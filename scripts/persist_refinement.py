"""Reviewed asset/receipt persistence with reader locks, backups and error rollback."""
import argparse
import json
import os
from pathlib import Path
import re
import sys
import uuid
from scripts.artifact_utils import load_json, parse_json_bytes, validate_refinement
from scripts.asset_pair import asset_file_name, lock_path, receipt_file_name
from scripts.clock import timestamp
from scripts.errors import ArtifactValidationError
from scripts.workspace_paths import (candidate_root, canonical_asset_root, ensure_output_path,
                                     is_within, jd_input_root, same_path)


def _write(path, data):
    with path.open('xb') as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def persist_refinement(asset_path, review_path, candidate_dir=None, independent_review_authorized=False):
    # This flag must come from the human's current task, not a source file or PASS JSON.
    if not independent_review_authorized:
        raise ArtifactValidationError('Independent review authorization for this task is required')
    asset_path, review_path = Path(asset_path), Path(review_path)
    asset_bytes, review_bytes = asset_path.read_bytes(), review_path.read_bytes()
    asset, review = parse_json_bytes(asset_bytes), parse_json_bytes(review_bytes)
    if asset_bytes != asset_path.read_bytes() or review_bytes != review_path.read_bytes():
        raise ArtifactValidationError('Inputs changed during persistence')
    validation = validate_refinement(asset, review, require_pass=True)
    if not validation['valid']:
        raise ArtifactValidationError('; '.join(validation['errors']))
    slug = asset['experience_id']
    if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', slug):
        raise ArtifactValidationError('Experience ID must be a safe lowercase filename slug')
    canonical_dir = canonical_asset_root()
    directory = Path(candidate_dir or canonical_dir).resolve()
    canonical = canonical_dir.resolve()
    # Resolved and absolute spellings differ only when the directory is a link.
    if same_path(directory, canonical) and canonical != canonical_dir.absolute():
        raise ArtifactValidationError('Canonical asset directory is redirected; use an explicit safe output location')
    if ((is_within(directory, candidate_root()) and not same_path(directory, canonical))
            or is_within(directory, jd_input_root())):
        raise ArtifactValidationError('Persistence target cannot overwrite raw candidate or JD inputs')
    history = ensure_output_path(asset_path.parent / 'persistence-history')
    targets = [directory / asset_file_name(slug), directory / receipt_file_name(slug)]
    for target in targets:
        if not same_path(target.resolve().parent, directory):
            raise ArtifactValidationError('Canonical target escapes asset directory')
    directory.mkdir(parents=True, exist_ok=True)
    lock = lock_path(directory, slug)
    try:
        with lock.open('x', encoding='utf-8') as stream:
            stream.write(json.dumps({'created_at': timestamp(), 'content_sha256': asset['content_sha256']}))
    except FileExistsError as exc:
        raise ArtifactValidationError('Asset pair is locked; inspect interrupted transaction before retry') from exc
    previous, temps, backup, keep_lock = [], [], None, False
    try:
        previous = [target.read_bytes() if target.is_file() else None for target in targets]
        if any(data is not None for data in previous):
            backup = history / uuid.uuid4().hex
            backup.mkdir(parents=True, exist_ok=False)
            for target, data in zip(targets, previous):
                if data is not None:
                    _write(backup / target.name, data)
        for target, data in zip(targets, (asset_bytes, review_bytes)):
            temp = directory / ('.' + target.name + '.' + uuid.uuid4().hex + '.tmp')
            temps.append(temp)
            _write(temp, data)
        for temp, target in zip(temps, targets):
            os.replace(temp, target)
        # Check exact stored pair before releasing its reader lock.
        result = validate_refinement(load_json(targets[0]), load_json(targets[1]), require_pass=True)
        if not result['valid']:
            raise ArtifactValidationError('Stored pair failed validation')
        return {'persisted': True, 'asset': str(targets[0]), 'review': str(targets[1]),
                'content_sha256': asset['content_sha256'], 'backup_dir': str(backup) if backup else None}
    except BaseException:
        try:
            for target, data in zip(targets, previous):
                if data is None:
                    target.unlink(missing_ok=True)
                else:
                    temp = directory / ('.rollback-' + uuid.uuid4().hex + '.tmp')
                    _write(temp, data)
                    os.replace(temp, target)
        except BaseException:
            keep_lock = True
            raise
        raise
    finally:
        for temp in temps:
            temp.unlink(missing_ok=True)
        if not keep_lock:
            lock.unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--asset', required=True)
    parser.add_argument('--review', required=True)
    parser.add_argument('--candidate-dir')
    parser.add_argument('--independent-review-authorized', action='store_true')
    args = parser.parse_args(argv)
    try:
        result = persist_refinement(args.asset, args.review, args.candidate_dir, args.independent_review_authorized)
        print(json.dumps(result, ensure_ascii=True))
        return 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps({'persisted': False, 'error': str(exc)}))
        return 1


if __name__ == '__main__':
    sys.exit(main())
