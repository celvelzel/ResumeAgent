"""Render a reviewed v2 document without rewriting or truncating its claims."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.artifact_utils import ArtifactValidationError, canonical_hash, validate_job, load_json, ensure_output_path
from scripts.document_model import document_references
from scripts.preflight import preflight

ROOT = Path(__file__).resolve().parents[1]
KINDS = ('education', 'skills', 'projects', 'experience', 'awards', 'activities', 'summary')
PREVIEW = 'PREVIEW - NOT FINAL - REVIEW PENDING'
LABELS = {
    'zh-CN': dict(zip(KINDS, ('教育背景', '专业技能', '项目经历', '工作经历', '获奖情况', '活动经历', '个人简介'))),
    'en': dict(zip(KINDS, ('Education', 'Skills', 'Projects', 'Experience', 'Awards', 'Activities', 'Summary')))
}


def load_template(template):
    if isinstance(template, dict):
        settings = dict(template)
    else:
        path = Path(template)
        if not path.is_file():
            if template not in ('cn-tech-clean', 'en-classic'):
                raise ArtifactValidationError('Unknown template')
            path = ROOT / 'templates' / (template + '.json')
        settings = load_json(path)
    required = {'id', 'version', 'language', 'page', 'margin_mm', 'body_pt', 'line_spacing',
                'name_pt', 'section_pt', 'text_color', 'accent_color', 'section_gap_pt',
                'paragraph_gap_pt', 'page_budget', 'labels'}
    if set(settings) != required or settings['language'] not in ('zh-CN', 'en') or settings['page'] != 'A4':
        raise ArtifactValidationError('Invalid template settings')
    for key in ('margin_mm', 'body_pt', 'line_spacing', 'name_pt', 'section_pt',
                'section_gap_pt', 'paragraph_gap_pt', 'page_budget', 'version'):
        if isinstance(settings[key], bool) or not isinstance(settings[key], (int, float)) or settings[key] <= 0:
            raise ArtifactValidationError('Invalid positive template setting: ' + key)
    if not 12 <= settings['margin_mm'] <= 30 or not 10.5 <= settings['body_pt'] <= 14:
        raise ArtifactValidationError('Template margins/body size outside readable bounds')
    if not 1.15 <= settings['line_spacing'] <= 1.5 or settings['section_pt'] < settings['body_pt']:
        raise ArtifactValidationError('Invalid template hierarchy or leading')
    if set(settings['labels']) != set(KINDS) or any(not isinstance(v, str) or not v.strip() for v in settings['labels'].values()):
        raise ArtifactValidationError('Controlled section labels required')
    if settings['labels'] != LABELS[settings['language']]:
        raise ArtifactValidationError('Section labels must use the controlled language vocabulary')
    for key in ('text_color', 'accent_color'):
        if not re.fullmatch(r'#[0-9A-Fa-f]{6}', settings[key]):
            raise ArtifactValidationError('Invalid color: ' + key)
    return settings


def document_blocks(draft, settings):
    """One common ordered stream for both formats; IDs, never array positions."""
    claims = {item['id']: item['text'] for item in draft['claims']}
    def claim_block(role, claim_id, **extra):
        return {'role': role, 'claims': [{'id': claim_id, 'text': claims[claim_id]}], **extra}
    blocks = []
    for reference in document_references(draft['document']):
        role = reference.role
        if role == 'section':
            blocks.append({'role': 'section', 'claims': [], 'text': settings['labels'][reference.section_kind],
                           'section_id': reference.section_id})
        elif role == 'title':
            blocks.append(claim_block('title_date', reference.claim_id, has_title=True, has_date=False,
                                      entry_id=reference.entry_id))
        elif role == 'date':
            previous = blocks[-1] if blocks else None
            if (previous and previous['role'] == 'title_date' and previous['entry_id'] == reference.entry_id
                    and not previous['has_date']):
                previous['claims'].append({'id': reference.claim_id, 'text': claims[reference.claim_id]})
                previous['has_date'] = True
            else:
                blocks.append(claim_block('title_date', reference.claim_id, has_title=False, has_date=True,
                                          entry_id=reference.entry_id))
        elif role in ('name', 'subtitle', 'contact'):
            blocks.append(claim_block(role, reference.claim_id))
        else:
            blocks.append(claim_block(role, reference.claim_id, entry_id=reference.entry_id))
    return blocks


def _plain_text_check(blocks):
    for block in blocks:
        for claim in block['claims']:
            text = claim['text']
            if not text.strip() or any(ord(c) < 32 and c not in '\n\r\t' for c in text):
                raise ArtifactValidationError('Empty or unsupported control text in claim: ' + claim['id'])


def _wrap(text, width, font, size):
    """Width-measured wrapping, including CJK and unbroken URLs. No character drops."""
    from reportlab.pdfbase.pdfmetrics import stringWidth
    lines = []
    # Preserve explicit blank lines; whitespace differences are reported, not rewritten in draft.
    for paragraph in text.replace('\r\n', '\n').replace('\r', '\n').split('\n'):
        if not paragraph:
            lines.append('')
            continue
        remaining = paragraph.expandtabs(4)
        while remaining:
            taken = 0
            for i, char in enumerate(remaining):
                if stringWidth(remaining[:i + 1], font, size) > width:
                    break
                taken = i + 1
            if taken == len(remaining):
                lines.append(remaining)
                break
            if taken == 0:
                raise ArtifactValidationError('A glyph exceeds available line width')
            space = remaining.rfind(' ', 0, taken + 1)
            split = space + 1 if space >= max(1, taken // 2) else taken
            lines.append(remaining[:split])
            remaining = remaining[split:]
    return lines


def _pdf(path, blocks, settings, font, preview):
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.lib.colors import HexColor
    from reportlab.pdfbase.pdfmetrics import stringWidth, getAscentDescent
    page_width, page_height = A4
    margin = settings['margin_mm'] * mm
    width = page_width - 2 * margin
    top = page_height - margin
    bottom = margin + 14
    canvas = Canvas(str(path), pagesize=A4, pageCompression=1)
    canvas.setTitle('Resume preview' if preview else 'Resume')
    canvas.setAuthor('')
    y = top
    page = 1
    placements = []
    warnings = []
    page_usage = []

    def decoration():
        canvas.setFont(font['pdf_name'], settings['body_pt'])
        canvas.setFillColor(HexColor(settings['text_color']))
        if preview:
            canvas.setFillColor(HexColor('#9B1C20'))
            canvas.drawString(margin, page_height - margin + 9, PREVIEW)
            canvas.setFillColor(HexColor(settings['text_color']))
        canvas.drawRightString(page_width - margin, margin - 6, str(page))

    def next_page():
        nonlocal page, y
        page_usage.append({'page': page, 'bottom_whitespace_pt': max(0, y - bottom)})
        canvas.showPage()
        page += 1
        decoration()
        y = top

    def ensure(height):
        nonlocal y
        if y - height < bottom and y < top:
            next_page()

    def lines_for(text, available, size):
        return _wrap(text, available, font['pdf_name'], size)

    def draw_lines(lines, cid, x, available, size, align='left', bullet=False):
        nonlocal y
        leading = size * settings['line_spacing']
        ascent, descent = getAscentDescent(font['pdf_name'], size)
        canvas.setFont(font['pdf_name'], size)
        for i, line in enumerate(lines):
            ensure(leading)
            # Page changes reset canvas font, so always restore the content size.
            canvas.setFont(font['pdf_name'], size)
            baseline = y - max(ascent, size * .8)
            xpos = x + available - stringWidth(line, font['pdf_name'], size) if align == 'right' else x
            canvas.drawString(xpos, baseline, line)
            if bullet and i == 0:
                canvas.drawString(x - 10, baseline, '-')
            placements.append({'claim_id': cid, 'page': page, 'text': line, 'font_pt': size,
                               'bounds': [xpos, baseline + descent,
                                          xpos + stringWidth(line, font['pdf_name'], size), baseline + ascent]})
            y -= leading

    decoration()
    for block_index, block in enumerate(blocks):
        role = block['role']
        size = settings['body_pt']
        canvas.setFillColor(HexColor(settings['text_color']))
        if role == 'section':
            size = settings['section_pt']
            # Reserve the actual next title block plus a body line, rather than
            # guessing two lines: wrapped titles otherwise move off the heading.
            reserve = settings['body_pt'] * settings['line_spacing'] * 2
            following = blocks[block_index + 1] if block_index + 1 < len(blocks) else None
            if following and following['role'] == 'title_date':
                if following['has_title'] and following['has_date']:
                    t, d = following['claims']
                    title_count = len(lines_for(t['text'], width * .72 - 12, settings['body_pt']))
                    date_count = len(lines_for(d['text'], width * .28, settings['body_pt']))
                    reserve = max(title_count, date_count) * settings['body_pt'] * settings['line_spacing']
                    reserve += settings['paragraph_gap_pt'] + settings['body_pt'] * settings['line_spacing']
            heading_height = settings['section_gap_pt'] + size * settings['line_spacing'] + 4
            ensure(min(heading_height + reserve, top - bottom))
            y -= settings['section_gap_pt']
            canvas.setFillColor(HexColor(settings['accent_color']))
            draw_lines(lines_for(block['text'], width, size), None, margin, width, size)
            canvas.setStrokeColor(HexColor(settings['accent_color']))
            canvas.setLineWidth(.4)
            canvas.line(margin, y + 1, page_width - margin, y + 1)
            y -= 4
            continue
        if role == 'name':
            size = settings['name_pt']
        if role == 'title_date' and block['has_title'] and block['has_date']:
            title, date = block['claims']
            date_width = width * .28
            gap = 12
            title_width = width - date_width - gap
            title_lines = lines_for(title['text'], title_width, size)
            date_lines = lines_for(date['text'], date_width, size)
            height = max(len(title_lines), len(date_lines)) * size * settings['line_spacing']
            follows_heading = block_index > 0 and blocks[block_index - 1]['role'] == 'section'
            can_keep = height <= top - bottom and (not follows_heading or height <= y - bottom)
            if can_keep:
                ensure(height)
                start = y
                draw_lines(title_lines, title['id'], margin, title_width, size)
                title_end = y
                y = start
                draw_lines(date_lines, date['id'], margin + title_width + gap, date_width, size, 'right')
                y = min(y, title_end)
            else:
                warnings.append('Oversized title/date block stacked across pages: ' + block['entry_id'])
                draw_lines(lines_for(title['text'], width, size), title['id'], margin, width, size)
                draw_lines(lines_for(date['text'], width, size), date['id'], margin, width, size, 'right')
        else:
            for claim in block['claims']:
                indent = 12 if role == 'bullet' else 0
                align = 'right' if role == 'title_date' and block['has_date'] else 'left'
                draw_lines(lines_for(claim['text'], width - indent, size), claim['id'],
                           margin + indent, width - indent, size, align, role == 'bullet')
        y -= settings['paragraph_gap_pt']
    page_usage.append({'page': page, 'bottom_whitespace_pt': max(0, y - bottom)})
    canvas.save()
    return {'placements': placements, 'page_usage': page_usage, 'warnings': warnings,
            'page_count': page, 'content_bounds': [margin, bottom, page_width - margin, top]}


def _docx(path, blocks, settings, font, preview):
    from docx import Document
    from docx.shared import Mm, Pt, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from reportlab.pdfbase.pdfmetrics import stringWidth
    document = Document()
    section = document.sections[0]
    section.page_width, section.page_height = Mm(210), Mm(297)
    section.top_margin = section.bottom_margin = section.left_margin = section.right_margin = Mm(settings['margin_mm'])
    normal = document.styles['Normal']
    normal.font.name = font['family']
    normal.font.size = Pt(settings['body_pt'])
    normal.font.color.rgb = RGBColor.from_string(settings['text_color'][1:])
    normal.paragraph_format.line_spacing = settings['line_spacing']
    normal.paragraph_format.space_after = Pt(settings['paragraph_gap_pt'])
    # Explicit East Asian/Latin assignments avoid accidental theme-font substitution.
    for style_name in ('Normal', 'Title', 'Heading 1'):
        style = document.styles[style_name]
        fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
        for key in ('ascii', 'hAnsi', 'eastAsia', 'cs'):
            fonts.set(qn('w:' + key), font['family'])
        style.font.name = font['family']
    document.styles['Title'].font.size = Pt(settings['name_pt'])
    document.styles['Title'].font.color.rgb = RGBColor(0, 0, 0)
    document.styles['Heading 1'].font.size = Pt(settings['section_pt'])
    document.styles['Heading 1'].font.color.rgb = RGBColor.from_string(settings['accent_color'][1:])
    document.core_properties.author = ''
    document.core_properties.title = 'Resume preview' if preview else 'Resume'
    if preview:
        for target in (section.header,):
            paragraph = target.paragraphs[0]
            run = paragraph.add_run(PREVIEW)
            run.font.size = Pt(settings['body_pt'])
            run.font.color.rgb = RGBColor.from_string('9B1C20')
    width_pt = (210 - 2 * settings['margin_mm']) / 25.4 * 72
    def text_run(paragraph, text):
        # python-docx's .text setter normalizes CR; explicit OOXML text retains
        # exact source characters while using native tabs and line breaks.
        run = paragraph.add_run()
        for part in re.split('(\n|\t)', text):
            if part == '\n':
                run.add_break()
            elif part == '\t':
                run.add_tab()
            elif part:
                run.add_text(part)
        return run
    expected = []
    bullet_count = 0
    title_date_count = 0
    for block in blocks:
        role = block['role']
        if role == 'section':
            paragraph = document.add_paragraph(block['text'], style='Heading 1')
            paragraph.paragraph_format.space_before = Pt(settings['section_gap_pt'])
            paragraph.paragraph_format.keep_with_next = True
            expected.append(paragraph.text)
            continue
        if role == 'title_date' and block['has_title'] and block['has_date']:
            title, date = block['claims']
            together = stringWidth(title['text'] + '    ' + date['text'], font['pdf_name'], settings['body_pt']) <= width_pt and not any(c in title['text'] + date['text'] for c in '\n\r\t')
            paragraph = document.add_paragraph()
            text_run(paragraph, title['text']).bold = True
            if together:
                paragraph.paragraph_format.tab_stops.add_tab_stop(Pt(width_pt), WD_TAB_ALIGNMENT.RIGHT)
                text_run(paragraph, '\t' + date['text'])
                expected.append(title['text'] + '\t' + date['text'])
            else:
                expected.append(title['text'])
                paragraph = document.add_paragraph()
                text_run(paragraph, date['text'])
                paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                expected.append(date['text'])
            paragraph.paragraph_format.keep_with_next = True
            title_date_count += 1
            continue
        for claim in block['claims']:
            style = 'Title' if role == 'name' else 'Normal'
            paragraph = document.add_paragraph(style=style)
            text_run(paragraph, claim['text'])
            if role == 'title_date':
                if block['has_date']:
                    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                else:
                    paragraph.runs[0].bold = True
                paragraph.paragraph_format.keep_with_next = True
            if role == 'bullet':
                # Real Word numbering, not extra text or a table/column.
                ppr = paragraph._p.get_or_add_pPr()
                num = OxmlElement('w:numPr')
                level = OxmlElement('w:ilvl'); level.set(qn('w:val'), '0')
                numid = OxmlElement('w:numId'); numid.set(qn('w:val'), '1')
                num.append(level); num.append(numid); ppr.append(num)
                paragraph.paragraph_format.left_indent = Pt(12)
                paragraph.paragraph_format.first_line_indent = Pt(-10)
                bullet_count += 1
            expected.append(claim['text'])
    # Use a dedicated decimal-free bullet definition, overriding the default numId assumption.
    numbering = document.part.numbering_part.element
    abstract = OxmlElement('w:abstractNum'); abstract.set(qn('w:abstractNumId'), '99')
    level = OxmlElement('w:lvl'); level.set(qn('w:ilvl'), '0')
    for tag, val in [('start', '1'), ('numFmt', 'bullet'), ('lvlText', '-'), ('lvlJc', 'left')]:
        elem = OxmlElement('w:' + tag); elem.set(qn('w:val'), val); level.append(elem)
    abstract.append(level)
    first_num = numbering.find(qn('w:num'))
    if first_num is not None:
        numbering.insert(numbering.index(first_num), abstract)
    else:
        numbering.append(abstract)
    num = OxmlElement('w:num'); num.set(qn('w:numId'), '99')
    elem = OxmlElement('w:abstractNumId'); elem.set(qn('w:val'), '99'); num.append(elem); numbering.append(num)
    for paragraph in document.paragraphs:
        for elem in paragraph._p.findall('.//' + qn('w:numId')):
            elem.set(qn('w:val'), '99')
    document.save(str(path))
    loaded = Document(str(path))
    actual = [p.text for p in loaded.paragraphs]
    exact = actual == expected
    hanging = [p for p in loaded.paragraphs if p._p.find('.//' + qn('w:numPr')) is not None]
    hanging_ok = len(hanging) == bullet_count and all(p.paragraph_format.first_line_indent == Pt(-10) and p.paragraph_format.left_indent == Pt(12) for p in hanging)
    normal_size = loaded.styles['Normal'].font.size.pt
    return {'status': 'STRUCTURE_VERIFIED' if exact and hanging_ok else 'FAILED',
            'exact_text_and_order': exact, 'paragraph_count': len(actual),
            'claim_order': [c['id'] for b in blocks for c in b['claims']],
            'formatting': {'body_pt': normal_size, 'hanging_bullets': hanging_ok,
                           'title_date_blocks': title_date_count, 'tables': len(loaded.tables),
                           'single_column': len(section._sectPr.findall('.//' + qn('w:cols'))) <= 1,
                           'font_family': font['family']},
            'visual_qa': {'status': 'UNVERIFIED', 'reason': 'DOCX converter unavailable; XML checks do not verify page layout'},
            'warnings': ['DOCX font is not embedded; viewing system needs the selected family',
                         'Long unbroken strings and pagination require independent DOCX visual QA']}


def _normalized(text):
    return ''.join(text.split())


def _pdf_audit(path, blocks, layout, settings):
    from pypdf import PdfReader
    import pdfplumber
    reader = PdfReader(str(path))
    extracted = []
    for page in reader.pages:
        def visitor(text, cm, tm, font_dict, font_size):
            # Exclude our out-of-content header/footer decorations, especially when
            # one long claim crosses pages. They must not break its text coverage.
            bullet_decoration = text.strip() == '-' and abs(tm[4] - layout['content_bounds'][0] - 2) < .1
            if not bullet_decoration and layout['content_bounds'][1] - 14 <= tm[5] <= layout['content_bounds'][3]:
                extracted.append(text)
        page.extract_text(visitor_text=visitor)
    text = _normalized(''.join(extracted))
    cursor = 0
    missing = []
    ordered = []
    for block in blocks:
        for claim in block['claims']:
            at = text.find(_normalized(claim['text']), cursor)
            if at < 0:
                missing.append(claim['id'])
            else:
                ordered.append(claim['id'])
                cursor = at + len(_normalized(claim['text']))
    bounds_violations = []
    overlaps = []
    sizes = []
    content_bounds = layout['content_bounds']
    left, bottom, right, top = content_bounds
    with pdfplumber.open(str(path)) as pdf:
        for number, page in enumerate(pdf.pages, 1):
            for char in page.chars:
                # Include header/footer in page bounds; content placement audited separately.
                if char['x0'] < -0.5 or char['x1'] > page.width + .5 or char['top'] < -.5 or char['bottom'] > page.height + .5:
                    bounds_violations.append({'page': number, 'text': char['text'], 'kind': 'glyph outside page'})
                if char['text'].strip():
                    sizes.append(char['size'])
    placements = layout['placements']
    for i, a in enumerate(placements):
        x0, y0, x1, y1 = a['bounds']
        if x0 < left - .5 or x1 > right + .5 or y0 < bottom - .5 or y1 > top + .5:
            bounds_violations.append({'claim_id': a['claim_id'], 'page': a['page'], 'kind': 'line outside content area'})
        if not a['text'].strip():
            continue
        for b in placements[:i]:
            if a['page'] != b['page'] or not b['text'].strip():
                continue
            u0, v0, u1, v1 = b['bounds']
            if min(x1, u1) - max(x0, u0) > .5 and min(y1, v1) - max(y0, v0) > .5:
                overlaps.append({'page': a['page'], 'claim_ids': [b['claim_id'], a['claim_id']]})
    warnings = list(layout['warnings'])
    if len(reader.pages) > settings['page_budget']:
        warnings.append('Page budget exceeded; retain readable body size and review content selection')
    if any(p['bottom_whitespace_pt'] > 250 for p in layout['page_usage']):
        warnings.append('Large bottom whitespace; review completeness without inventing filler')
    if any('\n' in c['text'] or '\t' in c['text'] or '  ' in c['text'] for b in blocks for c in b['claims']):
        warnings.append('PDF coverage/order ignores layout whitespace; DOCX exact text checks retain it')
    ok = not missing and not bounds_violations and not overlaps
    return {'status': 'AUTOMATED_CHECKS_PASSED' if ok else 'FAILED',
            'coverage': {'passed': not missing, 'missing_claim_ids': missing, 'rendered_claim_ids': ordered},
            'text_order': {'passed': not missing, 'method': 'PDF content stream extraction, whitespace normalized'},
            'page_count': len(reader.pages), 'minimum_body_font_pt': settings['body_pt'],
            'minimum_extracted_font_pt': min(sizes) if sizes else None,
            'bounds': {'passed': not bounds_violations, 'violations': bounds_violations},
            'possible_overlap': {'passed': not overlaps, 'candidates': overlaps,
                                 'method': 'measured drawn-line rectangles; not visual proof'},
            'page_usage': layout['page_usage'], 'warnings': warnings,
            'visual_qa': {'status': 'UNVERIFIED', 'reason': 'PNG pages require human inspection'}}


def render_resume(draft, catalog, output_dir, template=None, evidence_map=None,
                  review=None, font_path=None, preview=False):
    if not isinstance(draft, dict) or draft.get('schema_version') != 2:
        raise ArtifactValidationError('Upgrade required: renderer accepts schema_version=2 with explicit document references; v1 cannot inherit a review')
    validation = validate_job(draft, catalog, evidence_map, review, require_pass=not preview)
    if not validation['valid']:
        raise ArtifactValidationError('; '.join(validation['errors']))
    if preview and review and review['verdict'] not in ('PASS', 'PENDING'):
        raise ArtifactValidationError('Preview requires PENDING, PASS or no review; blocked/failed reviews cannot export')
    template = template or ('cn-tech-clean' if draft['document']['language'] == 'zh-CN' else 'en-classic')
    settings = load_template(template)
    if settings['language'] != draft['document']['language']:
        raise ArtifactValidationError('Template language does not match document language')
    blocks = document_blocks(draft, settings)
    _plain_text_check(blocks)
    font_text = ''.join(c['text'] for b in blocks for c in b['claims']) + ''.join(settings['labels'].values()) + PREVIEW + '-0123456789'
    environment = preflight(font_text, font_path)
    if not environment['ready']:
        raise ArtifactValidationError('Preflight blocked: ' + json.dumps(environment, ensure_ascii=True))
    output = ensure_output_path(output_dir)
    # Directory-level refusal preserves unknown files and all prior exports.
    if output.exists():
        raise ArtifactValidationError('Output directory already exists; choose a new run directory')
    output.parent.mkdir(parents=True, exist_ok=True)
    status = 'PREVIEW' if preview else 'FINAL_EXPORT'
    stem = 'resume-preview' if preview else 'resume'
    with tempfile.TemporaryDirectory(prefix='.resume-stage-', dir=output.parent) as temp:
        stage = Path(temp)
        pdf_path = stage / (stem + '.pdf')
        docx_path = stage / (stem + '.docx')
        layout = _pdf(pdf_path, blocks, settings, environment['font'], preview)
        pdf_report = _pdf_audit(pdf_path, blocks, layout, settings)
        docx_report = _docx(docx_path, blocks, settings, environment['font'], preview)
        if pdf_report['status'] == 'FAILED' or docx_report['status'] == 'FAILED':
            raise ArtifactValidationError('Export checks failed: ' + json.dumps({'pdf': pdf_report, 'docx': docx_report}, ensure_ascii=True))
        png_names = []
        if environment['poppler']['pdftoppm']:
            command = [environment['poppler']['pdftoppm'], '-r', '120', '-png', str(pdf_path), str(stage / 'page')]
            result = subprocess.run(command, capture_output=True, text=True, timeout=120)
            if result.returncode:
                raise ArtifactValidationError('Poppler PNG render failed: ' + result.stderr)
            png_names = sorted(p.name for p in stage.glob('page-*.png'))
            if len(png_names) != pdf_report['page_count']:
                raise ArtifactValidationError('Poppler did not produce one PNG per PDF page')
        else:
            pdf_report['warnings'].append('Poppler unavailable; PNG previews not generated')
        settings_hash = canonical_hash(settings)
        report = {'schema_version': 1, 'status': status, 'draft_id': draft['draft_id'],
                  'draft_content_sha256': draft['content_sha256'], 'review_validation': validation,
                  'template': {'id': settings['id'], 'version': settings['version'],
                               'settings_sha256': settings_hash, 'settings': settings},
                  'font': environment['font'], 'environment': environment,
                  'claim_order': [c['id'] for b in blocks for c in b['claims']],
                  'formats': {'pdf': pdf_report, 'docx': docx_report},
                  'files': {'pdf': pdf_path.name, 'docx': docx_path.name, 'pngs': png_names},
                  'artifact_sha256': {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                      for p in stage.iterdir() if p.is_file()},
                  'delivery_ready': False,
                  'warnings': ['Visual acceptance remains pending separately for each format']}
        (stage / 'presentation-report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        # Move only after both exports/checks succeed, without overwriting a raced destination.
        stage.rename(output)
    return {'ok': True, 'status': status, 'output_dir': str(output.resolve()),
            'report_path': str((output / 'presentation-report.json').resolve()),
            'formats': {'pdf': pdf_report['status'], 'docx': docx_report['status']},
            'delivery_ready': False}


def main(argv=None):
    parser = argparse.ArgumentParser()
    for key in ('draft', 'catalog', 'output-dir'):
        parser.add_argument('--' + key, required=True)
    for key in ('map', 'review', 'template', 'font'):
        parser.add_argument('--' + key)
    parser.add_argument('--preview', action='store_true')
    args = parser.parse_args(argv)
    def read(path):
        return load_json(path) if path else None
    try:
        result = render_resume(read(args.draft), read(args.catalog), args.output_dir, args.template,
                               read(args.map), read(args.review), args.font, args.preview)
        print(json.dumps(result, ensure_ascii=True))
        return 0
    except (OSError, ValueError, KeyError, TypeError, ImportError, subprocess.SubprocessError) as exc:
        print(json.dumps({'ok': False, 'error': str(exc)}, ensure_ascii=True))
        return 1


if __name__ == '__main__':
    sys.exit(main())
