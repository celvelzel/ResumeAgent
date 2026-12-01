"""Workspace path rules, reviewed-pair naming and persistence transaction contracts."""
import ast
import ctypes
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts.asset_pair import (asset_file_name, is_reviewed_asset, lock_path, lock_path_for_file,
                                 receipt_file_name, receipt_path)
from scripts.errors import ArtifactValidationError
from scripts.persist_refinement import persist_refinement
from scripts.workspace_paths import (candidate_root, canonical_asset_root, ensure_output_path,
                                     is_within, jd_input_root, protected_roots, same_path)
from synthetic_data import make_directory_link, refinement, review


class PathRuleTests(unittest.TestCase):
    def test_protected_roots_cover_candidate_and_jd_inputs(self):
        self.assertEqual(set(protected_roots()), {candidate_root(), jd_input_root()})
        self.assertEqual(canonical_asset_root(), candidate_root() / 'refined-experiences')

    def test_working_output_cannot_enter_protected_directories(self):
        for path in (candidate_root() / 'resumes/x.json', jd_input_root() / 'job.md'):
            with self.assertRaises(ArtifactValidationError):
                ensure_output_path(path)

    def test_working_output_is_allowed_elsewhere(self):
        with tempfile.TemporaryDirectory() as temp:
            self.assertEqual(ensure_output_path(temp), Path(temp).resolve())


class PathIdentityTests(unittest.TestCase):
    """One location has one identity, however the caller spelled it."""

    def short_name(self, path):
        """The 8.3 name Windows may use for a directory, or the path itself."""
        if os.name != 'nt':
            return str(path)
        buffer = ctypes.create_unicode_buffer(1024)
        length = ctypes.windll.kernel32.GetShortPathNameW(str(path), buffer, len(buffer))
        return buffer.value if length else str(path)

    def test_a_relative_segment_does_not_change_the_identity(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.assertTrue(same_path(root / 'missing' / '..' / 'file.md', root / 'file.md'))
            self.assertFalse(same_path(root / 'file.md', root / 'other.md'))

    def test_an_eight_dot_three_name_is_the_same_location(self):
        """Windows reports one directory under two names; both must resolve alike."""
        with tempfile.TemporaryDirectory() as temp:
            long_dir = Path(temp) / 'a-directory-name-long-enough-to-be-shortened'
            long_dir.mkdir()
            target = long_dir / 'file.md'
            target.write_text('synthetic\n', encoding='utf-8')
            short = self.short_name(long_dir)
            if short.lower() == str(long_dir).lower():
                self.skipTest('the volume does not produce 8.3 short names')
            self.assertTrue(same_path(Path(short) / 'file.md', target))

    def test_a_link_alias_resolves_to_the_same_location(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / 'target'
            target.mkdir()
            (target / 'file.md').write_text('synthetic\n', encoding='utf-8')
            alias = root / 'alias'
            make_directory_link(alias, target)
            self.assertTrue(same_path(alias / 'file.md', target / 'file.md'))
            self.assertTrue(is_within(alias / 'file.md', target))
            self.assertFalse(is_within(alias / 'file.md', root / 'elsewhere'))


class PairNamingTests(unittest.TestCase):
    def test_one_naming_convention_for_asset_receipt_and_lock(self):
        self.assertEqual(asset_file_name('login-easy'), 'login-easy.json')
        self.assertEqual(receipt_file_name('login-easy'), 'login-easy.review.json')
        self.assertEqual(receipt_path(Path('dir/login-easy.json')), Path('dir/login-easy.review.json'))
        self.assertEqual(lock_path(Path('dir'), 'login-easy'), Path('dir/.login-easy.lock'))
        self.assertEqual(lock_path_for_file(Path('dir/login-easy.json')), Path('dir/.login-easy.lock'))

    def test_reviewed_asset_detection(self):
        self.assertTrue(is_reviewed_asset(Path('workspace/candidate/refined-experiences/login-easy.json')))
        self.assertFalse(is_reviewed_asset(Path('workspace/candidate/experience-library.md')))
        self.assertFalse(is_reviewed_asset(Path('workspace/outputs/refinements/login-easy.json')))


class PersistenceTransactionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.asset = refinement()
        self.receipt = review(self.asset, refinement=True)
        self.work = self.root / 'work'
        self.work.mkdir()
        self.asset_path = self.work / 'example.json'
        self.receipt_path = self.work / 'example.review.json'
        self.asset_path.write_text(json.dumps(self.asset), encoding='utf-8')
        self.receipt_path.write_text(json.dumps(self.receipt), encoding='utf-8')
        self.target = self.root / 'canonical'

    def tearDown(self):
        self.temp.cleanup()

    def test_published_pair_uses_the_shared_names(self):
        result = persist_refinement(self.asset_path, self.receipt_path, self.target, True)
        self.assertTrue(result['persisted'])
        self.assertEqual(sorted(path.name for path in self.target.iterdir()),
                         sorted([asset_file_name('example'), receipt_file_name('example')]))

    def test_written_bytes_are_the_validated_bytes(self):
        persist_refinement(self.asset_path, self.receipt_path, self.target, True)
        self.assertEqual((self.target / asset_file_name('example')).read_bytes(),
                         self.asset_path.read_bytes())
        self.assertEqual((self.target / receipt_file_name('example')).read_bytes(),
                         self.receipt_path.read_bytes())

    def test_concurrent_change_is_refused_before_writing(self):
        real_read = Path.read_bytes
        seen = {'count': 0}

        def flaky_read(path):
            data = real_read(path)
            if Path(path) == self.asset_path:
                seen['count'] += 1
                if seen['count'] > 1:
                    return data + b' '
            return data

        with patch.object(Path, 'read_bytes', flaky_read):
            with self.assertRaises(ArtifactValidationError) as caught:
                persist_refinement(self.asset_path, self.receipt_path, self.target, True)
        self.assertIn('changed during persistence', str(caught.exception))
        self.assertFalse(self.target.exists())

    def test_persistence_does_not_depend_on_run_state(self):
        tree = ast.parse((Path(__file__).resolve().parents[1] / 'scripts' / 'persist_refinement.py')
                         .read_text(encoding='utf-8'))
        imported = {node.module for node in ast.walk(tree)
                    if isinstance(node, ast.ImportFrom) and node.module}
        self.assertNotIn('scripts.run_state', imported)


if __name__ == '__main__':
    unittest.main()
