"""Convert a written DOCX to PDF for visual QA.

Contract (see `scripts/presentation/docx_render.py`):

    docx_convert.py --headless --convert-to pdf --outdir DIR FILE

This project targets a machine without Word or LibreOffice, and the plan
requires the DOCX to be inspected page by page like the PDF. So the converter
ships here instead of being discovered from a desktop install.

It lays the DOCX out from the file's own properties: page size, margins,
paragraph spacing, exact or multiple line spacing, indents, alignment, tab
stops, bullet numbering, run formatting and anchored pictures. Text is
measured with the same font discovery and wrapping rule as the PDF writer, so
the two formats can be compared claim by claim.

It is deliberately strict. It renders the constructs the project's DOCX writer
emits and refuses anything else (tables, text boxes, tracked changes, notes,
comments, multi-column sections, shapes other than pictures) rather than
silently leaving content out — a page that is missing text must fail the
export, not pass as checked.
"""
import argparse
from io import BytesIO
import sys
from pathlib import Path

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from docx.oxml.ns import qn

from scripts.presentation.text_layout import wrap_text

TWIPS_PER_POINT = 20
EMU_PER_POINT = 12700
DEFAULT_TAB = 36.0
RED = '#9B1C20'

# Content the converter would have to drop. Refusing is the point: the export
# must fail instead of publishing pages that quietly lack a paragraph.
UNSUPPORTED = (
    ('w:tbl', 'tables'),
    ('w:txbxContent', 'text boxes'),
    ('w:ins', 'tracked insertions'),
    ('w:del', 'tracked deletions'),
    ('w:commentRangeStart', 'comments'),
    ('w:footnoteReference', 'footnotes'),
    ('w:endnoteReference', 'endnotes'),
    ('w:object', 'embedded objects'),
    ('w:drawing', 'drawings'),  # replaced below: only pictures are accepted
)


class ConversionError(Exception):
    """The DOCX holds something this converter cannot place faithfully."""


def _tag(element):
    return element.tag


def _pt(value, default=None):
    return value.pt if value is not None else default


def _length_pt(value, default=None):
    """A Length expressed by python-docx, in points."""
    if value is None:
        return default
    return value.pt if hasattr(value, 'pt') else float(value)


def _spacing(element):
    """`w:spacing` of a pPr as points, when exact, or as a multiple."""
    spacing = element.find(qn('w:spacing')) if element is not None else None
    if spacing is None:
        return {}
    result = {}
    before = spacing.get(qn('w:before'))
    after = spacing.get(qn('w:after'))
    line = spacing.get(qn('w:line'))
    rule = spacing.get(qn('w:lineRule')) or 'auto'
    if before is not None:
        result['before'] = int(before) / TWIPS_PER_POINT
    if after is not None:
        result['after'] = int(after) / TWIPS_PER_POINT
    if line is not None:
        if rule == 'exact':
            result['line_pt'] = int(line) / TWIPS_PER_POINT
        elif rule == 'atLeast':
            result['line_at_least_pt'] = int(line) / TWIPS_PER_POINT
        else:
            result['line_multiple'] = int(line) / 240
    return result


def _color(rpr):
    node = rpr.find(qn('w:color')) if rpr is not None else None
    if node is None:
        return None
    value = node.get(qn('w:val'))
    if not value or value.lower() == 'auto' or node.get(qn('w:themeColor')):
        return None
    if len(value) != 6:
        return None
    return '#' + value.upper()


def _first_child(element, path):
    if element is None:
        return None
    return element.find(qn(path))


def paragraph_style_chain(paragraph):
    chain = []
    style = paragraph.style
    seen = set()
    while style is not None and style.style_id not in seen:
        seen.add(style.style_id)
        chain.append(style)
        style = style.base_style
    return chain


