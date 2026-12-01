"""Workspace path rules: protected source directories and legal output locations.

One owner for the repository root and for every rule about where generated work
may and may not be written. The root is read at call time so tests can point the
rules at a synthetic repository.
"""
import os
from pathlib import Path

from scripts.errors import ArtifactValidationError

ROOT = Path(__file__).resolve().parents[1]


def candidate_root():
    """Directory holding raw candidate sources and derived reusable assets."""
    return ROOT / 'workspace/candidate'


def jd_input_root():
    """Directory holding read-only job descriptions."""
    return ROOT / 'workspace/jobs/input'


def canonical_asset_root():
    """Directory holding the reviewed reusable assets and their receipts."""
    return candidate_root() / 'refined-experiences'


def protected_roots():
    """Directories that generated working artifacts may never enter."""
    return (candidate_root(), jd_input_root())


def canonical_path(path):
    """One spelling for a location: absolute, link-free and case-normalized.

    Windows reports the same directory as `C:\\Users\\RUNNER~1\\...` and
    `C:\\Users\\runneradmin\\...` depending on how the caller named it. Comparing
    the raw strings therefore treats one file as two.
    """
    return os.path.normcase(str(Path(path).resolve()))


def same_path(left, right):
    """Whether two spellings denote the same location."""
    return canonical_path(left) == canonical_path(right)


def is_within(path, directory):
    """Whether a location lies inside a directory, whatever spelling each uses."""
    return Path(canonical_path(path)).is_relative_to(Path(canonical_path(directory)))


def ensure_output_path(path):
    """Generated working artifacts must not enter canonical source directories."""
    resolved = Path(path).resolve()
    for directory in protected_roots():
        if is_within(resolved, directory):
            raise ArtifactValidationError('Working output cannot be written under candidate or JD inputs')
    return resolved
