"""Older artifacts and older manifests still read, and new writes keep their meaning."""
import json
from pathlib import Path
import tempfile
import unittest

from scripts.artifact_utils import (canonical_hash, load_reviewed_asset, validate_job,
                                    validate_refinement)
from scripts.errors import ArtifactValidationError
from scripts.render_resume import render_resume
from scripts.run_state import STAGES, complete_stage, start_run, status
from scripts.workspace_paths import canonical_path
from synthetic_data import job, refinement, review, seal


def legacy_draft():
    """A v1 draft that maps claims through the legacy evidence map."""
    draft = seal({'draft_id': 'D-1', 'claims': [{'text': 'Example', 'evidence_ids': ['E-1']}]})
    row = {'requirement_id': 'R-1', 'status': 'DIRECT'}
    row['evidence'] = [{'id': 'E-1', 'location': 'synthetic:1', 'quote': 'Example'}]
    return draft, {'mappings': [row]}


class LegacyArtifactTests(unittest.TestCase):
    """v1 drafts, v1 receipts and legacy pairs keep working without migration."""

    def test_v1_draft_still_validates(self):
        draft, mapping = legacy_draft()
        result = validate_job(draft, None, mapping, review(draft), True)
        self.assertTrue(result['valid'])
        self.assertTrue(result['can_finalize'])

    def test_v1_draft_cannot_use_the_v2_renderer(self):
        draft, _ = legacy_draft()
        with self.assertRaisesRegex(ArtifactValidationError, 'Upgrade required'):
            render_resume(draft, {'schema_version': 1, 'evidence': []}, Path('unused'))

    def test_v1_receipt_does_not_bind_a_v2_draft(self):
        draft, catalog = job()
        legacy_receipt = {'draft_id': draft['draft_id'],
                          'draft_content_sha256': draft['content_sha256'],
                          'verdict': 'PASS', 'findings': []}
        result = validate_job(draft, catalog, review=legacy_receipt)
        self.assertFalse(result['valid'])
        self.assertFalse(result['can_finalize'])

    def test_reviewed_pair_without_a_version_still_loads(self):
        asset = refinement()
        receipt = {'experience_id': asset['experience_id'],
                   'experience_content_sha256': asset['content_sha256'],
                   'mode': 'EXPERIENCE_REFINEMENT', 'jd_coverage': 'N/A',
                   'verdict': 'PASS', 'findings': [], 'reviewed_at': '2026-10-02T00:00:00Z'}
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp) / 'refined-experiences'
            directory.mkdir()
            asset_path = directory / 'example.json'
            asset_path.write_text(json.dumps(asset), encoding='utf-8')
            asset_path.with_suffix('.review.json').write_text(json.dumps(receipt), encoding='utf-8')
            loaded = load_reviewed_asset(asset_path)
            self.assertEqual(loaded['content_sha256'], asset['content_sha256'])


class LegacyManifestTests(unittest.TestCase):
    """A manifest written before the audit collections still loads and still updates."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.run = self.root / 'runs' / 'legacy-run'
        self.run.mkdir(parents=True)
        self.legacy = {'schema_version': 1, 'run_id': 'legacy-run',
                        'created_at': '2026-09-23T00:00:00+00:00',
                        'stages': {stage: {'state': 'PENDING'} for stage in STAGES}}
        (self.run / 'manifest.json').write_text(json.dumps(self.legacy), encoding='utf-8')

    def tearDown(self):
        self.temp.cleanup()

    def test_legacy_manifest_is_normalized_not_rejected(self):
        report = status(self.run)
        self.assertEqual(report['inputs'], {})
        self.assertEqual(report['cache'], {})
        self.assertEqual(report['events'], [])
        self.assertEqual(report['metrics']['source_reads'], 0)
        for stage in STAGES:
            self.assertEqual(report['stages'][stage]['artifacts'], {})

    def test_legacy_manifest_can_be_updated_and_re_read(self):
        artifact = self.run / 'evidence-catalog.json'
        artifact.write_text('{"synthetic": true}\n', encoding='utf-8')
        complete_stage(self.run, 'evidence', [artifact])
        stored = json.loads((self.run / 'manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(stored['stages']['evidence']['state'], 'COMPLETE')
        self.assertIn('evidence-catalog.json', stored['stages']['evidence']['artifacts'])
        again = status(self.run)
        self.assertEqual(again['stages']['evidence']['state'], 'COMPLETE')


class RoundTripTests(unittest.TestCase):
    """What the current writer produces is read back with the same meaning."""

    def test_manifest_round_trip_preserves_recorded_data(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / 'source.md'
            source.write_text('synthetic source\n', encoding='utf-8')
            run = start_run(root / 'outputs', [source], 'job')
            artifact = run / 'evidence-catalog.json'
            artifact.write_text('{"synthetic": true}\n', encoding='utf-8')
            complete_stage(run, 'evidence', [artifact], elapsed_seconds=1.5,
                           source_reads=3, rewrite_rounds=2, token_usage=120)
            stored = json.loads((run / 'manifest.json').read_text(encoding='utf-8'))
            self.assertEqual(stored['metrics']['source_reads'], 3)
            self.assertEqual(stored['metrics']['rewrite_rounds'], 2)
            self.assertEqual(stored['metrics']['token_usage'], 120)
            self.assertEqual(stored['stages']['evidence']['state'], 'COMPLETE')
            recorded = {canonical_path(name) for name in stored['inputs']}
            self.assertIn(canonical_path(source), recorded)

    def test_hash_binding_survives_a_save_and_reload(self):
        asset = refinement()
        result = validate_refinement(asset, review(asset, refinement=True), require_pass=True)
        self.assertTrue(result['can_finalize'])
        self.assertEqual(asset['content_sha256'], canonical_hash(asset))


if __name__ == '__main__':
    unittest.main()
