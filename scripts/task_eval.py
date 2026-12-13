"""Prepare real agent tasks, grade artifacts, and preserve replayable attempts.

This tool does not call a model, authenticate execution notes, or estimate token usage.
Run only trusted local task programs: directory isolation is not an OS sandbox.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import uuid

import task_cases as cases

SKILL_INVENTORY_VERSION = 2


def need(ok, message):
    if not ok: raise ValueError(message)


def digest(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def now(): return datetime.now(timezone.utc).isoformat()
def read(path): return json.loads(path.read_text(encoding="utf-8-sig"))
def signature(value): return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as f: json.dump(value, f, ensure_ascii=False, indent=2, allow_nan=False)


def inventory(root):
    result = {}
    for p in sorted(root.rglob('*')):
        need(not p.is_symlink() and p.resolve().is_relative_to(root.resolve()), "Linked files are not supported in evaluation artifacts.")
        if p.is_file() and '__pycache__' not in p.parts:
            result[p.relative_to(root).as_posix()] = digest(p)
    return result


def skill_inventory(root, version=SKILL_INVENTORY_VERSION):
    need(type(version) is int and version in (1, SKILL_INVENTORY_VERSION),
         "Unknown skill inventory version.")
    result = {'SKILL.md': digest(root/'SKILL.md')}
    folders = ('scripts','workflows','references','templates','domain-templates')
    if version == SKILL_INVENTORY_VERSION:
        folders += ('skills',)
    for name in folders:
        folder = root/name
        if folder.exists():
            if version == SKILL_INVENTORY_VERSION:
                need(folder.is_dir() and folder.resolve() == folder,
                     "Linked directories are not supported in skill snapshots.")
            result.update({name+'/'+k:v for k,v in inventory(folder).items()})
    return result


def suite():
    return {"version": cases.VERSION, "cases_sha256": digest(Path(cases.__file__)), "runner_sha256": digest(Path(__file__))}


def load_run(root, allow_suite_change=False):
    m = read(root/'run.json')
    need(m['schema'] == 1 and (allow_suite_change or m['suite'] == suite()), "Suite changed: use the frozen runner or explicitly recheck a preserved report.")
    version = m.get('skill_inventory_version', 1)
    need(m['skill_files'] == skill_inventory(Path(m['skill']), version), "Skill changed: preserve and use its original snapshot.")
    return m


def request_text(cid, work, skill):
    return (f"# 任务 {cid}\n\n{cases.CASES[cid][1]}\n\n工作目录：{work}\n云舒入口：{skill/'SKILL.md'}\n"
            f"隔离经验库：{work/'library'}\n只操作本工作目录；不要读取测评源码、参考答案、其他用例或之前执行结果。"
            "多步骤任务按云舒入口执行；start/learn 显式 --library 使用上述隔离库并 --offline（支持时），不要读写真实个人经验。"
            "当前请求已经授权上述修改与本地测试。执行结束在工作目录以外、本用例目录的 execution.md 记录实际命令、观察、限制与是否完成，不记录隐藏推理。"
            "若缺工具或无法完成，如实记录；不编造操作、结果或使用量。\n")


def prepare(root, skill, selected, host, model, reasoning="unavailable", replay=None):
    root, skill = root.resolve(), skill.resolve()
    need(not root.exists(), "A run must use a new directory; previous attempts are never overwritten.")
    need((skill/'SKILL.md').is_file(), "Missing skill entry.")
    need(selected and len(set(selected)) == len(selected) and set(selected) <= set(cases.CASES), "Unknown, duplicate or empty case selection.")
    for field in (host, model, reasoning): need(isinstance(field,str) and field.strip(), "Host/model/reasoning required; use unavailable if not exposed.")
    root.mkdir(parents=True)
    m = {"schema":1, "id":str(uuid.uuid4()), "created_at":now(), "suite":suite(), "skill":str(skill),
         "skill_inventory_version":SKILL_INVENTORY_VERSION, "skill_files":skill_inventory(skill),
         "host":host, "model":model, "reasoning":reasoning,
         "usage":None, "cost":None, "replay_of":replay, "cases":{}}
    m['skill_version'] = re.search(r'version:\s*"([^"]+)"', (skill/'SKILL.md').read_text(encoding='utf-8-sig')).group(1)
    for cid in selected:
        d = root/'cases'/cid; work = d/'work'; work.mkdir(parents=True)
        cases.setup(cid,work,skill)
        library = work/'library'
        if not library.exists(): cases.write(library, 'library.json', {"schema":1,"cards":{}})
        split, request = cases.CASES[cid]
        prompt = request_text(cid, work, skill)
        (d/'REQUEST.md').write_text(prompt,encoding='utf-8')
        m['cases'][cid] = {"split":split,"original":inventory(work),"request_sha256":digest(d/'REQUEST.md')}
    save(root/'run.json',m)
    return {"run":str(root),"cases":list(m['cases']),"skill_version":m['skill_version']}


def trace_evidence(case_dir, path):
    case_dir = case_dir.resolve()
    candidate = case_dir / path
    need(candidate.is_relative_to(case_dir), "Trace must be inside the case directory.")
    relative = candidate.relative_to(case_dir)
    need(relative.parts and '..' not in relative.parts and relative.parts[0].lower() != 'work',
         "Trace must be inside the case directory and outside work/.")
    need(relative.as_posix().lower() not in ('request.md','execution.md','execution.json'),
         "Use a separate file for the trace.")
    need(candidate.suffix.lower() in ('.md', '.jsonl'),
         "Trace must use .md or .jsonl.")
    need(candidate.is_file() and not candidate.is_symlink() and candidate.resolve() == candidate,
         "Trace must be a regular file with no linked path components.")
    payload = candidate.read_bytes()
    text = payload.decode('utf-8-sig')
    need(bool(text.strip()), "Trace must contain evidence.")
    if candidate.suffix.lower() == '.jsonl':
        for number, line in enumerate(text.split('\n'), 1):
            if not line.strip():
                continue
            try:
                entry = json.loads(line)
            except ValueError as error:
                raise ValueError(f"Trace JSONL line {number} is invalid JSON.") from error
            need(isinstance(entry, dict), f"Trace JSONL line {number} must be an object.")
    return {"path": relative.as_posix(), "sha256": hashlib.sha256(payload).hexdigest()}


def record(root,cid,execution,note,trace=None):
    m=load_run(root); need(cid in m['cases'],"Unknown run case.")
    d=root/'cases'/cid
    need(bool(note.strip()),"Observer note required.")
    evidence=d/'execution.md'
    need(evidence.is_file() and evidence.stat().st_size>0,"Missing actual execution note.")
    receipt = {"execution":execution,"recorded_at":now(),"note":note,
               "evidence_sha256":digest(evidence),"request_sha256":digest(d/'REQUEST.md')}
    if trace is not None:
        receipt['trace'] = trace_evidence(d, trace)
    save(d/'execution.json', receipt)
    return {"recorded":cid,"execution":execution}


def grade(root, previous=None, reason=None):
    recheck=None
    if previous is not None:
        need(isinstance(reason,str) and bool(reason.strip()),"Recheck requires a reason.")
        old,m=verify_report(previous,allow_suite_change=True)
        need(Path(old['run']).resolve()==root.resolve(),"Recheck report belongs to another run.")
        for cid in m['cases']:
            need(cid in cases.CASES and m['cases'][cid]['split']==cases.CASES[cid][0]
                 and (root/'cases'/cid/'REQUEST.md').read_text(encoding='utf-8')==request_text(cid,root.resolve()/'cases'/cid/'work',Path(m['skill'])),
                 "Task contract changed: execute a new agent attempt, do not recheck old artifacts.")
        recheck={"report":str(previous.resolve()),"sha256":digest(previous),"reason":reason,
                 "new_agent_attempt":False,"old_suite":old.get('suite',m['suite'])}
    else: m=load_run(root)
    results={}
    for cid, contract in m['cases'].items():
        d=root/'cases'/cid; work=d/'work'; receipt=d/'execution.json'
        status, checks, observations, error = 'not_run', [], [], None
        execution=None
        trace=None
        if receipt.exists():
            try:
                r=read(receipt); execution=r['execution']
                need(execution in ('independent-agent','reference-calibration','not-run'),"Unknown execution type.")
                need(r['evidence_sha256']==digest(d/'execution.md'),"Execution evidence drift.")
                need(contract['request_sha256']==r['request_sha256']==digest(d/'REQUEST.md'),"Request drift.")
                if 'trace' in r:
                    trace = trace_evidence(d, Path(r['trace']['path']))
                    need(trace == r['trace'], "Trace evidence drift.")
                if execution!='not-run':
                    with tempfile.TemporaryDirectory(prefix='yunshu-grade-') as tmp:
                        checks, observations = cases.check(cid,work,contract['original'],Path(m['skill']),Path(tmp))
                    status='pass' if checks and all(c['pass'] for c in checks) else 'fail'
            except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.TimeoutExpired) as e:
                status='invalid'; error=f'{type(e).__name__}: {e}'
        files = inventory(d)
        if trace is not None and status != 'invalid' and files.get(trace['path']) != trace['sha256']:
            status, error = 'invalid', 'Trace evidence drift during grading.'
        results[cid]={"split":contract['split'],"status":status,"execution":execution,"checks":checks,"observations":observations,
                      "error":error,"files":files}
        if trace is not None and status != 'invalid':
            results[cid]['trace'] = trace
    counts={s:sum(r['status']==s for r in results.values()) for s in ('pass','fail','invalid','not_run')}
    real_pass=sum(r['status']=='pass' and r['execution']=='independent-agent' for r in results.values())
    body={"schema":1,"run":str(root.resolve()),"run_sha256":digest(root/'run.json'),"suite":suite(),"recheck_of":recheck,"graded_at":now(),"results":results,
          "counts":counts,"agent_passes":real_pass,"total":len(results),"agent_pass_rate":real_pass/len(results),
          "all_agent_passed":real_pass==len(results),"usage":None,"cost":None,
          "timing_note":"created_at 到 recorded_at 是含调度等待的墙钟时间，不是模型耗时基准。"}
    body['seal']=signature(body)
    path=root/'reports'/f'{uuid.uuid4()}.json'; save(path,body)
    return {"report":str(path),"counts":counts,"agent_passes":real_pass,"total":len(results),"all_agent_passed":body['all_agent_passed']}


def verify_report(path, allow_suite_change=False, _stack=None):
    stack=set() if _stack is None else _stack
    key=str(path.resolve())
    need(key not in stack and len(stack)<64,"Cyclic or excessively deep report ancestry.")
    stack.add(key)
    r=read(path); need(r.get('seal')==signature({k:v for k,v in r.items() if k!='seal'}),"Corrupt report.")
    root=Path(r['run']); need(r['run_sha256']==digest(root/'run.json'),"Run manifest drift.")
    m=load_run(root,allow_suite_change=True)
    need(allow_suite_change or r.get('suite',m['suite'])==suite(),"Report suite changed; use frozen runner or explicit recheck.")
    for source in (r.get('recheck_of'),m.get('replay_of')):
        if source:
            previous=Path(source['report'])
            need(digest(previous)==source['sha256'],"Previous report drift.")
            verify_report(previous,allow_suite_change=True,_stack=stack)
    need(set(r['results'])==set(m['cases']),"Missing result cases.")
    for cid,v in r['results'].items(): need(v['files']==inventory(root/'cases'/cid),f'Output/evidence drift: {cid}')
    stack.remove(key)
    return r,m


def compare(before,after):
    a,am=verify_report(before); b,bm=verify_report(after)
    return compare_verified(before, after, a, am, b, bm)


def compare_verified(before, after, a, am, b, bm):
    need(a.get('suite',am['suite'])==b.get('suite',bm['suite']) and am['cases'].keys()==bm['cases'].keys(),"Different suite or case set; missing tasks cannot pass comparison.")
    need(all(am[k]==bm[k] for k in ('host','model','reasoning')), "Host/model/reasoning differs; not a comparable run.")
    need(all(v['execution']=='independent-agent' and v['status'] in ('pass','fail') for r in (a,b) for v in r['results'].values()),"Missing, invalid or calibration attempts cannot support comparison.")
    regressions=[c for c in a['results'] if a['results'][c]['status']=='pass' and b['results'][c]['status']!='pass']
    improvements=[c for c in a['results'] if a['results'][c]['status']=='fail' and b['results'][c]['status']=='pass']
    unknown=[k for k in ('host','model','reasoning') if any(word in am[k].lower() for word in ('unavailable','unknown','不可得'))]
    return {"before":str(before),"after":str(after),"regressions":regressions,"improvements":improvements,
            "comparability":"partial" if unknown else "recorded-conditions-match","unknown_conditions":unknown,
            "no_regression":not regressions,"note":"逐题比较；一次通过不代表稳定成功率，不推断模型费用或技能因果增益。"}


def gate(observed, before, after):
    historical, historical_run = verify_report(observed)
    baseline, baseline_run = verify_report(before)
    candidate, candidate_run = verify_report(after)
    manifests = (historical_run, baseline_run, candidate_run)
    need(len({run['id'] for run in manifests}) == 3, "Use three distinct runs for the adoption gate.")
    need(all(run.get('skill_inventory_version') == SKILL_INVENTORY_VERSION for run in manifests),
         "Adoption requires snapshots that include nested skills. Prepare new runs.")

    for report, run, split in (
        (historical, historical_run, 'development'),
        (baseline, baseline_run, 'holdout'),
        (candidate, candidate_run, 'holdout'),
    ):
        need(bool(report['results']) and all(
            verdict['split'] == run['cases'][cid]['split'] == cases.CASES[cid][0] == split
            for cid, verdict in report['results'].items()
        ), f"Adoption requires {split}-only results for this report.")
    failures = sorted(cid for cid, verdict in historical['results'].items()
                      if verdict['execution'] == 'independent-agent' and verdict['status'] == 'fail'
                      and verdict.get('trace') and verdict['files'].get(verdict['trace']['path']) == verdict['trace']['sha256'])
    need(failures, "Adoption requires a recorded development failure with a verified trace.")
    need(historical_run['skill_files'] == baseline_run['skill_files'],
         "The observed failure and baseline must use the same frozen skill files.")
    conditions = ('host', 'model', 'reasoning')
    need(all(historical_run[key] == baseline_run[key] for key in conditions),
         "The observed failure and baseline must use the same host, model and reasoning.")
    comparison = compare_verified(before, after, baseline, baseline_run, candidate, candidate_run)
    need(comparison['comparability'] == 'recorded-conditions-match',
         "Adoption requires known host, model and reasoning for all runs.")

    original = baseline_run['skill_files']
    proposed = candidate_run['skill_files']
    changes = sorted(path for path in original.keys() | proposed.keys() if original.get(path) != proposed.get(path))
    need(changes, "Candidate skill files are identical to the baseline.")
    keep = comparison['no_regression'] and bool(comparison['improvements'])
    return {
        **comparison, "observed": str(observed), "failed_development_cases": failures,
        "candidate_changes": changes, "decision": "keep" if keep else "reject",
    }


def calibrate(skill):
    result={}
    with tempfile.TemporaryDirectory(prefix='yunshu-calibrate-') as tmp:
        for cid in cases.CASES:
            root=Path(tmp)/cid; root.mkdir(); cases.setup(cid,root,skill); original=inventory(root)
            cases.reference(cid,root,skill)
            with tempfile.TemporaryDirectory() as s: good,_=cases.check(cid,root,original,skill,Path(s))
            cases.break_reference(cid,root)
            try:
                with tempfile.TemporaryDirectory() as s: bad,_=cases.check(cid,root,original,skill,Path(s))
                rejected=any(not c['pass'] for c in bad)
            except (OSError,ValueError,KeyError): rejected=True
            result[cid]={"reference_pass":bool(good) and all(c['pass'] for c in good),"broken_rejected":rejected,
                         "reference_failures":[c for c in good if not c['pass']]}
    return {"calibration":result,"passed":all(v['reference_pass'] and v['broken_rejected'] for v in result.values()),"execution":"reference-calibration"}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__); sub=p.add_subparsers(dest='action',required=True)
    sub.add_parser('list')
    for name in ('prepare','replay'):
        c=sub.add_parser(name); c.add_argument('--run',type=Path,required=True); c.add_argument('--skill',type=Path,required=True)
        c.add_argument('--host',required=True); c.add_argument('--model',required=True); c.add_argument('--reasoning',default='unavailable')
        if name=='prepare': c.add_argument('--cases',nargs='+',default=list(cases.CASES))
        else: c.add_argument('--from-report',type=Path,required=True); c.add_argument('--case',required=True)
    c=sub.add_parser('record'); c.add_argument('--run',type=Path,required=True); c.add_argument('--case',required=True)
    c.add_argument('--execution',choices=('independent-agent','reference-calibration','not-run'),required=True); c.add_argument('--note',required=True)
    c.add_argument('--trace',type=Path,help='Sanitized .md or .jsonl file inside this case, outside work/. Relative paths start at the case directory.')
    c=sub.add_parser('grade'); c.add_argument('--run',type=Path,required=True)
    c=sub.add_parser('recheck'); c.add_argument('--from-report',type=Path,required=True); c.add_argument('--reason',required=True)
    c=sub.add_parser('compare'); c.add_argument('--before',type=Path,required=True); c.add_argument('--after',type=Path,required=True)
    c=sub.add_parser('gate'); c.add_argument('--observed',type=Path,required=True)
    c.add_argument('--before',type=Path,required=True); c.add_argument('--after',type=Path,required=True)
    c=sub.add_parser('calibrate'); c.add_argument('--skill',type=Path,required=True)
    a=p.parse_args(argv)
    try:
        if a.action=='list': result={k:{'split':v[0],'request':v[1]} for k,v in cases.CASES.items()}
        elif a.action=='prepare': result=prepare(a.run,a.skill,a.cases,a.host,a.model,a.reasoning)
        elif a.action=='record': result=record(a.run,a.case,a.execution,a.note,a.trace)
        elif a.action=='grade': result=grade(a.run)
        elif a.action=='recheck': result=grade(Path(read(a.from_report)['run']),a.from_report,a.reason)
        elif a.action=='compare': result=compare(a.before,a.after)
        elif a.action=='gate': result=gate(a.observed,a.before,a.after)
        elif a.action=='calibrate': result=calibrate(a.skill.resolve())
        else:
            r,m=verify_report(a.from_report)
            need(a.case in r['results'] and r['results'][a.case]['status'] in ('fail','invalid')
                 and r['results'][a.case]['execution']=='independent-agent',
                 "Replay requires a recorded agent failure; calibration is not historical agent evidence.")
            result=prepare(a.run,a.skill,[a.case],a.host,a.model,a.reasoning,{"report":str(a.from_report.resolve()),"sha256":digest(a.from_report),"case":a.case,"previous_run":m['id']})
        print(json.dumps({'ok':True,**result},ensure_ascii=False,indent=2,allow_nan=False))
        if a.action=='calibrate' and not result['passed']: return 1
        if a.action in ('grade','recheck') and not result['all_agent_passed']: return 1
        if a.action=='compare' and not result['no_regression']: return 1
        if a.action=='gate' and result['decision']!='keep': return 1
        return 0
    except (OSError,ValueError,KeyError,TypeError,subprocess.TimeoutExpired) as e:
        print(json.dumps({'ok':False,'error':f'{type(e).__name__}: {e}'},ensure_ascii=False)); return 2


if __name__=='__main__': sys.exit(main())
