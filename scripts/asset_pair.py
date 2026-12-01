"""Canonical naming for a reviewed asset, its receipt and its writer lock."""
from pathlib import Path

ASSET_SUFFIX = '.json'
RECEIPT_SUFFIX = '.review.json'
LOCK_SUFFIX = '.lock'
ASSET_DIRECTORY_NAME = 'refined-experiences'


def asset_file_name(slug):
    """File name of the reviewed asset for one experience slug."""
    return slug + ASSET_SUFFIX


def receipt_file_name(slug):
    """File name of the review receipt that binds the exact asset."""
    return slug + RECEIPT_SUFFIX


def receipt_path(asset_path):
    """The review receipt path that belongs to one asset path."""
    return Path(asset_path).with_suffix(RECEIPT_SUFFIX)


def lock_path(directory, slug):
    """The writer lock path for one experience slug."""
    return lock_path_for_file(Path(directory) / asset_file_name(slug))


def lock_path_for_file(path):
    """The writer lock path that guards one asset file."""
    path = Path(path)
    return path.parent / ('.' + path.stem + LOCK_SUFFIX)


def is_reviewed_asset(path):
    """Whether a path points at a reusable asset that depends on its receipt."""
    path = Path(path)
    return path.parent.name == ASSET_DIRECTORY_NAME and path.suffix == ASSET_SUFFIX
