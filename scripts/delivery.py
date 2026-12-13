"""One goal, one Yunshu task. Advance by compare-and-swap, inspect before replay."""
from __future__ import annotations

from argparse import Namespace
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import re
import time
import uuid

import delivery_checks as checks
import delivery_model as model

MAX_REPAIRS = 2
INSTRUCTIONS = {
    'expand':'保留已有检查，补验缺少的用户场景。',
    'prepare':'登记交付文件和独立验收计划。','gate':'重跑原项目最后一项检查。',
    'plan':'从原目标推导交付范围与验收要求。','cases':'独立设计正常、边界和失败样例。',
    'build':'按已确认接口生成交付文件。','test':'在禁网隔离环境逐例验收。',
    'review':'独立对照原目标、验收结果和当前实现。','repair':'定位失败原因，仅修改受影响文件。',
    'publish':'核对通过版本，交付到本项目输出目录。','host':'调用当前宿主的实际工具执行下一步。',
    'done':'从交付路径打开本版成果。'
}


def project_id(c, root, selected=None):
    profile=c.project_module().current(root,c.project_api(),selected)
    if profile:
        return c.identifier(profile['project'])
    # A replay can arrive while the first command is committing its receipt.
    # Only repeat the read. Never repeat a model call or a task write here.
    for attempt in range(11):
        try:
            board=c.task_board(Namespace(root=str(root),project=None,task=None))
        except c.YunshuError:
            if attempt==10 or not (root/'.yunshu/.yunshu.lock').exists():
                raise
        else:
            if not board.get('errors'):
                break
            c.require(attempt<10,'工单正在更新或历史不完整，请核对原单后再操作。')
        time.sleep(0.05)
    groups=board['groups']
    known={item['project'] for group in groups.values() for item in group}
    if selected:
        c.require(not known or selected in known,'项目标识与原任务不匹配。')
        return c.identifier(selected)
    if len(known)>1:
        entry=c.child(root,'项目入口.md')
        if entry.is_file() and entry.resolve()==entry and entry.stat().st_size<=256000:
            choices=re.findall(r'^默认项目编号 `([A-Za-z0-9_.-]+)`$',entry.read_text(encoding='utf-8-sig'),re.M)
            if len(choices)==1 and choices[0] in known:
                return c.identifier(choices[0])
    c.require(len(known)<=1,'当前目录包含多个项目，请指定原项目标识。')
    return next(iter(known),'local-'+c.digest(str(root))[:16])


def read(c,root,task):
    state=c.snapshots(root,task)[-1]
    c.require('delivery' in state, '请用原有 task recover 读取普通工单。')
    return state


def folder(c,root,task):
    path=c.child(root,'.yunshu/tasks/'+c.identifier(task)+'/delivery')
    c.require(path.resolve()==path,'回执目录已改变。')
    return path


def receipt(c,root,state,key):
    row=state['delivery']['records'][key]
    file=folder(c,root,state['task'])/(c.identifier(row['id'])+'.json')
    c.require(file.resolve()==file,'回执位置改变。')
    obj=c.read_json(file)
    c.require(obj.get('task')==state['task'] and obj.get('id')==row['id']
              and c.digest(obj)==row['digest'],'本次回执摘要不匹配。')
    return obj['result']


def status(c,root,state):
    d=state['delivery']
    issues=c.drift_issues(root,state)
    if d.get('recorded'):
        issues.extend(proof_issues(c,root,d))
    pending=d.get('pending')
    ready=pending and (folder(c,root,state['task'])/(pending['id']+'.json')).is_file()
    phase='paused' if d['paused'] else 'pending' if pending and not ready else state['phase']
    if issues:
        phase='changed'
    plan=d.get('plan')
    return {'task':state['task'],'project':state['project'],'snapshot':state['snapshot'],
            'goal':state['goal'],'phase':phase,'step':d['step'],'next':state['next_action'],
            'summary':state['summary'],'blockers':state['blockers'],'issues':issues,
            'plan':plan,'completed_milestones':len(d.get('recorded',[])),
            'planned_new_paths':state.get('path_tracking',{}).get('planned_new_paths',[]),
            'attempts':d['attempts'],'reused':d.get('reused'),'calls':d['calls'],
            'pending':pending,'receipt_ready':bool(ready),'tests':d.get('tests'),
            'delivered':state['phase']=='done' and not issues,
            'files':state['artifacts'] if state['phase']=='done' and not issues else []}


