"""PDF writer and the automated layout audit that runs beside it."""
from io import BytesIO
from itertools import takewhile

from scripts.errors import ArtifactValidationError
from scripts.presentation import PREVIEW_MARK
from scripts.presentation.text_layout import normalized_text, wrap_text
from scripts.presentation.v6 import (
    BULLET_INDENT, BULLET_OFFSET, DATE_COLOR, DATE_INSET, ENTRY_GAP, HEADER_ROLES, PHOTO_GAP, PHOTO_HEIGHT,
    PHOTO_WIDTH, SECTION_RULE_COLOR, SECTION_RULE_GAP, SECTION_RULE_INSET, SECTION_TAB_HEIGHT,
    SECTION_TAB_INSET, SECTION_TAB_SLOPE, SECTION_TAB_WIDTH, education_tab_stop, label_length,
)


def write_pdf(path, blocks, settings, font, preview, photo=None):
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.lib.colors import HexColor
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfbase.pdfmetrics import stringWidth, getAscentDescent
    page_width, page_height = A4
    margin = settings['margin_mm'] * mm
    width = page_width - 2 * margin
    top = page_height - margin
    bottom = margin + 14
    v6 = settings.get('layout') == 'v6'
    bullet_indent = BULLET_INDENT if v6 else 12
    body_size = settings['body_pt']
    line_spacing = settings['line_spacing']
    date_inset = DATE_INSET if v6 else 0
    date_width = width * .28 - date_inset
    gap = 12
    title_width = width - date_width - date_inset - gap
    text_color = HexColor(settings['text_color'])
    accent = HexColor(settings['accent_color'])
    header_inset = PHOTO_WIDTH + PHOTO_GAP if photo else 0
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
            canvas.drawString(margin, page_height - margin + 9, PREVIEW_MARK)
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
        return wrap_text(text, available, font['pdf_name'], size, cjk_boundaries=v6)

    def education_layout(item):
        claims = item['claims']
        middle = education_tab_stop(claims, width, font['pdf_name'], body_size, item['has_date']) if v6 else None
        columns = []
        for index, claim in enumerate(claims):
            is_date = item['has_date'] and index == len(claims) - 1
            offset = middle if middle is not None and index == 1 else 0
            available = width - offset - (date_inset if is_date else 0)
            columns.append((claim, lines_for(claim['text'], available, body_size), offset, available, is_date))
        return middle is not None, columns

    def draw_lines(lines, cid, x, available, size, align='left', bullet=False,
                   *, bold=False, label=0, leading=None, color=None, italic=False):
        nonlocal y
        leading = leading or size * line_spacing
        ascent, descent = getAscentDescent(font['pdf_name'], size)
        shear = .15 if italic else 0
        canvas.setFont(font['pdf_name'], size)
        for i, line in enumerate(lines):
            ensure(leading)
            # Page changes reset canvas font, so always restore the content size.
            baseline = y - max(ascent, size * .8) - (leading - size * line_spacing) / 2
            line_width = stringWidth(line, font['pdf_name'], size)
            xpos = x
            if align == 'right':
                xpos += available - line_width - shear * max(0, ascent)
            elif align == 'center':
                xpos += (available - line_width) / 2
            bold_end = len(line) if bold else label if i == 0 else 0
            canvas.saveState()
            canvas.setFont(font['pdf_name'], size)
            if color:
                canvas.setFillColor(color)
            if bold_end or italic:
                canvas.setStrokeColor(color or text_color)
                canvas.setLineWidth(.25)
                run = canvas.beginText(xpos, baseline)
                if italic:
                    run.setTextTransform(1, 0, shear, 1, xpos, baseline)
                if bold_end:
                    run.setTextRenderMode(2)
                    run.textOut(line[:bold_end])
                    run.setTextRenderMode(0)
                run.textOut(line[bold_end:])
                canvas.drawText(run)
            else:
                canvas.drawString(xpos, baseline, line)
            if bullet and i == 0:
                if v6:
                    canvas.setFillColor(accent)
                    canvas.circle(x - bullet_indent + BULLET_OFFSET + 1, baseline + size * .23, 1.05,
                                  fill=1, stroke=0)
                else:
                    canvas.drawString(x - 10, baseline, '-')
            canvas.restoreState()
            placements.append({'claim_id': cid, 'page': page, 'text': line, 'font_pt': size,
                               'bounds': [xpos + shear * min(0, descent), baseline + descent,
                                          xpos + line_width + shear * max(0, ascent), baseline + ascent]})
            y -= leading

    def entry_height(start):
        entry_id = blocks[start].get('entry_id')
        height = 0
        for item in takewhile(lambda block: block.get('entry_id') == entry_id, blocks[start:]):
            role = item['role']
            if item.get('has_qualification'):
                inline, columns = education_layout(item)
                line_count = 1 if inline else sum(len(lines) for _, lines, _, _, _ in columns)
            elif role == 'title_date' and item['has_title'] and item['has_date']:
                title, date = item['claims']
                line_count = max(len(lines_for(title['text'], title_width, body_size)),
                                 len(lines_for(date['text'], date_width, body_size)))
            else:
                line_count = sum(len(lines_for(claim['text'], width - (bullet_indent if role == 'bullet' else 0),
                                               body_size)) for claim in item['claims'])
            height += line_count * body_size * line_spacing + settings['paragraph_gap_pt']
        return height

    decoration()
    if photo:
        canvas.drawImage(ImageReader(BytesIO(photo.png)), page_width - margin - PHOTO_WIDTH,
                         top - PHOTO_HEIGHT, PHOTO_WIDTH, PHOTO_HEIGHT)
    header_end = sum(1 for _ in takewhile(lambda b: b['role'] in HEADER_ROLES, blocks))
    for block_index, block in enumerate(blocks):
        role = block['role']
        size = body_size
        canvas.setFillColor(text_color)
        if photo and block_index == header_end and page == 1:
            y = min(y, top - PHOTO_HEIGHT - PHOTO_GAP)
        if role == 'section':
            size = settings['section_pt']
            # Reserve the actual next title block plus a body line, rather than
            # guessing two lines: wrapped titles otherwise move off the heading.
            reserve = settings['body_pt'] * settings['line_spacing'] * 2
            following = blocks[block_index + 1] if block_index + 1 < len(blocks) else None
            if following and following['role'] == 'title_date' and not following.get('has_qualification'):
                if following['has_title'] and following['has_date']:
                    t, d = following['claims']
                    title_count = len(lines_for(t['text'], title_width, body_size))
                    date_count = len(lines_for(d['text'], date_width, body_size))
                    reserve = max(title_count, date_count) * settings['body_pt'] * settings['line_spacing']
                    reserve += settings['paragraph_gap_pt'] + settings['body_pt'] * settings['line_spacing']
            heading_height = settings['section_gap_pt'] + (SECTION_TAB_HEIGHT if v6 else size * line_spacing) + 4
            if v6 and following and following.get('entry_id'):
                group_height = entry_height(block_index + 1)
                if heading_height + group_height <= top - bottom:
                    reserve = group_height
            ensure(min(heading_height + reserve, top - bottom))
            y -= settings['section_gap_pt']
            if v6:
                bar_width = SECTION_TAB_WIDTH
                canvas.setFillColor(accent)
                tab = canvas.beginPath()
                tab.moveTo(margin, y)
                tab.lineTo(margin + bar_width - SECTION_TAB_SLOPE, y)
                tab.lineTo(margin + bar_width, y - SECTION_TAB_HEIGHT)
                tab.lineTo(margin, y - SECTION_TAB_HEIGHT)
                tab.close()
                canvas.drawPath(tab, fill=1, stroke=0)
                draw_lines([block['text']], None, margin + SECTION_TAB_INSET,
                           bar_width - 2 * SECTION_TAB_INSET, size, leading=SECTION_TAB_HEIGHT,
                           color=HexColor('#FFFFFF'), bold=True)
                canvas.setStrokeColor(HexColor(SECTION_RULE_COLOR))
                canvas.setLineWidth(.5)
                canvas.line(margin + bar_width + SECTION_RULE_GAP, y + SECTION_RULE_INSET,
                            page_width - margin, y + SECTION_RULE_INSET)
            else:
                canvas.setFillColor(accent)
                draw_lines(lines_for(block['text'], width, size), None, margin, width, size)
                canvas.setStrokeColor(accent)
                canvas.setLineWidth(.4)
                canvas.line(margin, y + 1, page_width - margin, y + 1)
            y -= 4
            continue
        if role == 'name':
            size = settings['name_pt']
        previous = blocks[block_index - 1] if block_index else {}
        if (v6 and block.get('entry_id') and previous.get('entry_id') != block['entry_id']
                and previous.get('role') != 'section'):
            group_height = entry_height(block_index)
            spacing = ENTRY_GAP if previous.get('entry_id') else 0
            if group_height <= top - bottom:
                ensure(group_height + spacing)
            if y < top:
                y -= spacing
        date_color = HexColor(DATE_COLOR) if v6 else None
        if block.get('has_qualification'):
            inline, columns = education_layout(block)
            if inline:
                ensure(body_size * line_spacing)
            start = y
            for claim, lines, offset, available, is_date in columns:
                if inline:
                    y = start
                draw_lines(lines, claim['id'], margin + offset, available, size,
                           'right' if is_date else 'left', bold=not is_date,
                           color=date_color if is_date else None, italic=v6 and is_date)
        elif role == 'title_date' and block['has_title'] and block['has_date']:
            title, date = block['claims']
            title_lines = lines_for(title['text'], title_width, size)
            date_lines = lines_for(date['text'], date_width, size)
            height = max(len(title_lines), len(date_lines)) * size * settings['line_spacing']
            follows_heading = block_index > 0 and blocks[block_index - 1]['role'] == 'section'
            can_keep = height <= top - bottom and (not follows_heading or height <= y - bottom)
            if can_keep:
                ensure(height)
                start = y
                draw_lines(title_lines, title['id'], margin, title_width, size, bold=v6)
                title_end = y
                y = start
                draw_lines(date_lines, date['id'], margin + title_width + gap, date_width, size, 'right',
                           color=date_color, italic=v6)
                y = min(y, title_end)
            else:
                warnings.append('Oversized title/date block stacked across pages: ' + block['entry_id'])
                draw_lines(lines_for(title['text'], width, size), title['id'], margin, width, size, bold=v6)
                draw_lines(lines_for(date['text'], width - date_inset, size), date['id'],
                           margin, width - date_inset, size, 'right', color=date_color, italic=v6)
        else:
            for claim in block['claims']:
                indent = bullet_indent if role == 'bullet' else 0
                available = width - indent
                align = 'right' if role == 'title_date' and block['has_date'] else 'left'
                if align == 'right':
                    available -= date_inset
                if v6 and role in HEADER_ROLES:
                    indent = header_inset
                    available = width - 2 * header_inset
                    align = 'center'
                    if role == 'subtitle':
                        canvas.setFillColor(accent)
                draw_lines(lines_for(claim['text'], available, size), claim['id'],
                           margin + indent, available, size, align, role == 'bullet',
                           bold=v6 and (role == 'name' or (role == 'title_date' and block['has_title'])),
                           label=label_length(claim['text']) if v6 and role == 'bullet' else 0,
                           color=date_color if align == 'right' else None, italic=v6 and align == 'right')
        y -= settings['paragraph_gap_pt']
    page_usage.append({'page': page, 'bottom_whitespace_pt': max(0, y - bottom)})
    canvas.save()
    return {'placements': placements, 'page_usage': page_usage, 'warnings': warnings,
            'page_count': page, 'content_bounds': [margin, bottom, page_width - margin, top]}

