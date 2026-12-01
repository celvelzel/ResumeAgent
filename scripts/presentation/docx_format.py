"""Editable DOCX writer with exact text and formatting checks."""
from io import BytesIO
from itertools import takewhile
import re

from scripts.presentation import PREVIEW_MARK
from scripts.presentation.text_layout import wrap_text
from scripts.presentation.v6 import (
    BULLET_INDENT, BULLET_OFFSET, DATE_COLOR, DATE_INSET, ENTRY_GAP, HEADER_ROLES, PHOTO_GAP, PHOTO_HEIGHT,
    PHOTO_WIDTH, SECTION_RULE_COLOR, SECTION_RULE_GAP, SECTION_RULE_INSET, SECTION_TAB_HEIGHT,
    SECTION_TAB_INSET, SECTION_TAB_SLOPE, SECTION_TAB_WIDTH, education_tab_stop, label_length,
)


def _section_decoration(width, accent):
    """Draw the strip behind the native Word heading on a transparent image."""
    from PIL import Image, ImageDraw

    scale = 4
    strip = Image.new('RGBA', (round(width * scale), SECTION_TAB_HEIGHT * scale))
    shape = ImageDraw.Draw(strip)
    end = round(SECTION_TAB_WIDTH * scale)
    bottom = strip.height - 1
    shape.polygon(((0, 0), (end - SECTION_TAB_SLOPE * scale, 0), (end, bottom), (0, bottom)),
                  fill=accent)
    rule_y = round((SECTION_TAB_HEIGHT - SECTION_RULE_INSET) * scale)
    shape.line(((end + SECTION_RULE_GAP * scale, rule_y), (strip.width - 1, rule_y)),
               fill=SECTION_RULE_COLOR, width=2)
    buffer = BytesIO()
    strip.save(buffer, format='PNG')
    return buffer.getvalue()


