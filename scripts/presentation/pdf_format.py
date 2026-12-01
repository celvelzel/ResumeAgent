"""PDF writer and the automated layout audit that runs beside it."""
from scripts.errors import ArtifactValidationError
from scripts.presentation import PREVIEW_MARK
from scripts.presentation.text_layout import normalized_text, wrap_text


def write_pdf(path, blocks, settings, font, preview):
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
        return wrap_text(text, available, font['pdf_name'], size)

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


