"""End-to-end state and evidence tests without a live model or user data."""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import yunshu as c
import delivery as dl
import delivery_checks as checks
import delivery_model as model
import yunshu_mcp as mcp


def plan(route='python'):
    return dict(name='测试工具',route=route,interface='stdin -> stdout',checks=['正确输出'],
                milestones=[dict(work='创建',proof='读回文件'),dict(work='实测',proof='打开使用')],
                files=[] if route=='host' else ['main.py','使用说明.md'],risk='误用旧结果')


def cases():
    return [dict(kind=k,criterion=1,inputs=[],outputs=[],exit=0,args=[],stdin=t,stdout=t,stderr_contains='',absent=[])
            for k,t in zip(('normal','boundary','negative'),('9','0','-1'))]


class TestDelivery(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.agent={'root':str(self.root),'project':'qa'}
        self.called=[]
        self.failures=0
        self.out=None
        for obj,name,method in ((model,'propose',self.propose),(checks,'run',self.check)):
            p=patch.object(obj,name,method)
            p.start()
            self.addCleanup(p.stop)

    def propose(self,stage,context):
        self.called.append(stage)
        if stage=='repair':
            return {'value':{'files':[{'name':'main.py','text':'print(input())'}],'reason':'按原样例修复'}}
        if stage=='review':
            return {'value':{'accepted':True,'reason':'已对照目标','unmet':[],'action':'pass'}}
        if stage=='expand':
            updated=cases()
            updated.append({**updated[-1],'stdin':'-2','stdout':'-2'})
            return {'value':{'cases':updated}}
        if stage=='build':
            return {'value':{'reason':'按接口生成','files':[{'name':'main.py','text':'print(input())\n'},
                                                    {'name':'使用说明.md','text':'操作说明'}]}}
        if stage=='cases':
            return {'value':{'cases':cases()}}
        return {'value':plan()}

    def check(self,api,runtime,files,examples):
        self.called.append('test')
        self.failures-=1
        return {'tests':len(examples),'passed':len(examples)-int(self.failures>=0),
                'status':'fail' if self.failures>=0 else 'pass','output':'模拟失败输入',
                'files_sha256':api.digest(files),'cases_sha256':api.digest(examples)}

    def action(self,action,payload=None,**params):
        data=dict(self.agent,action=action)
        if action=='start':
            data.update(request='origin',goal='新建离线汇总工具')
        else:
            data.update(task=self.out['task'],parent=self.out['snapshot'])
        if payload:
            data['payload']=json.dumps(payload,ensure_ascii=False)
        self.out=mcp.handle('delivery',{**data,**params},[self.root],None)
        return self.out

    def run_to_stop(self):
        for i in range(22):
            self.action('advance')
            if self.out['phase'] in ('done','blocked'):
                return
        self.fail('runner never stopped')

    def test_repair_frozen_inputs_replay_and_reuse(self):
        self.failures=1
        first=self.action('start')
        self.assertEqual(self.action('start')['snapshot'], first['snapshot'])
        with self.assertRaises(c.YunshuError):
            self.action('start',goal='换目标')
        self.action('advance')
        with self.assertRaises(c.YunshuError):
            self.action('advance',parent=first['snapshot'])
        self.run_to_stop()
        self.assertTrue(self.out['delivered'])
        self.assertEqual(self.called,['plan','cases','build','test','repair','test','review'])
        self.assertEqual(self.out['tests']['passed'],3)
        old=self.out
        self.called.clear()
        self.action('start',request='another')
        self.run_to_stop()
        self.assertEqual(self.out['reused'],first['task'])
        self.assertEqual(self.called,['test','review'])
        second=self.out
        (self.root/old['files'][0]['path']).write_text('changed')
        self.assertFalse(self.action('status',task=first['task'])['delivered'])
        self.action('start',request='third')
        self.action('advance')
        self.assertEqual(self.out['reused'],second['task'])
        (self.root/second['files'][0]['path']).write_text('changed')
        self.action('start',request='fourth')
        self.action('advance')
        self.assertIsNone(self.out['reused'])

    def test_stop_and_unknown_operation(self):
        self.action('start')
        paused=self.action('pause')
        self.assertEqual(self.action('advance')['snapshot'],paused['snapshot'])
        self.action('resume')
        with patch.object(model,'propose',side_effect=KeyboardInterrupt()):
            with self.assertRaises(KeyboardInterrupt):
                self.action('advance')
        item=self.action('status')
        self.assertEqual(self.action('advance')['pending'],item['pending'])
        self.assertEqual(self.called,[])
        with self.assertRaises(c.YunshuError):
            self.action('recover-test')

    def test_fixed_repair_budget(self):
        self.action('start')
        self.failures=20
        self.run_to_stop()
        self.assertEqual(self.out['phase'],'blocked')
        with self.assertRaises(c.YunshuError):
            self.action('resume')
        self.assertFalse(self.out['delivered'])
        self.assertEqual(self.called.count('repair'),2)

    def test_review_only_expands_checks(self):
        self.action('start')
        real=self.propose
        def ask(stage,req):
            if stage=='review' and not req['expanded']:
                return {'value':{'accepted':False,'action':'expand','reason':'缺少边界检查','unmet':['负值']}}
            return real(stage,req)
        with patch.object(model,'propose',ask):
            self.run_to_stop()
        self.assertTrue(self.out['delivered'])
        self.assertEqual(self.out['tests']['passed'],4)
        self.assertNotIn('repair',self.called)
        self.assertEqual(self.called.count('test'),2)

    def proof(self,index,path,condition,wrong=False):
        proof='proof-'+str(index)+'.json'
        data=dict(parent=self.out['snapshot'],task=self.out['task'],milestone=index)
        evidence=dict(data,result='pass',method='实际读回',files=[c.artifact(self.root,path)],
                      condition=condition,observed='实际输出',checks=['正确输出'])
        if wrong:
            evidence['files'][0]['sha256']='a'*64
        (self.root/proof).write_text(json.dumps(evidence),encoding='utf8')
        return self.action('record',dict(data,proof=proof))

    def test_host_recheck_and_version_bindings(self):
        self.action('start',plan('host'))
        self.action('advance')
        self.action('register',dict(task=self.out['task'],parent=self.out['snapshot'],
                                   paths=['one.txt','two.txt','proof-1.json','proof-2.json']))
        (self.root/'one.txt').write_text('A')
        with self.assertRaises(c.YunshuError):
            self.proof(1,'one.txt','读回文件',True)
        self.proof(1,'one.txt','读回文件')
        (self.root/'one.txt').write_text('B')
        (self.root/'two.txt').write_text('2')
        with self.assertRaises(c.YunshuError):
            self.proof(2,'two.txt','打开使用')
        self.action('recheck',dict(task=self.out['task'],parent=self.out['snapshot'],milestone=1,reason='版本更新'))
        self.proof(1,'one.txt','读回文件')
        self.proof(2,'two.txt','打开使用')
        self.assertTrue(self.out['delivered'])
        self.assertEqual(len(self.out['files']),2)

    def test_boundaries(self):
        for f in ['../bad.py','COM1.txt','C:/bad.txt','verify.py','file:ads.txt','NUL.mjs']:
            with self.assertRaises(ValueError):
                checks.filename(f)
        with self.assertRaises(ValueError):
            checks.valid_files([{'name':'test.csv','text':'\0'}])
        with self.assertRaises(ValueError):
            checks.cases_for(plan(),dict(cases=cases()[:2]))
        self.assertTrue(dl.alive(os.getpid()))

    def test_shared_root_needs_explicit_project(self):
        board={'groups':{'completed':[{'project':'legacy'}],'pending':[{'project':'current'}]}}
        with patch.object(c,'task_board',return_value=board):
            with self.assertRaises(c.YunshuError):
                dl.project_id(c,self.root)
            entry=self.root/'项目入口.md'
            entry.write_text('默认项目编号 `unknown`',encoding='utf8')
            with self.assertRaises(c.YunshuError):
                dl.project_id(c,self.root)
            entry.write_text('默认项目编号 `current`',encoding='utf8')
            self.assertEqual(dl.project_id(c,self.root),'current')
            self.assertEqual(dl.project_id(c,self.root,'legacy'),'legacy')

    def test_replay_during_commit_only_repeats_read(self):
        first=self.action('start')
        args=argparse.Namespace(action='start',root=str(self.root),project=None,owner=None,
                                goal=first['goal'],request='origin',input=None)
        lock=c.locked(self.root/'.yunshu')
        lock.__enter__()
        with patch.object(dl.time,'sleep',side_effect=lambda _:lock.__exit__(None,None,None)):
            after=dl.command(c,args)
        self.assertEqual(first['snapshot'],after['snapshot'])
        self.assertEqual(self.called,[])
        self.assertEqual(len(c.snapshots(self.root,first['task'])),1)

    @unittest.skipUnless(os.environ.get('YUNSHU_MCP_TEST_IMAGE'),'needs Docker')
    def test_real_frozen_examples(self):
        from importlib import reload
        # Reload only in this test to exercise the actual isolated runner.
        real=reload(checks)
        for runtime,program in [('python','print(input())'),('node',"import fs from 'node:fs';console.log(fs.readFileSync(0,'utf8'))")]:
            files=[dict(name=real.ENTRY[runtime],text=program)]
            self.assertEqual(real.run(c,runtime,files,cases())['passed'],3)
            bad=cases()
            bad[1]['stdout']='wrong'
            self.assertEqual(real.run(c,runtime,files,bad)['status'],'fail')
