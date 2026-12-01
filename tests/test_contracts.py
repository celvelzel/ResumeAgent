"""Frozen public contracts: CLI surfaces, exit codes, hashes, files and manifest shape."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from scripts.artifact_utils import canonical_hash
from synthetic_data import job, refinement, review, seal

PYTHON = sys.executable
ROOT = Path(__file__).resolve().parents[1]

# Independently computed from the documented canonical form: SHA-256 over UTF-8 JSON
# with ensure_ascii=True, sorted keys, separators ',' and ':', allow_nan=False, after
# removing only the top-level content_sha256 field.
HASH_VECTORS = [
    ({'schema_version': 1, 'draft_id': 'D-1'},
     'a5894b1a91efb50298dc0c2406a1452c8066c8c30b8f87c8d477cdf71addf698'),
    ({'schema_version': 2, 'draft_id': 'D-2', 'text': '\u4f1a\u5458\u767b\u5f55\u63a5\u53e3'},
     '277f0be9e4afa01cb35d0c7bc8680bb88128f5191136017d33e4b02f6daa53a4'),
    ({'content_sha256': 'ignored', 'draft_id': 'D-3', 'items': [1, 2, 3]},
     '7a16dcd3c5d57671bb8dbbbba09d82543d8866c0531fe996cf6b4d91f66d5e1a'),
    ({'b': 2, 'a': 1, 'c': {'z': 1, 'y': 2}},
     '68502ff8fb4921bec2ebc3a69e16c5576d297982dc1c17438e5119ac18687560'),
]

VALIDATION_KEYS = {'valid', 'binding_valid', 'can_finalize', 'errors', 'warnings'}


def run_cli(args, cwd=None):
    """Run a project CLI and return (returncode, parsed stdout or raw text)."""
    result = subprocess.run([PYTHON, '-m', *args], capture_output=True, text=True, cwd=cwd or ROOT)
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError:
        payload = result.stdout
    return result.returncode, payload


class CanonicalHashContract(unittest.TestCase):
    def test_fixed_vectors(self):
        for value, expected in HASH_VECTORS:
            self.assertEqual(canonical_hash(value), expected)

    def test_hash_ignores_only_the_top_level_hash_field(self):
        sealed = seal({'draft_id': 'D-1', 'nested': {'content_sha256': 'kept'}})
        self.assertNotEqual(canonical_hash(sealed), canonical_hash({'draft_id': 'D-1'}))
        self.assertEqual(canonical_hash(sealed), canonical_hash({'draft_id': 'D-1', 'nested': {'content_sha256': 'kept'}}))


class ValidationCliContract(unittest.TestCase):
    def test_job_exit_codes_and_payload(self):
        with tempfile.TemporaryDirectory() as temp:
            draft, catalog = job()
            draft_path = Path(temp) / 'draft.json'
            catalog_path = Path(temp) / 'catalog.json'
            draft_path.write_text(json.dumps(draft), encoding='utf-8')
            catalog_path.write_text(json.dumps(catalog), encoding='utf-8')
            report_path = Path(temp) / 'review.json'
            report_path.write_text(json.dumps(review(draft, catalog=catalog)), encoding='utf-8')

            code, payload = run_cli(['scripts.validate_artifacts', 'job', '--draft', str(draft_path),
                                      '--catalog', str(catalog_path), '--review', str(report_path), '--require-pass'])
            self.assertEqual(code, 0)
            self.assertEqual(set(payload), VALIDATION_KEYS)
            self.assertTrue(payload['can_finalize'])

            broken = seal({'schema_version': 2, 'draft_id': 'D-1', 'claims': [],
                           'document': {'language': 'en', 'header': {'name_claim_id': 'C-1', 'contact_claim_ids': []},
                                        'sections': []}})
            broken_path = Path(temp) / 'broken.json'
            broken_path.write_text(json.dumps(broken), encoding='utf-8')
            code, payload = run_cli(['scripts.validate_artifacts', 'job', '--draft', str(broken_path),
                                      '--catalog', str(catalog_path)])
            self.assertEqual(code, 1)
            self.assertFalse(payload['valid'])
            self.assertTrue(payload['errors'])

            code, payload = run_cli(['scripts.validate_artifacts', 'job', '--draft', str(Path(temp) / 'missing.json'),
                                      '--catalog', str(catalog_path)])
            self.assertEqual(code, 2)
            self.assertFalse(payload['valid'])

    def test_missing_required_argument_is_not_json(self):
        result = subprocess.run([PYTHON, '-m', 'scripts.validate_artifacts', 'job'],
                                capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout.strip(), '')
        self.assertIn('usage', result.stderr.lower())

    def test_direct_script_invocation_still_supported(self):
        result = subprocess.run([PYTHON, str(ROOT / 'scripts' / 'validate_artifacts.py'), '--help'],
                                capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(result.returncode, 0)
        for mode in ('job', 'refinement', 'asset'):
            self.assertIn(mode, result.stdout)
        result = subprocess.run([PYTHON, str(ROOT / 'scripts' / 'validate_artifacts.py'), 'job', '--help'],
                                capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(result.returncode, 0)
        self.assertIn('require-pass', result.stdout)

    def test_asset_and_refinement_modes(self):
        with tempfile.TemporaryDirectory() as temp:
            asset = refinement()
            receipt = review(asset, refinement=True)
            asset_path = Path(temp) / 'example.json'
            receipt_path = asset_path.with_suffix('.review.json')
            asset_path.write_text(json.dumps(asset), encoding='utf-8')
            receipt_path.write_text(json.dumps(receipt), encoding='utf-8')
            code, payload = run_cli(['scripts.validate_artifacts', 'asset', '--asset', str(asset_path)])
            self.assertEqual(code, 0)
            self.assertEqual(set(payload), VALIDATION_KEYS)
            for mode in ('refinement',):
                code, payload = run_cli(['scripts.validate_artifacts', mode, '--asset', str(asset_path),
                                         '--review', str(receipt_path), '--require-pass'])
                self.assertEqual(code, 0)
                self.assertEqual(set(payload), VALIDATION_KEYS)


class QualityCliContract(unittest.TestCase):
    def test_report_shape_and_exit_codes(self):
        with tempfile.TemporaryDirectory() as temp:
            draft, catalog = job()
            draft_path = Path(temp) / 'draft.json'
            catalog_path = Path(temp) / 'catalog.json'
            out_path = Path(temp) / 'quality.json'
            draft_path.write_text(json.dumps(draft), encoding='utf-8')
            catalog_path.write_text(json.dumps(catalog), encoding='utf-8')
            code, payload = run_cli(['scripts.content_quality', '--draft', str(draft_path),
                                     '--catalog', str(catalog_path), '--out', str(out_path)])
            self.assertEqual(code, 0)
            self.assertEqual(set(payload), {'schema_version', 'draft_content_sha256', 'valid', 'assessment',
                                            'errors', 'warnings', 'entries', 'bullets', 'limits'})
            self.assertEqual(json.loads(out_path.read_text(encoding='utf-8')), payload)

            code, payload = run_cli(['scripts.content_quality', '--draft', str(draft_path),
                                     '--catalog', str(catalog_path), '--out', str(out_path)])
            self.assertEqual(code, 2)
            self.assertFalse(payload['valid'])


class RunStateContract(unittest.TestCase):
    def test_manifest_shape_and_stage_names(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'source.md'
            source.write_text('synthetic source\n', encoding='utf-8')
            output_root = Path(temp) / 'outputs'
            code, payload = run_cli(['scripts.run_state', 'start', '--output-root', str(output_root),
                                     '--input', str(source), '--intent', 'refinement'])
            self.assertEqual(code, 0)
            run_dir = Path(payload['run_dir'])
            self.assertTrue(run_dir.is_dir())

            code, manifest = run_cli(['scripts.run_state', 'status', '--run-dir', str(run_dir)])
            self.assertEqual(code, 0)
            self.assertEqual(set(manifest), {'schema_version', 'run_id', 'intent', 'created_at', 'inputs',
                                             'stages', 'cache', 'events', 'metrics', 'updated_at',
                                             'changed_inputs'})
            self.assertEqual(manifest['schema_version'], 1)
            self.assertEqual(manifest['intent'], 'refinement')
            self.assertEqual(list(manifest['stages']),
                             ['evidence', 'discovery', 'draft', 'quality', 'review', 'presentation', 'persist'])
            self.assertEqual({stage['state'] for stage in manifest['stages'].values()}, {'PENDING'})

    def test_missing_run_directory_is_reported_as_json(self):
        code, payload = run_cli(['scripts.run_state', 'status', '--run-dir', 'definitely-not-a-run'])
        self.assertEqual(code, 1)
        self.assertFalse(payload['ok'])
        self.assertTrue(payload['error'])


class PersistenceContract(unittest.TestCase):
    def test_pair_is_written_with_exact_bytes(self):
        with tempfile.TemporaryDirectory() as temp:
            asset = refinement()
            receipt = review(asset, refinement=True)
            work = Path(temp) / 'work'
            work.mkdir()
            asset_path = work / 'example.json'
            receipt_path = work / 'example.review.json'
            asset_path.write_bytes(json.dumps(asset, indent=2).encode('utf-8'))
            receipt_path.write_bytes(json.dumps(receipt, indent=2).encode('utf-8'))
            target = Path(temp) / 'canonical'
            code, payload = run_cli(['scripts.persist_refinement', '--asset', str(asset_path),
                                     '--review', str(receipt_path), '--candidate-dir', str(target),
                                     '--independent-review-authorized'])
            self.assertEqual(code, 0)
            self.assertTrue(payload['persisted'])
            self.assertEqual((target / 'example.json').read_bytes(), asset_path.read_bytes())
            self.assertEqual((target / 'example.review.json').read_bytes(), receipt_path.read_bytes())

    def test_authorization_is_required(self):
        with tempfile.TemporaryDirectory() as temp:
            asset = refinement()
            receipt = review(asset, refinement=True)
            asset_path = Path(temp) / 'example.json'
            receipt_path = Path(temp) / 'example.review.json'
            asset_path.write_text(json.dumps(asset), encoding='utf-8')
            receipt_path.write_text(json.dumps(receipt), encoding='utf-8')
            code, payload = run_cli(['scripts.persist_refinement', '--asset', str(asset_path),
                                     '--review', str(receipt_path), '--candidate-dir', str(Path(temp) / 'canonical')])
            self.assertEqual(code, 1)
            self.assertFalse(payload['persisted'])
            self.assertIn('authorization', payload['error'].lower())
            self.assertFalse((Path(temp) / 'canonical').exists())


class PreflightContract(unittest.TestCase):
    def test_capability_report_shape(self):
        code, payload = run_cli(['scripts.preflight', '--text', 'Resume'])
        self.assertIn(code, (0, 1))
        self.assertEqual(set(payload), {'python', 'packages', 'poppler', 'docx_converter', 'formats', 'font', 'ready'})
        self.assertEqual(set(payload['formats']), {'pdf', 'docx'})


class ExportContract(unittest.TestCase):
    def test_preview_names_and_delivery_state(self):
        with tempfile.TemporaryDirectory() as temp:
            draft, catalog = job()
            draft_path = Path(temp) / 'draft.json'
            catalog_path = Path(temp) / 'catalog.json'
            draft_path.write_text(json.dumps(draft), encoding='utf-8')
            catalog_path.write_text(json.dumps(catalog), encoding='utf-8')
            output = Path(temp) / 'exports' / 'preview-1'
            code, payload = run_cli(['scripts.render_resume', '--draft', str(draft_path), '--catalog', str(catalog_path),
                                     '--output-dir', str(output), '--preview'])
            self.assertEqual(code, 0)
            self.assertEqual(set(payload), {'ok', 'status', 'output_dir', 'report_path', 'formats', 'delivery_ready'})
            self.assertEqual(payload['status'], 'PREVIEW')
            self.assertFalse(payload['delivery_ready'])
            produced = sorted(path.name for path in output.iterdir())
            for required in ('presentation-report.json', 'resume-preview.docx', 'resume-preview.pdf'):
                self.assertIn(required, produced)
            report = json.loads((output / 'presentation-report.json').read_text(encoding='utf-8'))
            self.assertEqual(report['status'], 'PREVIEW')
            self.assertFalse(report['delivery_ready'])
            self.assertEqual(set(report['formats']), {'pdf', 'docx'})
            self.assertEqual(report['formats']['pdf']['visual_qa']['status'], 'UNVERIFIED')
            self.assertEqual(sorted(report['files']['pngs']),
                             sorted(name for name in produced if name.startswith('page-')))


if __name__ == '__main__':
    unittest.main()
