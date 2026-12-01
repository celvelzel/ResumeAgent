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
        # Page images need Poppler; without it the render still happens and the
        # report says why there are none.
        if preflight('Resume')['poppler']['pdftoppm']:
            self.assertEqual(len(report['files']['docx_pngs']),1)
            self.assertTrue(report['files']['docx_pngs'][0].startswith('resume-preview-docx-page-'))
            self.assertIn('machine-checked',docx['visual_qa']['reason'])
        else:
            self.assertEqual(report['files']['docx_pngs'],[])
            self.assertIn('Poppler is unavailable',docx['visual_qa']['reason'])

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

