"""Run state, invalidation rules and cache dependency contracts."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from scripts.errors import ArtifactValidationError
from scripts.run_state import STAGES, complete_stage, register_inputs, start_run, status

PYTHON = sys.executable
ROOT = Path(__file__).resolve().parents[1]
STAGE_ARTIFACTS = {
    'evidence': 'evidence-catalog.json',
    'discovery': 'discovery.md',
    'draft': 'resume-draft-r01.json',
    'quality': 'content-quality-report.json',
    'review': 'review-report.json',
    'presentation': 'exports/presentation-report.json',
    'persist': 'persistence-report.json',
}


def run_cli(args):
    result = subprocess.run([PYTHON, '-m', *args], capture_output=True, text=True, cwd=ROOT)
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError:
        payload = result.stdout
    return result.returncode, payload


def same_path(left, right):
    return os.path.normcase(str(left)) == os.path.normcase(str(right))


class RunStateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = self.root / 'source.md'
        self.source.write_text('synthetic source\n', encoding='utf-8')
        self.run = start_run(self.root / 'outputs', [self.source], 'job')
        self.artifact = self.run / 'evidence-catalog.json'

    def tearDown(self):
        self.temp.cleanup()

    def complete_through(self, stage):
        """Complete every stage up to and including the named one, in order."""
        for name in STAGES[:STAGES.index(stage) + 1]:
            path = self.run / STAGE_ARTIFACTS[name]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('{"synthetic": true}\n', encoding='utf-8')
            complete_stage(self.run, name, [path])

    def test_input_change_invalidates_evidence_and_later_stages(self):
        self.complete_through('discovery')
        self.source.write_text('changed source\n', encoding='utf-8')
        manifest = status(self.run, refresh=True)
        self.assertEqual(manifest['stages']['evidence']['state'], 'INVALIDATED')
        self.assertEqual(manifest['stages']['discovery']['state'], 'INVALIDATED')
        self.assertTrue(any(same_path(path, self.source) for path in manifest['changed_inputs']))

    def test_artifact_change_invalidates_that_stage_and_later_stages(self):
        self.complete_through('draft')
        draft = self.run / STAGE_ARTIFACTS['draft']
        draft.write_text('{"synthetic": false}\n', encoding='utf-8')
        manifest = status(self.run, refresh=True)
        self.assertEqual(manifest['stages']['draft']['state'], 'INVALIDATED')
        self.assertEqual(manifest['stages']['review']['state'], 'PENDING')

    def test_presentation_drift_keeps_the_text_review(self):
        self.complete_through('presentation')
        presentation = self.run / STAGE_ARTIFACTS['presentation']
        presentation.write_text('{"synthetic": false}\n', encoding='utf-8')
        manifest = status(self.run, refresh=True)
        self.assertEqual(manifest['stages']['review']['state'], 'COMPLETE')
        self.assertEqual(manifest['stages']['presentation']['state'], 'INVALIDATED')

    def test_newly_registered_source_invalidates_earlier_stages(self):
        self.complete_through('evidence')
        extra = self.root / 'extra.md'
        extra.write_text('another synthetic source\n', encoding='utf-8')
        manifest = register_inputs(self.run, [extra])
        self.assertEqual(manifest['stages']['evidence']['state'], 'INVALIDATED')

    def test_metrics_are_recorded_from_the_command_line(self):
        self.complete_through('evidence')
        discovery = self.run / STAGE_ARTIFACTS['discovery']
        discovery.write_text('{"synthetic": true}\n', encoding='utf-8')
        code, manifest = run_cli(['scripts.run_state', 'complete', '--run-dir', str(self.run),
                                  '--stage', 'discovery', '--artifact', str(discovery),
                                  '--source-reads', '4', '--rewrite-rounds', '2',
                                  '--token-usage', '1234'])
        self.assertEqual(code, 0)
        self.assertEqual(manifest['metrics']['source_reads'], 4)
        self.assertEqual(manifest['metrics']['rewrite_rounds'], 2)
        self.assertEqual(manifest['metrics']['token_usage'], 1234)

    def test_refresh_persists_the_invalidation(self):
        self.complete_through('evidence')
        self.source.write_text('changed source\n', encoding='utf-8')
        run_cli(['scripts.run_state', 'status', '--run-dir', str(self.run), '--refresh'])
        code, manifest = run_cli(['scripts.run_state', 'status', '--run-dir', str(self.run)])
        self.assertEqual(code, 0)
        self.assertEqual(manifest['stages']['evidence']['state'], 'INVALIDATED')

    def test_older_manifest_without_audit_collections_stays_usable(self):
        manifest_path = self.run / 'manifest.json'
        stored = json.loads(manifest_path.read_text(encoding='utf-8'))
        for key in ('cache', 'events', 'metrics'):
            stored.pop(key, None)
        manifest_path.write_text(json.dumps(stored), encoding='utf-8')
        self.complete_through('evidence')
        code, manifest = run_cli(['scripts.run_state', 'status', '--run-dir', str(self.run),
                                  '--refresh'])
        self.assertEqual(code, 0)
        self.assertEqual(manifest['stages']['evidence']['state'], 'COMPLETE')
        self.assertEqual(manifest['metrics']['source_reads'], 0)

    def test_stage_order_is_enforced(self):
        self.complete_through('evidence')
        with self.assertRaises(ArtifactValidationError):
            complete_stage(self.run, 'review', [self.artifact])

    def test_cache_of_a_reviewed_asset_requires_its_receipt(self):
        from scripts.run_state import cache_index
        assets = self.root / 'candidate' / 'refined-experiences'
        assets.mkdir(parents=True)
        asset = assets / 'example.json'
        asset.write_text('{"synthetic": true}\n', encoding='utf-8')
        receipt = asset.with_suffix('.review.json')
        receipt.write_text('{"verdict": "PENDING"}\n', encoding='utf-8')
        run = start_run(self.root / 'outputs', [asset], 'refinement')
        index = run / 'index.json'
        index.write_text('{}\n', encoding='utf-8')
        with self.assertRaises(ArtifactValidationError):
            cache_index(run, asset, index)
        register_inputs(run, [receipt])
        cache_index(run, asset, index, [receipt])


if __name__ == '__main__':
    unittest.main()