def save(c,root,head,d,summary,*,phase='execute',blockers=None,next_step=None,**extra):
    data={'phase':phase,'parent':head['snapshot'],'summary':summary,
          'next_action':next_step or INSTRUCTIONS[d['step']],**extra}
    if blockers is not None:
        data['blockers']=blockers
    item=c.commit_checkpoint(root,Namespace(task=head['task'],library=None),data,delivery=d)
    return c.organized_commit(item,root)


def new(c,root,args):
    goal=c.text_field(args.goal,'goal')
    c.require(len(goal)<=4000,'目标请限制在 4000 字以内。')
    project=project_id(c,root,args.project)
    req=c.text_field(args.request,'request')
    c.require(len(req)<=512,'请求标识过长。')
    key=c.digest([str(root),project,req])
    task='delivery-'+key[:24]
    plan=model.valid_plan(c.read_json(Path(args.input))) if args.input else None
    route=plan and plan['route']
    spec=c.digest([goal,plan])
    home=c.task_dir(root,task)
    if home.exists() and c.snapshot_files(home):
        head=read(c,root,task)
        c.require(head['delivery']['request']==key and head['delivery']['spec']==spec,
                  '同一请求编号已有其他目标或计划。')
        return head
    delivery={'schema':1,'request':key,'spec':spec,'owner':args.owner,'step':'plan' if not plan else 'prepare',
              'records':{},'calls':0,'attempts':0,'paused':False,'plan':plan,'recorded':[]}
    acceptance=plan['checks'] if plan else [goal]
    data=dict(project=project,goal=goal,acceptance=acceptance,domains=['software'],
              next_action='按原目标验收，先确定影响成品的关键条件。',
              authorization='当前项目内执行请求范围。外发、付费、主机安装和覆盖原件按用户实际授权处理。')
    with TemporaryDirectory() as tmp:
        path=Path(tmp)/'init.json'
        c.atomic_json(path,data)
        return c.task_init(Namespace(root=str(root),task=task,input=str(path),delivery=delivery))


def proof_issues(c,root,d):
    issues=[]
    for milestone in d['recorded']:
        for item in milestone['files']+[milestone['proof']]:
            try:
                if c.artifact(root,item['path'])!=item:
                    issues.append({'path':item['path'],'reason':'已验收版本发生变化'})
            except (OSError,ValueError,c.YunshuError) as exc:
                issues.append({'path':item['path'],'reason':str(exc)})
    return issues


def previous_success(c,root,head):
    groups=c.task_board(Namespace(root=str(root),project=head['project'],task=None))['groups']
    for row in reversed(groups['completed']):
        if row['goal']!=head['goal'] or row['task']==head['task']:
            continue
        old=c.snapshots(root,row['task'])[-1]
        d=old.get('delivery')
        if not d or d['spec']!=head['delivery']['spec'] or d['plan']['route'] not in checks.IMAGES:
            continue
        if c.drift_issues(root,old):
            continue
        try:
            f=receipt(c,root,old,'build')['files']
            cases=receipt(c,root,old,'cases')['cases']
            tests=receipt(c,root,old,'test')
            if (c.digest(f)==tests['files_sha256'] and c.digest(cases)==tests['cases_sha256']
                    and tests['status']=='pass' and receipt(c,root,old,'review')['accepted']):
                return old
        except (KeyError,OSError,ValueError,c.YunshuError):
            continue
    return None


def prepare(c,root,head,d):
    plan=d['plan']
    if plan['route']=='host':
        d['step']='host'
        return save(c,root,head,d,'已按实际使用方式拆分任务。',phase='plan',
                    next_step=plan['milestones'][0]['work'],planned_new_paths=[])
    prefix='output/云舒交付-'+head['task'][9:]
    c.require(not c.child(root,prefix).exists(),'目标输出目录已存在，请核对原任务。')
    d['prefix']=prefix
    d['step']='test' if d.get('reused') else 'cases'
    return save(c,root,head,d,'已确定交付接口和独立验收项。',phase='plan',
                planned_new_paths=[prefix+'/'+n for n in [*plan['files'],'验收记录.json']])


def context(c,root,head,d):
    stage=d['step']
    source={'goal':head['goal']}
    if stage=='plan':
        profile=c.project_module().current(root,c.project_api(),head['project'])
        if profile:
            source['project']={k:profile[k] for k in ('purpose','success','constraints','non_goals') if k in profile}
        return source
    source['plan']=d['plan']
    if stage=='expand':
        source['cases']=receipt(c,root,head,'cases')['cases']
        source['missing_evidence']=d['failure']
    if stage=='review':
        source['expanded']=bool(d.get('expanded'))
    if stage in ('repair','review'):
        source['files']=receipt(c,root,head,'build')['files']
        source['test']=receipt(c,root,head,'test')
        source['cases']=receipt(c,root,head,'cases')['cases']
        if stage=='repair' and d.get('failure'):
            source['failure']=d['failure']
    return source


