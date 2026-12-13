"""Grader and run-accounting regressions; these are NOT model task evaluations."""
import contextlib
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import task_eval as ev


class TaskEvalTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        # Minimal skill for title-only lifecycle tests; real skill for calibration/recovery.
        self.skill = self.root/'skill'; self.skill.mkdir()
        (self.skill/'SKILL.md').write_text('---\nmetadata:\n  version: "fixture"\n---\n',encoding='utf-8')

    def prepare(self,name='run',selected=None):
        root=self.root/name
        ev.prepare(root,self.skill,selected or ['title-edit'],'test-host','test-model')
        return root

    def complete(self,root,kind='independent-agent',broken=False):
        work=root/'cases/title-edit/work'
        ev.cases.reference('title-edit',work,self.skill)
        if broken: ev.cases.break_reference('title-edit',work)
        (work.parent/'execution.md').write_text('Synthetic lifecycle test, not a real model run.',encoding='utf-8')
        ev.record(root,'title-edit',kind,'Synthetic test of accounting only.')
        return Path(ev.grade(root)['report'])

    def test_all_reference_and_meaningful_broken_artifacts(self):
        result=ev.calibrate(Path(__file__).resolve().parents[1])
        self.assertTrue(result['passed'],result)
        self.assertEqual(len(result['calibration']),8)

    def test_unrun_and_reference_never_count_as_agent_success(self):
        root=self.prepare()
        result=ev.grade(root)
        self.assertEqual(result['counts']['not_run'],1)
        self.assertFalse(result['all_agent_passed'])
        report=ev.read(self.complete(root,'reference-calibration'))
        self.assertEqual(report['counts']['pass'],1)
        self.assertEqual(report['agent_passes'],0)
        self.assertFalse(report['all_agent_passed'])

    def test_missing_artifact_is_invalid_and_cannot_compare(self):
        root=self.prepare()
        report=self.complete(root)
        (root/'cases/title-edit/work/index.html').unlink()
        result=ev.grade(root)
        self.assertEqual(result['counts']['invalid'],1)
        with self.assertRaisesRegex(ValueError,'drift'): ev.verify_report(report)
        with self.assertRaises(ValueError): ev.compare(Path(result['report']),Path(result['report']))

    def test_manifest_evidence_and_skill_drift_detected(self):
        root=self.prepare(); report=self.complete(root)
        note=root/'cases/title-edit/execution.md'; note.write_text('changed',encoding='utf-8')
        self.assertEqual(ev.grade(root)['counts']['invalid'],1)
        with self.assertRaisesRegex(ValueError,'drift'): ev.verify_report(report)
        (self.skill/'SKILL.md').write_text('changed',encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'Skill changed'): ev.grade(root)

    def test_comparison_is_per_case_and_rejects_missing_cases(self):
        a=self.complete(self.prepare('a')); b=self.complete(self.prepare('b'),broken=True)
        diff=ev.compare(a,b)
        self.assertFalse(diff['no_regression']); self.assertEqual(diff['regressions'],['title-edit'])
        self.assertEqual(diff['comparability'],'partial')
        self.assertEqual(diff['unknown_conditions'],['reasoning'])
        other=self.prepare('other',['title-edit','quality-gate'])
        c=Path(ev.grade(other)['report'])
        with self.assertRaisesRegex(ValueError,'case set'): ev.compare(a,c)

    def test_attempts_and_execution_receipts_are_not_overwritten(self):
        root=self.prepare(); self.complete(root)
        with self.assertRaises(ValueError): self.prepare()
        with self.assertRaises(FileExistsError): ev.record(root,'title-edit','independent-agent','second attempt')

    def test_failed_checks_have_nonzero_exit_and_calibration_cannot_replay(self):
        with patch.object(ev,'calibrate',return_value={'passed':False}), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(ev.main(['calibrate','--skill',str(self.skill)]),1)
        root=self.prepare()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(ev.main(['grade','--run',str(root)]),1)
        report=self.complete(root,'reference-calibration',broken=True)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(ev.main(['replay','--run',str(self.root/'fake'),'--skill',str(self.skill),'--host','h','--model','m','--from-report',str(report),'--case','title-edit']),2)

    def test_malformed_case_does_not_drop_other_results(self):
        root=self.prepare(selected=['title-edit','quality-gate'])
        self.complete(root)
        d=root/'cases/quality-gate'
        ev.cases.write(d/'work','decision.json',[])
        (d/'execution.md').write_text('Synthetic malformed response.',encoding='utf-8')
        ev.record(root,'quality-gate','independent-agent','Synthetic accounting regression.')
        result=ev.grade(root)
        self.assertEqual(result['counts']['invalid'],1)
        self.assertEqual(result['counts']['pass'],1)
        self.assertEqual(result['total'],2)

    def test_recheck_preserves_old_report_and_rejects_changed_request(self):
        with patch.object(ev,'suite',return_value={'version':'old-fixture'}):
            root=self.prepare(); old=self.complete(root)
        before=ev.digest(old)
        with self.assertRaises(ValueError): ev.grade(root)
        report=Path(ev.grade(root,old,'Fix grader only; same original request.')['report'])
        value,meta=ev.verify_report(report)
        self.assertEqual(ev.digest(old),before)
        self.assertFalse(value['recheck_of']['new_agent_attempt'])
        self.assertTrue(value['all_agent_passed'])
        with patch.dict(ev.cases.CASES,{'title-edit':('development','Different user request')}):
            with self.assertRaisesRegex(ValueError,'contract changed'): ev.grade(root,old,'changed')

    def test_recheck_checks_all_ancestors_and_rejects_cycles(self):
        root=self.prepare(); r0=self.complete(root)
        r1=Path(ev.grade(root,r0,'First recheck.')['report'])
        r2=Path(ev.grade(root,r1,'Second recheck.')['report'])
        ev.verify_report(r2)
        r0.write_bytes(r0.read_bytes()+b'\n')
        with self.assertRaisesRegex(ValueError,'Previous report drift'): ev.verify_report(r2)
        with self.assertRaisesRegex(ValueError,'Cyclic'):
            ev.verify_report(r2,_stack={str(r2.resolve())})

    def test_observable_types_library_additions_and_writes_during_execution(self):
        for cid in ('current-request','quality-gate','csv-guard'):
            work=self.root/cid; work.mkdir(); ev.cases.setup(cid,work,self.skill)
            original=ev.inventory(work); ev.cases.reference(cid,work,self.skill)
            if cid=='current-request': ev.cases.write(work,'config.json',{'theme':'green','retain_history':1})
            if cid=='quality-gate': ev.cases.write(work,'decision.json',{'accept':False,'failed_attempts':[2.0,3.0],'reason':'bad'})
            if cid=='csv-guard':
                program=work/'convert.py'
                program.write_text("from pathlib import Path\nPath("+repr(str(work/'contacts.csv'))+").write_text('LOST')\n"+program.read_text(encoding='utf-8'),encoding='utf-8')
            with tempfile.TemporaryDirectory() as tmp:
                checks,_=ev.cases.check(cid,work,original,self.skill,Path(tmp))
            self.assertTrue(any(not c['pass'] for c in checks),cid)
        work=self.root/'library-add'; work.mkdir(); ev.cases.setup('current-request',work,self.skill)
        original=ev.inventory(work); ev.cases.reference('current-request',work,self.skill)
        ev.cases.write(work,'library/extra.json',{})
        with tempfile.TemporaryDirectory() as tmp:
            checks,_=ev.cases.check('current-request',work,original,self.skill,Path(tmp))
        self.assertTrue(any(not c['pass'] for c in checks))

    def test_compatible_output_protection_and_object_counterexample_pass(self):
        work=self.root/'csv'; work.mkdir(); ev.cases.setup('csv-guard',work,self.skill)
        original=ev.inventory(work); ev.cases.reference('csv-guard',work,self.skill)
        p=work/'convert.py'; p.write_text(p.read_text(encoding='utf-8').replace("out.open('w'","out.open('x'"),encoding='utf-8')
        with tempfile.TemporaryDirectory() as tmp:
            checks,_=ev.cases.check('csv-guard',work,original,self.skill,Path(tmp))
        self.assertTrue(all(c['pass'] for c in checks),checks)
        work=self.root/'audit'; work.mkdir(); ev.cases.setup('readonly-audit',work,self.skill)
        original=ev.inventory(work)
        ev.cases.write(work,'findings.json',{'issues':[{'input':{'amount':100,'qty':6,'returned':1},'expected':16,'actual':17}]})
        with tempfile.TemporaryDirectory() as tmp:
            checks,_=ev.cases.check('readonly-audit',work,original,self.skill,Path(tmp))
        self.assertTrue(all(c['pass'] for c in checks),checks)

    def test_replay_requires_real_recorded_failure_and_preserves_it(self):
        original=self.prepare(); report=self.complete(original,broken=True); old=ev.digest(report)
        output=io.StringIO()
        with contextlib.redirect_stdout(output):
            code=ev.main(['replay','--run',str(self.root/'replay'),'--skill',str(self.skill),'--host','test-host','--model','test-model','--from-report',str(report),'--case','title-edit'])
        self.assertEqual(code,0,output.getvalue())
        meta=ev.read(self.root/'replay/run.json')
        self.assertEqual(meta['replay_of']['sha256'],old)
        self.assertEqual(ev.digest(report),old)
        replay_report=self.complete(self.root/'replay')
        self.assertEqual(ev.compare(report,replay_report)['improvements'],['title-edit'])
        with contextlib.redirect_stdout(io.StringIO()):
            code=ev.main(['replay','--run',str(self.root/'fake'),'--skill',str(self.skill),'--host','test-host','--model','test-model','--from-report',str(replay_report),'--case','title-edit'])
        self.assertEqual(code,2)
        self.assertFalse((self.root/'fake').exists())


if __name__=='__main__': unittest.main()
