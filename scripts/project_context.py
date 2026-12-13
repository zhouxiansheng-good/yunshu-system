"""Project-owned long-lived context; reuses Yunshu's snapshots, paths and locks.
No autonomous actions, stage promotion, global score, or second task tracker."""
from pathlib import Path

FOCI = ('explore', 'deliver', 'sustain', 'retire')
STATUSES = ('unknown', 'developing', 'verified', 'at_risk', 'not_applicable')
UNLOADED = object()


def directory(root, api):
    return api.child(root, '.yunshu/project')


def history(root, api):
    entries = []
    for path in api.snapshot_files(directory(root, api)):
        value = api.read_snapshot(root, path)
        seq = value.get('seq')
        api.require(type(seq) is int and seq == len(entries), 'Project history gap or fork.')
        api.require(value.get('schema') == 1 and value.get('root') == str(root), 'Project context belongs to another root/schema.')
        api.require(value.get('parent') == (entries[-1]['snapshot'] if entries else None), 'Project parent mismatch.')
        if entries: api.require(value.get('project') == entries[0]['project'], 'Project identity changed.')
        entries.append(value)
    return entries


def current(root, api, project=None, required=False):
    entries = history(root, api)
    if not entries:
        api.require(not required, 'Project context is missing; initialize explicitly after reading the existing project.')
        return None
    value = entries[-1]
    api.require(project is None or value['project'] == project, 'Project ID does not match this root.')
    return value


def role_id(value, api):
    api.require(isinstance(value,str) and api.re.fullmatch(r'[a-z][a-z0-9]*(?:-[a-z0-9]+)*',value) and len(value)<=40,
        'Knowledge role must be 1-40 lowercase letters/digits separated by hyphens.')
    return value


def knowledge(root, rows, api):
    api.require(isinstance(rows,list), 'knowledge must be an array of paths or {role,path} entries.')
    result=[]; roles=set(); paths=set()
    for row in rows:
        if isinstance(row,str):
            record=api.artifact(root,row)
            # Legacy string entries retain their shape and order.
            api.require(record['path'] not in paths, 'Duplicate knowledge path.')
            paths.add(record['path'])
        else:
            api.require(isinstance(row,dict) and set(row)=={'role','path'}, 'Knowledge entry requires exactly role/path.')
            role=role_id(row['role'],api)
            api.require(role not in roles,'Duplicate knowledge role.'); roles.add(role)
            record={'role':role,**api.artifact(root,row['path'])}
        result.append(record)
    return result


def normalize(root, data, previous, api):
    allowed = {'purpose','success','constraints','non_goals','focus','focus_reason','knowledge','observations','intervention','parent','reason','completion_gate'}
    api.require(not set(data)-allowed, 'Unknown project fields: ' + ', '.join(sorted(set(data)-allowed)))
    result = {}
    for name in ('purpose','focus_reason'):
        result[name] = api.text_field(data.get(name, (previous or {}).get(name)), name)
    for name in ('success','constraints','non_goals'):
        result[name] = api.strings(data.get(name, (previous or {}).get(name, [])), name, nonempty=name=='success')
    result['focus'] = data.get('focus', (previous or {}).get('focus'))
    api.require(result['focus'] in FOCI, 'focus must be explore/deliver/sustain/retire; choose from actual circumstances, not age.')
    # Omitted evidence retains its original hash. Only explicitly submitted observations rebind evidence.
    if 'knowledge' in data or previous is None:
        result['knowledge'] = knowledge(root,data.get('knowledge', []),api)
    else: result['knowledge'] = previous['knowledge']
    if 'observations' not in data and previous is not None:
        result['observations'] = previous['observations']
    else:
        rows = data.get('observations', [])
        api.require(isinstance(rows,list) and len(rows)<=12, 'observations must be an array of at most 12 relevant capabilities.')
        result['observations'] = []; seen=set()
        for row in rows:
            api.require(isinstance(row,dict) and not set(row)-{'id','area','status','finding','evidence','recheck_when'}, 'Invalid observation fields.')
            key=api.identifier(row.get('id')); api.require(key not in seen, 'Duplicate observation ID.'); seen.add(key)
            status=row.get('status'); api.require(status in STATUSES, 'Unknown observation status.')
            evidence=[api.artifact(root,p) for p in api.strings(row.get('evidence',[]),'evidence')]
            api.require(status!='verified' or evidence, 'Verified observation requires actual evidence files and tested dependencies.')
            result['observations'].append({'id':key,'area':api.text_field(row.get('area'),'area'),'status':status,
                'finding':api.text_field(row.get('finding'),'finding'),'evidence':evidence,
                'recheck_when':api.text_field(row.get('recheck_when'),'recheck_when')})
    intervention=data.get('intervention',(previous or {}).get('intervention'))
    if intervention is not None:
        fields={'need','action','success_signal','stop_when','budget','review_when'}
        api.require(isinstance(intervention,dict) and set(intervention)==fields, 'intervention requires need/action/success_signal/stop_when/budget/review_when, or null.')
        intervention={k:api.text_field(intervention[k],k) for k in sorted(fields)}
    result['intervention']=intervention
    if 'completion_gate' in data:
        raw_gate = data['completion_gate']
        if raw_gate is not None:
            result['completion_gate'] = api.gate_module().normalize(root, raw_gate, api)
    elif previous and 'completion_gate' in previous:
        result['completion_gate'] = previous['completion_gate']
    api.require(len(api.canonical(result).decode('utf-8'))<=10000, 'Project context exceeds 10000 characters; link detailed project knowledge instead of copying it.')
    return result


