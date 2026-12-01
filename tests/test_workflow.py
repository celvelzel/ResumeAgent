"""Synthetic public gate, quality and interrupted-run regression tests."""
import copy
import json
import os
import subprocess
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from scripts.artifact_utils import ArtifactValidationError, load_reviewed_asset
from scripts.content_quality import check_quality
from scripts.persist_refinement import persist_refinement
from scripts.run_state import (
    STAGES, start_run, status, complete_stage, cache_index, cached_index, register_inputs,
)
from synthetic_data import refinement, resume_demo, review, seal


def make_directory_link(link, target):
    """Link a directory, skipping the test when the environment forbids links."""
    if os.name == 'nt':
        result = subprocess.run(['cmd','/c','mklink','/J',str(link),str(target)],
                                capture_output=True, text=True)
        if result.returncode:
            raise unittest.SkipTest('directory junction unavailable: ' + (result.stderr or result.stdout).strip())
    else:
        try:
            link.symlink_to(target, target_is_directory=True)
        except OSError as exc:
            raise unittest.SkipTest('directory symlink unavailable: ' + str(exc))


def quality_plan(draft, catalog):
    by_id = {c['id']: c for c in draft['claims']}
    entries, bullets = [], []
    for section in draft['document']['sections']:
        if section['kind'] not in ('projects', 'experience'):
            continue
        for entry in section['entries']:
            ids = [eid for cid in entry.get('bullet_claim_ids', []) for eid in by_id[cid]['evidence_ids']]
            entries.append({'entry_id': entry['id'], 'priority': 'primary',
                            'elements': {'action': ids}, 'important_evidence_ids': ids})
            for cid in entry.get('bullet_claim_ids', []):
                # Fixture text explicitly supplies these parts. This is not an NLP classifier.
                refs = by_id[cid]['evidence_ids']
                bullets.append({'claim_id': cid, 'elements': {
                    'action': refs, 'object': refs, 'method': refs, 'verification': refs}})
    return {'schema_version': 1, 'draft_content_sha256': draft['content_sha256'],
            'entries': entries, 'bullets': bullets}


class QualityTests(unittest.TestCase):
    def test_rich_evidence_missing_jd_detail_and_no_forced_padding(self):
        d,c=resume_demo('zh-CN',entry_count=1)
        cid=d['document']['sections'][1]['entries'][0]['bullet_claim_ids'][0]
        claim=next(x for x in d['claims'] if x['id']==cid)
        claim['text']='为注册接口编写测试，覆盖缺失字段并核对返回码。'
        seal(d);p=quality_plan(d,c)
        result=check_quality(d,c,p)
        self.assertEqual(result['assessment'],'ANNOTATED')
        self.assertTrue(next(x for x in result['bullets'] if x['claim_id']==cid)['short'])
        self.assertNotIn('MISSING_NARRATIVE_DETAIL',[w['code'] for w in result['warnings']])
        d['document']['sections'][1]['entries'][0]['bullet_claim_ids'].remove(cid)
        d['claims']=[x for x in d['claims'] if x['id']!=cid];seal(d)
        p=quality_plan(d,c)
        p['entries'][0]['important_evidence_ids'].extend(claim['evidence_ids'])
        result=check_quality(d,c,p)
        self.assertTrue(any(w['code']=='IMPORTANT_FACT_OMITTED' for w in result['warnings']))
    def test_unassessed_and_incomplete_annotations(self):
        d,c=resume_demo(entry_count=1)
        self.assertEqual(check_quality(d,c)['assessment'],'NEEDS_ASSESSMENT')
        p=quality_plan(d,c);p['bullets'][0]['elements']={'action':p['bullets'][0]['elements']['action']}
        result=check_quality(d,c,p)
        self.assertTrue(any(w['code']=='MISSING_NARRATIVE_DETAIL' for w in result['warnings']))
        self.assertTrue(result['valid'])  # A hint never invents a detail or a metric.
    def test_unknown_annotation_and_stale_hash(self):
        d,c=resume_demo(entry_count=1);p=quality_plan(d,c)
        p['bullets'][0]['elements']['method']=['MISSING']
        self.assertFalse(check_quality(d,c,p)['valid'])
        p=quality_plan(d,c);d['claims'][0]['text']='Changed';seal(d)
        with self.assertRaises(ArtifactValidationError):check_quality(d,c,p)
    def test_duplicate_topics(self):
        d,c=resume_demo(entry_count=1)
        ids=d['document']['sections'][1]['entries'][0]['bullet_claim_ids']
        by_id={x['id']:x for x in d['claims']}
        by_id[ids[1]]['text']=by_id[ids[0]]['text'];seal(d)
        self.assertTrue(any(w['code']=='DUPLICATE_BULLET' for w in check_quality(d,c)['warnings']))


class RunTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.a=self.root/'a.md';self.a.write_text('Synthetic A')
        self.b=self.root/'b.md';self.b.write_text('Synthetic B')
        self.run=start_run(self.root/'outputs',[self.a,self.b])
    def tearDown(self):
        self.temp.cleanup()
    def fill_stages(self, until='presentation'):
        for stage in STAGES[:STAGES.index(until)+1]:
            artifact=self.run/(stage+'.json');artifact.write_text('{}')
            complete_stage(self.run,stage,[artifact])
    def test_unique_run_and_order(self):
        other=start_run(self.root/'outputs',[self.a,self.b])
        self.assertNotEqual(self.run,other)
        artifact=self.run/'draft.json';artifact.write_text('{}')
        with self.assertRaises(ArtifactValidationError):complete_stage(self.run,'draft',[artifact])
        self.assertEqual(status(self.run)['stages']['draft']['state'],'PENDING')
    def test_source_change_selective_cache_and_downstream_invalidation(self):
        self.fill_stages()
        ia=self.run/'a-index.json';ia.write_text('{"ids":["E-A"]}')
        ib=self.run/'b-index.json';ib.write_text('{"ids":["E-B"]}')
        cache_index(self.run,self.a,ia);cache_index(self.run,self.b,ib)
        self.assertEqual(cached_index(self.run,self.a),ia)
        self.a.write_text('Changed synthetic A')
        self.assertIsNone(cached_index(self.run,self.a))
        self.assertEqual(cached_index(self.run,self.b),ib)
        current=status(self.run,True)
        self.assertEqual(current['stages']['review']['state'],'INVALIDATED')
        with self.assertRaises(ArtifactValidationError):complete_stage(self.run,'presentation',[self.run/'presentation.json'])
    def test_artifact_change_and_style_change(self):
        self.fill_stages()
        (self.run/'presentation.json').write_text('{"style":"new"}')
        current=status(self.run,True)
        self.assertEqual(current['stages']['presentation']['state'],'INVALIDATED')
        self.assertEqual(current['stages']['review']['state'],'COMPLETE')
        complete_stage(self.run,'presentation',[self.run/'presentation.json'])
        (self.run/'draft.json').write_text('{"text":"new"}')
        current=status(self.run,True)
        self.assertEqual(current['stages']['draft']['state'],'INVALIDATED')
        self.assertEqual(current['stages']['review']['state'],'INVALIDATED')
    def test_discovered_source_registration_cannot_reuse_old_review(self):
        self.fill_stages()
        source=self.root/'more-source.md';source.write_text('More synthetic source')
        result=register_inputs(self.run,[source])
        self.assertIn(str(source.resolve()),result['inputs'])
        self.assertEqual(result['stages']['review']['state'],'INVALIDATED')
        self.assertIn(str(self.a.resolve()),result['inputs'])
    def test_tampered_cache_receipt_dependency_and_path_escape(self):
        source=self.root/'refined-experiences'/'example.json'
        source.parent.mkdir();source.write_text('{}')
        receipt=source.with_suffix('.review.json');receipt.write_text('{}')
        run=start_run(self.root/'outputs',[source,receipt])
        index=run/'index.json';index.write_text('{}');cache_index(run,source,index)
        receipt.write_text('{"verdict":"FAIL"}')
        self.assertIsNone(cached_index(run,source))
        with self.assertRaises(ArtifactValidationError):cache_index(run,source,self.a)
        index=self.run/'index.json';index.write_text('{}');cache_index(self.run,self.a,index)
        index.write_text('{"tampered":true}')
        self.assertIsNone(cached_index(self.run,self.a))
    def test_junction_cannot_redirect_run_into_source_folder(self):
        import scripts.artifact_utils as utils
        fake=self.root/'synthetic-repo';protected=fake/'workspace/candidate/resumes'
        protected.mkdir(parents=True)
        output=fake/'workspace/outputs/redirect';output.mkdir(parents=True)
        junction=output/'runs'
        make_directory_link(junction, protected)
        with patch.object(utils,'ROOT',fake):
            with self.assertRaises(ArtifactValidationError):start_run(output,[self.a])
        self.assertEqual(list(protected.iterdir()),[])


class PersistenceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.asset=self.root/'draft.json';self.receipt=self.root/'review.json'
        self.target=self.root/'candidate-assets'
        self.a=refinement();self.r=review(self.a,refinement=True)
        self.write_pair()
    def tearDown(self):
        self.temp.cleanup()
    def write_pair(self):
        self.asset.write_text(json.dumps(self.a),encoding='utf-8')
        self.receipt.write_text(json.dumps(self.r),encoding='utf-8')
    def persist(self,authorized=True):
        return persist_refinement(self.asset,self.receipt,self.target,authorized)
    def test_authorization_pending_and_stale_rejected_without_writes(self):
        with self.assertRaises(ArtifactValidationError):self.persist(False)
        self.assertFalse(self.target.exists())
        self.r=review(self.a,'PENDING',True);self.write_pair()
        with self.assertRaises(ArtifactValidationError):self.persist()
        self.r=review(self.a,refinement=True);self.a['bullets'][0]['text']='Changed';seal(self.a);self.write_pair()
        with self.assertRaises(ArtifactValidationError):self.persist()
        self.assertFalse(self.target.exists())
    def test_success_exact_bytes_and_update_backup(self):
        result=self.persist()
        target=Path(result['asset'])
        self.assertEqual(target.read_bytes(),self.asset.read_bytes())
        self.assertEqual(load_reviewed_asset(target),self.a)
        original=target.read_bytes()
        self.a['bullets'][0]['text']='Updated synthetic wording';seal(self.a)
        self.r=review(self.a,refinement=True);self.write_pair()
        result=self.persist()
        self.assertEqual((Path(result['backup_dir'])/'example.json').read_bytes(),original)
        self.assertTrue(Path(result['backup_dir']).is_relative_to(self.root/'persistence-history'))
    def test_receipt_write_failure_rolls_back_pair_and_reader_lock(self):
        result=self.persist();target=Path(result['asset'])
        old=[target.read_bytes(),target.with_suffix('.review.json').read_bytes()]
        self.a['bullets'][0]['text']='New synthetic wording';seal(self.a)
        self.r=review(self.a,refinement=True);self.write_pair()
        original_replace=os.replace;calls=[]
        def fail_second(src,dst):
            calls.append(str(dst))
            if len(calls)==2:raise OSError('Injected receipt replacement error')
            return original_replace(src,dst)
        with patch('scripts.persist_refinement.os.replace',side_effect=fail_second):
            with self.assertRaises(OSError):self.persist()
        self.assertEqual([target.read_bytes(),target.with_suffix('.review.json').read_bytes()],old)
        lock=self.target/'.example.lock';lock.write_text('interrupted')
        with self.assertRaises(ArtifactValidationError):load_reviewed_asset(target)
        with self.assertRaises(ArtifactValidationError):self.persist()
    def test_unsafe_slug_and_raw_output_rejected(self):
        self.a['experience_id']='../escape';seal(self.a)
        self.r=review(self.a,refinement=True);self.write_pair()
        with self.assertRaises(ArtifactValidationError):self.persist()
        from scripts.artifact_utils import ROOT,ensure_output_path
        with self.assertRaises(ArtifactValidationError):ensure_output_path(ROOT/'workspace/candidate/resumes/x.json')
    def test_protected_persistence_target_and_fsync_cleanup(self):
        from scripts.artifact_utils import ROOT
        for directory in (ROOT/'workspace/jobs/input', ROOT/'workspace/candidate/projects'):
            with self.assertRaises(ArtifactValidationError):
                persist_refinement(self.asset,self.receipt,directory,True)
        with patch('scripts.persist_refinement.os.fsync',side_effect=OSError('Injected fsync failure')):
            with self.assertRaises(OSError):self.persist()
        self.assertEqual(list(self.target.iterdir()),[])
    def test_canonical_junction_cannot_overwrite_raw_resume(self):
        fake=self.root/'synthetic-repo';raw=fake/'workspace/candidate/resumes'
        raw.mkdir(parents=True)
        original=raw/'example.json';original.write_text('Synthetic raw resume bytes')
        junction=raw.parent/'refined-experiences'
        make_directory_link(junction, raw)
        with patch('scripts.persist_refinement.ROOT',fake):
            with self.assertRaises(ArtifactValidationError):
                persist_refinement(self.asset,self.receipt,independent_review_authorized=True)
        self.assertEqual(original.read_text(),'Synthetic raw resume bytes')


if __name__=='__main__':
    unittest.main()
