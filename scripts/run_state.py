"""Explicit-input runs, byte fingerprints and bounded cached indices under outputs."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys
import uuid
from scripts.asset_pair import is_reviewed_asset, receipt_path
from scripts.clock import timestamp
from scripts.errors import ArtifactValidationError
from scripts.workspace_paths import ensure_output_path
from scripts.artifact_utils import load_json

STAGES = ('evidence', 'discovery', 'draft', 'quality', 'review', 'presentation', 'persist')

# One table owns the invalidation rule. The command help and the runtime
# reference both describe it, and tests/validate.py checks the reference
# against this table.
INVALIDATION_TABLE = (
    {'change': 'A registered input file changed',
     'stages': 'evidence and every later stage',
     'rule': 'A changed or newly registered input invalidates evidence and every later stage.'},
    {'change': 'A newly registered source was added',
     'stages': 'evidence and every later stage',
     'rule': 'A changed or newly registered input invalidates evidence and every later stage.'},
    {'change': 'An evidence, draft, quality or review artifact changed',
     'stages': 'that stage and every later stage',
     'rule': 'A changed stage artifact invalidates that stage and every later stage.'},
    {'change': 'A presentation artifact changed',
     'stages': 'presentation and later stages only; the text review is kept, '
               'visual acceptance must be redone',
     'rule': 'Changed presentation artifacts invalidate presentation and later stages only, so '
             'the text review is kept while visual acceptance must be redone.'},
)

INVALIDATION_RULES = tuple(dict.fromkeys(row['rule'] for row in INVALIDATION_TABLE))

COMPLETION_RULE = (
    'A COMPLETE stage records its artifacts and their byte hashes. It does not mean the '
    'stage passed its own review or acceptance gate: delivery still needs the current '
    'review verdict and per-format visual acceptance.'
)


def fingerprint(path):
    path = Path(path)
    data = path.read_bytes()
    return {'sha256': hashlib.sha256(data).hexdigest(), 'bytes': len(data)}


def _inside(root, path):
    root = Path(root).resolve()
    path = Path(path).resolve()
    if not path.is_relative_to(root):
        raise ArtifactValidationError('Run artifact escapes its run directory')
    return path


@contextmanager
def _lock(root):
    lock = Path(root) / '.manifest.lock'
    try:
        with lock.open('x', encoding='utf-8') as stream:
            stream.write(timestamp())
    except FileExistsError as exc:
        raise ArtifactValidationError('Run is locked; finish or recover its interrupted writer') from exc
    try:
        yield
    finally:
        lock.unlink(missing_ok=True)


def _save(root, manifest):
    manifest['updated_at'] = timestamp()
    temp = Path(root) / ('.manifest-' + uuid.uuid4().hex + '.tmp')
    try:
        with temp.open('x', encoding='utf-8') as stream:
            json.dump(manifest, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, Path(root) / 'manifest.json')
    finally:
        temp.unlink(missing_ok=True)


def _load(root):
    root = ensure_output_path(root)
    manifest = load_json(root / 'manifest.json')
    if manifest.get('schema_version') != 1 or manifest.get('run_id') != root.name:
        raise ArtifactValidationError('Invalid run manifest identity')
    if set(manifest['stages']) != set(STAGES):
        raise ArtifactValidationError('Invalid manifest stages')
    # Older manifests may predate the audit collections; keep their recorded data.
    manifest.setdefault('inputs', {})
    manifest.setdefault('cache', {})
    manifest.setdefault('events', [])
    metrics = manifest.setdefault('metrics', {})
    for key, default in (('source_reads', 0), ('cache_hits', 0), ('rewrite_rounds', 0), ('token_usage', None)):
        metrics.setdefault(key, default)
    for stage in STAGES:
        manifest['stages'][stage].setdefault('artifacts', {})
    return manifest


def start_run(output_root, inputs, intent='job'):
    if intent not in ('job', 'refinement'):
        raise ArtifactValidationError('Unknown run intent')
    inputs = [str(Path(path).resolve()) for path in inputs]
    if not inputs or len(set(inputs)) != len(inputs):
        raise ArtifactValidationError('Supply distinct explicit input files')
    snapshots = {path: fingerprint(path) for path in inputs}
    run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ-') + uuid.uuid4().hex[:8]
    root = ensure_output_path(ensure_output_path(output_root) / 'runs' / run_id)
    root.mkdir(parents=True, exist_ok=False)
    manifest = {'schema_version': 1, 'run_id': run_id, 'intent': intent,
                'created_at': timestamp(), 'inputs': snapshots,
                'stages': {stage: {'state': 'PENDING', 'artifacts': {}} for stage in STAGES},
                'cache': {}, 'events': [],
                'metrics': {'source_reads': 0, 'cache_hits': 0, 'rewrite_rounds': 0, 'token_usage': None}}
    _save(root, manifest)
    return root


def _invalidate(manifest, stage, reason):
    for name in STAGES[STAGES.index(stage):]:
        if manifest['stages'][name]['state'] == 'COMPLETE':
            manifest['stages'][name]['state'] = 'INVALIDATED'
    manifest['events'].append({'at': timestamp(), 'event': 'INVALIDATE', 'from_stage': stage, 'reason': reason})


def _refresh(root, manifest):
    changed = []
    for path, old in manifest['inputs'].items():
        try:
            current = fingerprint(path)
        except OSError:
            current = None
        if current != old:
            changed.append(path)
    if changed:
        _invalidate(manifest, 'evidence', {'changed_inputs': changed})
    for stage in STAGES:
        item = manifest['stages'][stage]
        if item['state'] != 'COMPLETE':
            continue
        for relative, expected in item['artifacts'].items():
            try:
                current = fingerprint(_inside(root, Path(root) / relative))
            except OSError:
                current = None
            if current != expected:
                _invalidate(manifest, stage, {'changed_artifact': relative})
                break
    return changed


def status(root, refresh=False):
    with _lock(ensure_output_path(root)):
        manifest = _load(root)
        changed = _refresh(root, manifest)
        if refresh:
            _save(root, manifest)
        manifest['changed_inputs'] = changed
        return manifest


def register_inputs(root, inputs):
    """Discovery may find more relevant files; adding them invalidates prior gates."""
    root = ensure_output_path(root)
    paths = list(dict.fromkeys(str(Path(path).resolve()) for path in inputs))
    if not paths:
        raise ArtifactValidationError('Supply explicit input files to register')
    snapshots = {path: fingerprint(path) for path in paths}
    with _lock(root):
        manifest = _load(root)
        _refresh(root, manifest)
        added = [path for path in paths if path not in manifest['inputs']]
        for path in added:
            manifest['inputs'][path] = snapshots[path]
        if added:
            _invalidate(manifest, 'evidence', {'added_inputs': added})
        _save(root, manifest)
    return manifest


def complete_stage(root, stage, artifacts, elapsed_seconds=0, source_reads=0, rewrite_rounds=0, token_usage=None):
    if stage not in STAGES or not artifacts:
        raise ArtifactValidationError('Stage requires a known name and at least one audit artifact')
    for value in (elapsed_seconds, source_reads, rewrite_rounds, token_usage):
        if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0):
            raise ArtifactValidationError('Metrics must be nonnegative measured values')
    root = ensure_output_path(root)
    with _lock(root):
        manifest = _load(root)
        _refresh(root, manifest)
        previous = STAGES[:STAGES.index(stage)]
        if any(manifest['stages'][name]['state'] != 'COMPLETE' for name in previous):
            raise ArtifactValidationError('Complete or explicitly document preceding stages first')
        missing = [p for p in manifest['inputs'] if not Path(p).is_file()]
        if missing:
            raise ArtifactValidationError('An input disappeared; cannot resume')
        if stage == 'evidence':
            manifest['inputs'] = {p: fingerprint(p) for p in manifest['inputs']}
        records = {str(_inside(root, path).relative_to(root)): fingerprint(path) for path in artifacts}
        _invalidate(manifest, stage, 'Stage replaced; downstream outputs need revalidation')
        manifest['stages'][stage] = {'state': 'COMPLETE', 'artifacts': records,
                                    'completed_at': timestamp(), 'elapsed_seconds': elapsed_seconds}
        manifest['events'].append({'at': timestamp(), 'event': 'COMPLETE', 'stage': stage, 'artifacts': records})
        manifest['metrics']['source_reads'] += source_reads
        manifest['metrics']['rewrite_rounds'] += rewrite_rounds
        if token_usage is not None:
            manifest['metrics']['token_usage'] = (manifest['metrics']['token_usage'] or 0) + token_usage
        _save(root, manifest)
    return manifest


def cache_index(root, source, index, dependencies=None):
    """Cache data only; a hit does not replace load_reviewed_asset or semantic review."""
    root = ensure_output_path(root)
    source = str(Path(source).resolve())
    dependencies = list(dict.fromkeys([source] + [str(Path(p).resolve()) for p in dependencies or []]))
    with _lock(root):
        manifest = _load(root)
        if any(p not in manifest['inputs'] for p in dependencies):
            raise ArtifactValidationError('Cache dependencies must be registered inputs')
        # Reviewed assets always depend on their receipt, even if callers omit it.
        if is_reviewed_asset(source):
            receipt = str(receipt_path(source))
            if receipt not in manifest['inputs']:
                raise ArtifactValidationError('Register the reviewed asset receipt as an input')
            if receipt not in dependencies:
                dependencies.append(receipt)
        path = _inside(root, index)
        manifest['cache'][source] = {'dependencies': {p: fingerprint(p) for p in dependencies},
                                     'index': str(path.relative_to(root)), 'fingerprint': fingerprint(path)}
        _save(root, manifest)


def cached_index(root, source):
    root = ensure_output_path(root)
    with _lock(root):
        manifest = _load(root)
        entry = manifest['cache'].get(str(Path(source).resolve()))
        if not entry:
            return None
        try:
            good = all(fingerprint(p) == fp for p, fp in entry['dependencies'].items())
            index = _inside(root, root / entry['index'])
            good = good and fingerprint(index) == entry['fingerprint']
        except OSError:
            good = False
        if not good:
            return None
        manifest['metrics']['cache_hits'] += 1
        _save(root, manifest)
        return index


def main(argv=None):
    parser = argparse.ArgumentParser(epilog=COMPLETION_RULE + ' ' + ' '.join(INVALIDATION_RULES))
    sub = parser.add_subparsers(dest='command', required=True)
    start = sub.add_parser('start')
    start.add_argument('--output-root', required=True)
    start.add_argument('--input', action='append', required=True)
    start.add_argument('--intent', choices=('job', 'refinement'), default='job')
    check = sub.add_parser('status')
    check.add_argument('--run-dir', required=True)
    check.add_argument('--refresh', action='store_true')
    register = sub.add_parser('register')
    register.add_argument('--run-dir', required=True)
    register.add_argument('--input', action='append', required=True)
    done = sub.add_parser('complete')
    done.add_argument('--run-dir', required=True)
    done.add_argument('--stage', choices=STAGES, required=True)
    done.add_argument('--artifact', action='append', required=True)
    done.add_argument('--elapsed-seconds', type=float, default=0)
    done.add_argument('--source-reads', type=int, default=0)
    done.add_argument('--rewrite-rounds', type=int, default=0)
    done.add_argument('--token-usage', type=int)
    args = parser.parse_args(argv)
    try:
        if args.command == 'start':
            result = {'run_dir': str(start_run(args.output_root, args.input, args.intent))}
        elif args.command == 'status':
            result = status(args.run_dir, args.refresh)
        elif args.command == 'register':
            result = register_inputs(args.run_dir, args.input)
        else:
            result = complete_stage(args.run_dir, args.stage, args.artifact, args.elapsed_seconds,
                                    args.source_reads, args.rewrite_rounds, args.token_usage)
        print(json.dumps(result, ensure_ascii=True))
        return 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps({'ok': False, 'error': str(exc)}))
        return 1


if __name__ == '__main__':
    sys.exit(main())
