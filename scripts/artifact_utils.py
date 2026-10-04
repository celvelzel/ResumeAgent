"""Schema, provenance and exact-content review gates; no semantic truth inference."""
import hashlib
import json
from pathlib import Path
import jsonschema

ROOT = Path(__file__).resolve().parents[1]

class ArtifactValidationError(ValueError):
    """Artifact cannot safely cross the requested validation gate."""

def load_json(path):
    """Read strict JSON: ambiguous duplicate keys and nonfinite constants fail."""
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ArtifactValidationError('Duplicate JSON key: ' + key)
            result[key] = value
        return result
    def constant(value):
        raise ArtifactValidationError('Nonfinite JSON constant: ' + value)
    return json.loads(Path(path).read_text(encoding='utf-8-sig'),
                      object_pairs_hook=pairs, parse_constant=constant)

def canonical_hash(value):
    body = {k: v for k, v in value.items() if k != 'content_sha256'}
    return hashlib.sha256(json.dumps(body, ensure_ascii=True, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')).hexdigest()

def ensure_output_path(path):
    """Generated working artifacts must not enter canonical source directories."""
    resolved = Path(path).resolve()
    for directory in (ROOT / 'workspace/candidate', ROOT / 'workspace/jobs/input'):
        if resolved.is_relative_to(directory.resolve()):
            raise ArtifactValidationError('Working output cannot be written under candidate or JD inputs')
    return resolved

def _schema(value, name, errors):
    schema = json.loads((ROOT / 'schemas' / (name + '.schema.json')).read_text(encoding='utf-8'))
    for error in jsonschema.Draft202012Validator(schema, format_checker=jsonschema.FormatChecker()).iter_errors(value):
        errors.append(f'{name}:{"/".join(map(str, error.path))}: {error.message}')

def _refs(value, suffix='evidence_ids'):
    if isinstance(value, dict):
        for key, child in value.items():
            if key == suffix and isinstance(child, list):
                yield from child
            elif suffix == 'claim_id' and key.endswith('_claim_id'):
                yield child
            elif suffix == 'claim_id' and key.endswith('_claim_ids') and isinstance(child, list):
                yield from child
            else:
                yield from _refs(child, suffix)
    elif isinstance(value, list):
        for child in value:
            yield from _refs(child, suffix)

def _index(records, errors, label):
    result = {}
    for record in records:
        rid = record.get('id')
        if rid in result:
            errors.append(f'duplicate {label} id: {rid}')
        result[rid] = record
    return result

def _hash(value, errors):
    try:
        if value.get('content_sha256') != canonical_hash(value):
            errors.append('content hash mismatch')
    except (ValueError, TypeError) as exc:
        errors.append(f'cannot hash artifact: {exc}')

def _review(value, review, errors, refinement=False, require_pass=False):
    binding = False
    if review is not None:
        review_errors = []
        _schema(review, 'review-report', review_errors)
        errors.extend(review_errors)
        if review_errors:
            return {'valid': False, 'binding_valid': False, 'can_finalize': False, 'errors': errors, 'warnings': []}
        if not refinement and value.get('schema_version') == 2 and (review.get('schema_version') != 2 or review.get('mode') != 'JOB_TAILORING'):
            errors.append('v2 job draft requires schema_version=2 JOB_TAILORING review')
        prefix = 'experience' if refinement else 'draft'
        binding = (value.get('content_sha256') == canonical_hash(value) and
                   review.get(prefix + '_id') == value.get(prefix + '_id') and
                   review.get(prefix + '_content_sha256') == value.get('content_sha256'))
        if refinement:
            binding = binding and review.get('mode') == 'EXPERIENCE_REFINEMENT'
        else:
            binding = binding and review.get('mode', 'JOB_TAILORING') == 'JOB_TAILORING'
            if value.get('schema_version') == 2:
                binding = binding and review.get('schema_version') == 2
        if not binding:
            errors.append('review binding mismatch')
        selected = value.get('claims', []) if not refinement else value.get('bullets', []) + value.get('metrics', [])
        ids = {item.get('id') for item in selected if item.get('id')}
        for finding in review.get('findings', []):
            if 'claim_index' in finding and (refinement or finding['claim_index'] >= len(selected)):
                errors.append('Review finding claim_index outside draft; refinement findings use stable claim_id')
            if 'claim_id' in finding and finding['claim_id'] not in ids:
                errors.append('Review finding refers to unknown claim_id: ' + finding['claim_id'])
            if ('claim_index' in finding and 'claim_id' in finding and not refinement and
                    finding['claim_index'] < len(selected) and
                    selected[finding['claim_index']].get('id') != finding['claim_id']):
                errors.append('Review finding claim_index and claim_id disagree')
    passed = bool(review and review.get('verdict') == 'PASS' and not any(x.get('severity') == 'CRITICAL' for x in review.get('findings', [])))
    can_finalize = not errors and binding and passed
    if require_pass and not can_finalize:
        errors.append('PASS review and all finalization gates required')
    return {'valid': not errors, 'binding_valid': binding, 'can_finalize': can_finalize, 'errors': errors, 'warnings': [] if review else ['No review supplied; cannot finalize']}

def validate_job(draft, catalog=None, evidence_map=None, review=None, require_pass=False):
    errors = []
    _schema(draft, 'resume-draft', errors)
    if errors:
        return _review(draft, review, errors, require_pass=require_pass)
    _hash(draft, errors)
    records = {}
    if catalog is not None:
        _schema(catalog, 'evidence-catalog', errors)
        if errors:
            return _review(draft, review, errors, require_pass=require_pass)
        records = _index(catalog.get('evidence', []), errors, 'evidence')
    elif draft.get('schema_version') == 2:
        errors.append('v2 draft requires evidence catalog')
    if evidence_map is not None:
        _schema(evidence_map, 'evidence-map', errors)
        if errors:
            return _review(draft, review, errors, require_pass=require_pass)
        seen = {}
        requirements = set()
        for row in evidence_map.get('mappings', []):
            if row['requirement_id'] in requirements:
                errors.append('duplicate requirement id')
            requirements.add(row['requirement_id'])
            for record in row.get('evidence', []):
                rid = record['id']
                signature = record if catalog is not None else (record, row['status'])
                if rid in seen and seen[rid] != signature:
                    errors.append(f'conflicting map evidence: {rid}')
                seen[rid] = signature
                if catalog is not None:
                    if rid not in records:
                        errors.append(f'unknown map evidence: {rid}')
                    elif (record['quote'] != records[rid].get('quote', records[rid].get('provenance', {}).get('answer')) or
                          (records[rid].get('source_location') and record['location'] != records[rid]['source_location'])):
                        errors.append(f'map evidence differs from catalog: {rid}')
                else:
                    records[rid] = {'status': 'VERIFIED' if row['status'] in ('DIRECT', 'TRANSFERABLE') else 'NOT_SUPPORTED', 'source_type': 'RAW_SOURCE'}
    for claim in draft['claims']:
        if (draft.get('schema_version') == 2 and claim.get('claim_type', 'FACT') != 'FACT' and
                claim['id'] != draft['document']['header'].get('subtitle_claim_id')):
            errors.append('Non-factual display intent is allowed only in the header subtitle')
        for rid in _refs(claim):
            fact = records.get(rid)
            if not fact or fact.get('status') != 'VERIFIED':
                errors.append(f'unverified or unknown evidence: {rid}')
            elif fact.get('source_type') == 'USER_REQUEST' and claim.get('claim_type', 'FACT') not in ('TARGET_ROLE', 'OUTPUT_PREFERENCE'):
                errors.append(f'user request cannot support candidate fact: {rid}')
    if draft.get('schema_version') == 2:
        claims = _index(draft['claims'], errors, 'claim')
        doc = draft['document']
        _index(doc['sections'], errors, 'section')
        entries = [e for s in doc['sections'] for e in s['entries']]
        _index(entries, errors, 'entry')
        rendered = list(_refs(doc, 'claim_id'))
        if len(rendered) != len(set(rendered)):
            errors.append('document claim referenced more than once')
        if set(rendered) != set(claims):
            errors.append('document references must cover every claim exactly once')
        if any(not list(_refs(e, 'claim_id')) for e in entries):
            errors.append('empty document entry')
    snapshot_binding = True
    if draft.get('schema_version') == 2 and review is not None:
        snapshot_binding = (catalog is not None and
                            review.get('evidence_catalog_sha256') == canonical_hash(catalog))
        if not snapshot_binding:
            errors.append('review evidence catalog snapshot mismatch')
        map_hash = canonical_hash(evidence_map) if evidence_map is not None else None
        if review.get('evidence_map_sha256') != map_hash:
            snapshot_binding = False
            errors.append('review evidence map snapshot mismatch')
    result = _review(draft, review, errors, require_pass=require_pass)
    result['binding_valid'] = result['binding_valid'] and snapshot_binding
    return result

def validate_refinement(asset, receipt=None, require_pass=False):
    errors = []
    _schema(asset, 'refined-experience', errors)
    if errors:
        return _review(asset, receipt, errors, True, require_pass)
    _hash(asset, errors)
    records = _index(asset['source_evidence'] + asset['confirmed_facts'], errors, 'evidence')
    _index(asset['bullets'] + asset['metrics'] + asset['unresolved_items'], errors, 'claim or unresolved')
    if set(asset['source_evidence_ids']) != {x['id'] for x in asset['source_evidence']}:
        errors.append('source evidence ids do not match source records')
    unresolved = {x['id'] for x in asset['unresolved_items']}
    for rid in list(_refs(asset)) + asset['identity_evidence_ids'] + asset['source_evidence_ids']:
        if rid not in records or rid in unresolved:
            errors.append(f'unknown or unresolved evidence: {rid}')
    if any(x['blocking'] for x in asset['unresolved_items']):
        errors.append('blocking confirmation unresolved')
    if bool(asset['unresolved_items']) != (asset['confirmation_status'] == 'HAS_OPEN_ITEMS'):
        errors.append('confirmation status inconsistent with unresolved items')
    return _review(asset, receipt, errors, True, require_pass)

def load_reviewed_asset(path):
    path = Path(path)
    try:
        if path.parent.joinpath('.' + path.stem + '.lock').exists():
            raise ArtifactValidationError('Asset pair is being updated; retry after writer completes')
        asset = load_json(path)
        receipt = load_json(path.with_suffix('.review.json'))
        if path.parent.joinpath('.' + path.stem + '.lock').exists():
            raise ArtifactValidationError('Asset pair changed while loading; retry')
        result = validate_refinement(asset, receipt, require_pass=True)
        if not result['valid']:
            raise ArtifactValidationError('; '.join(result['errors']))
        return asset
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise ArtifactValidationError(str(exc)) from exc

# Malformed caller inputs produce the same structured result as schema failures.
def _fail_closed(function):
    from functools import wraps
    @wraps(function)
    def guarded(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            return {'valid': False, 'binding_valid': False, 'can_finalize': False,
                    'errors': [f'Malformed artifact: {exc}'], 'warnings': []}
    return guarded

validate_job = _fail_closed(validate_job)
validate_refinement = _fail_closed(validate_refinement)