def resolve_paragraph(paragraph, document, numbering):
    """The properties this converter needs, direct first, then the style chain."""
    direct = paragraph._p.pPr
    chain = paragraph_style_chain(paragraph)
    style_spacing = {}
    for style in chain:
        style_spacing = _spacing(style.element.pPr)
        if style_spacing:
            break
    # Word merges the style's spacing with the paragraph's own per attribute,
    # so a paragraph that sets only `before` keeps the style's line rule.
    spacing = {**style_spacing, **_spacing(direct)}

    def from_chain(attribute, default=None):
        for style in chain:
            value = getattr(style.paragraph_format, attribute)
            if value is not None:
                return value
        return default

    size = None
    for style in chain:
        size = _pt(style.font.size)
        if size:
            break
    size = size or 10.5
    color = None
    for style in chain:
        try:
            rgb = style.font.color.rgb if style.font.color and style.font.color.type is not None else None
        except (AttributeError, ValueError):
            rgb = None
        if rgb is not None:
            color = '#' + str(rgb)
            break
    align = {'left': 'left', 'right': 'right', 'center': 'center',
             'both': 'left', 'justify': 'left', 'start': 'left', 'end': 'right'}.get(
        str(from_chain('alignment') or 'left'), 'left')
    tabs = {}
    for style in chain:
        stops = list(style.paragraph_format.tab_stops)
        if stops:
            for stop in stops:
                tabs[round(stop.position.pt, 3)] = str(stop.alignment).lower()
            break
    for stop in paragraph.paragraph_format.tab_stops:
        tabs[round(stop.position.pt, 3)] = str(stop.alignment).lower()
    indent = direct.find(qn('w:ind')) if direct is not None else None

    def indent_pt(attribute, fallback):
        # A direct w:ind is the paragraph's own instruction and wins over the
        # style's; a hanging indent is a negative first-line offset.
        if indent is not None and indent.get(qn(attribute)) is not None:
            return int(indent.get(qn(attribute))) / TWIPS_PER_POINT
        return _length_pt(fallback, 0.0)

    def bottom_border():
        # The section rule under a heading lives in the heading style.
        for source in [direct] + [style.element.pPr for style in chain]:
            border = source.find(qn('w:pBdr')) if source is not None else None
            bottom = border.find(qn('w:bottom')) if border is not None else None
            if bottom is None or bottom.get(qn('w:val')) in (None, 'nil', 'none'):
                continue
            color = (bottom.get(qn('w:color')) or '000000').upper()
            if len(color) != 6 or color == 'AUTO':
                color = '000000'
            return {'color': '#' + color,
                    'width': max(int(bottom.get(qn('w:sz')) or 4) / 8, .4),
                    'space': int(bottom.get(qn('w:space')) or 1)}
        return None

    left_indent = indent_pt('w:left', from_chain('left_indent'))
    right_indent = indent_pt('w:right', from_chain('right_indent'))
    if indent is not None and indent.get(qn('w:firstLine')) is not None:
        first_indent = int(indent.get(qn('w:firstLine'))) / TWIPS_PER_POINT
    elif indent is not None and indent.get(qn('w:hanging')) is not None:
        first_indent = -int(indent.get(qn('w:hanging'))) / TWIPS_PER_POINT
    else:
        first_indent = _length_pt(from_chain('first_line_indent'), 0.0)
    level = direct.find(qn('w:numPr')) if direct is not None else None
    num_id = level.find(qn('w:numId')) if level is not None else None
    marker = None
    marker_color = None
    if num_id is not None:
        marker, marker_color = numbering.get(num_id.get(qn('w:val')), ('•', None))
    line_multiple = spacing.get('line_multiple')
    return {
        'size': size,
        'color': color or '#000000',
        'before': spacing.get('before', _length_pt(from_chain('space_before'), 0.0)),
        'after': spacing.get('after', _length_pt(from_chain('space_after'), 0.0)),
        'line_pt': spacing.get('line_pt'),
        'line_at_least_pt': spacing.get('line_at_least_pt'),
        'line_multiple': line_multiple if line_multiple is not None else 1.0,
        'align': align,
        'left_indent': left_indent,
        'right_indent': right_indent,
        'first_indent': first_indent,
        'tabs': tabs,
        'keep_next': bool(from_chain('keep_with_next', False)),
        'marker': marker,
        'marker_color': marker_color,
        'border_bottom': bottom_border(),
    }


def load_numbering(document):
    """numId -> (marker text, marker color) from the file's numbering part."""
    result = {}
    try:
        part = document.part.numbering_part
    except (KeyError, NotImplementedError):
        return result
    root = part.element
    abstract = {}
    for node in root.findall(qn('w:abstractNum')):
        levels = {}
        for lvl in node.findall(qn('w:lvl')):
            ilvl = lvl.get(qn('w:ilvl')) or '0'
            text = lvl.find(qn('w:lvlText'))
            color = _color(lvl.find(qn('w:rPr')))
            levels[ilvl] = (text.get(qn('w:val')) if text is not None else '•', color)
        abstract[node.get(qn('w:abstractNumId'))] = levels
    for num in root.findall(qn('w:num')):
        ref = num.find(qn('w:abstractNumId'))
        if ref is None:
            continue
        result[num.get(qn('w:numId'))] = abstract.get(ref.get(qn('w:val')), {})
    return {key: values.get('0', ('•', None)) for key, values in result.items()}