def extracted_text(reader, content_bounds=None):
    """The text a PDF's content stream carries, in the order it was written.

    With content bounds, only text inside that area is taken, which drops the
    page header and footer the writer draws outside the content area.

    The writer emits its own text in reading order, so this is the reading
    order for the PDFs this module produces. A converter may write glyphs in
    any order; `reading_order_text` measures those pages instead.
    """
    extracted = []
    for page in reader.pages:
        def visitor(text, cm, tm, font_dict, font_size):
            inside = content_bounds is None or content_bounds[1] - 14 <= tm[5] <= content_bounds[3]
            # Exclude our out-of-content header/footer decorations, especially when
            # one long claim crosses pages. They must not break its text coverage.
            bullet_decoration = (content_bounds is not None and text.strip() == '-'
                                  and abs(tm[4] - content_bounds[0] - 2) < .1)
            if inside and not bullet_decoration:
                extracted.append(text)
        page.extract_text(visitor_text=visitor)
    return ''.join(extracted)


def reading_order_text(pages):
    """The text of the given pages in the order a reader sees it.

    A converter may write the glyphs of one line into the content stream in a
    different order than they appear on the page. The characters' positions
    are what a reader sees, so the order comes from them.
    """
    return '\n'.join(page.extract_text() or '' for page in pages)


def ordered_coverage(blocks, text):
    """Which claim texts the rendered text contains, and in which order."""
    cursor = 0
    missing = []
    ordered = []
    for block in blocks:
        for claim in block['claims']:
            wanted = normalized_text(claim['text'])
            at = text.find(wanted, cursor)
            if at < 0:
                missing.append(claim['id'])
            else:
                ordered.append(claim['id'])
                cursor = at + len(wanted)
    return missing, ordered


def audit_pdf(path, blocks, layout, settings):
    from pypdf import PdfReader
    import pdfplumber
    reader = PdfReader(str(path))
    text = normalized_text(extracted_text(reader, layout['content_bounds']))
    missing, ordered = ordered_coverage(blocks, text)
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