def run_step(c,root,head,d):
    stage=d['step']
    if stage=='test':
        files=receipt(c,root,head,'build')['files']
        cases=receipt(c,root,head,'cases')['cases']
        return {'value':checks.run(c,d['plan']['route'],files,cases)}
    response=model.propose(stage,context(c,root,head,d))
    if stage=='repair':
        original=receipt(c,root,head,'build')['files']
        by_name={f['name']:f for f in response['value']['files']}
        response['value']['files']=[by_name.get(f['name'],f) for f in original]
        checks.valid_files(response['value']['files'],d['plan']['files'])
    return response


def reconcile(c,root,head,d,op,record):
    expected={'id':op['id'],'source':op['source'],'stage':d['step'],'task':head['task']}
    c.require(all(record.get(k)==v for k,v in expected.items()),'回执不属于当前任务、操作和版本。')
    d.pop('pending')
    stage=d['step']
    if 'error' in record:
        reason=record['error']
        d['error_op']=op['id']
        return save(c,root,head,d,'本轮没有产生可交付的结果。',phase='blocked',
                    blockers=[reason],next_step='核对本轮原因，明确继续后再试。')
    v=record['result']
    key={'expand':'cases','repair':'build'}.get(stage,stage)
    d['records'][key]=dict(id=op['id'],digest=c.digest(record))
    phase='execute'
    reason=None
    if stage=='plan':
        d['plan']=model.valid_plan(v)
        d['step']='prepare'
    elif stage in ('cases','expand'):
        if stage=='expand':
            d['expanded']=True
        checks.cases_for(d['plan'],v)
        d['step']='test' if 'build' in d['records'] else 'build'
    elif stage in ('build','repair'):
        d['attempts']+=1
        d['step']='test'
        d['change']=v['reason'][:900]
    elif stage=='test':
        d['tests']={k:v[k] for k in ('tests','passed','status')}
        phase='verify'
        if v['status']=='pass':
            d['step']='review'
        elif v['status']=='fail':
            reason=v['output'][-1600:] or '未通过独立验收。'
        else:
            issue='隔离环境未能运行检查。'+v['output'][-600:]
            return save(c,root,head,d,issue,phase='blocked',blockers=[issue])
    elif stage=='review':
        if v['accepted']:
            d['step']='publish'
        else:
            reason=v['reason'][:800]+' '+str(v['unmet'])[:800]
    if reason:
        d['failure']=reason
        if stage=='review' and v.get('action')=='expand':
            if d.get('expanded'):
                return save(c,root,head,d,'独立复核仍缺少验收证据，保留当前实现。',phase='blocked',
                            blockers=[reason],next_step='结合原始验收项目复查缺口。')
            d['step']='expand'
            return save(c,root,head,d,'独立复核要求补充检查，保留当前实现。',phase='verify')
        d['step']='repair'
        if d['attempts']>=1+MAX_REPAIRS:
            return save(c,root,head,d,'已到自动返工上限，保留当前版本和失败证据。',phase='blocked',
                        blockers=[reason],next_step='沿原单检查失败证据，调整方案后再推进。')
    if d['step']=='prepare' and not d['paused']:
        return prepare(c,root,head,d)
    return save(c,root,head,d,('已暂停。' if d['paused'] else '')+{
        'plan':'已完成规划。','cases':'已固定独立样例。','expand':'已追加新样例。','build':'首版已生成。','repair':'已按失败证据返工。',
        'test':'独立运行通过。' if not reason else '运行失败，已保留原检查。','review':'独立复核通过。' if not reason else '复核发现缺项。'
    }[stage],phase=phase,next_step='继续时核对本次回执。' if d['paused'] else None)