def run_segments(paragraph):
    """Paragraph text as styled segments, with tabs and hard breaks marked."""
    segments = []
    for run in paragraph.runs:
        rpr = run._r.rPr
        size = _pt(run.font.size)
        bold = run.font.bold
        italic = run.font.italic
        color = _color(rpr)
        for child in run._r:
            tag = _tag(child)
            if tag == qn('w:t'):
                text = child.text or ''
                if text:
                    segments.append({'kind': 'text', 'text': text, 'size': size,
                                     'bold': bool(bold), 'italic': bool(italic),
                                     'color': color})
            elif tag == qn('w:tab'):
                segments.append({'kind': 'tab'})
            elif tag == qn('w:br'):
                segments.append({'kind': 'break'})
            elif tag == qn('w:noBreakHyphen'):
                segments.append({'kind': 'text', 'text': '-', 'size': size,
                                 'bold': bool(bold), 'italic': bool(italic),
                                 'color': color})
    return segments


def find_pictures(paragraph):
    """Anchored or inline pictures in a paragraph, with their placement."""
    pictures = []
    for drawing in paragraph._p.findall('.//' + qn('w:drawing')):
        blips = drawing.findall('.//' + qn('a:blip'))
        if len(blips) != 1:
            raise ConversionError('A drawing holds %d images; only one is supported' % len(blips))
        embed = blips[0].get(qn('r:embed'))
        extent = drawing.find('.//' + qn('wp:extent'))
        if embed is None or extent is None:
            raise ConversionError('A picture has no relationship or no size')
        image = paragraph.part.related_parts[embed]
        anchor = drawing.find('.//' + qn('wp:anchor'))
        if anchor is None:
            raise ConversionError('Inline pictures are not supported; use an anchored picture')
        horizontal = anchor.find(qn('wp:positionH'))
        vertical = anchor.find(qn('wp:positionV'))
        pictures.append({
            'blob': image.blob,
            'width': int(extent.get('cx')) / EMU_PER_POINT,
            'height': int(extent.get('cy')) / EMU_PER_POINT,
            'behind': anchor.get('behindDoc') == '1',
            'h_from': horizontal.get('relativeFrom') if horizontal is not None else 'margin',
            'h_align': (horizontal.findtext(qn('wp:align')) if horizontal is not None else 'left') or 'left',
            'v_from': vertical.get('relativeFrom') if vertical is not None else 'line',
            'v_offset': int(vertical.findtext(qn('wp:posOffset')) or 0) / EMU_PER_POINT
            if vertical is not None else 0.0,
        })
    return pictures


def document_text(document):
    return ''.join(p.text for p in document.paragraphs)


def check_supported(document):
    body = document.element.body
    for path, label in UNSUPPORTED:
        if path == 'w:drawing':
            continue
        found = body.findall('.//' + qn(path))
        if found:
            raise ConversionError('This DOCX uses %s, which the bundled converter does not render' % label)
    columns = document.sections[0]._sectPr.find('.//' + qn('w:cols'))
    if columns is not None and columns.get(qn('w:num')) not in (None, '1'):
        raise ConversionError('Multi-column sections are not supported')