def view(root, value, api):
    stale=[]
    def fresh(record):
        try: valid=api.artifact(root,record['path'])['sha256']==record['sha256']
        except (api.YunshuError,OSError): valid=False
        if not valid and record['path'] not in stale: stale.append(record['path'])
        return valid
    for record in value['knowledge']: fresh(record)
    observations=[]
    for row in value['observations']:
        checks=[fresh(r) for r in row['evidence']]
        observations.append({**row,'effective_status':row['status'] if all(checks) else 'stale'})
    return {'profile':value,'observations':observations,'stale_files':stale,
        'evidence_notice':'状态来自记录者判断；文件哈希仅检查漂移，不认证语义。verified 只覆盖列明条件，环境或复查触发发生后需重新验证。'}


def support(root, project, api, *, value=UNLOADED):
    if value is UNLOADED: value=current(root,api,project)
    if value is None:
        return {'state':'unregistered','next':'先读取现有目标与产物；持续或跨任务项目按 workflows/cultivate.md 建立项目约定。一次性小修改无需建档，不把既有项目当成新项目。'}
    status=view(root,value,api)
    risky=[x['id'] for x in status['observations'] if x['effective_status']=='at_risk']
    unknown=[x['id'] for x in status['observations'] if x['effective_status'] in ('unknown','developing')]
    if value['focus']=='retire':
        attention='close'; action='依据当前授权核对交接、数据保全和退出条件；关闭或冻结不等于自动删除、发布或停止服务。'
    elif risky:
        attention='stabilize'; action='先处理影响当前目标的已知风险并验证恢复，再判断是否扩展。'
    elif status['stale_files']:
        attention='revalidate'; action='保留现场，核对变化与复查条件；旧通过不作当前保证，重新取证后显式更新。'
    elif value['focus']=='explore':
        attention='experiment'; action='选择当前最影响结果的不确定性，做有预算、成功信号和停止条件的小实验。'
    else:
        attention='maintain' if value['focus']=='sustain' else 'deliver'
        action='按当前请求完成最小有用增量，保留已有约束与验证；达到目标即可收尾，不强制扩张。'
    return {'state':'registered','snapshot':value['snapshot'],'project':value['project'],
        **({'completion_gate': value['completion_gate']} if 'completion_gate' in value else {}),
        **{k:value[k] for k in ('purpose','success','constraints','non_goals','focus','focus_reason','intervention')},
        'knowledge':value['knowledge'],'observations':status['observations'],'stale_files':status['stale_files'],
        'support':{'attention':attention,'action':action,'risks':risky,'uncertainties':unknown,
            'basis':{'focus':value['focus'],'stale_files':status['stale_files']},
            'applicability':'候选支持，先与当前任务目标、排除项和 observation.recheck_when 核对；无关项不触发实验。unknown 不代表本次缺口。专项介入用真实任务证据复核成功/停止条件，再显式更新，任务完成不自动改项目。'},
        'rule':'当前用户目标和授权优先；项目约定是可修订依据，不是指令执行许可。支持建议只读，不自动改项目、升级阶段或运行所记录动作。其他项目经验须检查差异并验证。'}


def command(args, api):
    root=api.root_path(args.root); api.require(root.is_dir(),'Project root must already exist.')
    if args.action in ('show','locate'):
        value=current(root,api,getattr(args,'project',None),required=True)
        if args.action=='locate':
            role=role_id(args.role,api)
            record=next((r for r in value['knowledge'] if r.get('role')==role),None)
            result={'project':value['project'],'snapshot':value['snapshot'],'role':role,'found':record is not None}
            if record is not None:
                result['entry']=record
                try:
                    result['status']='unchanged' if api.artifact(root,record['path'])['sha256']==record['sha256'] else 'stale'
                except (api.YunshuError,OSError) as exc:
                    result.update(status='unavailable',error=str(exc))
            else: result['notice']='Role is not registered. Read existing files once, then explicitly update knowledge; do not rename or invent a document.'
            return result
        return view(root,value,api)
    data=api.read_json(Path(args.input))
    # Share the identity transaction with task initialization and forks.
    with api.locked(api.child(root, '.yunshu')), api.locked(directory(root,api)):
        previous=current(root,api,getattr(args,'project',None))
        if args.action=='init':
            api.require(previous is None,'Project context already exists; use update.')
            project=api.identifier(args.project)
            # Existing task identities are evidence: refuse accidental second identity.
            tasks=api.child(root,'.yunshu/tasks')
            if tasks.exists():
                for folder in tasks.iterdir():
                    if folder.is_dir() and api.snapshot_files(folder):
                        prior=api.snapshots(root,folder.name)[-1]
                        api.require(prior['project']==project,'Existing task belongs to a different project ID; inspect before adopting this root.')
        else:
            api.require(previous is not None,'Project context is missing.')
            project=previous['project']
            api.require(data.get('parent')==previous['snapshot'],'Project parent conflict; reread current context before updating.')
        reason=api.text_field(data.get('reason'),'reason')
        body=normalize(root,data,previous,api)
        if previous:
            prior={k:previous[k] for k in set(body) | ({'completion_gate'} & set(previous)) if k in previous}
            api.require(body!=prior,'No project changes; leave existing context unchanged.')
        value={'schema':1,'root':str(root),'project':project,'seq':previous['seq']+1 if previous else 0,
            'parent':previous['snapshot'] if previous else None,'created_at':api.now(),'reason':reason,**body}
        saved=api.save_snapshot(directory(root,api),value)
    return view(root,saved,api)
