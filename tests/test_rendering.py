"""Real synthetic exports plus independent text/geometry checks; no real candidates."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from scripts.artifact_utils import canonical_hash
from scripts.errors import ArtifactValidationError
from scripts.render_resume import render_resume, document_blocks
from scripts.preflight import preflight, discover_font
from scripts.presentation.pdf_format import extracted_text, reading_order_text
from scripts.presentation.text_layout import normalized_text
from scripts.templates import load_template
from synthetic_data import (resume_demo, job, review, seal, write_fake_converter,
                            write_reversed_converter)

# Exporting needs a font that covers the sample text. A host without one cannot
# run these assertions at all, so say so instead of reporting a false failure.
FONT_AVAILABLE = discover_font('简历 Resume').get('status') == 'AVAILABLE'
NO_FONT = 'no usable font in this environment; rendering assertions not executed'


def requires_font(test):
    """Mark one export test as needing a usable font."""
    def wrapper(self):
        if not FONT_AVAILABLE:
            self.skipTest(NO_FONT)
        return test(self)
    wrapper.__name__ = test.__name__
    return wrapper


def access_rules_protected(path):
    """True when a Windows directory's DACL is protected from its parent.

    `tempfile.mkdtemp` asks for mode 0700, and Windows turns that into exactly
    this flag: the directory keeps only the ACEs written to it and inherits
    nothing. Reading the flag is the property the staging rule controls, and it
    does not depend on a shell or on which ACEs the parent happens to carry.
    """
    import ctypes
    SE_FILE_OBJECT = 1
    DACL_SECURITY_INFORMATION = 4
    SE_DACL_PROTECTED = 0x1000
    advapi32 = ctypes.WinDLL('advapi32', use_last_error=True)
    advapi32.GetNamedSecurityInfoW.argtypes = [
        ctypes.c_wchar_p, ctypes.c_int, ctypes.c_uint32,
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_void_p)]
    advapi32.GetSecurityDescriptorControl.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint16), ctypes.POINTER(ctypes.c_uint32)]
    descriptor = ctypes.c_void_p()
    error = advapi32.GetNamedSecurityInfoW(
        str(path), SE_FILE_OBJECT, DACL_SECURITY_INFORMATION,
        None, None, None, None, ctypes.byref(descriptor))
    if error:
        raise OSError(error, 'GetNamedSecurityInfoW failed for %s' % path)
    control, revision = ctypes.c_uint16(), ctypes.c_uint32()
    advapi32.GetSecurityDescriptorControl(
        descriptor, ctypes.byref(control), ctypes.byref(revision))
    return bool(control.value & SE_DACL_PROTECTED)


class RenderingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.output = self.root / 'out'
    def tearDown(self):
        self.temp.cleanup()
    def report(self):
        return json.loads((self.output / 'presentation-report.json').read_text(encoding='utf-8'))
    def assert_passed(self, report):
        self.assertEqual(report['formats']['pdf']['status'],'AUTOMATED_CHECKS_PASSED')
        self.assertTrue(report['formats']['pdf']['coverage']['passed'])
        self.assertTrue(report['formats']['pdf']['bounds']['passed'])
        self.assertTrue(report['formats']['pdf']['possible_overlap']['passed'])
        self.assertTrue(report['formats']['docx']['exact_text_and_order'])
        self.assertEqual(report['formats']['docx']['visual_qa']['status'],'UNVERIFIED')
        self.assertFalse(report['delivery_ready'])
    @requires_font
    def test_final_gate_preview_and_overwrite(self):
        d,c=resume_demo()
        with self.assertRaises(ArtifactValidationError):render_resume(d,c,self.output)
        self.assertFalse(self.output.exists())
        result=render_resume(d,c,self.output,review=review(d,'PENDING',catalog=c),preview=True)
        self.assertEqual(result['status'],'PREVIEW')
        report=self.report();self.assert_passed(report)
        from pypdf import PdfReader
        self.assertIn('PREVIEW',PdfReader(str(self.output/'resume-preview.pdf')).pages[0].extract_text())
        from docx import Document
        self.assertIn('PREVIEW',Document(str(self.output/'resume-preview.docx')).sections[0].header.paragraphs[0].text)
        with self.assertRaises(ArtifactValidationError):render_resume(d,c,self.output,review=review(d,catalog=c))
    @requires_font
    def test_export_directory_inherits_readable_access(self):
        # Staging with a mode-0700 temp directory gives Windows a protected DACL,
        # and the rename carries it to the export: only the rendering identity can
        # open the files, so the bridge and the person cannot show the pages.
        d,c=resume_demo()
        render_resume(d,c,self.output,review=review(d,'PENDING',catalog=c),preview=True)
        report=self.output/'presentation-report.json'
        self.assertTrue(report.is_file())
        # The person opening the page is the outcome that matters, so read a
        # file from the export instead of trusting the listing alone.
        self.assertIn('formats',json.loads(report.read_text(encoding='utf-8')))
        if sys.platform=='win32':
            # "Inherited" cannot be read from the ACL text: a child of a parent
            # with no inheritable ACEs correctly shows none, and a runner's TEMP
            # is exactly that. Ask Windows for the property the staging rule
            # actually controls — whether the DACL is protected from the parent.
            # Get-Acl is unavailable in the runner's session, so read the security
            # descriptor directly instead of shelling out.
            self.assertFalse(access_rules_protected(self.output),
                             'the export must not carry a protected DACL; a plain directory would inherit')
    @requires_font
    def test_many_claims_multipage_and_reorder(self):
        d,c=resume_demo(entry_count=7,bullets_per_entry=5)
        self.assertGreater(len(d['claims']),22)
        d['claims'].reverse()
        d['document']['sections'][1]['entries'].reverse();seal(d)
        render_resume(d,c,self.output,review=review(d,catalog=c))
        report=self.report();self.assert_passed(report)
        self.assertGreater(report['formats']['pdf']['page_count'],1)
        self.assertEqual(len(report['claim_order']),len(d['claims']))
        self.assertEqual(set(report['claim_order']),{x['id'] for x in d['claims']})
        self.assertEqual(report['formats']['pdf']['minimum_body_font_pt'],11)
    @requires_font
    def test_cn_and_exact_escaped_multiline_text(self):
        d,c=resume_demo('zh-CN',entry_count=2)
        text='合成 & <tag> "引号"\r\nPython / FastAPI / 账户服务\t详情\nhttps://example.invalid/'+'VeryLongUnbrokenToken'*35
        cid=d['document']['sections'][1]['entries'][0]['bullet_claim_ids'][0]
        next(x for x in d['claims'] if x['id']==cid)['text']=text;seal(d)
        render_resume(d,c,self.output,review=review(d,catalog=c))
        report=self.report();self.assert_passed(report)
        self.assertTrue(report['font']['cjk_required'])
        self.assertEqual(report['formats']['pdf']['minimum_body_font_pt'],10.5)
        from docx import Document
        self.assertIn(text,[p.text for p in Document(str(self.output/'resume.docx')).paragraphs])
    @requires_font
    def test_huge_single_claim_across_pages(self):
        d,c=job();d['claims'][0]['text']='LongUnbrokenToken'*1200;seal(d)
        render_resume(d,c,self.output,review=review(d,'PENDING',catalog=c),preview=True)
        self.assert_passed(self.report())
        self.assertGreater(self.report()['formats']['pdf']['page_count'],2)
    @requires_font
    def test_style_change_and_stale_review(self):
        d,c=resume_demo();before=copy.deepcopy(d);r=review(d,catalog=c)
        render_resume(d,c,self.output,review=r)
        settings=load_template('en-classic');settings['body_pt']=11.5
        second=self.root/'second'
        render_resume(d,c,second,settings,review=r)
        self.assertEqual(d,before)
        newer=json.loads((second/'presentation-report.json').read_text())
        self.assertEqual(newer['draft_content_sha256'],self.report()['draft_content_sha256'])
        self.assertNotEqual(newer['template']['settings_sha256'],self.report()['template']['settings_sha256'])
        d['claims'][0]['text']='Changed text';seal(d)
        with self.assertRaises(ArtifactValidationError):render_resume(d,c,self.root/'stale',review=r)
    def test_fail_blocked_and_v1(self):
        d,c=job()
        for verdict in ('FAIL','BLOCKED'):
            with self.assertRaises(ArtifactValidationError):render_resume(d,c,self.output,review=review(d,verdict,catalog=c),preview=True)
        d.pop('schema_version')
        with self.assertRaisesRegex(ArtifactValidationError,'Upgrade required'):render_resume(d,c,self.output,preview=True)
    def test_missing_font_blocks_and_preflight_converter(self):
        info=preflight('中文测试',font_path=self.root/'absent.ttf')
        self.assertFalse(info['ready'])
        self.assertEqual(info['formats']['pdf']['status'],'BLOCKED')
        self.assertEqual(info['docx_converter']['status'],'UNAVAILABLE')
        d,c=job()
        with self.assertRaisesRegex(ArtifactValidationError,'Preflight blocked'):render_resume(d,c,self.output,review=review(d,catalog=c),font_path=self.root/'absent.ttf')
    @requires_font
    def test_added_removed_claims(self):
        d,c=resume_demo();entry=d['document']['sections'][1]['entries'][0]
        removed=entry['bullet_claim_ids'].pop()
        d['claims']=[x for x in d['claims'] if x['id']!=removed]
        new={'id':'NEW','text':'New synthetic supported detail','evidence_ids':['E-1']}
        d['claims'].insert(0,new);entry['detail_claim_ids']=['NEW'];seal(d)
        render_resume(d,c,self.output,review=review(d,catalog=c))
        self.assert_passed(self.report())
        self.assertIn('NEW',self.report()['claim_order'])
        self.assertNotIn(removed,self.report()['claim_order'])
    def test_cli_malformed(self):
        p=self.root/'bad.json';p.write_text('{"schema_version":1,"schema_version":2}')
        result=subprocess.run([sys.executable,'-m','scripts.render_resume','--draft',str(p),'--catalog',str(p),'--output-dir',str(self.output)],capture_output=True,text=True)
        self.assertNotEqual(result.returncode,0)
        self.assertIn('Duplicate JSON key',json.loads(result.stdout)['error'])
    @requires_font
    def test_section_kept_with_wrapped_title(self):
        d,c=resume_demo(entry_count=1,bullets_per_entry=1)
        education=d['document']['sections'][0]['entries'][0]
        project=d['document']['sections'][1]['entries'][0]
        changes={education['detail_claim_ids'][0]:'Synthetic coursework and verified detail\n'*39,
                 project['title_claim_id']:'Synthetic project title\nSupported implementation context\nInterface test delivery'}
        for claim in d['claims']:
            if claim['id'] in changes:
                claim['text']=changes[claim['id']]
                for record in c['evidence']:
                    if record['id'] in claim['evidence_ids']:
                        record.update(fact=claim['text'],quote=claim['text'])
        seal(d);render_resume(d,c,self.output,review=review(d,catalog=c))
        from pypdf import PdfReader
        pages=[p.extract_text() for p in PdfReader(self.output/'resume.pdf').pages]
        heading_page=next(i for i,text in enumerate(pages) if 'Projects' in text)
        title_page=next(i for i,text in enumerate(pages) if 'Synthetic project title' in text)
        self.assertEqual(heading_page,title_page)
        self.assert_passed(self.report())

    @requires_font
    def test_v6_native_heading_label_and_photo_keep_the_review_bound(self):
        from docx import Document
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from PIL import Image
        import pdfplumber

        draft, catalog = resume_demo('zh-CN', entry_count=1, bullets_per_entry=1)
        entry = draft['document']['sections'][1]['entries'][0]
        bullet_id = entry['bullet_claim_ids'][0]
        bullet = next(claim for claim in draft['claims'] if claim['id'] == bullet_id)
        bullet['text'] = '回归验证：' + bullet['text']
        seal(draft)
        receipt = review(draft, catalog=catalog)
        render_resume(draft, catalog, self.output, 'cn-v6', review=receipt)
        no_photo = self.report()
        self.assert_passed(no_photo)
        self.assertIsNone(no_photo['photo'])

        photo = self.root / 'synthetic.png'
        Image.new('RGB', (100, 140), '#6285A4').save(photo)
        second = self.root / 'photo-export'
        render_resume(draft, catalog, second, 'cn-v6', review=receipt, photo_path=photo)
        report = json.loads((second / 'presentation-report.json').read_text(encoding='utf-8'))
        self.assert_passed(report)
        self.assertEqual(report['draft_content_sha256'], no_photo['draft_content_sha256'])
        self.assertEqual(report['template']['settings_sha256'], no_photo['template']['settings_sha256'])
        self.assertEqual(len(report['photo']['sha256']), 64)
        self.assertNotIn(str(photo), json.dumps(report))
        self.assertEqual(report['formats']['pdf']['minimum_body_font_pt'], 10.5)
        doc = Document(second / 'resume.docx')
        self.assertEqual(doc.paragraphs[0].alignment, WD_ALIGN_PARAGRAPH.CENTER)
        self.assertEqual(len(doc.element.xpath('.//wp:anchor/wp:docPr[@descr="Resume portrait"]')), 1)
        self.assertFalse(doc.sections[0]._sectPr.xpath('./w:docGrid'))
        self.assertAlmostEqual(doc.styles['Normal'].paragraph_format.line_spacing.pt,
                               10.5 * load_template('cn-v6')['line_spacing'], delta=.05)
        heading = next(p for p in doc.paragraphs if p.style.name == 'Heading 1')
        self.assertEqual(heading.text, '教育背景')
        self.assertTrue(heading._p.xpath('.//wp:anchor[@behindDoc="1"]/wp:positionV[@relativeFrom="line"]'))
        date_run = next(run for p in doc.paragraphs for run in p.runs if run.text.startswith('\t'))
        self.assertTrue(date_run.italic)
        self.assertTrue(doc.part.numbering_part.element.xpath('.//w:lvlText[@w:val="•"]'))
        paragraph = next(p for p in doc.paragraphs if p.text == bullet['text'])
        self.assertEqual(paragraph.runs[0].text, '回归验证：')
        self.assertTrue(paragraph.runs[0].bold)
        self.assertTrue(paragraph._p.xpath('.//w:numPr'))
        with pdfplumber.open(second / 'resume.pdf') as pdf:
            page = pdf.pages[0]
            self.assertEqual(len(page.images), 1)
            self.assertGreaterEqual(page.images[0]['x0'], page.width * .75)
            self.assertTrue(any(curve['width'] >= 95 and curve['height'] == 15 for curve in page.curves))
            self.assertTrue(any(1.9 < curve['width'] < 2.3 for curve in page.curves))
        with pdfplumber.open(self.output / 'resume.pdf') as pdf:
            self.assertFalse(pdf.pages[0].images)

    @requires_font
    def test_v6_wraps_long_titles_keeps_dates_and_continues_across_pages(self):
        from pypdf import PdfReader

        draft, catalog = resume_demo('zh-CN', entry_count=7, bullets_per_entry=5)
        entries = draft['document']['sections'][1]['entries']
        claims = {claim['id']: claim for claim in draft['claims']}
        for entry in entries:
            claims[entry['title_claim_id']]['text'] *= 7
            for cid in entry['bullet_claim_ids']:
                claims[cid]['text'] *= 4
        seal(draft)
        render_resume(draft, catalog, self.output, 'cn-v6', review=review(draft, catalog=catalog))
        report = self.report()
        self.assert_passed(report)
        self.assertGreater(report['formats']['pdf']['page_count'], 1)
        self.assertEqual(report['formats']['pdf']['minimum_body_font_pt'], 10.5)
        pages = PdfReader(self.output / 'resume.pdf').pages
        for number, page in enumerate(pages, 1):
            self.assertIn(str(number), page.extract_text().splitlines())

    def test_photo_requires_v6_and_a_readable_presentation_input(self):
        draft, catalog = resume_demo('zh-CN')
        bad_image = self.root / 'fake.png'
        bad_image.write_text('not a PNG')
        with self.assertRaisesRegex(ArtifactValidationError, 'requires a v6 layout'):
            render_resume(draft, catalog, self.output, preview=True, photo_path=bad_image)
        with self.assertRaisesRegex(ArtifactValidationError, 'readable JPEG or PNG'):
            render_resume(draft, catalog, self.output, 'cn-v6', preview=True, photo_path=bad_image)
        self.assertFalse(self.output.exists())

    @requires_font
    def test_v6_education_columns_preserve_optional_header_order_and_stack_long_fields(self):
        from docx import Document
        import pdfplumber

        draft, catalog = resume_demo('zh-CN', entry_count=1)
        header = draft['document']['header']
        header['subtitle_after_contacts'] = True
        school = draft['document']['sections'][0]['entries'][0]
        school['qualification_claim_id'] = 'QUAL'
        qualification = {'id': 'QUAL', 'text': '合成理学硕士', 'evidence_ids': ['E-1']}
        draft['claims'].append(qualification)
        seal(draft)
        receipt = review(draft, catalog=catalog)
        render_resume(draft, catalog, self.output, 'cn-v6', review=receipt)
        report = self.report()
        self.assert_passed(report)
        self.assertLess(report['claim_order'].index(header['contact_claim_ids'][-1]),
                        report['claim_order'].index(header['subtitle_claim_id']))

        doc = Document(self.output / 'resume.docx')
        row = next(p for p in doc.paragraphs if qualification['text'] in p.text)
        self.assertEqual(len(row.text.split('\t')), 3)
        self.assertEqual(row.text.split('\t')[1], qualification['text'])
        with pdfplumber.open(self.output / 'resume.pdf') as pdf:
            first_page = pdf.pages[0]
            words = first_page.extract_words()
            degree = next(word for word in words if word['text'] == qualification['text'])
            self.assertGreater(degree['x0'], 200)
            self.assertLess(degree['x0'], 230)

        qualification['text'] = '合成跨专业项目研究和工程实践学位方向' * 4
        seal(draft)
        with self.assertRaises(ArtifactValidationError):
            render_resume(draft, catalog, self.root / 'stale', 'cn-v6', review=receipt)
        stacked = self.root / 'stacked'
        render_resume(draft, catalog, stacked, 'cn-v6', review=review(draft, catalog=catalog))
        paragraphs = Document(stacked / 'resume.docx').paragraphs
        self.assertIn(qualification['text'], [p.text for p in paragraphs])


class VisualAcceptanceTests(unittest.TestCase):
    """The DOCX gets a layout estimate always, and real pages when a converter is named."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.output = self.root / 'out'
    def tearDown(self):
        self.temp.cleanup()
    def report(self):
        return json.loads((self.output / 'presentation-report.json').read_text(encoding='utf-8'))

    def test_oblique_glyph_boxes_allow_natural_slant_but_detect_overlap(self):
        from scripts.presentation.docx_render import _glyph_overlaps

        def oblique(char, x):
            return {'text': char, 'top': 20, 'bottom': 30, 'x0': x - .8, 'x1': x + 8.2,
                    'matrix': (.05, 0., .015, .05, x, 70.), 'adv': 120.}

        self.assertFalse(_glyph_overlaps([oblique('2', 20), oblique('0', 26)], 1))
        self.assertEqual(_glyph_overlaps([oblique('2', 20), oblique('0', 23)], 1),
                         [{'page': 1, 'text': '20'}])

    @requires_font
    def test_rendered_docx_audit_failure_prevents_publishing(self):
        draft, catalog = resume_demo()
        converter = write_fake_converter(self.root)
        with patch('scripts.render_resume.render_docx_pages', return_value={'audit': {'status': 'FAIL'}}):
            with self.assertRaisesRegex(ArtifactValidationError, 'Converted DOCX checks failed'):
                render_resume(draft, catalog, self.output, preview=True, converter=converter)
        self.assertFalse(self.output.exists())

    @requires_font
    def test_layout_audit_estimates_without_a_converter(self):
        d,c=resume_demo()
        render_resume(d,c,self.output,review=review(d,'PENDING',catalog=c),preview=True)
        report=self.report();audit=report['formats']['docx']['layout_audit']
        self.assertEqual(audit['status'],'PASS')
        self.assertEqual(audit['estimated_pages'],report['formats']['pdf']['page_count'])
        self.assertFalse(audit['page_budget_exceeded'])
        self.assertIn('not a render',audit['method_note'])
        self.assertEqual(report['formats']['docx']['visual_qa']['status'],'UNVERIFIED')
        self.assertFalse(report['delivery_ready'])

    @requires_font
    def test_layout_audit_flags_a_document_over_the_page_budget(self):
        d,c=resume_demo(entry_count=7,bullets_per_entry=5)
        render_resume(d,c,self.output,review=review(d,'PENDING',catalog=c),preview=True)
        audit=self.report()['formats']['docx']['layout_audit']
        self.assertEqual(audit['status'],'ATTENTION')
        self.assertTrue(audit['page_budget_exceeded'])
        self.assertGreater(audit['estimated_pages'],1)
        self.assertIn('page budget',audit['warnings'][0])

    @requires_font
    def test_a_configured_converter_renders_and_checks_the_pages(self):
        d,c=resume_demo()
        converter=write_fake_converter(self.root)
        render_resume(d,c,self.output,review=review(d,'PENDING',catalog=c),preview=True,
                      converter=str(converter))
        report=self.report();docx=report['formats']['docx']
        self.assertEqual(docx['visual_qa']['status'],'RENDERED')
        self.assertEqual(docx['visual_qa']['page_count'],1)
        self.assertTrue(docx['render_audit']['coverage']['passed'])
        self.assertTrue(docx['render_audit']['bounds']['passed'])
        self.assertEqual(docx['render_audit']['coverage']['missing_claim_ids'],[])
        self.assertEqual(report['files']['docx_pdf'],'resume-preview-docx.pdf')
        self.assertTrue((self.output/'resume-preview-docx.pdf').is_file())
        self.assertFalse(report['delivery_ready'])
        # Page images come from Poppler when it is installed, otherwise from the
        # bundled rasterizer; either way the converted pages can be inspected.
        if preflight('Resume')['poppler']['pdftoppm']:
            self.assertEqual(len(report['files']['docx_pngs']),1)
            self.assertTrue(report['files']['docx_pngs'][0].startswith('resume-preview-docx-page-'))
            self.assertIn('machine-checked',docx['visual_qa']['reason'])
        else:
            self.assertEqual(len(report['files']['docx_pngs']),1)
            self.assertTrue(report['files']['docx_pngs'][0].startswith('resume-preview-docx-page-'))
            self.assertTrue((self.output/report['files']['docx_pngs'][0]).is_file())
            self.assertIn('machine-checked',docx['visual_qa']['reason'])

    @requires_font
    def test_the_bundled_converter_renders_the_english_export(self):
        # The converter that ships with the project is a real renderer, not a
        # fixture: its pages must pass the same audit a desktop conversion does.
        d,c=resume_demo()
        converter=Path(__file__).resolve().parents[1]/'scripts'/'presentation'/'docx_convert.py'
        render_resume(d,c,self.output,review=review(d,'PENDING',catalog=c),preview=True,
                      converter=str(converter))
        report=self.report();docx=report['formats']['docx'];audit=docx['render_audit']
        self.assertEqual(docx['visual_qa']['status'],'RENDERED')
        self.assertEqual(audit['status'],'PASS')
        self.assertEqual(audit['coverage']['missing_claim_ids'],[])
        self.assertTrue(audit['bounds']['passed'])
        self.assertTrue(audit['possible_overlap']['passed'])
        self.assertGreaterEqual(audit['minimum_rendered_font_pt'],load_template('en-classic')['body_pt']-.5)
        self.assertEqual(report['formats']['docx']['page_count'],audit['page_count'])
        self.assertEqual(len(report['files']['docx_pngs']),audit['page_count'])
        self.assertTrue((self.output/report['files']['docx_pdf']).is_file())

    @requires_font
    def test_the_bundled_converter_renders_the_v6_export_with_a_photo(self):
        # Anchored pictures, the section strip, tab stops and hanging bullets are
        # the constructs this converter exists to lay out for the v6 template.
        from PIL import Image
        d,c=resume_demo('zh-CN',entry_count=2,bullets_per_entry=2)
        photo=self.root/'synthetic.png'
        Image.new('RGB',(100,140),'#6285A4').save(photo)
        converter=Path(__file__).resolve().parents[1]/'scripts'/'presentation'/'docx_convert.py'
        render_resume(d,c,self.output,'cn-v6',review=review(d,catalog=c),
                      converter=str(converter),photo_path=photo)
        report=self.report();audit=report['formats']['docx']['render_audit']
        self.assertEqual(audit['status'],'PASS')
        self.assertEqual(audit['coverage']['missing_claim_ids'],[])
        self.assertEqual(audit['page_count'],report['formats']['pdf']['page_count'])
        self.assertGreaterEqual(audit['minimum_rendered_font_pt'],load_template('cn-v6')['body_pt']-.5)

    def test_the_bundled_converter_refuses_content_it_cannot_place(self):
        # Dropping a table silently would let an incomplete page pass the check.
        from docx import Document
        source=self.root/'table.docx'
        document=Document()
        document.add_paragraph('Synthetic paragraph')
        document.add_table(rows=1,cols=1).cell(0,0).text='Synthetic table cell'
        document.save(str(source))
        converter=Path(__file__).resolve().parents[1]/'scripts'/'presentation'/'docx_convert.py'
        outdir=self.root/'converted'
        result=subprocess.run([sys.executable,str(converter),'--headless','--convert-to','pdf',
                               '--outdir',str(outdir),str(source)],
                              capture_output=True,text=True)
        self.assertEqual(result.returncode,2)
        self.assertIn('tables',result.stderr)
        self.assertFalse((outdir/'table.pdf').exists())

    @requires_font
    def test_a_broken_converter_stops_the_export(self):
        d,c=resume_demo()
        broken=self.root/'broken.py'
        broken.write_text('import sys\nsys.exit(3)\n',encoding='utf-8')
        with self.assertRaises(ArtifactValidationError):
            render_resume(d,c,self.output,review=review(d,'PENDING',catalog=c),preview=True,
                          converter=str(broken))
        self.assertFalse(self.output.exists())

    @requires_font
    def test_a_converter_may_write_the_glyphs_in_another_order(self):
        d,c=resume_demo()
        converter=write_reversed_converter(self.root)
        render_resume(d,c,self.output,review=review(d,'PENDING',catalog=c),preview=True,
                      converter=str(converter))
        docx=self.report()['formats']['docx']
        self.assertEqual(docx['visual_qa']['status'],'RENDERED')
        self.assertEqual(docx['render_audit']['coverage']['missing_claim_ids'],[])
        self.assertTrue(docx['render_audit']['text_order']['passed'])
        # The fixture only proves something when the stream order really differs.
        import pdfplumber
        from pypdf import PdfReader
        converted=self.output/'resume-preview-docx.pdf'
        stream=normalized_text(extracted_text(PdfReader(str(converted))))
        with pdfplumber.open(str(converted)) as pdf:
            seen=normalized_text(reading_order_text(pdf.pages))
        name=normalized_text('Synthetic Example Alex Chen')
        self.assertNotEqual(stream,seen)
        self.assertIn(name,seen)
        self.assertNotIn(name,stream)

    @requires_font
    def test_the_docx_names_the_selected_font_instead_of_a_theme_font(self):
        d,c=resume_demo()
        render_resume(d,c,self.output,review=review(d,'PENDING',catalog=c),preview=True)
        from docx import Document
        from docx.oxml.ns import qn
        document=Document(str(self.output/'resume-preview.docx'))
        family=self.report()['font']['family']
        def fonts_of(element):
            rpr=element.find(qn('w:rPr'))
            return None if rpr is None else rpr.find(qn('w:rFonts'))
        for style_name in ('Normal','Title','Heading 1'):
            fonts=fonts_of(document.styles[style_name].element)
            self.assertIsNotNone(fonts,style_name)
            for key in ('ascii','hAnsi','eastAsia','cs'):
                self.assertEqual(fonts.get(qn('w:'+key)),family,style_name)
            for key in ('asciiTheme','hAnsiTheme','eastAsiaTheme','cstheme'):
                self.assertIsNone(fonts.get(qn('w:'+key)),style_name)
        for paragraph in document.paragraphs:
            for run in paragraph.runs:
                fonts=fonts_of(run._element)
                if fonts is None:
                    continue
                for key in ('ascii','hAnsi','eastAsia','cs'):
                    self.assertEqual(fonts.get(qn('w:'+key)),family)
                self.assertIsNone(fonts.get(qn('w:asciiTheme')))
        name_run=document.paragraphs[0].runs[0]
        self.assertEqual(fonts_of(name_run._element).get(qn('w:eastAsia')),family)

    @requires_font
    def test_the_docx_styles_follow_the_template_not_the_default_template(self):
        d,c=resume_demo()
        render_resume(d,c,self.output,review=review(d,'PENDING',catalog=c),preview=True)
        from docx import Document
        from docx.oxml.ns import qn
        document=Document(str(self.output/'resume-preview.docx'))
        settings=load_template('en-classic')
        title=document.styles['Title'].element
        self.assertIsNone(title.find(qn('w:pPr')).find(qn('w:pBdr')))
        self.assertIsNone(title.find(qn('w:rPr')).find(qn('w:spacing')))
        heading=document.styles['Heading 1'].element
        self.assertIsNone(heading.find(qn('w:rPr')).find(qn('w:b')))
        border=heading.find(qn('w:pPr')).find(qn('w:pBdr')).find(qn('w:bottom'))
        self.assertEqual(border.get(qn('w:color')),settings['accent_color'][1:])
        self.assertEqual(border.get(qn('w:val')),'single')


if __name__=='__main__':unittest.main()