class PageWriter:
    """Draws top-down lines of text on reportlab pages."""

    def __init__(self, canvas, page_width, page_height, margins, font_name, header, footer,
                 mark, header_distance, footer_distance):
        self.canvas = canvas
        self.page_width = page_width
        self.page_height = page_height
        self.margins = margins
        self.font_name = font_name
        self.header = header
        self.footer = footer
        self.mark = mark
        self.header_distance = header_distance
        self.footer_distance = footer_distance
        self.page = 1
        self.top = margins['top']
        self.bottom = page_height - margins['bottom']
        self.y = self.top
        self.page_texts = []
        self.furniture()

    def furniture(self):
        from reportlab.pdfbase.pdfmetrics import getAscentDescent
        self.canvas.setFillColorRGB(0, 0, 0)
        for paragraph in self.header:
            size = paragraph.get('size', 10.5)
            ascent, _ = getAscentDescent(self.font_name, size)
            baseline = self.page_height - self.header_distance - ascent
            x = self.margins['left']
            for text, color, bold in paragraph['runs']:
                self.canvas.setFont(self.font_name, size)
                self.canvas.setFillColor(_hex(color) if color else _hex(RED))
                self.canvas.drawString(x, baseline, text)
                from reportlab.pdfbase.pdfmetrics import stringWidth
                x += stringWidth(text, self.font_name, size)
        for paragraph in self.footer:
            size = paragraph.get('size', 10.5)
            ascent, _ = getAscentDescent(self.font_name, size)
            baseline = self.footer_distance + ascent
            text = ''.join(part if part is not None else str(self.page)
                           for part in [t for t, _, _ in paragraph['runs']])
            right = self.page_width - self.margins['right']
            from reportlab.pdfbase.pdfmetrics import stringWidth
            self.canvas.setFont(self.font_name, size)
            self.canvas.setFillColorRGB(0, 0, 0)
            if paragraph.get('align') == 'right':
                self.canvas.drawRightString(right, baseline, text)
            else:
                self.canvas.drawString(self.margins['left'], baseline, text)

    def new_page(self):
        self.canvas.showPage()
        self.page += 1
        self.y = self.top
        self.furniture()

    def ensure(self, height):
        if self.y + height > self.bottom and self.y > self.top:
            self.new_page()

    def draw_segment(self, text, x, baseline_top, size, color, bold, italic):
        from reportlab.pdfbase.pdfmetrics import getAscentDescent
        ascent, descent = getAscentDescent(self.font_name, size)
        baseline = self.page_height - baseline_top
        shear = 0.15 if italic else 0
        self.canvas.saveState()
        self.canvas.setFont(self.font_name, size)
        self.canvas.setFillColor(_hex(color))
        if bold or italic:
            self.canvas.setStrokeColor(_hex(color))
            self.canvas.setLineWidth(0.25)
            run = self.canvas.beginText(x, baseline)
            if italic:
                run.setTextTransform(1, 0, shear, 1, x, baseline)
            if bold:
                run.setTextRenderMode(2)
                run.textOut(text)
                run.setTextRenderMode(0)
            else:
                run.textOut(text)
            self.canvas.drawText(run)
        else:
            self.canvas.drawString(x, baseline, text)
        self.canvas.restoreState()


def _hex(value):
    from reportlab.lib.colors import HexColor
    return HexColor(value)


def build_lines(spec, segments, width, font_name):
    """Split segments into drawn lines: [{'segments': [...], 'width': ..., 'size': ...}]."""
    from reportlab.pdfbase.pdfmetrics import stringWidth
    size = spec['size']
    available = width - spec['left_indent'] - spec['right_indent']

    def measure(segments, size):
        return sum(stringWidth(seg['text'], font_name, seg['size'] or size)
                   for seg in segments)

    # Hard breaks start a new line; tabs are resolved inside a line.
    chunks = [[]]
    for segment in segments:
        if segment['kind'] == 'break':
            chunks.append([])
        else:
            chunks[-1].append(segment)

    lines = []
    for chunk in chunks:
        has_tab = any(seg['kind'] == 'tab' for seg in chunk)
        if has_tab:
            lines.append(tabbed_line(spec, chunk, available, font_name, measure))
            continue
        text = ''.join(seg['text'] for seg in chunk if seg['kind'] == 'text')
        if not text:
            lines.append({'segments': [], 'width': 0.0, 'size': size})
            continue
        wrapped = wrap_text(text, available, font_name, size,
                            cjk_boundaries=any('⺀' <= c <= '鿿' for c in text))
        cursor = 0
        for line in wrapped:
            used = line
            start = cursor
            cursor += len(used)
            pieces = []
            offset = 0
            for segment in chunk:
                if segment['kind'] != 'text':
                    continue
                text = segment['text']
                end = offset + len(text)
                low, high = max(start, offset), min(start + len(used), end)
                if low < high:
                    piece = dict(segment)
                    piece['text'] = text[low - offset:high - offset]
                    pieces.append(piece)
                offset = end
            lines.append({'segments': pieces, 'width': measure(pieces, size), 'size': size})
    return lines


