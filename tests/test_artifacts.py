import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from scripts.artifact_utils import (load_json, load_reviewed_asset, validate_job,
                                    validate_refinement)
from scripts.errors import ArtifactValidationError
from synthetic_data import job, refinement, review, seal

class ArtifactTests(unittest.TestCase):
    def test_positive_and_legacy(self):
        d,c=job()
        self.assertTrue(validate_job(d,c,review=review(d,catalog=c),require_pass=True)['can_finalize'])
        legacy=seal({'draft_id':'D-1','claims':[{'text':'Example','evidence_ids':['E-1']}]})
        m={'mappings':[{'requirement_id':'R-1','status':'DIRECT','evidence':[{'id':'E-1','location':'synthetic:1','quote':'Example'}]}]}
        self.assertTrue(validate_job(legacy,None,m,review(legacy),True)['valid'])
    def test_review_verdicts(self):
        d,c=job()
        for verdict in ['PENDING','FAIL','BLOCKED']:
            r=review(d,verdict,catalog=c)
            result=validate_job(d,c,review=r)
            self.assertTrue(result['valid'])
            self.assertTrue(result['binding_valid'])
            self.assertFalse(result['can_finalize'])
            self.assertFalse(validate_job(d,c,review=r,require_pass=True)['valid'])
        r=review(d,'PENDING',catalog=c);r['reviewed_at']='2026-10-02T00:00:00Z'
        self.assertFalse(validate_job(d,c,review=r)['valid'])
        r=review(d,catalog=c);r['findings']=[{'severity':'CRITICAL','message':'Unsupported'}]
        self.assertFalse(validate_job(d,c,review=r)['can_finalize'])
        r=review(d,catalog=c);d['claims'][0]['text']='Changed';seal(d)
        self.assertFalse(validate_job(d,c,review=r)['binding_valid'])
    def test_evidence_and_document_negatives(self):
        for mutate in [lambda d,c:d['claims'].clear(),lambda d,c:c['evidence'].append(copy.deepcopy(c['evidence'][0])),lambda d,c:c['evidence'][0].update(status='NOT_SUPPORTED'),lambda d,c:c['evidence'][0].pop('quote'),lambda d,c:d['claims'][0].update(metric={'value':1,'unit':'ms','context':'synthetic','evidence_ids':['MISSING']}),lambda d,c:d['document']['header']['contact_claim_ids'].append('C-1'),lambda d,c:d['document']['header'].update(name_claim_id='MISSING')]:
            d,c=job();mutate(d,c);seal(d)
            self.assertFalse(validate_job(d,c)['valid'])
    def test_duplicate_claims_and_refinement_blocking(self):
        d,c=job();d['claims'].append(copy.deepcopy(d['claims'][0]));seal(d)
        self.assertFalse(validate_job(d,c)['valid'])
        a=refinement();a['source_evidence'].append(copy.deepcopy(a['source_evidence'][0]));seal(a)
        self.assertFalse(validate_refinement(a)['valid'])
        a=refinement();a['unresolved_items']=[{'id':'Q-1','status':'NEEDS_USER_CONFIRMATION','description':'Scope unclear','blocking':True}];a['confirmation_status']='HAS_OPEN_ITEMS';seal(a)
        self.assertFalse(validate_refinement(a,review(a,refinement=True),True)['can_finalize'])
    def test_versioned_timestamp_and_hash(self):
        d,c=job();r=review(d,catalog=c);r['schema_version']=2;r.pop('reviewed_at')
        self.assertFalse(validate_job(d,c,review=r)['valid'])
        r['reviewed_at']='2026-10-02T00:00:00Z'
        self.assertTrue(validate_job(d,c,review=r)['can_finalize'])
        d['claims'][0]['text']='Mutation'
        self.assertFalse(validate_job(d,c,review=r)['binding_valid'])
    def test_legacy_map_conflict(self):
        d=seal({'draft_id':'D-1','claims':[{'text':'Example','evidence_ids':['E-1']}]})
        e={'id':'E-1','location':'synthetic:1','quote':'Example'}
        rows=[{'requirement_id':'R-1','status':'DIRECT','evidence':[e]},{'requirement_id':'R-2','status':'GAP','evidence':[e]}]
        for mappings in [rows,list(reversed(rows))]:
            self.assertFalse(validate_job(d,None,{'mappings':mappings})['valid'])
    def test_request_boundaries(self):
        d,c=job();c['evidence'][0]={'id':'E-1','status':'VERIFIED','source_type':'USER_REQUEST','fact':'Example role','provenance':{'question':'Desired role?','answer':'Example role'}}
        self.assertFalse(validate_job(d,c)['valid'])
        d['claims'][0]['claim_type']='TARGET_ROLE'
        d['document']['header']['name_claim_id']='C-2'
        d['document']['header']['subtitle_claim_id']='C-1'
        d['claims'].append({'id':'C-2','text':'Example Name','evidence_ids':['E-2']})
        c['evidence'].append({'id':'E-2','status':'VERIFIED','source_type':'RAW_SOURCE','fact':'Example Name','source_file':'synthetic.md','source_location':None,'quote':'Example Name'})
        seal(d)
        self.assertTrue(validate_job(d,c)['valid'])
    def test_snapshot_binding_and_non_fact_body(self):
        d,c=job();r=review(d,catalog=c)
        c['evidence'][0]['quote']='Different Person'
        result=validate_job(d,c,review=r,require_pass=True)
        self.assertFalse(result['binding_valid']);self.assertFalse(result['can_finalize'])
        d,c=job();m={'mappings':[]};r=review(d,catalog=c,evidence_map=m)
        self.assertTrue(validate_job(d,c,m,r,True)['can_finalize'])
        self.assertFalse(validate_job(d,c,None,r,True)['can_finalize'])
        m['mappings']=[{'requirement_id':'R-new','status':'GAP','evidence':[]}]
        self.assertFalse(validate_job(d,c,m,r,True)['can_finalize'])
        d,c=job();d['claims'][0]['claim_type']='OUTPUT_PREFERENCE';seal(d)
        self.assertFalse(validate_job(d,c)['valid'])
    def test_map_order_independent(self):
        d,c=job();e={'id':'E-1','location':'line 1','quote':'Example Person'}
        rows=[{'requirement_id':'R-1','status':'DIRECT','evidence':[e]},{'requirement_id':'R-2','status':'GAP','evidence':[e]}]
        for mappings in [rows,list(reversed(rows))]:
            self.assertTrue(validate_job(d,c,{'mappings':mappings})['valid'])
        rows[1]['evidence']=[{**e,'quote':'Different'}]
        self.assertFalse(validate_job(d,c,{'mappings':rows})['valid'])
    def test_refinement_and_loader(self):
        a=refinement();r=review(a,refinement=True)
        self.assertTrue(validate_refinement(a,r,True)['valid'])
        self.assertTrue(validate_refinement(a,review(a,'PENDING',True))['valid'])
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)/'example.json';p.write_text(json.dumps(a));p.with_suffix('.review.json').write_text(json.dumps(r))
            self.assertEqual(load_reviewed_asset(p),a)
            a['bullets'][0]['text']='Changed';seal(a);p.write_text(json.dumps(a))
            with self.assertRaises(ArtifactValidationError):load_reviewed_asset(p)
        a=refinement();a['metrics']=[{'id':'M-1','value':1,'unit':'ms','context':'test','evidence_ids':['E-MISSING']}];seal(a)
        self.assertFalse(validate_refinement(a)['valid'])
    def test_review_mode_isolation(self):
        d,c=job();r=review(refinement(),refinement=True)
        r.update(draft_id=d['draft_id'],draft_content_sha256=d['content_sha256'])
        result=validate_job(d,c,review=r,require_pass=True)
        self.assertFalse(result['valid']);self.assertFalse(result['binding_valid']);self.assertFalse(result['can_finalize'])
        r=review(d,catalog=c);r['mode']='EXPERIENCE_REFINEMENT'
        self.assertFalse(validate_job(d,c,review=r)['binding_valid'])
        r=review(d,catalog=c);r.pop('schema_version')
        self.assertFalse(validate_job(d,c,review=r)['can_finalize'])
    def test_malformed_inputs(self):
        d,c=job()
        for bad in [None, [], 'bad', {'claims': [None]}]:
            self.assertFalse(validate_job(bad,c)['valid'])
            self.assertFalse(validate_refinement(bad)['valid'])
        self.assertFalse(validate_job(d,{'schema_version':1,'evidence':[None]})['valid'])
        self.assertFalse(validate_job(d,c,{'mappings':[None]})['valid'])
    def test_strict_json_and_finding_references(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)/'input.json'
            for text in ['{"verdict":"FAIL","verdict":"PASS"}', '{"value":NaN}', '{"value":Infinity}']:
                p.write_text(text)
                with self.assertRaises(ArtifactValidationError):load_json(p)
        d,c=job();r=review(d,catalog=c);r['findings']=[{'severity':'MINOR','message':'test','claim_index':999}]
        self.assertFalse(validate_job(d,c,review=r)['can_finalize'])
        r['findings'][0].pop('claim_index');r['findings'][0]['claim_id']='MISSING'
        self.assertFalse(validate_job(d,c,review=r)['valid'])
        r['findings'][0]['claim_id']='C-1'
        self.assertTrue(validate_job(d,c,review=r)['valid'])
        a=refinement();r=review(a,refinement=True);r['findings']=[{'severity':'MINOR','message':'test','claim_index':0}]
        self.assertFalse(validate_refinement(a,r)['valid'])
        d,c=job();d['claims'].append({'id':'C-2','text':'Synthetic contact','evidence_ids':['E-1']})
        d['document']['header']['contact_claim_ids']=['C-2'];seal(d)
        r=review(d,catalog=c);r['findings']=[{'severity':'MINOR','message':'test','claim_index':0,'claim_id':'C-2'}]
        self.assertFalse(validate_job(d,c,review=r)['valid'])
    def test_cli_missing_input(self):
        result=subprocess.run([sys.executable,'-m','scripts.validate_artifacts','job','--draft','missing.json','--catalog','missing.json'],capture_output=True,text=True)
        self.assertEqual(result.returncode,2)
        self.assertFalse(json.loads(result.stdout)['valid'])

if __name__=='__main__':unittest.main()
