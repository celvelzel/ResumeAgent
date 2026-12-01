"""The page geometry a written DOCX asks for, measured from the file itself.

The model measures the real font and reuses the same wrapping rule as the PDF
writer, so it answers "how tall will this be" and "does anything not fit". It
is an estimate: only a rendered page proves the layout.
"""
import math

from docx import Document

from scripts.errors import ArtifactValidationError
from scripts.presentation.text_layout import wrap_text


def _points(value, fallback=0.0):
    """A length in points, or the fallback when the document leaves it inherited."""
    return float(value.pt) if value is not None else fallback


def docx_geometry(path):
    """Page size, margins and text area of the written DOCX, in points."""
    section = Document(str(path)).sections[0]
    page_width = section.page_width.pt
    page_height = section.page_height.pt
    margins = {'top': section.top_margin.pt, 'bottom': section.bottom_margin.pt,
               'left': section.left_margin.pt, 'right': section.right_margin.pt}
    area = {'left': margins['left'], 'right': page_width - margins['right'],
            'top': margins['top'], 'bottom': page_height - margins['bottom']}
    return {'page_width_pt': page_width, 'page_height_pt': page_height,
            'margins_pt': margins, 'text_area': area}


def audit_docx_layout(path, settings, font):
    """Estimate the pagination and the overflow risk of a written DOCX."""
    document = Document(str(path))
    geometry = docx_geometry(path)
    styles = document.styles
    normal = styles['Normal'].paragraph_format
    sizes = {'Normal': _points(styles['Normal'].font.size, settings['body_pt']),
             'Title': _points(styles['Title'].font.size, settings['name_pt']),
             'Heading 1': _points(styles['Heading 1'].font.size, settings['section_pt'])}
    default_spacing = normal.line_spacing or settings['line_spacing']
    default_gap = _points(normal.space_after, settings['paragraph_gap_pt'])
    width = geometry['text_area']['right'] - geometry['text_area']['left']
    height = geometry['text_area']['bottom'] - geometry['text_area']['top']
    paragraphs = []
    total = 0.0
    warnings = []
    for index, paragraph in enumerate(document.paragraphs):
        style = paragraph.style.name
        size = sizes.get(style, sizes['Normal'])
        spacing = (paragraph.paragraph_format.line_spacing or
                   paragraph.style.paragraph_format.line_spacing or default_spacing)
        leading = spacing.pt if hasattr(spacing, 'pt') else size * spacing
        before = _points(paragraph.paragraph_format.space_before, 0.0)
        after = _points(paragraph.paragraph_format.space_after,
                        default_gap if style == 'Normal' else 0.0)
        indent = (_points(paragraph.paragraph_format.left_indent)
                  + _points(paragraph.paragraph_format.right_indent))
        try:
            lines = len(wrap_text(paragraph.text, width - indent, font['pdf_name'], size,
                                  cjk_boundaries=settings.get('layout') == 'v6'))
        except ArtifactValidationError as exc:
            lines = 1
            warnings.append('Paragraph ' + str(index + 1) + ' does not fit the line width: ' + str(exc))
        paragraph_height = lines * leading + before + after
        total += paragraph_height
        paragraphs.append({'index': index + 1, 'style': style, 'lines': lines,
                           'height_pt': round(paragraph_height, 2)})
    estimated_pages = max(1, math.ceil(total / height)) if height > 0 else 1
    over_page = [p for p in paragraphs if p['height_pt'] > height]
    if over_page:
        warnings.append('A paragraph needs more than one page: ' +
                        ', '.join(str(p['index']) for p in over_page))
    if estimated_pages > settings['page_budget']:
        warnings.append('Estimated page count exceeds the template page budget; review content selection')
    return {'status': 'PASS' if not warnings else 'ATTENTION',
            'method': 'Font-metric layout model measured on the written DOCX',
            'method_note': 'An estimate from the real font and the real wrapping rule. '
                           'It is not a render and not visual proof.',
            'page_size_pt': [round(geometry['page_width_pt'], 2), round(geometry['page_height_pt'], 2)],
            'margins_pt': {k: round(v, 2) for k, v in geometry['margins_pt'].items()},
            'text_area_pt': {'width': round(width, 2), 'height': round(height, 2)},
            'estimated_pages': estimated_pages,
            'page_budget': settings['page_budget'],
            'page_budget_exceeded': estimated_pages > settings['page_budget'],
            'estimated_content_height_pt': round(total, 2),
            'paragraph_count': len(paragraphs),
            'paragraphs_over_one_page': [p['index'] for p in over_page],
            'warnings': warnings}
