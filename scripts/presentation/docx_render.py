"""Render a written DOCX to PDF with an explicitly configured converter.

Converter contract: the executable must accept

    <converter> --headless --convert-to pdf --outdir <dir> <file>

and write <stem>.pdf into <dir>. Nothing is discovered automatically, so a
desktop install is never used unless the caller named it.
"""
import subprocess
import sys
import tempfile
from pathlib import Path

from scripts.errors import ArtifactValidationError
from scripts.presentation.layout_audit import docx_geometry
from scripts.presentation.page_images import rasterize_pages
from scripts.presentation.pdf_format import ordered_coverage, reading_order_text
from scripts.presentation.text_layout import normalized_text


def convert_to_pdf(converter, docx_path, output_dir):
    """Convert the DOCX with the named converter and return the produced PDF."""
    command = converter_command(converter, docx_path, output_dir)
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=300)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ArtifactValidationError('DOCX converter could not run: ' + str(exc))
    produced = Path(output_dir) / (Path(docx_path).stem + '.pdf')
    if result.returncode or not produced.is_file():
        detail = (result.stderr or result.stdout or '').strip()
        raise ArtifactValidationError('DOCX conversion failed: ' + detail)
    return produced


def converter_command(converter, docx_path, output_dir):
    """The command line that asks the converter for a PDF of the DOCX.

    A converter given as a .py file runs with the current interpreter, so a
    script wrapper behaves the same way on every platform.
    """
    command = [str(converter)]
    if str(converter).lower().endswith('.py'):
        command = [sys.executable] + command
    return command + ['--headless', '--convert-to', 'pdf',
                      '--outdir', str(output_dir), str(docx_path)]


def _glyph_overlaps(chars, number):
    """Glyph boxes that sit on top of each other on one rendered page."""
    def horizontal_overlap(left, right):
        lm, rm = left['matrix'], right['matrix']
        if (lm[1] == rm[1] == 0 and lm[2] and rm[2] and lm[3] and rm[3]
                and abs(lm[2] / lm[3] - rm[2] / rm[3]) < .01 and abs(lm[5] - rm[5]) < .1):
            # Adjacent oblique glyphs share a slanted edge. Compare their
            # spans at the baseline so their enclosing rectangles do not
            # make normal italic text look like overlapping characters.
            return min(lm[4] + left['adv'] * lm[0], rm[4] + right['adv'] * rm[0]) - max(lm[4], rm[4])
        return min(left['x1'], right['x1']) - max(left['x0'], right['x0'])

    rows = {}
    for char in chars:
        if not (char['text'] or '').strip():
            continue
        rows.setdefault(int(char['top']), []).append(char)
    found = []
    for row in rows.values():
        row.sort(key=lambda char: char['x0'])
        for index, char in enumerate(row):
            for other in row[index + 1:]:
                if other['x0'] >= char['x1']:
                    break
                if (horizontal_overlap(char, other) > 1.0
                        and min(char['bottom'], other['bottom']) - max(char['top'], other['top']) > 1.0):
                    found.append({'page': number, 'text': char['text'] + other['text']})
    return found


def audit_rendered_pages(pdf_path, blocks, geometry, settings):
    """Check the pages a converter produced: coverage, order, bounds and pages."""
    from pypdf import PdfReader
    import pdfplumber
    reader = PdfReader(str(pdf_path))
    area = geometry['text_area']
    bounds_violations = []
    overlaps = []
    sizes = []
    empty_pages = []
    with pdfplumber.open(str(pdf_path)) as pdf:
        # The coverage is judged on the page as a reader sees it: a converter
        # may write the content stream in another order than it renders.
        text = normalized_text(reading_order_text(pdf.pages))
        missing, ordered = ordered_coverage(blocks, text)
        for number, page in enumerate(pdf.pages, 1):
            if not any((char['text'] or '').strip() for char in page.chars):
                empty_pages.append(number)
            for char in page.chars:
                if char['x0'] < -.5 or char['x1'] > page.width + .5 or char['top'] < -.5 or char['bottom'] > page.height + .5:
                    bounds_violations.append({'page': number, 'text': char['text'], 'kind': 'glyph outside page'})
                elif char['x0'] < area['left'] - 2 or char['x1'] > area['right'] + 2:
                    bounds_violations.append({'page': number, 'text': char['text'], 'kind': 'glyph outside the text area'})
                if (char['text'] or '').strip():
                    sizes.append(char['size'])
            overlaps.extend(_glyph_overlaps(page.chars, number))
    warnings = []
    if empty_pages:
        warnings.append('The converted document has empty pages: ' +
                        ', '.join(str(page) for page in empty_pages))
    if overlaps:
        warnings.append('Glyph boxes overlap on the converted pages; inspect them')
    if sizes and min(sizes) < settings['body_pt'] - .5:
        warnings.append('The converted pages use a smaller font than the template body size')
    ok = not missing and not bounds_violations
    return {'status': 'PASS' if ok else 'FAIL',
            'coverage': {'passed': not missing, 'missing_claim_ids': missing, 'rendered_claim_ids': ordered},
            'text_order': {'passed': not missing,
                           'method': 'glyph positions on the rendered page; whitespace normalized'},
            'page_count': len(reader.pages),
            'empty_pages': empty_pages,
            'bounds': {'passed': not bounds_violations, 'violations': bounds_violations},
            'possible_overlap': {'passed': not overlaps, 'candidates': overlaps[:20],
                                 'method': 'measured glyph boxes on the rendered page; not visual proof'},
            'minimum_rendered_font_pt': min(sizes) if sizes else None,
            'warnings': warnings}


def render_docx_pages(docx_path, converter, blocks, settings, environment, stage):
    """Convert the DOCX, check the rendered pages and write the page images."""
    stem = Path(docx_path).stem
    stage = Path(stage)
    with tempfile.TemporaryDirectory(prefix='.docx-render-', dir=stage) as work:
        produced = convert_to_pdf(converter, docx_path, work)
        audit = audit_rendered_pages(produced, blocks, docx_geometry(docx_path), settings)
        pdf_name = stem + '-docx.pdf'
        (stage / pdf_name).write_bytes(produced.read_bytes())
        png_names = []
        pdftoppm = environment['poppler']['pdftoppm']
        if pdftoppm:
            command = [pdftoppm, '-r', '120', '-png', str(produced), str(Path(work) / 'page')]
            result = subprocess.run(command, capture_output=True, text=True, timeout=120)
            if result.returncode:
                raise ArtifactValidationError('Poppler PNG render failed for the converted DOCX: ' + result.stderr)
            for page in sorted(Path(work).glob('page-*.png')):
                name = stem + '-docx-' + page.name
                (stage / name).write_bytes(page.read_bytes())
                png_names.append(name)
        else:
            for name in rasterize_pages(produced, Path(work)):
                target = stem + '-docx-' + name
                (stage / target).write_bytes((Path(work) / name).read_bytes())
                png_names.append(target)
    visual_qa = {'status': 'RENDERED',
                 'reason': 'The DOCX was converted and the rendered pages were machine-checked; '
                           'a person still has to inspect them',
                 'converter': str(converter),
                 'rendered_pdf': pdf_name,
                 'page_count': audit['page_count'],
                 'pngs': png_names}
    if not png_names:
        visual_qa['reason'] = ('The DOCX was converted and machine-checked, but no page images were '
                                'produced')
    return {'visual_qa': visual_qa, 'audit': audit, 'pdf_name': pdf_name, 'png_names': png_names}
