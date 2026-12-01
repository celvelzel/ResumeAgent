"""Template vocabulary and font registration boundaries."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

from scripts.errors import ArtifactValidationError
from scripts.preflight import discover_font, register_font
from scripts.schema_registry import load_schema
from scripts.templates import (builtin_labels, builtin_template_ids, builtin_template_path,
                               load_template, section_kinds)
from scripts.workspace_paths import ROOT

PYTHON = sys.executable


class TemplateVocabularyTests(unittest.TestCase):
    def test_section_kinds_come_from_the_draft_schema(self):
        schema = load_schema('resume-draft')
        node = schema
        for key in ('properties', 'document', 'properties', 'sections',
                    'items', 'properties', 'kind'):
            node = node[key]
        self.assertEqual(section_kinds(), tuple(node['enum']))

    def test_builtin_ids_come_from_the_templates_directory(self):
        stems = tuple(sorted(path.stem for path in (ROOT / 'templates').glob('*.json')))
        self.assertEqual(builtin_template_ids(), stems)
        self.assertTrue(stems)

    def test_labels_have_one_source(self):
        for template_id in builtin_template_ids():
            settings = load_template(template_id)
            on_disk = json.loads(builtin_template_path(template_id).read_text(encoding='utf-8'))
            self.assertEqual(settings['labels'], on_disk['labels'])
            self.assertEqual(settings['labels'], builtin_labels(settings['language']))
            self.assertEqual(set(settings['labels']), set(section_kinds()))

    def test_foreign_labels_are_rejected(self):
        settings = dict(load_template('en-classic'))
        settings['labels'] = dict(settings['labels'])
        settings['labels']['projects'] = 'Selected Work'
        with self.assertRaisesRegex(ArtifactValidationError, 'controlled language vocabulary'):
            load_template(settings)

    def test_missing_and_invalid_settings_are_rejected(self):
        settings = dict(load_template('en-classic'))
        settings['body_pt'] = 40
        with self.assertRaises(ArtifactValidationError):
            load_template(settings)
        with self.assertRaises(ArtifactValidationError):
            load_template('no-such-template')
        broken = dict(load_template('en-classic'))
        del broken['labels']
        with self.assertRaises(ArtifactValidationError):
            load_template(broken)

    def test_builtin_id_must_match_the_file_name(self):
        import tempfile
        from unittest.mock import patch
        from scripts import templates
        settings = dict(load_template('en-classic'))
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp) / 'templates'
            directory.mkdir()
            (directory / 'renamed-template.json').write_text(json.dumps(settings), encoding='utf-8')
            with patch.object(templates, 'ROOT', Path(temp)):
                templates.builtin_template_ids.cache_clear()
                with self.assertRaisesRegex(ArtifactValidationError, 'file name'):
                    templates.load_template('renamed-template')
            templates.builtin_template_ids.cache_clear()


class FontRegistrationTests(unittest.TestCase):
    def test_discovery_does_not_touch_global_state(self):
        probe = ("import json;from scripts.preflight import discover_font;"
                 "from reportlab.pdfbase import pdfmetrics;"
                 "f=discover_font('Resume');"
                 "print(json.dumps({'pdf_name':f['pdf_name'],"
                 "'registered':f['pdf_name'] in pdfmetrics.getRegisteredFontNames()}))")
        result = subprocess.run([PYTHON, '-c', probe], capture_output=True, text=True,
                                cwd=str(ROOT))
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertTrue(payload['pdf_name'].startswith('ResumeFont_'))
        self.assertFalse(payload['registered'])

    def test_register_font_is_explicit_and_idempotent(self):
        font = discover_font('Resume')
        self.assertEqual(font['status'], 'AVAILABLE')
        name = register_font(font)
        self.assertEqual(name, font['pdf_name'])
        from reportlab.pdfbase import pdfmetrics
        self.assertIn(name, pdfmetrics.getRegisteredFontNames())
        self.assertEqual(register_font(font), name)


if __name__ == '__main__':
    unittest.main()