def write_docx(path, blocks, settings, font, preview, photo=None):
    from docx import Document
    from docx.shared import Mm, Pt, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from reportlab.pdfbase.pdfmetrics import stringWidth

    v6 = settings.get('layout') == 'v6'
    bullet_indent = BULLET_INDENT if v6 else 12
    bullet_offset = BULLET_OFFSET if v6 else 2

    def set_font(element, family):
        """Name one family for every script and drop any theme font reference.

        A theme attribute wins over an explicit family in Word and LibreOffice,
        so a viewer would pick a face of its own instead of the selected one.
        """
        fonts = element.get_or_add_rPr().get_or_add_rFonts()
        for key in ('ascii', 'hAnsi', 'eastAsia', 'cs'):
            fonts.set(qn('w:' + key), family)
        for key in ('asciiTheme', 'hAnsiTheme', 'eastAsiaTheme', 'cstheme'):
            if qn('w:' + key) in fonts.attrib:
                del fonts.attrib[qn('w:' + key)]

    def drop_child(parent, tag):
        """Remove one optional element from a style's properties."""
        child = parent.find(qn(tag))
        if child is not None:
            parent.remove(child)

    def set_bottom_border(properties, color):
        """Give a style the rule the PDF draws under a section heading."""
        borders = properties.find(qn('w:pBdr'))
        if borders is None:
            borders = OxmlElement('w:pBdr')
            properties.insert_element_before(borders, 'w:shd', 'w:tabs', 'w:spacing',
                                              'w:ind', 'w:jc', 'w:outlineLvl', 'w:rPr',
                                              'w:sectPr', 'w:pPrChange')
        bottom = borders.find(qn('w:bottom'))
        if bottom is None:
            bottom = OxmlElement('w:bottom')
            borders.append(bottom)
        bottom.set(qn('w:val'), 'single')
        bottom.set(qn('w:sz'), '4')
        bottom.set(qn('w:space'), '4')
        bottom.set(qn('w:color'), color)

    def anchor_picture(paragraph, picture, width, height, side, vertical, offset, description=''):
        """Anchor a picture to the page margin without moving native paragraph text."""
        inline = paragraph.add_run().add_picture(BytesIO(picture), Pt(width), Pt(height))._inline
        drawing = inline.find(qn('wp:docPr'))
        drawing.set('descr', description)
        anchor = OxmlElement('wp:anchor')
        for key, value in {'distT': '0', 'distB': '0', 'distL': '0', 'distR': '0',
                           'simplePos': '0', 'relativeHeight': '0', 'behindDoc': '0' if description else '1',
                           'locked': '0', 'layoutInCell': '1', 'allowOverlap': '1'}.items():
            anchor.set(key, value)
        origin = OxmlElement('wp:simplePos')
        origin.set('x', '0')
        origin.set('y', '0')
        anchor.append(origin)
        for axis, location, tag, value in (
            ('H', 'margin', 'align', side),
            ('V', vertical, 'posOffset', str(int(offset))),
        ):
            position = OxmlElement('wp:position' + axis)
            position.set('relativeFrom', location)
            offset = OxmlElement('wp:' + tag)
            offset.text = value
            position.append(offset)
            anchor.append(position)
        anchor.append(inline.find(qn('wp:extent')))
        anchor.append(OxmlElement('wp:wrapNone'))
        for child in list(inline):
            anchor.append(child)
        inline.getparent().replace(inline, anchor)

    document = Document()
    section = document.sections[0]
    section.page_width, section.page_height = Mm(210), Mm(297)
    section.top_margin = section.bottom_margin = section.left_margin = section.right_margin = Mm(settings['margin_mm'])
    if v6:
        drop_child(section._sectPr, 'w:docGrid')
        section.header_distance = Mm(7)
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    page_field = OxmlElement('w:fldSimple')
    page_field.set(qn('w:instr'), 'PAGE')
    footer._p.append(page_field)
    normal = document.styles['Normal']
    normal.font.name = font['family']
    normal.font.size = Pt(settings['body_pt'])
    normal.font.color.rgb = RGBColor.from_string(settings['text_color'][1:])
    normal.paragraph_format.line_spacing = (Pt(settings['body_pt'] * settings['line_spacing'])
                                            if v6 else settings['line_spacing'])
    normal.paragraph_format.space_after = Pt(settings['paragraph_gap_pt'])
    # Explicit East Asian/Latin assignments avoid accidental theme-font substitution.
    for style_name in ('Normal', 'Title', 'Heading 1'):
        style = document.styles[style_name]
        set_font(style.element, font['family'])
        style.font.name = font['family']
    # The linked character styles carry the same theme fonts and would take over
    # from the paragraph style as soon as a run is edited by hand.
    for style_name in ('Title Char', 'Heading 1 Char'):
        try:
            set_font(document.styles[style_name].element, font['family'])
        except KeyError:
            pass
    document.styles['Title'].font.size = Pt(settings['name_pt'])
    document.styles['Title'].font.color.rgb = RGBColor(0, 0, 0)
    document.styles['Heading 1'].font.size = Pt(settings['section_pt'])
    document.styles['Heading 1'].font.color.rgb = RGBColor.from_string(settings['accent_color'][1:])
    # The default template dresses the name with a rule and extra letter
    # spacing, bolds the headings and gives the headings no rule. The PDF
    # template draws a rule under each heading in the accent color and nothing
    # else, so the DOCX styles follow the template settings instead.
    title = document.styles['Title']
    drop_child(title.element.get_or_add_pPr(), 'w:pBdr')
    drop_child(title.element.get_or_add_rPr(), 'w:spacing')
    title.paragraph_format.line_spacing = (Pt(settings['name_pt'] * settings['line_spacing'])
                                           if v6 else settings['line_spacing'])
    title.paragraph_format.space_after = Pt(settings['paragraph_gap_pt'])
    heading = document.styles['Heading 1']
    drop_child(heading.element.get_or_add_rPr(), 'w:b')
    drop_child(heading.element.get_or_add_rPr(), 'w:bCs')
    if v6:
        heading.paragraph_format.line_spacing = Pt(SECTION_TAB_HEIGHT)
        heading.paragraph_format.space_after = Pt(4)
        heading.paragraph_format.left_indent = Pt(SECTION_TAB_INSET)
    else:
        heading.paragraph_format.line_spacing = settings['line_spacing']
        heading.paragraph_format.space_after = Pt(settings['paragraph_gap_pt'])
        set_bottom_border(heading.element.get_or_add_pPr(), settings['accent_color'][1:])
    document.core_properties.author = ''
    document.core_properties.title = 'Resume preview' if preview else 'Resume'
    if preview:
        for target in (section.header,):
            paragraph = target.paragraphs[0]
            run = paragraph.add_run(PREVIEW_MARK)
            set_font(run._element, font['family'])
            run.font.size = Pt(settings['body_pt'])
            run.font.color.rgb = RGBColor.from_string('9B1C20')
            if v6:
                paragraph.paragraph_format.line_spacing = Pt(settings['body_pt'] * settings['line_spacing'])
    width_pt = (210 - 2 * settings['margin_mm']) / 25.4 * 72
    date_inset = DATE_INSET if v6 else 0
    section_strip = _section_decoration(width_pt, settings['accent_color']) if v6 else None
    header_end = sum(1 for _ in takewhile(lambda block: block['role'] in HEADER_ROLES, blocks))
    inset = PHOTO_WIDTH + PHOTO_GAP if photo else 0
    header_clearance = 0
    if photo:
        for block in blocks[:header_end]:
            size = settings['name_pt'] if block['role'] == 'name' else settings['body_pt']
            for claim in block['claims']:
                lines = wrap_text(claim['text'], width_pt - 2 * inset, font['pdf_name'], size, cjk_boundaries=True)
                header_clearance += len(lines) * size * settings['line_spacing'] + settings['paragraph_gap_pt']
        header_clearance = max(0, PHOTO_HEIGHT + PHOTO_GAP - header_clearance)

    def text_run(paragraph, text):
        # python-docx's .text setter normalizes CR; explicit OOXML text retains
        # exact source characters while using native tabs and line breaks.
        run = paragraph.add_run()
        set_font(run._element, font['family'])
        for part in re.split('(\n|\t)', text):
            if part == '\n':
                run.add_break()
            elif part == '\t':
                run.add_tab()
            elif part:
                run.add_text(part)
        return run

    def date_run(paragraph, text):
        run = text_run(paragraph, text)
        if v6:
            run.italic = True
            run.font.color.rgb = RGBColor.from_string(DATE_COLOR[1:])
        return run
    expected = []
    bullet_count = 0
    title_date_count = 0
    for index, block in enumerate(blocks):
        role = block['role']
        previous = blocks[index - 1] if index else {}
        following = blocks[index + 1] if index + 1 < len(blocks) else {}
        keep_entry = bool(v6 and block.get('entry_id') and block['entry_id'] == following.get('entry_id'))
        starts_entry = bool(v6 and block.get('entry_id') and previous.get('entry_id')
                            and block['entry_id'] != previous['entry_id'])
        if role == 'section':
            paragraph = document.add_paragraph(style='Heading 1')
            if v6:
                run = text_run(paragraph, block['text'])
                run.font.color.rgb = RGBColor(255, 255, 255)
                run.bold = True
                anchor_picture(paragraph, section_strip, width_pt, SECTION_TAB_HEIGHT,
                               'left', 'line', Pt(2))
            else:
                paragraph.add_run(block['text'])
            paragraph.paragraph_format.space_before = Pt(settings['section_gap_pt'])
            paragraph.paragraph_format.keep_with_next = True
            expected.append(paragraph.text)
            continue
        if block.get('has_qualification'):
            claims = block['claims']
            middle = (education_tab_stop(claims, width_pt, font['pdf_name'], settings['body_pt'], block['has_date'])
                      if v6 else None)
            paragraph = document.add_paragraph()
            if starts_entry:
                paragraph.paragraph_format.space_before = Pt(ENTRY_GAP)
            if middle is not None:
                stops = paragraph.paragraph_format.tab_stops
                stops.add_tab_stop(Pt(middle), WD_TAB_ALIGNMENT.LEFT)
                if block['has_date']:
                    stops.add_tab_stop(Pt(width_pt - date_inset), WD_TAB_ALIGNMENT.RIGHT)
            for number, claim in enumerate(claims):
                if number and middle is None:
                    paragraph.paragraph_format.keep_with_next = True
                    paragraph = document.add_paragraph()
                text = ('\t' if number and middle is not None else '') + claim['text']
                last = number == len(claims) - 1
                if last and block['has_date']:
                    date_run(paragraph, text)
                    if middle is None:
                        paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                        if v6:
                            paragraph.paragraph_format.right_indent = Pt(date_inset)
                else:
                    text_run(paragraph, text).bold = True
                if last or middle is None:
                    expected.append(paragraph.text)
            paragraph.paragraph_format.keep_with_next = keep_entry
            title_date_count += int(block['has_date'])
            continue
        if role == 'title_date' and block['has_title'] and block['has_date']:
            title, date = block['claims']
            date_stop = width_pt - date_inset
            together = (stringWidth(title['text'] + '    ' + date['text'], font['pdf_name'], settings['body_pt']) <= date_stop
                        and not any(c in title['text'] + date['text'] for c in '\n\r\t'))
            paragraph = document.add_paragraph()
            if starts_entry:
                paragraph.paragraph_format.space_before = Pt(ENTRY_GAP)
            text_run(paragraph, title['text']).bold = True
            if together:
                paragraph.paragraph_format.tab_stops.add_tab_stop(Pt(date_stop), WD_TAB_ALIGNMENT.RIGHT)
                date_run(paragraph, '\t' + date['text'])
                expected.append(title['text'] + '\t' + date['text'])
            else:
                expected.append(title['text'])
                paragraph = document.add_paragraph()
                date_run(paragraph, date['text'])
                paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                if v6:
                    paragraph.paragraph_format.right_indent = Pt(date_inset)
                expected.append(date['text'])
            paragraph.paragraph_format.keep_with_next = True
            title_date_count += 1
            continue
        for claim in block['claims']:
            style = 'Title' if role == 'name' else 'Normal'
            paragraph = document.add_paragraph(style=style)
            if starts_entry:
                paragraph.paragraph_format.space_before = Pt(ENTRY_GAP)
            label = label_length(claim['text']) if v6 and role == 'bullet' else 0
            if label:
                text_run(paragraph, claim['text'][:label]).bold = True
                text_run(paragraph, claim['text'][label:])
            elif role == 'title_date' and block['has_date']:
                date_run(paragraph, claim['text'])
            else:
                text_run(paragraph, claim['text'])
            if v6 and role in HEADER_ROLES:
                paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                paragraph.runs[0].bold = role == 'name'
                if role == 'subtitle':
                    paragraph.runs[0].font.color.rgb = RGBColor.from_string(settings['accent_color'][1:])
                if photo:
                    paragraph.paragraph_format.left_indent = Pt(inset)
                    paragraph.paragraph_format.right_indent = Pt(inset)
                    if index == 0:
                        anchor_picture(paragraph, photo.png, PHOTO_WIDTH, PHOTO_HEIGHT,
                                       'right', 'page', Mm(settings['margin_mm']), 'Resume portrait')
                    if index + 1 == header_end:
                        paragraph.paragraph_format.space_after = Pt(settings['paragraph_gap_pt'] + header_clearance)
            if keep_entry:
                paragraph.paragraph_format.keep_with_next = True
            if role == 'title_date':
                if block['has_date']:
                    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                    if v6:
                        paragraph.paragraph_format.right_indent = Pt(date_inset)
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
                paragraph.paragraph_format.left_indent = Pt(bullet_indent)
                paragraph.paragraph_format.first_line_indent = Pt(bullet_offset - bullet_indent)
                bullet_count += 1
            expected.append(claim['text'])
    # Use a dedicated decimal-free bullet definition, overriding the default numId assumption.
    numbering = document.part.numbering_part.element
    abstract = OxmlElement('w:abstractNum'); abstract.set(qn('w:abstractNumId'), '99')
    level = OxmlElement('w:lvl'); level.set(qn('w:ilvl'), '0')
    for tag, val in [('start', '1'), ('numFmt', 'bullet'), ('lvlText', '•' if v6 else '-'), ('lvlJc', 'left')]:
        elem = OxmlElement('w:' + tag); elem.set(qn('w:val'), val); level.append(elem)
    if v6:
        marker = OxmlElement('w:rPr')
        marker_font = OxmlElement('w:rFonts')
        for script in ('ascii', 'hAnsi', 'eastAsia', 'cs'):
            marker_font.set(qn('w:' + script), font['family'])
        marker.append(marker_font)
        marker_color = OxmlElement('w:color')
        marker_color.set(qn('w:val'), settings['accent_color'][1:])
        marker.append(marker_color)
        level.append(marker)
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
    hanging_ok = len(hanging) == bullet_count and all(
        p.paragraph_format.first_line_indent == Pt(bullet_offset - bullet_indent)
        and p.paragraph_format.left_indent == Pt(bullet_indent) for p in hanging)
    photo_ok = len(loaded.element.xpath('.//wp:anchor/wp:docPr[@descr="Resume portrait"]')) == int(photo is not None)
    normal_size = loaded.styles['Normal'].font.size.pt
    return {'status': 'STRUCTURE_VERIFIED' if exact and hanging_ok and photo_ok else 'FAILED',
            'exact_text_and_order': exact, 'paragraph_count': len(actual),
            'claim_order': [c['id'] for b in blocks for c in b['claims']],
            'formatting': {'body_pt': normal_size, 'hanging_bullets': hanging_ok,
                           'title_date_blocks': title_date_count, 'tables': len(loaded.tables),
                           'single_column': len(section._sectPr.findall('.//' + qn('w:cols'))) <= 1,
                           'font_family': font['family']},
            'visual_qa': {'status': 'UNVERIFIED', 'reason': 'The DOCX pages are not rendered here; the layout audit estimates, it does not verify'},
            'warnings': ['DOCX font is not embedded; viewing system needs the selected family',
                         'Long unbroken strings and pagination require independent DOCX visual QA']}
