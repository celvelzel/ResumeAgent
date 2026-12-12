"""Machine-checked architecture rules for the scripts package.

Every rule is a pure function over a mapping of module name to source text.
That keeps the rule itself testable: a synthetic sample that must be rejected
and a positive sample that must be accepted, both without touching the tree.
"""
from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Dependency direction. A module may import its own layer or a lower one.
LAYERS = (
    ('foundation', ('errors', 'clock', 'workspace_paths', 'asset_pair', 'document_model')),
    ('domain', ('schema_registry', 'artifact_utils', 'templates')),
    ('service', ('preflight', 'content_quality', 'persist_refinement', 'run_state')),
    ('entry', ('render_resume', 'validate_artifacts', 'presentation')),
)

# Modules allowed to touch the filesystem. Domain and contract modules stay read-only.
WRITER_MODULES = frozenset({
    'scripts.content_quality', 'scripts.persist_refinement', 'scripts.render_resume',
    'scripts.run_state', 'scripts.presentation.docx_convert',
    'scripts.presentation.docx_format', 'scripts.presentation.docx_render',
    'scripts.presentation.page_images', 'scripts.presentation.pdf_format',
})

# Symbols that keep exactly one definition, in the named module.
SINGLE_DEFINITION_SYMBOLS = {
    'ArtifactValidationError': 'scripts.errors',
    'evidence_ids': 'scripts.document_model',
    'claim_ids': 'scripts.document_model',
    'document_references': 'scripts.document_model',
    'document_entries': 'scripts.document_model',
    'canonical_hash': 'scripts.artifact_utils',
    'load_json': 'scripts.artifact_utils',
    'parse_json_bytes': 'scripts.artifact_utils',
    'load_reviewed_asset': 'scripts.artifact_utils',
    'validate_job': 'scripts.artifact_utils',
    'validate_refinement': 'scripts.artifact_utils',
    'ensure_output_path': 'scripts.workspace_paths',
    'canonical_path': 'scripts.workspace_paths',
    'same_path': 'scripts.workspace_paths',
    'is_within': 'scripts.workspace_paths',
    'load_schema': 'scripts.schema_registry',
    'check_schema': 'scripts.schema_registry',
    'timestamp': 'scripts.clock',
    'load_template': 'scripts.templates',
    'section_kinds': 'scripts.templates',
    'asset_file_name': 'scripts.asset_pair',
    'receipt_file_name': 'scripts.asset_pair',
    'lock_path': 'scripts.asset_pair',
}

WRITE_MODES = ('w', 'wb', 'x', 'xb', 'a', 'ab', 'w+', 'x+', 'a+')
WRITE_METHODS = frozenset({'write_text', 'write_bytes', 'mkdir', 'rename', 'unlink',
                            'rmdir', 'touch', 'save', 'write'})
WRITE_FUNCTIONS = frozenset({'makedirs', 'rmdir', 'remove', 'unlink', 'rename', 'replace',
                              'rmtree', 'copy', 'copy2', 'copyfile', 'copytree', 'move'})


def module_name(path, root=ROOT):
    """Package path of one Python file, for example scripts.presentation.pdf_format."""
    relative = Path(path).resolve().relative_to(Path(root).resolve())
    parts = list(relative.with_suffix('').parts)
    if parts[-1] == '__init__':
        parts.pop()
    return '.'.join(parts)


def read_modules(root=ROOT):
    """Every production module of the scripts package, as name to source text."""
    modules = {}
    for path in sorted((Path(root) / 'scripts').rglob('*.py')):
        modules[module_name(path, root)] = path.read_text(encoding='utf-8')
    return modules


def imported_modules(source):
    """The scripts modules one source file imports."""
    tree = ast.parse(source)
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith('scripts'):
            found.add(node.module)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith('scripts'):
                    found.add(alias.name)
    return found


def find_cycles(modules):
    """Import cycles between production modules, each reported once."""
    edges = {}
    for name, source in modules.items():
        targets = set()
        for target in imported_modules(source):
            if target in modules and target != name:
                targets.add(target)
        edges[name] = targets
    cycles, stack, done = [], [], set()

    def walk(node):
        if node in stack:
            cycles.append(stack[stack.index(node):] + [node])
            return
        if node in done:
            return
        stack.append(node)
        for target in sorted(edges.get(node, ())):
            walk(target)
        stack.pop()
        done.add(node)

    for name in sorted(edges):
        walk(name)
    return cycles


