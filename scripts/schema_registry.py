"""Single entry point for the local JSON Schema contract."""
from functools import lru_cache
import json
from pathlib import Path

import jsonschema

ROOT = Path(__file__).resolve().parents[1]


class SchemaValidationError(ValueError):
    """Instance does not satisfy the named JSON Schema."""

    def __init__(self, violations):
        self.violations = list(violations)
        super().__init__('; '.join(self.violations))


@lru_cache(maxsize=None)
def load_schema(name):
    """Read one named schema from the local contract directory."""
    return json.loads((ROOT / 'schemas' / (name + '.schema.json')).read_text(encoding='utf-8'))


@lru_cache(maxsize=None)
def validator(name):
    """Draft 2020-12 validator with format checking for one named schema."""
    return jsonschema.Draft202012Validator(load_schema(name), format_checker=jsonschema.FormatChecker())


def check_schema(value, name):
    """Validate a value, raising SchemaValidationError with every violation."""
    violations = [f'{name}:{"/".join(map(str, error.path))}: {error.message}'
                   for error in validator(name).iter_errors(value)]
    if violations:
        raise SchemaValidationError(violations)