def tabbed_line(spec, chunk, available, font_name, measure):
    """One line whose chunks are positioned by tab stops."""
    from reportlab.pdfbase.pdfmetrics import stringWidth
    size = spec['size']
    groups = [[]]
    for segment in chunk:
        if segment['kind'] == 'tab':
            groups.append([])
        else:
            groups[-1].append(segment)
    stops = sorted(spec['tabs'].items())
    x = 0.0
    width = 0.0
    placed = []
    for index, group in enumerate(groups):
        group_width = measure(group, size)
        if index:
            stop = next(((pos, align) for pos, align in stops if pos > x + .01), None)
            if stop is None:
                stop = (DEFAULT_TAB * (int(x // DEFAULT_TAB) + 1), 'left')
            position, align = stop
            if 'right' in align:
                x = position - group_width
            elif 'center' in align:
                x = position - group_width / 2
            else:
                x = position
        placed.append((x, group))
        x += group_width
        width = x
    if width > available + .5:
        raise ConversionError('A tabbed line does not fit the text width (%.1f > %.1f)' % (width, available))
    return {'segments': [dict(segment, x=x) for x, group in placed for segment in group],
            'width': width, 'size': size, 'tabbed': True}


def draw_paragraph(writer, spec, segments, width, font_name):
    from reportlab.pdfbase.pdfmetrics import getAscentDescent
    size = spec['size']
    leading = spec['line_pt'] or (size * 1.2 * (spec['line_multiple'] or 1.0))
    if spec['line_at_least_pt']:
        leading = max(spec['line_at_least_pt'], size * 1.2)
    writer.y += spec['before']
    lines = build_lines(spec, segments, width, font_name)
    for index, line in enumerate(lines):
        line_size = line['size'] or size
        ascent, _ = getAscentDescent(font_name, line_size)
        writer.ensure(leading)
        baseline_top = writer.y + max(ascent, line_size * 0.8)
        # A hanging bullet occupies the first-line indent and the text starts
        # at the left indent, exactly as the list level asks Word to draw it.
        base = spec['left_indent']
        if index == 0 and not spec['marker']:
            base += spec['first_indent']
        line_available = width - base - spec['right_indent']
        offset = 0.0
        if not line.get('tabbed'):
            if spec['align'] == 'right':
                offset = line_available - line['width']
            elif spec['align'] == 'center':
                offset = (line_available - line['width']) / 2
        for segment in line['segments']:
            if segment['kind'] != 'text' or not segment['text']:
                continue
            x = writer.margins['left'] + base + offset
            if 'x' in segment:
                x = writer.margins['left'] + base + segment['x']
            writer.draw_segment(segment['text'], x, baseline_top,
                                segment['size'] or size,
                                segment['color'] or spec['color'],
                                segment['bold'], segment['italic'])
        if spec['marker'] and index == 0:
            marker_x = writer.margins['left'] + spec['left_indent'] + spec['first_indent']
            writer.draw_segment(spec['marker'], marker_x, baseline_top, size,
                                spec['marker_color'] or spec['color'], False, False)
        writer.y += leading
    if spec.get('border_bottom'):
        border = spec['border_bottom']
        x0 = writer.margins['left'] + spec['left_indent']
        x1 = writer.page_width - writer.margins['right'] - spec['right_indent']
        y = writer.page_height - (writer.y + border['space'])
        writer.canvas.setStrokeColor(_hex(border['color']))
        writer.canvas.setLineWidth(border['width'])
        writer.canvas.line(x0, y, x1, y)
    writer.y += spec['after']


def draw_picture(writer, picture, line_top):
    from reportlab.lib.utils import ImageReader
    if 'page' in picture['v_from']:
        top = picture['v_offset']
    else:
        top = line_top + picture['v_offset']
    if 'right' in picture['h_align']:
        x = writer.page_width - writer.margins['right'] - picture['width']
    elif 'center' in picture['h_align']:
        x = (writer.page_width - picture['width']) / 2
    else:
        x = writer.margins['left']
    writer.canvas.drawImage(ImageReader(BytesIO(picture['blob'])), x,
                            writer.page_height - top - picture['height'],
                            picture['width'], picture['height'], mask='auto')


def header_content(section, font_name):
    """Header paragraphs this converter can draw, with their sizes and colors."""
    from docx.shared import Pt
    paragraphs = []
    header = section.header
    if header.is_linked_to_previous:
        return paragraphs
    for paragraph in header.paragraphs:
        runs = []
        size = _pt(paragraph.style.font.size) or 10.5
        for run in paragraph.runs:
            text = ''.join(child.text or '' for child in run._r.findall(qn('w:t')))
            if not text:
                continue
            runs.append((text, _color(run._r.rPr), bool(run.font.bold)))
            size = _pt(run.font.size) or size
        if runs:
            paragraphs.append({'runs': runs, 'size': size})
    return paragraphs


def footer_content(section):
    """Footer paragraphs; a PAGE field becomes this page's number when drawn."""
    from docx.shared import Pt
    paragraphs = []
    footer = section.footer
    if footer.is_linked_to_previous:
        return paragraphs
    for paragraph in footer.paragraphs:
        size = _pt(paragraph.style.font.size) or 10.5
        runs = []
        for run in paragraph.runs:
            text = ''.join(child.text or '' for child in run._r.findall(qn('w:t')))
            runs.append((text, None, False))
            size = _pt(run.font.size) or size
        for field in paragraph._p.findall(qn('w:fldSimple')):
            if (field.get(qn('w:instr')) or '').strip().upper().startswith('PAGE'):
                runs.append((None, None, False))
        if runs:
            paragraphs.append({'runs': runs, 'size': size,
                               'align': str(paragraph.alignment or 'left').lower().replace('right (2)', 'right')})
    return paragraphs


def convert(source, outdir):
    from docx import Document
    from reportlab.pdfgen import canvas as canvas_module
    from scripts.preflight import preflight, register_font

    source = Path(source)
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    document = Document(str(source))
    check_supported(document)
    text = document_text(document)
    environment = preflight(text)
    if environment['font']['status'] != 'AVAILABLE':
        raise ConversionError('No usable font for the DOCX text: ' +
                              str(environment['font'].get('error') or environment['font']))
    register_font(environment['font'])
    font_name = environment['font']['pdf_name']

    section = document.sections[0]
    page_width = section.page_width.pt
    page_height = section.page_height.pt
    margins = {'top': section.top_margin.pt, 'bottom': section.bottom_margin.pt,
               'left': section.left_margin.pt, 'right': section.right_margin.pt}
    header_distance = _length_pt(section.header_distance, 36.0)
    footer_distance = _length_pt(section.footer_distance, 36.0)
    width = page_width - margins['left'] - margins['right']
    numbering = load_numbering(document)
    writer = PageWriter(canvas_module.Canvas(str(outdir / (source.stem + '.pdf')),
                                             pagesize=(page_width, page_height),
                                             pageCompression=1),
                        page_width, page_height, margins, font_name,
                        header_content(section, font_name), footer_content(section), True,
                        header_distance, footer_distance)
    writer.canvas.setTitle('Resume')
    writer.canvas.setAuthor('')
    writer.canvas.setSubject('Converted from DOCX by the bundled ResumeAgent converter')

    for paragraph in document.paragraphs:
        spec = resolve_paragraph(paragraph, document, numbering)
        segments = run_segments(paragraph)
        pictures = find_pictures(paragraph)
        behind = [picture for picture in pictures if picture['behind']]
        front = [picture for picture in pictures if not picture['behind']]
        line_top = writer.y + spec['before']
        for picture in behind:
            draw_picture(writer, picture, line_top)
        if segments:
            draw_paragraph(writer, spec, segments, width, font_name)
        else:
            writer.y += spec['before'] + spec['after']
        for picture in front:
            draw_picture(writer, picture, line_top)
    writer.canvas.showPage()
    writer.canvas.save()
    return outdir / (source.stem + '.pdf')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--headless', action='store_true', help='accepted for the converter contract')
    parser.add_argument('--convert-to', default='pdf', choices=['pdf'])
    parser.add_argument('--outdir', required=True)
    parser.add_argument('source')
    args = parser.parse_args(argv)
    try:
        convert(args.source, args.outdir)
    except ConversionError as exc:
        print('DOCX conversion refused: ' + str(exc), file=sys.stderr)
        return 2
    except Exception as exc:  # noqa: BLE001 - the caller shows the reason verbatim
        print('DOCX conversion failed: ' + type(exc).__name__ + ': ' + str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