def layer_of(name):
    """The layer one module belongs to, or None when it is unclassified."""
    short = name[len('scripts.'):] if name.startswith('scripts.') else name
    for index, (layer, members) in enumerate(LAYERS):
        if short in members or short.split('.')[0] in members:
            return index
    return None


def find_layer_violations(modules):
    """Imports that point from a lower layer to a higher one."""
    violations = []
    for name, source in sorted(modules.items()):
        source_layer = layer_of(name)
        if source_layer is None:
            continue
        for target in sorted(imported_modules(source)):
            target_layer = layer_of(target)
            if target_layer is not None and target_layer > source_layer:
                violations.append(f'{name} imports {target}')
    return violations


def defined_symbols(source):
    """Top-level function and class names defined by one source file."""
    tree = ast.parse(source)
    names = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
    return names


def find_duplicate_definitions(modules, symbols=None):
    """Symbols that exist in more than one module, or in the wrong module."""
    symbols = SINGLE_DEFINITION_SYMBOLS if symbols is None else symbols
    problems = []
    for symbol, owner in symbols.items():
        homes = sorted(name for name, source in modules.items()
                       if symbol in defined_symbols(source))
        if len(homes) > 1:
            problems.append(f'{symbol} defined in {", ".join(homes)}')
        elif homes and homes[0] != owner:
            problems.append(f'{symbol} defined in {homes[0]}, expected {owner}')
    return problems


def find_forwarding_imports(modules, symbols=None):
    """A symbol owned by one module must be imported from that module, not a relay."""
    symbols = SINGLE_DEFINITION_SYMBOLS if symbols is None else symbols
    owners = {symbol: owner for symbol, owner in symbols.items()}
    problems = []
    for name, source in sorted(modules.items()):
        for node in ast.walk(ast.parse(source)):
            if not (isinstance(node, ast.ImportFrom) and node.module
                    and node.module.startswith('scripts')):
                continue
            for alias in node.names:
                owner = owners.get(alias.name)
                if owner and node.module != owner:
                    problems.append(f'{name} imports {alias.name} from {node.module}, not {owner}')
    return problems


def _write_mode_is_write(node):
    """Whether an open() call writes; an unknown mode counts as a write."""
    mode = node.args[0] if node.args else None
    if isinstance(mode, ast.Constant) and isinstance(mode.value, str):
        return mode.value in WRITE_MODES
    return True


def _is_write_call(node):
    """Whether one call performs a filesystem write."""
    if not isinstance(node, ast.Call):
        return False
    function = node.func
    if isinstance(function, ast.Attribute):
        if function.attr in WRITE_METHODS:
            return True
        if function.attr == 'open':
            return _write_mode_is_write(node)
        if isinstance(function.value, ast.Name) and function.value.id in ('os', 'shutil'):
            return function.attr in WRITE_FUNCTIONS
    elif isinstance(function, ast.Name):
        if function.id == 'open':
            return _write_mode_is_write(node)
        return function.id in WRITE_FUNCTIONS
    return False


def find_rogue_writers(modules, writers=WRITER_MODULES):
    """Modules that write to the filesystem without owning that write."""
    problems = []
    for name, source in sorted(modules.items()):
        if name in writers:
            continue
        for node in ast.walk(ast.parse(source)):
            if _is_write_call(node):
                problems.append(f'{name} performs a filesystem write')
                break
    return problems


def has_entrypoint_guard(source):
    """Whether a module runs main() when executed as a script."""
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.If):
            test = node.test
            if (isinstance(test, ast.Compare) and isinstance(test.left, ast.Name)
                    and test.left.id == '__name__'
                    and any(isinstance(c, ast.Constant) and c.value == '__main__'
                            for c in test.comparators)):
                return True
    return False


def find_missing_entrypoints(modules):
    """Modules that define main() but cannot be executed as a command."""
    problems = []
    for name, source in sorted(modules.items()):
        if 'main' in defined_symbols(source) and not has_entrypoint_guard(source):
            problems.append(f'{name} defines main() without a __main__ guard')
    return problems