def perform(c,root,head,d):
    op=d.get('pending')
    claimed=not op
    if claimed:
        op={'id':uuid.uuid4().hex,'source':head['snapshot'],'stage':d['step'],'pid':os.getpid()}
        d['pending']=op
        if d['step']!='test':
            d['calls']+=1
        head=save(c,root,head,d,INSTRUCTIONS[d['step']],next_step='先核对本轮结果，避免重复执行。')
    path=folder(c,root,head['task'])/(op['id']+'.json')
    if claimed:
        record={**op,'task':head['task']}
        try:
            result=run_step(c,root,head,d)
            record.update(result=result['value'],usage={k:v for k,v in result.items() if k!='value'})
        except (RuntimeError,ValueError,KeyError,TypeError,OSError,c.YunshuError) as exc:
            record['error']=str(exc)[:800] or type(exc).__name__
        c.atomic_json(path,record,immutable=True)
        head=read(c,root,head['task'])
        d=deepcopy(head['delivery'])
        if d.get('pending')!=op:
            return head
    if not path.is_file():
        return head
    return reconcile(c,root,head,d,op,c.read_json(path))


def publish(c,root,head,d):
    files=receipt(c,root,head,'build')['files']
    check=receipt(c,root,head,'test')
    review=receipt(c,root,head,'review')
    cases=receipt(c,root,head,'cases')['cases']
    c.require(review['accepted'] and check['status']=='pass' and check['passed']==len(cases)
              and c.digest(files)==check['files_sha256'] and c.digest(cases)==check['cases_sha256'],
              '验收未绑定到这批交付文件。')
    payload={item['name']:item['text'].encode() for item in files}
    report={'task':head['task'],'goal':head['goal'],'plan':d['plan'],'cases':cases,'checks':check,
            'review':review,'repairs':max(0,d['attempts']-1),
            'artifacts':{n:sha256(raw).hexdigest() for n,raw in payload.items()}}
    payload['验收记录.json']=c.canonical(report)+b'\n'
    destination=c.child(root,d['prefix'])
    c.require(destination.resolve()==destination,'交付目录已改变。')
    with c.locked(c.task_dir(root,head['task'])):
        c.require(read(c,root,head['task'])['snapshot']==head['snapshot'],'原单已暂停或更新。')
        if not destination.exists():
            destination.parent.mkdir(parents=True,exist_ok=True)
            staging=folder(c,root,head['task'])/('export-'+uuid.uuid4().hex)
            staging.mkdir()
            try:
                for name,body in payload.items():
                    (staging/name).write_bytes(body)
                staging.rename(destination)
            finally:
                if staging.exists():
                    for filename in payload:
                        (staging/filename).unlink(missing_ok=True)
                    staging.rmdir()
        c.require({p.name for p in destination.iterdir()}==set(payload)
                  and all((destination/n).resolve()==destination/n and (destination/n).read_bytes()==b
                          for n,b in payload.items()), '交付目录与已验收版本不一致，已保留现有文件。')
    paths=[d['prefix']+'/'+f['name'] for f in files]
    proof=d['prefix']+'/验收记录.json'
    d['recorded']=[{'files':[{'path':path,'sha256':report['artifacts'][Path(path).name]} for path in paths],
                    'proof':{'path':proof,'sha256':sha256(payload['验收记录.json']).hexdigest()},
                    'method':f"原目标独立复核与 {len(cases)} 个离线输入输出检查。"}]
    return finish(c,root,head,d)


def finish(c,root,head,d):
    issues=proof_issues(c,root,d)
    c.require(not issues,'已有验收的文件发生变化，请复验。')
    paths=list(dict.fromkeys(item['path'] for step in d['recorded'] for item in step['files']))
    verification=[dict(artifact=row['proof']['path'],result='pass',method=row['method']) for row in d['recorded']]
    extra={}
    policy=head.get('completion_gate')
    if policy:
        kind='node' if policy.get('kind')=='node-test' else 'python'
        gate=c.task_gate(Namespace(root=str(root),task=head['task'],parent=head['snapshot'],
                                   artifact=paths,isolation_image=checks.IMAGES[kind]))
        if not gate['passed']:
            d['step']='gate'
            return save(c,root,head,d,'项目原验收未通过。',phase='blocked',
                        blockers=['重新核对项目原验收。'],next_step='核对项目检查失败记录，修复后重验。')
        extra['gate_receipt']=gate['receipt']
    d['step']='done'
    return save(c,root,head,d,'已按原目标验收并读回本版成果。',phase='done',blockers=[],
                artifacts=paths,verification=verification,acceptance_met=head['acceptance'],
                learning='任务保留本版交付、实际检查和返工依据。相同目标复用前重验。',**extra)


