"""Evidence-linked completeness hints; length is never a truth or acceptance gate."""
import argparse
import json
import re
import sys
from scripts.artifact_utils import (
    load_json, validate_job,
)
from scripts.document_model import claim_ids, document_entries, document_references, evidence_ids
from scripts.errors import ArtifactValidationError
from scripts.schema_registry import check_schema
from scripts.workspace_paths import ensure_output_path

# The soft ranges this tool reports. The runtime reference mirrors these
# numbers for readers; tests/validate.py checks the two stay equal.
BULLET_BUDGET = {'primary': (2, 4), 'secondary': (1, 2)}
LENGTH_SOFT_RANGE = {'zh-CN': (45, 95), 'en': (18, 38)}


def _plan_annotations(plan, draft, claims, entries, bullet_ids, verified):
    """Validate the annotation plan and index it by the subject it describes."""
    errors = []
    entry_plans, bullet_plans = {}, {}
    check_schema(plan, 'quality-plan')
    if plan['draft_content_sha256'] != draft['content_sha256']:
        raise ArtifactValidationError('Quality annotations refer to a different draft hash')
    for rows, key, index, allowed in (
        (plan['entries'], 'entry_id', entry_plans, entries),
        (plan['bullets'], 'claim_id', bullet_plans, bullet_ids),
    ):
        for row in rows:
            rid = row[key]
            if rid in index or rid not in allowed:
                errors.append('Duplicate or unknown quality subject: ' + rid)
            index[rid] = row
            refs = set(row.get('important_evidence_ids', []))
            refs.update(eid for ids in row['elements'].values() for eid in ids)
            if not refs <= verified:
                errors.append('Quality annotation uses unknown/unverified evidence: ' + rid)
            if key == 'claim_id' and not refs <= set(evidence_ids(claims.get(rid, {}))):
                errors.append('Bullet elements must cite evidence already attached to its claim: ' + rid)
    return errors, entry_plans, bullet_plans


def _entry_hints(entries, claims, entry_plans):
    """What each selected entry leaves out, and which of its bullets repeat."""
    warnings, entry_reports = [], []
    for eid, entry in entries.items():
        used = {ref for cid in claim_ids(entry) for ref in evidence_ids(claims[cid])}
        annotation = entry_plans.get(eid)
        if annotation:
            missing = sorted(set(annotation['important_evidence_ids']) - used)
            if missing:
                warnings.append({'code': 'IMPORTANT_FACT_OMITTED', 'entry_id': eid,
                                 'evidence_ids': missing,
                                 'suggestion': 'Inspect these verified facts before shortening for the JD'})
            count = len(entry.get('bullet_claim_ids', []))
            desired = BULLET_BUDGET[annotation['priority']]
            if not desired[0] <= count <= desired[1]:
                warnings.append({'code': 'BULLET_BUDGET_HINT', 'entry_id': eid,
                                 'count': count, 'suggested_range': list(desired),
                                 'suggestion': 'Use distinct supported topics; never add filler to meet a count'})
        entry_reports.append({'entry_id': eid, 'assessed': annotation is not None,
                              'elements': annotation['elements'] if annotation else {},
                              'used_evidence_ids': sorted(used)})
        seen = {}
        for cid in entry.get('bullet_claim_ids', []):
            normalized = re.sub(r'\s+', '', claims[cid]['text']).casefold()
            if normalized in seen:
                warnings.append({'code': 'DUPLICATE_BULLET', 'claim_ids': [seen[normalized], cid]})
            seen[normalized] = cid
    return warnings, entry_reports


def _bullet_hints(bullet_ids, claims, bullet_plans, language):
    """Whether each bullet carries a supported narrative, and how long it is."""
    warnings, bullet_reports = [], []
    chinese = language == 'zh-CN'
    limits = LENGTH_SOFT_RANGE[language]
    for cid in sorted(bullet_ids):
        text = claims[cid]['text']
        size = len(re.sub(r'\s+', '', text)) if chinese else len(text.split())
        annotation = bullet_plans.get(cid)
        elements = annotation['elements'] if annotation else {}
        complete = bool(elements.get('action') and elements.get('object') and
                        (elements.get('method') or elements.get('result') or elements.get('verification')))
        if annotation and not complete:
            warnings.append({'code': 'MISSING_NARRATIVE_DETAIL', 'claim_id': cid,
                             'evidence_ids': list(evidence_ids(claims[cid])),
                             'suggestion': 'Recover supported object, method or verification; ask only if material'})
        if size > limits[1]:
            warnings.append({'code': 'LONG_BULLET_HINT', 'claim_id': cid,
                             'suggestion': 'Inspect rendered lines and distinct themes before editing'})
        bullet_reports.append({'claim_id': cid, 'size': size, 'unit': 'characters' if chinese else 'words',
                               'soft_range': list(limits), 'short': size < limits[0],
                               'annotated_complete': complete, 'assessed': annotation is not None})
    return warnings, bullet_reports


def check_quality(draft, catalog, plan=None):
    """Assess a v2 draft against its catalog and, when given, its annotation plan."""
    validation = validate_job(draft, catalog)
    if not validation['valid'] or draft.get('schema_version') != 2:
        raise ArtifactValidationError('Quality check needs a valid v2 draft: ' + '; '.join(validation['errors']))
    claims = {c['id']: c for c in draft['claims']}
    entries = {entry['id']: entry for _, entry in document_entries(draft['document'],
                                                                  kinds=('projects', 'experience'))}
    bullet_ids = {reference.claim_id for reference in document_references(draft['document'])
                  if reference.role == 'bullet' and reference.entry_id in entries}
    verified = {e['id'] for e in catalog['evidence']
                if e['status'] == 'VERIFIED' and e['source_type'] != 'USER_REQUEST'}
    errors, entry_plans, bullet_plans = [], {}, {}
    if plan is not None:
        errors, entry_plans, bullet_plans = _plan_annotations(plan, draft, claims, entries,
                                                             bullet_ids, verified)
    entry_warnings, entry_reports = _entry_hints(entries, claims, entry_plans)
    bullet_warnings, bullet_reports = _bullet_hints(bullet_ids, claims, bullet_plans,
                                                    draft['document']['language'])
    warnings = entry_warnings + bullet_warnings
    assessed = (set(entry_plans) == set(entries) and set(bullet_plans) == bullet_ids and plan is not None)
    return {'schema_version': 1, 'draft_content_sha256': draft['content_sha256'],
            'valid': not errors, 'assessment': 'ANNOTATED' if assessed else 'NEEDS_ASSESSMENT',
            'errors': errors, 'warnings': warnings, 'entries': entry_reports, 'bullets': bullet_reports,
            'limits': 'Annotations require semantic review; no word minimum, invented metric or automatic rewrite'}


def main(argv=None):
    parser = argparse.ArgumentParser()
    for name in ('draft', 'catalog', 'out'):
        parser.add_argument('--' + name, required=True)
    parser.add_argument('--plan')
    args = parser.parse_args(argv)
    try:
        result = check_quality(load_json(args.draft), load_json(args.catalog),
                               load_json(args.plan) if args.plan else None)
        output = ensure_output_path(args.out)
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open('x', encoding='utf-8') as stream:
            json.dump(result, stream, ensure_ascii=False, indent=2)
        print(json.dumps(result, ensure_ascii=True))
        return 0 if result['valid'] else 1
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(json.dumps({'valid': False, 'errors': [str(exc)]}))
        return 2


if __name__ == '__main__':
    sys.exit(main())
