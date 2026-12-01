"""Check one rendered output directory against the visual contract.

The renderer records what it produced. This checker decides whether the files
on disk back up what the report claims, so a green pipeline means the pages
really exist and were checked, not merely that a report says so.

The report is the source of truth for what happened. When it shows a converter
was used, the converted PDF and its page images must exist and the page audit
must have passed. When no converter was used, the DOCX must stay UNVERIFIED
and no converted file may be listed.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

REPORT_NAME = 'presentation-report.json'


def _present(path):
    """Whether a file exists and carries content."""
    path = Path(path)
    return path.is_file() and path.stat().st_size > 0


def check_output(output_dir, expect_rendered=False):
    """Return the problems found in one output directory and what it holds."""
    problems = []
    output = Path(output_dir)
    report_path = output / REPORT_NAME
    if not _present(report_path):
        return ['no presentation report in ' + str(output)], {'output_dir': str(output)}
    report = json.loads(report_path.read_text(encoding='utf-8'))
    files = report.get('files') or {}
    formats = report.get('formats') or {}
    pdf = formats.get('pdf') or {}
    docx = formats.get('docx') or {}
    converter = (report.get('environment') or {}).get('docx_converter') or {}
    audit = docx.get('render_audit') or {}
    summary = {'output_dir': str(output),
               'pdf_pages': pdf.get('page_count'),
               'pdf_pngs': len(files.get('pngs') or []),
               'docx_pages': audit.get('page_count'),
               'docx_pngs': len(files.get('docx_pngs') or []),
               'converter': converter.get('status'),
               'delivery_ready': report.get('delivery_ready')}

    if pdf.get('status') != 'AUTOMATED_CHECKS_PASSED':
        problems.append('the PDF export did not pass its machine checks: ' + str(pdf.get('status')))
    if not files.get('pdf') or not _present(output / files['pdf']):
        problems.append('the PDF file named in the report is missing')
    pdf_pngs = files.get('pngs') or []
    if len(pdf_pngs) != pdf.get('page_count'):
        problems.append('the PDF page images do not match the page count')
    for name in pdf_pngs:
        if not _present(output / name):
            problems.append('PDF page image missing: ' + name)
    if (pdf.get('visual_qa') or {}).get('status') != 'UNVERIFIED':
        problems.append('the PDF must stay unverified until a person looks at the pages')

    if docx.get('status') != 'STRUCTURE_VERIFIED':
        problems.append('the DOCX structure check did not pass: ' + str(docx.get('status')))
    if not files.get('docx') or not _present(output / files['docx']):
        problems.append('the DOCX file named in the report is missing')

    if converter.get('status') == 'AVAILABLE':
        if (docx.get('visual_qa') or {}).get('status') != 'RENDERED':
            problems.append('the converted DOCX did not reach the rendered state')
        if audit.get('status') != 'PASS':
            problems.append('the rendered DOCX pages did not pass the audit: ' + str(audit.get('status')))
        if not files.get('docx_pdf') or not _present(output / files['docx_pdf']):
            problems.append('the converted PDF named in the report is missing')
        docx_pngs = files.get('docx_pngs') or []
        if len(docx_pngs) != audit.get('page_count'):
            problems.append('the converted page images do not match the page count')
        for name in docx_pngs:
            if not _present(output / name):
                problems.append('converted page image missing: ' + name)
    else:
        if expect_rendered:
            problems.append('no converter was used, so the DOCX pages were never rendered')
        if (docx.get('visual_qa') or {}).get('status') != 'UNVERIFIED':
            problems.append('a DOCX that was not rendered must stay unverified')
        if files.get('docx_pdf'):
            problems.append('a converted PDF is listed although no converter was used')

    if report.get('delivery_ready') is not False:
        problems.append('delivery_ready must stay false until a person accepts the pages')
    return problems, summary


def main(argv=None):
    parser = argparse.ArgumentParser(description='Check one rendered output directory.')
    parser.add_argument('--output-dir', required=True)
    parser.add_argument('--expect-rendered', action='store_true',
                        help='Require that a converter rendered the DOCX pages.')
    args = parser.parse_args(argv)
    problems, summary = check_output(args.output_dir, args.expect_rendered)
    print(json.dumps({'ok': not problems, 'problems': problems, 'summary': summary},
                     ensure_ascii=False, indent=2))
    return 0 if not problems else 1


if __name__ == '__main__':
    sys.exit(main())