def record(c,root,head,d,item):
    c.require(d['step']=='host' and not d['paused'],'当前步骤不能提交现场回执。')
    plan=d['plan']
    index=len(d['recorded'])
    c.require(index<len(plan['milestones']) and item.get('milestone')==index+1,'须按原计划核对本步。')
    c.require(item.get('parent')==head['snapshot'] and item.get('task')==head['task'],'现场回执的原任务或版本不符。')
    proof=c.artifact(root,item['proof'])
    evidence=c.read_json(c.child(root,proof['path'],exists=True))
    c.require(evidence.get('task')==head['task'] and evidence.get('parent')==head['snapshot']
              and evidence.get('milestone')==index+1 and evidence.get('result') in ('pass','fail'),
              '验收报告不属于对应任务、版本和步骤。')
    method=c.text_field(evidence.get('method'),'method')
    if evidence['result']=='fail':
        error=c.text_field(evidence.get('failure'),'failure')
        return save(c,root,head,d,'本步验收失败，保留其余已验证结果。',phase='blocked',
                    blockers=[error],next_step=plan['milestones'][index]['work'],
                    verification=[dict(artifact=proof['path'],result='fail',method=method)])
    c.require(evidence.get('observed') and isinstance(evidence.get('files'),list) and evidence['files'],
              '缺少实际操作结果或本步成果。')
    c.require(evidence.get('condition')==plan['milestones'][index]['proof'],'验收条件与原计划不一致。')
    files=[c.artifact(root,f['path']) for f in evidence['files']]
    c.require(evidence['files']==files and proof not in files,'当前成果与现场回执不符。')
    c.require(not proof_issues(c,root,d),'前序成果发生变化。')
    d['recorded'].append({'files':files,'proof':proof,'method':method})
    if index+1==len(plan['milestones']):
        c.require(evidence.get('checks')==plan['checks'],'最后一步须复核所有原始要求。')
        return finish(c,root,head,d)
    return save(c,root,head,d,'第 '+str(index+1)+' 步已核对。',phase='verify',blockers=[],
                next_step=plan['milestones'][index+1]['work'],
                artifacts=[f['path'] for row in d['recorded'] for f in row['files']],
                verification=[dict(artifact=row['proof']['path'],result='pass',method=row['method'])
                              for row in d['recorded']])


def advance(c,root,head):
    d=deepcopy(head['delivery'])
    if head['phase'] in ('done','blocked') or d['paused'] or d['step']=='host':
        return head
    if d.get('pending'):
        return perform(c,root,head,d)
    if d['step']=='plan':
        old=previous_success(c,root,head)
        if old:
            d.update(reused=old['task'],plan=old['delivery']['plan'],attempts=1)
            for stage in ('build','cases'):
                rec={'id':uuid.uuid4().hex,'source':old['snapshot'],'stage':stage,'task':head['task'],
                     'result':receipt(c,root,old,stage)}
                c.atomic_json(folder(c,root,head['task'])/(rec['id']+'.json'),rec,immutable=True)
                d['records'][stage]=dict(id=rec['id'],digest=c.digest(rec))
            return prepare(c,root,head,d)
    if d['step']=='gate':
        return finish(c,root,head,d)
    if d['step']=='prepare':
        return prepare(c,root,head,d)
    if d['step']=='publish':
        return publish(c,root,head,d)
    return perform(c,root,head,d)


