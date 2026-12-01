"""Architecture rules hold on the real tree and reject known bad shapes."""
import unittest

from architecture_rules import (find_cycles, find_duplicate_definitions, find_forwarding_imports,
                                find_layer_violations, find_missing_entrypoints, find_rogue_writers,
                                read_modules)


class RealTreeTests(unittest.TestCase):
    """The shipped scripts package satisfies every rule."""

    def setUp(self):
        self.modules = read_modules()

    def test_no_import_cycles(self):
        self.assertEqual(find_cycles(self.modules), [])

    def test_dependencies_point_downwards(self):
        self.assertEqual(find_layer_violations(self.modules), [])

    def test_each_symbol_has_one_definition(self):
        self.assertEqual(find_duplicate_definitions(self.modules), [])

    def test_only_writer_modules_touch_the_filesystem(self):
        self.assertEqual(find_rogue_writers(self.modules), [])

    def test_command_modules_are_executable(self):
        self.assertEqual(find_missing_entrypoints(self.modules), [])

    def test_no_module_relays_another_modules_symbol(self):
        self.assertEqual(find_forwarding_imports(self.modules), [])


class RuleBehaviourTests(unittest.TestCase):
    """Each rule rejects the shape it exists to prevent."""

    def test_cycle_is_reported(self):
        modules = {'scripts.a': 'from scripts.b import x\n', 'scripts.b': 'from scripts.a import y\n'}
        cycles = find_cycles(modules)
        self.assertTrue(cycles)
        self.assertEqual(len(cycles[0]), 3)

    def test_lower_layer_may_not_import_upper_layer(self):
        modules = {'scripts.templates': 'from scripts.render_resume import render_resume\n'}
        self.assertEqual(find_layer_violations(modules),
                         ['scripts.templates imports scripts.render_resume'])

    def test_lower_layer_may_import_its_own_layer(self):
        modules = {'scripts.templates': 'from scripts.artifact_utils import load_json\n'}
        self.assertEqual(find_layer_violations(modules), [])

    def test_second_definition_is_reported(self):
        modules = {'scripts.document_model': 'def evidence_ids():\n    return []\n',
                   'scripts.artifact_utils': 'def evidence_ids():\n    return []\n'}
        problems = find_duplicate_definitions(modules)
        self.assertEqual(len(problems), 1)
        self.assertIn('scripts.artifact_utils', problems[0])

    def test_definition_in_the_wrong_module_is_reported(self):
        modules = {'scripts.artifact_utils': 'def section_kinds():\n    return ()\n'}
        problems = find_duplicate_definitions(modules)
        self.assertEqual(problems, ['section_kinds defined in scripts.artifact_utils, '
                                    'expected scripts.templates'])

    def test_write_outside_a_writer_module_is_reported(self):
        modules = {'scripts.document_model': "path.write_text('x')\n"}
        self.assertEqual(find_rogue_writers(modules),
                         ['scripts.document_model performs a filesystem write'])

    def test_reading_a_file_is_not_a_write(self):
        modules = {'scripts.document_model': "path.read_text(encoding='utf-8')\n"}
        self.assertEqual(find_rogue_writers(modules), [])

    def test_main_without_a_guard_is_reported(self):
        modules = {'scripts.thing': 'def main():\n    return 0\n'}
        self.assertEqual(find_missing_entrypoints(modules),
                         ['scripts.thing defines main() without a __main__ guard'])

    def test_main_with_a_guard_is_accepted(self):
        modules = {'scripts.thing': 'def main():\n    return 0\n\n\nif __name__ == "__main__":\n'
                                   '    raise SystemExit(main())\n'}
        self.assertEqual(find_missing_entrypoints(modules), [])

    def test_relayed_import_is_reported(self):
        modules = {'scripts.render_resume': 'from scripts.artifact_utils import ensure_output_path\n'}
        self.assertEqual(find_forwarding_imports(modules),
                         ['scripts.render_resume imports ensure_output_path from scripts.artifact_utils, '
                          'not scripts.workspace_paths'])

    def test_import_from_the_owner_is_accepted(self):
        modules = {'scripts.render_resume': 'from scripts.workspace_paths import ensure_output_path\n'}
        self.assertEqual(find_forwarding_imports(modules), [])


if __name__ == '__main__':
    unittest.main()
