"""Shared document model and schema entry contracts."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from scripts.artifact_utils import validate_job
from scripts.content_quality import check_quality
from scripts.document_model import claim_ids, document_entries, document_references, evidence_ids
from scripts.render_resume import document_blocks
from scripts.schema_registry import SchemaValidationError, check_schema
from scripts.templates import load_template
from synthetic_data import job, resume_demo, seal


def draft_with_entries(entry_specs):
    """Build a v2 draft whose entries carry the requested reference fields."""
    claims = []

    def claim(text):
        claim_id = f'C-{len(claims) + 1}'
        claims.append({'id': claim_id, 'text': text, 'evidence_ids': ['E-1']})
        return claim_id

    name_claim_id = claim('Name')
    sections = []
    for index, spec in enumerate(entry_specs, start=1):
        entry = {'id': f'entry-{index}'}
        for field, text in spec.items():
            entry[field] = [claim(text)] if field.endswith('_claim_ids') else claim(text)
        sections.append({'id': f'section-{index}', 'kind': 'projects', 'entries': [entry]})
    return seal({'schema_version': 2, 'draft_id': 'D-1', 'claims': claims,
                 'document': {'language': 'en',
                              'header': {'name_claim_id': name_claim_id, 'contact_claim_ids': []},
                              'sections': sections}})


class ReferenceTraversalTests(unittest.TestCase):
    def test_evidence_ids_include_nested_metric_references(self):
        claim = {'id': 'C-1', 'text': 'Example', 'evidence_ids': ['E-1'],
                 'metric': {'value': 1, 'unit': 'ms', 'context': 'synthetic', 'evidence_ids': ['E-2']}}
        self.assertEqual(list(evidence_ids(claim)), ['E-1', 'E-2'])
        self.assertEqual(list(evidence_ids({'a': [{'evidence_ids': ['E-3']}]})), ['E-3'])
        self.assertEqual(list(evidence_ids({'identity_evidence_ids': ['E-9']})), [])

    def test_claim_ids_cover_every_reference_field(self):
        entry = {'id': 'E-1', 'title_claim_id': 'C-1', 'date_claim_id': 'C-2', 'context_claim_id': 'C-3',
                 'detail_claim_ids': ['C-4'], 'bullet_claim_ids': ['C-5', 'C-6']}
        self.assertEqual(list(claim_ids(entry)), ['C-1', 'C-2', 'C-3', 'C-4', 'C-5', 'C-6'])

    def test_document_references_follow_reading_order(self):
        draft, _ = resume_demo(entry_count=1, bullets_per_entry=2)
        self.assertEqual([r.role for r in document_references(draft['document'])],
                         ['name', 'subtitle', 'contact', 'contact',
                          'section', 'title', 'date', 'detail',
                          'section', 'title', 'date', 'context', 'bullet', 'bullet'])

    def test_document_entries_can_be_scoped_by_section_kind(self):
        draft, _ = resume_demo(entry_count=1, bullets_per_entry=1)
        self.assertEqual(len(list(document_entries(draft['document']))), 2)
        scoped = list(document_entries(draft['document'], kinds=('projects',)))
        self.assertEqual(len(scoped), 1)
        self.assertEqual(scoped[0][0], 'projects')


class SharedStreamTests(unittest.TestCase):
    def test_renderer_and_quality_read_the_same_stream(self):
        draft, catalog = resume_demo(entry_count=2, bullets_per_entry=2)
        blocks = document_blocks(draft, load_template('en-classic'))
        rendered = [c['id'] for b in blocks for c in b['claims']]
        stream = [r.claim_id for r in document_references(draft['document']) if r.role != 'section']
        self.assertEqual(rendered, stream)
        report = check_quality(draft, catalog)
        stream_bullets = [r.claim_id for r in document_references(draft['document']) if r.role == 'bullet']
        self.assertEqual(sorted(row['claim_id'] for row in report['bullets']), sorted(stream_bullets))

    def test_title_and_date_share_one_block_per_entry(self):
        draft = draft_with_entries([{'title_claim_id': 'Title'}, {'date_claim_id': 'Date'}])
        blocks = document_blocks(draft, load_template('en-classic'))
        title_date = [b for b in blocks if b['role'] == 'title_date']
        self.assertEqual(len(title_date), 2)
        self.assertEqual((title_date[0]['has_title'], title_date[0]['has_date']), (True, False))
        self.assertEqual((title_date[1]['has_title'], title_date[1]['has_date']), (False, True))
        self.assertEqual([c['id'] for c in title_date[0]['claims']], ['C-2'])
        self.assertEqual([c['id'] for c in title_date[1]['claims']], ['C-3'])

    def test_both_title_and_date_stay_in_one_block(self):
        draft = draft_with_entries([{'title_claim_id': 'Title', 'date_claim_id': 'Date'}])
        blocks = document_blocks(draft, load_template('en-classic'))
        title_date = [b for b in blocks if b['role'] == 'title_date']
        self.assertEqual(len(title_date), 1)
        self.assertEqual([c['id'] for c in title_date[0]['claims']], ['C-2', 'C-3'])
        self.assertTrue(title_date[0]['has_title'] and title_date[0]['has_date'])


class SchemaEntryTests(unittest.TestCase):
    def test_violations_keep_the_named_message_format(self):
        with self.assertRaises(SchemaValidationError) as caught:
            check_schema({'schema_version': 1}, 'quality-plan')
        self.assertTrue(caught.exception.violations)
        self.assertTrue(all(v.startswith('quality-plan:') for v in caught.exception.violations))

    def test_artifact_errors_use_the_same_format(self):
        broken = seal({'schema_version': 2, 'draft_id': 'D-1', 'claims': [],
                       'document': {'language': 'en',
                                    'header': {'name_claim_id': 'C-1', 'contact_claim_ids': []},
                                    'sections': []}})
        result = validate_job(broken, job()[1])
        self.assertFalse(result['valid'])
        self.assertTrue(any(error.startswith('resume-draft:') for error in result['errors']))

    def test_invalid_quality_plan_stays_a_read_error(self):
        with tempfile.TemporaryDirectory() as temp:
            draft, catalog = resume_demo(entry_count=1, bullets_per_entry=1)
            draft_path = Path(temp) / 'draft.json'
            catalog_path = Path(temp) / 'catalog.json'
            plan_path = Path(temp) / 'plan.json'
            out_path = Path(temp) / 'quality.json'
            draft_path.write_text(json.dumps(draft), encoding='utf-8')
            catalog_path.write_text(json.dumps(catalog), encoding='utf-8')
            plan_path.write_text(json.dumps({'schema_version': 1}), encoding='utf-8')
            result = subprocess.run([sys.executable, '-m', 'scripts.content_quality', '--draft', str(draft_path),
                                     '--catalog', str(catalog_path), '--plan', str(plan_path), '--out', str(out_path)],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertFalse(json.loads(result.stdout)['valid'])
            self.assertFalse(out_path.exists())


if __name__ == '__main__':
    unittest.main()
