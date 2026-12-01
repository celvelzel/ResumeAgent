"""The visual contract checker: one accepted case and one rejected case each."""
import json
from pathlib import Path
import tempfile
import unittest

from visual_check import check_output


def build_output(root, converter=True, rendered=True, delivery_ready=False):
    """Write a rendered output directory whose report matches its files."""
    output = Path(root)
    output.mkdir(parents=True, exist_ok=True)
    (output / 'resume-preview.pdf').write_bytes(b'%PDF-1.7 synthetic')
    (output / 'resume-preview.docx').write_bytes(b'PK synthetic')
    files = {'pdf': 'resume-preview.pdf', 'docx': 'resume-preview.docx', 'pngs': ['page-1.png']}
    (output / 'page-1.png').write_bytes(b'PNG synthetic')
    docx = {'status': 'STRUCTURE_VERIFIED',
            'visual_qa': {'status': 'UNVERIFIED', 'reason': 'No DOCX converter was configured'}}
    if rendered:
        files['docx_pdf'] = 'resume-preview-docx.pdf'
        files['docx_pngs'] = ['resume-preview-docx-page-1.png']
        (output / 'resume-preview-docx.pdf').write_bytes(b'%PDF-1.7 converted')
        (output / 'resume-preview-docx-page-1.png').write_bytes(b'PNG converted')
        docx['visual_qa'] = {'status': 'RENDERED', 'reason': 'converted and checked'}
        docx['render_audit'] = {'status': 'PASS', 'page_count': 1}
    report = {'schema_version': 1, 'status': 'PREVIEW', 'files': files,
              'delivery_ready': delivery_ready,
              'environment': {'docx_converter': {'status': 'AVAILABLE' if converter else 'UNAVAILABLE'}},
              'formats': {'pdf': {'status': 'AUTOMATED_CHECKS_PASSED', 'page_count': 1,
                                  'visual_qa': {'status': 'UNVERIFIED', 'reason': 'pages need a person'}},
                          'docx': docx}}
    (output / 'presentation-report.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return output


class VisualCheckTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
    def tearDown(self):
        self.temp.cleanup()

    def test_rendered_output_passes(self):
        problems, summary = check_output(build_output(self.root / 'out'))
        self.assertEqual(problems, [])
        self.assertEqual(summary['docx_pngs'], 1)

    def test_output_without_a_converter_is_accepted_as_unrendered(self):
        problems, _ = check_output(build_output(self.root / 'out', converter=False, rendered=False))
        self.assertEqual(problems, [])

    def test_expected_render_rejects_a_run_without_a_converter(self):
        problems, _ = check_output(build_output(self.root / 'out', converter=False, rendered=False),
                                   expect_rendered=True)
        self.assertTrue(any('never rendered' in problem for problem in problems))

    def test_missing_page_image_is_rejected(self):
        output = build_output(self.root / 'out')
        (output / 'page-1.png').unlink()
        problems, _ = check_output(output)
        self.assertTrue(any('page image missing' in problem for problem in problems))

    def test_rendered_state_without_pages_is_rejected(self):
        output = build_output(self.root / 'out')
        (output / 'resume-preview-docx-page-1.png').unlink()
        problems, _ = check_output(output)
        self.assertTrue(any('converted page image missing' in problem for problem in problems))

    def test_failed_page_audit_is_rejected(self):
        output = build_output(self.root / 'out')
        report = json.loads((output / 'presentation-report.json').read_text(encoding='utf-8'))
        report['formats']['docx']['render_audit']['status'] = 'FAILED'
        (output / 'presentation-report.json').write_text(json.dumps(report), encoding='utf-8')
        problems, _ = check_output(output)
        self.assertTrue(any('did not pass the audit' in problem for problem in problems))

    def test_delivery_ready_is_never_accepted(self):
        problems, _ = check_output(build_output(self.root / 'out', delivery_ready=True))
        self.assertTrue(any('delivery_ready' in problem for problem in problems))

    def test_missing_report_is_rejected(self):
        problems, _ = check_output(self.root / 'absent')
        self.assertTrue(any('no presentation report' in problem for problem in problems))


if __name__ == '__main__':
    unittest.main()
