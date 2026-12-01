"""Editable DOCX writer with exact text and formatting checks."""
import re
from scripts.presentation import PREVIEW_MARK


def write_docx(path, blocks, settings, font, preview):
    from docx import Document
    from docx.shared import Mm, Pt, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from reportlab.pdfbase.pdfmetrics import stringWidth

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

    document = Document()
    section = document.sections[0]
    section.page_width, section.page_height = Mm(210), Mm(297)
    section.top_margin = section.bottom_margin = section.left_margin = section.right_margin = Mm(settings['margin_mm'])
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    page_field = OxmlElement('w:fldSimple')
    page_field.set(qn('w:instr'), 'PAGE')
    footer._p.append(page_field)
    normal = document.styles['Normal']
    normal.font.name = font['family']
    normal.font.size = Pt(settings['body_pt'])
    normal.font.color.rgb = RGBColor.from_string(settings['text_color'][1:])
    normal.paragraph_format.line_spacing = settings['line_spacing']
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
    title.paragraph_format.line_spacing = settings['line_spacing']
    title.paragraph_format.space_after = Pt(settings['paragraph_gap_pt'])
    heading = document.styles['Heading 1']
    drop_child(heading.element.get_or_add_rPr(), 'w:b')
    drop_child(heading.element.get_or_add_rPr(), 'w:bCs')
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
    width_pt = (210 - 2 * settings['margin_mm']) / 25.4 * 72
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
            'visual_qa': {'status': 'UNVERIFIED', 'reason': 'The DOCX pages are not rendered here; the layout audit estimates, it does not verify'},
            'warnings': ['DOCX font is not embedded; viewing system needs the selected family',
                         'Long unbroken strings and pagination require independent DOCX visual QA']}