def command(c,args):
    root=c.root_path(args.root)
    c.require(root.is_dir(),'项目目录不存在。')
    if args.action=='start':
        return status(c,root,new(c,root,args))
    if args.action=='adopt':
        head=c.snapshots(root,c.identifier(args.task))[-1]
        c.require(head['snapshot']==args.parent and head['project']==args.project and
                  'delivery' not in head and head['phase'] in ('frame','plan','execute') and
                  not head['blockers'] and not c.drift_issues(root,head),
                  '请先核对原任务版本、当前产物、在途操作与阻塞项。')
        c.require(args.input and not head.get('evidence_required'),'需要完整计划。带专项证据要求的任务沿原流程。')
        plan=model.valid_plan(c.read_json(Path(args.input)))
        c.require(plan['route']=='host' and plan['checks']==head['acceptance'],'保留原单全部验收条件。')
        d=dict(schema=1,step='host',spec=c.digest([head['goal'],plan]),plan=plan,recorded=[],
               pending=None,calls=0,attempts=0,paused=False,records={},owner=None)
        current=save(c,root,head,d,'已沿原工单接入现场验收。',phase=head['phase'],
                     next_step=plan['milestones'][0]['work'],
                     planned_new_paths=head.get('path_tracking',{}).get('planned_new_paths',[]))
        return status(c,root,current)
    head=read(c,root,c.identifier(args.task))
    if args.owner:
        c.require(head['delivery'].get('owner')==args.owner,'请在创建该目标的原主会话操作。')
    if args.project:
        c.require(head['project']==args.project,'当前任务不属于该项目。')
    if args.action=='status':
        return status(c,root,head)
    c.require(head['snapshot']==args.parent,'原任务版本已改变，请读取最新状态。')
    c.require(head['phase']!='done','本次任务已经交付。')
    d=deepcopy(head['delivery'])
    if args.action=='pause':
        if not d['paused']:
            d['paused']=True
            head=save(c,root,head,d,'已暂停后续步骤。在途操作保留原编号。',phase=head['phase'],
                       next_step='核对原操作后继续。')
    elif args.action=='resume':
        c.require(d['paused'] or head['phase']=='blocked','目标没有暂停或受阻。')
        if d['step']=='repair' and 'cases' in d['records']:
            frozen=receipt(c,root,head,'cases')
            if d.get('tests',{}).get('status')=='pass' and 'review' in d['records']:
                review=receipt(c,root,head,'review')
                if 'action' not in review:
                    d['step']='review'
            if any('\0' in f['text'] for case in frozen['cases'] for f in case['inputs']+case['outputs']):
                d['step']='cases'
                d['invalid_cases']=d['records'].pop('cases')
                d.pop('failure',None)
                d.pop('tests',None)
        c.require(d['step']!='repair' or d['attempts']<1+MAX_REPAIRS,
                  '返工已到上限，需先复核失败证据和方案。')
        d['paused']=False
        head=save(c,root,head,d,'已恢复原任务。',blockers=[],
                  next_step='核对原操作结果。' if d.get('pending') else
                  d['plan']['milestones'][len(d['recorded'])]['work'] if d['step']=='host'
                  else INSTRUCTIONS[d['step']])
    elif args.action=='recover-test':
        op=d.get('pending')
        c.require(op and op['stage']=='test' and not d['paused'],'仅可核对中断的离线检查。')
        path=folder(c,root,head['task'])/(op['id']+'.json')
        if not path.exists():
            c.require(not alive(op['pid']),'检查仍在运行，请等原回执。')
            data=run_step(c,root,head,d)
            c.atomic_json(path,{**op,'task':head['task'],'result':data['value']},immutable=True)
        head=perform(c,root,head,d)
    elif args.action in ('register','recheck'):
        c.require(d.get('plan') and d['plan']['route']=='host' and d['step'] in ('gate','host')
                  and not d['paused'] and args.input,'需要原项目和操作清单。')
        payload=c.read_json(Path(args.input))
        c.require(payload.get('parent')==head['snapshot'] and payload.get('task')==head['task'],'操作针对旧版本。')
        if args.action=='register':
            paths=c.strings(payload['paths'],'paths')
            head=save(c,root,head,d,'已核对本单交付路径。',phase=head['phase'],
                      planned_new_paths=paths,next_step=head['next_action'])
        else:
            index=payload.get('milestone')
            c.require(type(index) is int and 1<=index<=len(d['recorded']),'该步骤尚未验收。')
            reason=c.text_field(payload.get('reason'),'reason')
            d['recorded']=d['recorded'][:index-1]
            c.require(not proof_issues(c,root,d),'前序成果已经变化，请从最早受影响的一步重验。')
            d['step']='host'
            head=save(c,root,head,d,'从第 '+str(index)+' 步重新验收。'+reason,blockers=[],
                      artifacts=[f['path'] for row in d['recorded'] for f in row['files']],
                      next_step=d['plan']['milestones'][index-1]['work'])
    elif args.action=='record':
        c.require(args.input,'需要现场验收记录。')
        head=record(c,root,head,d,c.read_json(Path(args.input)))
    else:
        for _ in range(20 if args.action=='run' else 1):
            updated=advance(c,root,head)
            if updated['snapshot']==head['snapshot']:
                break
            head=updated
    return status(c,root,head)


def alive(pid):
    if type(pid) is not int or pid<=0:
        return True
    if os.name=='nt':
        import ctypes
        dll=ctypes.WinDLL('kernel32',use_last_error=True)
        dll.OpenProcess.restype=ctypes.c_void_p
        handle=dll.OpenProcess(0x1000,False,pid)
        if handle:
            dll.CloseHandle(ctypes.c_void_p(handle))
            return True
        return ctypes.get_last_error()!=87
    try:
        os.kill(pid,0)
    except ProcessLookupError:
        return False
    return True
