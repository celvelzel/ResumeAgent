"""Fail-closed JSON artifact validation CLI."""
import argparse
import json
import sys
from pathlib import Path
if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.artifact_utils import validate_job, validate_refinement, load_reviewed_asset, load_json

def main(argv=None):
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest='mode', required=True)
    job = sub.add_parser('job')
    job.add_argument('--draft', required=True)
    job.add_argument('--catalog', required=True)
    job.add_argument('--map')
    job.add_argument('--review')
    job.add_argument('--require-pass', action='store_true')
    refinement = sub.add_parser('refinement')
    refinement.add_argument('--asset', required=True)
    refinement.add_argument('--review')
    refinement.add_argument('--require-pass', action='store_true')
    asset = sub.add_parser('asset')
    asset.add_argument('--asset', required=True)
    args = parser.parse_args(argv)
    def read(path):
        return load_json(path) if path else None
    try:
        if args.mode == 'job':
            result = validate_job(read(args.draft), read(args.catalog), read(args.map), read(args.review), args.require_pass)
        elif args.mode == 'refinement':
            result = validate_refinement(read(args.asset), read(args.review), args.require_pass)
        else:
            load_reviewed_asset(args.asset)
            result = {'valid': True, 'binding_valid': True, 'can_finalize': True, 'errors': [], 'warnings': []}
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        print(json.dumps({'valid':False,'binding_valid':False,'can_finalize':False,'errors':[str(exc)],'warnings':[]}))
        return 2
    print(json.dumps(result, ensure_ascii=True))
    return 0 if result['valid'] else 1

if __name__ == '__main__':
    sys.exit(main())
