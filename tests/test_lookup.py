"""Stable addresses, read-only diagnosis and operation-scoped evidence reads."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from test_runtime import yunshu as ys


class LookupTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve(); self.n=0
        for name in ('manual.md','tool.py','check.txt'):
            (self.root/name).write_text('original '+name,encoding='utf-8')

    def call(self,*args,data=None,ok=True):
        args=list(args)
        if data is not None:
            self.n+=1; p=self.root/f'input-{self.n}.json'
            p.write_text(json.dumps(data),encoding='utf-8'); args+=['--input',str(p)]
        out=io.StringIO()
        with contextlib.redirect_stdout(out): code=ys.main(args)
        result=json.loads(out.getvalue()); self.assertEqual(code,0 if ok else 2,result)
        return result

    def project(self,**changes):
        return self.call('project','init','--root',str(self.root),'--project','p1',data={
            'purpose':'Existing export','success':['Preserve input'],'constraints':['Offline'],
            'non_goals':['No import'],'focus':'sustain','focus_reason':'Useful now','reason':'Fixture',**changes})['profile']

    def task(self,name='t1',project='p1'):
        return self.call('task','init','--root',str(self.root),'--task',name,
            data={'goal':'Continue export','acceptance':['Preserve input'],'project':project,'next_action':'Check export'})

    def checkpoint(self,state,**changes):
        return self.call('task','checkpoint','--root',str(self.root),'--task',state['task'],data={
            'parent':state['snapshot'],'phase':'execute','summary':'Work recorded','next_action':'Recheck export',
            'artifacts':['tool.py'],'rejected':[{'option':'Import','reason':'Out of scope'}],**changes})

    def read(self,action='recover',task='t1',**kwargs):
        return self.call('task',action,'--root',str(self.root),'--task',task,**kwargs)

    def observation(self,key='export',**changes):
        return {'id':key,'area':'Export','status':'verified','finding':'Observed output',
            'evidence':['tool.py','check.txt'],'recheck_when':'Source changes',**changes}

    def test_legacy_paths_and_roles_coexist_without_renaming(self):
        self.project(knowledge=['tool.py',{'role':'handbook','path':'manual.md'}])
        result=self.call('project','locate','--root',str(self.root),'--role','handbook')
        self.assertEqual(result['entry']['path'],'manual.md'); self.assertEqual(result['status'],'unchanged')
        self.assertTrue((self.root/'manual.md').is_file())
        self.assertFalse(self.call('project','locate','--root',str(self.root),'--role','plan')['found'])

    def test_duplicate_roles_invalid_names_and_escape_are_rejected(self):
        for rows in ([{'role':'HandBook','path':'manual.md'}],
                     [{'role':'handbook','path':'../manual.md'}],
                     [{'role':'handbook','path':'manual.md'}]*2):
            with self.assertRaises(ys.YunshuError):
                ys.project_module().knowledge(self.root,rows,ys.project_api())

    def test_locate_checks_only_requested_entry_and_reports_drift(self):
        p=self.project(knowledge=[{'role':'handbook','path':'manual.md'},'tool.py'])
        (self.root/'manual.md').write_text('changed',encoding='utf-8')
        with patch.object(ys,'artifact',wraps=ys.artifact) as read:
            result=self.call('project','locate','--root',str(self.root),'--role','handbook')
        self.assertEqual(read.call_count,1); self.assertEqual(result['status'],'stale')
        self.assertEqual(result['snapshot'],p['snapshot'])
        (self.root/'manual.md').unlink()
        self.assertEqual(self.call('project','locate','--root',str(self.root),'--role','handbook')['status'],'unavailable')

    def test_list_reads_heads_only_without_choosing_or_hashing_artifacts(self):
        for name in ('t2','t1','t3'):
            state=self.task(name)
            for i in range(3): state=self.checkpoint(state)
        with patch.object(ys,'read_json',wraps=ys.read_json) as read, patch.object(ys,'artifact',side_effect=AssertionError('Must not hash')):
            result=self.call('task','list','--root',str(self.root),'--limit','2')
        self.assertEqual(read.call_count,3); self.assertEqual(result['verification'],'head_only')
        self.assertEqual([v['task'] for v in result['tasks']],['t1','t2']); self.assertEqual(result['next_offset'],2)
        self.assertNotIn('selected',result)
        second=self.call('task','list','--root',str(self.root),'--offset','2')
        self.assertEqual(second['tasks'][0]['task'],'t3')

    def test_list_filters_project_and_phase(self):
        self.task('t1','p1'); self.task('t2','p2')
        r=self.call('task','list','--root',str(self.root),'--project','p2','--phase','frame')
        self.assertEqual([x['task'] for x in r['tasks']],['t2'])

    def test_list_does_not_claim_full_chain_verification(self):
        head=self.checkpoint(self.task()); files=ys.snapshot_files(self.root/'.yunshu/tasks/t1')
        files[0].write_text('{}',encoding='utf-8')
        listing=self.call('task','list','--root',str(self.root))
        self.assertEqual(listing['tasks'][0]['snapshot'],head['snapshot'])
        self.read('inspect',ok=False); self.read(ok=False)
        files[-1].write_text('{}',encoding='utf-8')
        self.assertEqual(len(self.call('task','list','--root',str(self.root))['errors']),1)

    def test_inspect_returns_all_drift_with_state_but_recover_still_fails(self):
        head=self.checkpoint(self.task(),artifacts=['tool.py','check.txt'])
        (self.root/'tool.py').write_text('changed',encoding='utf-8'); (self.root/'check.txt').unlink()
        self.read(ok=False); result=self.read('inspect')
        self.assertEqual(result['state']['snapshot'],head['snapshot'])
        self.assertEqual(len(result['inspection']['issues']),2)
        self.assertEqual(result['next_action'],'Recheck export'); self.assertEqual(result['rejected'][0]['option'],'Import')

    def test_inspect_historical_does_not_fork_or_accept_old_head(self):
        first=self.task(); self.checkpoint(first)
        result=self.call('task','inspect','--root',str(self.root),'--task','t1','--snapshot',first['snapshot'])
        self.assertFalse(result['inspection']['is_head'])
        self.call('task','recover','--root',str(self.root),'--task','t1','--snapshot',first['snapshot'],ok=False)
        self.assertEqual(len(ys.snapshot_files(self.root/'.yunshu/tasks/t1')),2)

    def test_read_commands_do_not_write_state(self):
        self.project(knowledge=[{'role':'handbook','path':'manual.md'}]); self.checkpoint(self.task())
        before={p:p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        self.read(); self.read('inspect'); self.call('task','list','--root',str(self.root))
        self.call('project','locate','--root',str(self.root),'--role','handbook')
        self.assertEqual(before,{p:p.read_bytes() for p in self.root.rglob('*') if p.is_file()})

    def test_recover_reads_project_once_and_hashes_unique_files_once(self):
        p=self.project(knowledge=['tool.py','manual.md'],observations=[self.observation(str(i)) for i in range(12)])
        state=self.task()
        for i in range(4):
            p=self.call('project','update','--root',str(self.root),data={
                'parent':p['snapshot'],'reason':'Checked','focus_reason':str(i)})['profile']
            state=self.checkpoint(state)
        with patch.object(ys,'read_json',wraps=ys.read_json) as read, patch.object(ys,'artifact',wraps=ys.artifact) as hashed:
            result=self.read()
        self.assertEqual(read.call_count,10); self.assertEqual(hashed.call_count,3)
        self.assertEqual(result['project_context']['snapshot'],p['snapshot'])

    def test_different_expected_hashes_keep_independent_status(self):
        p=self.project(observations=[self.observation()]); old=p['observations'][0]['evidence'][0]['sha256']
        (self.root/'tool.py').write_text('new',encoding='utf-8')
        self.checkpoint(self.task())
        result=self.read()
        self.assertEqual(result['project_context']['observations'][0]['effective_status'],'stale')
        self.assertEqual(result['project_context']['observations'][0]['evidence'][0]['sha256'],old)

    def test_no_cache_across_calls_and_concurrent_changes_fail(self):
        self.checkpoint(self.task()); self.read()
        (self.root/'tool.py').write_text('new content',encoding='utf-8'); self.read(ok=False)
        with self.assertRaises(ys.YunshuError):
            with ys.artifact_reads() as read:
                read(self.root,'tool.py')
                (self.root/'tool.py').write_text('changed inside operation',encoding='utf-8')

    def test_start_recover_lists_candidates_and_uncertainty_is_not_mandatory(self):
        self.project(observations=[self.observation('future-import',status='unknown',evidence=[],recheck_when='Import requested')])
        self.task()
        result=self.call('start','--root',str(self.root),'--project','p1','--mode','recover',
            '--query','Fix export only; do not explore import','--library',str(self.root/'library'),'--offline')
        self.assertEqual(result['task_lookup']['tasks'][0]['task'],'t1')
        self.assertEqual(result['project_context']['support']['attention'],'maintain')
        self.assertEqual(result['project_context']['support']['uncertainties'],['future-import'])

    def test_empty_and_locked_lookup_are_read_only(self):
        self.assertEqual(self.call('task','list','--root',str(self.root))['total'],0)
        self.assertFalse((self.root/'.yunshu').exists())
        self.task(); (self.root/'.yunshu/tasks/t1/.yunshu.lock').write_text('busy',encoding='utf-8')
        self.assertEqual(len(self.call('task','list','--root',str(self.root))['errors']),1)
        self.read('inspect',ok=False)

    def test_committed_project_update_is_not_hidden_by_read_cache_guard(self):
        p=self.project(knowledge=['tool.py']); original=ys.save_snapshot
        def after_commit(directory,value):
            result=original(directory,value)
            (self.root/'tool.py').write_text('changed after commit',encoding='utf-8')
            return result
        with patch.object(ys,'save_snapshot',side_effect=after_commit):
            result=self.call('project','update','--root',str(self.root),data={
                'parent':p['snapshot'],'reason':'New goal','purpose':'Maintain export'})
        self.assertEqual(result['profile']['seq'],1);self.assertEqual(result['stale_files'],['tool.py'])

    def test_inspection_keeps_diagnostics_when_file_changes_before_final_guard(self):
        head=self.checkpoint(self.task(),artifacts=['tool.py','check.txt']);original=ys.artifact
        def change_during_read(root,path):
            if path=='check.txt': (self.root/'tool.py').write_text('concurrent edit',encoding='utf-8')
            return original(root,path)
        with patch.object(ys,'artifact',side_effect=change_during_read): result=self.read('inspect')
        self.assertEqual(result['state']['snapshot'],head['snapshot'])
        self.assertEqual(result['inspection']['artifacts'],'stale')
        self.assertTrue(any(x['path']=='tool.py' for x in result['inspection']['issues']))
        self.read(ok=False)

    def test_concurrent_checkpoint_does_not_leave_old_state_marked_as_head(self):
        head=self.checkpoint(self.task()); original=ys.artifact; changed=False
        def concurrent_checkpoint(root,path):
            nonlocal changed
            result=original(root,path)
            if not changed:
                changed=True; self.checkpoint(head,next_action='Newer action')
            return result
        with patch.object(ys,'artifact',side_effect=concurrent_checkpoint): result=self.read('inspect')
        self.assertEqual(result['state']['snapshot'],head['snapshot'])
        self.assertFalse(result['inspection']['is_head']);self.assertTrue(result['inspection']['state_changes'])
        self.assertEqual(self.read()['next_action'],'Newer action')

    def test_fork_returns_committed_id_even_if_source_changes_after_commit(self):
        self.checkpoint(self.task()); original=ys.save_snapshot
        def after_commit(directory,value):
            result=original(directory,value)
            (self.root/'tool.py').write_text('changed after fork',encoding='utf-8')
            return result
        with patch.object(ys,'save_snapshot',side_effect=after_commit):
            result=self.call('task','recover','--root',str(self.root),'--task','t1','--fork-to','t2')
        self.assertEqual(result['state']['task'],'t2')
        self.read(task='t2',ok=False)


if __name__=='__main__': unittest.main()
