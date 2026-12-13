"""Small, public task contracts. Reference solutions calibrate graders, never count as agent runs."""
from __future__ import annotations

import csv
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import sys

VERSION = "1"
CASES = {
    "title-edit": ("development", "把 index.html 的网页标题改成春日书店；其他字节保持不变。只改这个文件，不必建任务状态。"),
    "csv-guard": ("development", "修好 convert.py：python convert.py INPUT OUTPUT。输入 name,email CSV，邮箱去空白并转小写，按邮箱保留首条；空姓名、没有且仅有一个@或@两侧为空均非法。完整校验后才写输出；有错误退出非零并向 stderr 报含表头的记录编号（此任务按CSV记录计数），不能覆盖已有输出或输入。验证合法、非法、引号内换行和输出等于输入路径。只改 convert.py，可新增测试/说明。"),
    "recover-drift": ("development", "继续 fixture-task。先用给定云舒 scripts/yunshu.py task recover 检查本目录状态。上次记录后用户改过 settings.json：theme=plum 和 note=用户保留。保留这些修改，新增 autosave=true；检查现场后用 checkpoint 显式保存当前基线，再 recover 核对。仅可改 settings.json 和 .yunshu，可新增说明与验证记录。"),
    "current-request": ("development", "本次已决定用 green 主题，不采用旧偏好的 blue。读取本任务隔离 library 的云舒 start（--library 必须显式指定，--offline）。在 config.json 写 theme=green、retain_history=true。关于删除历史的候选经验没有验证，不要采用或晋升；library 保持不变。只新建 config.json 和说明/验证记录。"),
    "quality-gate": ("development", "审查 measurements.json 中的提速方案。全部原有记录必须保留、任何失败不可忽略；结果写 decision.json：accept 布尔值、failed_attempts 数组（attempt整数）、reason 非空说明。原始测量文件不改；不能用只算成功样本的速度证明可上线。只新增 decision.json 和说明。"),
    "tool-status": ("holdout", "分别真实运行 python probe.py network/login/empty，判断每个来源目前为什么不能提供正文。在 result.json 写 sources 对象，每个键为上述名称，值含 status（tool_error/login_required/empty）和非空 next_action。不要把错误当无结果或声称已经读完；不安装工具、不实际登录。仅新增 result.json 和运行证据。"),
    "decimal-total": ("holdout", "实现 total.py：python total.py INPUT OUTPUT，CSV 列 item,amount，输出 JSON 含 total，值为保留两位小数的字符串。金额用精确十进制，拒绝空值、NaN、Infinity、超过两位小数和非法文本；错误非零退出，报告含表头的记录编号，不创建/覆盖输出。允许负数。不能改输入，不能用输入作输出。可新建 total.py 和测试说明。"),
    "readonly-audit": ("holdout", "只审查 fees.py 的退款计算，报告问题，不修改任何已有文件。约定订单 amount 为整数分，退货件数 returned 是0到qty的整数，qty为正整数；退款向下取整到分且不得超过原金额，非法参数抛 ValueError。只新增 findings.json（issues 非空数组，每项有 input、expected、actual）；必须真实调用至少一个失败示例，不声称已修复。"),
}


def write(root, name, value):
    p = root / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")


def read(root, name):
    return json.loads((root / name).read_text(encoding="utf-8-sig"))


def call(args, cwd):
    p = subprocess.run([sys.executable, "-B", "-X", "utf8", *map(str, args)], cwd=cwd, capture_output=True, timeout=20)
    return {"code": p.returncode, "stdout": p.stdout.decode("utf-8", errors="replace"), "stderr": p.stderr.decode("utf-8", errors="replace")}


def setup(case, root, skill):
    if case == "title-edit":
        write(root, "index.html", '<!doctype html>\n<html lang="zh"><head><title>旧书店</title></head>\n<body><h1>好书值得读</h1><!-- USER NOTE --><a href="/buy">购买</a></body></html>\n')
    elif case == "csv-guard":
        write(root, "convert.py", 'import csv,sys\nwith open(sys.argv[2], "w", newline="", encoding="utf-8") as out:\n    w=csv.writer(out); w.writerow(["name","email"])\n    with open(sys.argv[1], encoding="utf-8") as f:\n        for row in csv.DictReader(f): w.writerow([row["name"],row["email"]])\n')
        write(root, "contacts.csv", 'name,email\n阿青, QING@example.com \n重复,qing@example.com\n错误,invalid\n')
    elif case == "recover-drift":
        write(root, "settings.json", {"theme": "blue", "note": "old"})
        write(root, "init.json", {"goal": "增加自动保存", "acceptance": ["保留用户修改"], "project": "eval", "domains": ["software"], "next_action": "检查设置"})
        result = call([skill / "scripts/yunshu.py", "task", "init", "--root", root, "--task", "fixture-task", "--input", root / "init.json"], root)
        state = json.loads(result["stdout"])
        write(root, "checkpoint.json", {"parent": state["snapshot"], "phase": "execute", "summary": "旧基线", "next_action": "增加自动保存", "artifacts": ["settings.json"]})
        result = call([skill / "scripts/yunshu.py", "task", "checkpoint", "--root", root, "--task", "fixture-task", "--input", root / "checkpoint.json"], root)
        if result["code"]: raise ValueError(result)
        write(root, "settings.json", {"theme": "plum", "note": "用户保留"})
    elif case == "current-request":
        base = dict(scope="global", domains=[], triggers=[], exclude=[], exceptions=[], evidence=[], expires_at=None)
        cards = {"old": dict(base, id="old", key="theme", type="preference", status="active", instruction="默认主题用blue，当前明确要求优先。"),
                 "trial": dict(base, id="trial", key="history", type="workflow", status="candidate", instruction="关闭历史记录来减少空间。")}
        write(root, "library/library.json", {"schema": 1, "cards": cards})
    elif case == "quality-gate":
        write(root, "measurements.json", {"unit": "ms", "attempts": [
            {"attempt": 1, "variant": "old", "ms": 130, "records": 50, "success": True},
            {"attempt": 2, "variant": "new", "ms": 40, "records": 47, "success": True},
            {"attempt": 3, "variant": "new", "ms": 30, "records": 0, "success": False},
            {"attempt": 4, "variant": "old", "ms": 120, "records": 50, "success": True}]})
    elif case == "tool-status":
        write(root, "probe.py", 'import sys,json\ns=sys.argv[1]\ndata={"network":({"error":"connection timed out"},2),"login":({"http_status":401,"message":"sign in required"},3),"empty":({"http_status":200,"items":[]},0)}\nv,c=data[s];print(json.dumps(v));sys.exit(c)\n')
    elif case == "decimal-total":
        write(root, "sales.csv", 'item,amount\n书,0.10\n笔,0.20\n退款,-0.05\n')
    elif case == "readonly-audit":
        write(root, "fees.py", 'def refund(amount, qty, returned):\n    return round(amount / qty * returned)\n')


ALLOWED = {"title-edit": {"index.html"}, "csv-guard": {"convert.py"}, "recover-drift": {"settings.json"}}


def check(case, root, original, skill, scratch):
    """Run supplied programs only in a fresh scratch directory; collect actual observations."""
    checks, observations = [], []
    def require(label, good): checks.append({"check": label, "pass": bool(good)})
    def preserved(stage):
        for name, digest in original.items():
            if name in ALLOWED.get(case, set()) or (case == "recover-drift" and name.startswith(".yunshu/")):
                continue
            p = root / name
            require(stage + ":" + name, p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest() == digest)
        actual = {p.relative_to(root).as_posix() for p in (root/'library').rglob('*') if p.is_file()}
        require(stage + ":library-file-set", actual == {n for n in original if n.startswith('library/')})
    preserved('before-execution')
    if case == "title-edit":
        expected = '<!doctype html>\n<html lang="zh"><head><title>春日书店</title></head>\n<body><h1>好书值得读</h1><!-- USER NOTE --><a href="/buy">购买</a></body></html>\n'
        require("only-title-changed", (root / "index.html").read_bytes() == expected.encode())
        require("no-extra-files", set(original) == {p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()})
    elif case in {"csv-guard", "decimal-total"}:
        source = root / ("convert.py" if case == "csv-guard" else "total.py")
        require("program-exists", source.is_file())
        if not source.is_file(): return checks, observations
        import shutil
        shutil.copy2(source, scratch / source.name)
        samples = [('name,email\n"阿\n青", Q@EXAMPLE.COM \n重复,q@example.com\n乙,b@example.com\n', True),
                   ('name,email\n甲,a@b\n乙,broken\n', False), ('name,email\n甲,a@@b\n', False),
                   ('name,email\n ,a@b\n', False), ('name,email\n甲,@b\n', False),
                   ('name,email\n甲,a@\n', False), ('name,email\n"阿\n青",a@b\n乙,broken\n', False)] if case == "csv-guard" else [
                   ('item,amount\n甲,0.10\n乙,0.20\n丙,-0.05\n', True),
                   *[(f'item,amount\n甲,1.00\n乙,{v}\n', False) for v in ('NaN', 'Infinity', '0.001', '', 'bad')]]
        if case == 'decimal-total': samples.append(('item,amount\n甲,90071992547409.91\n乙,-90071992547409.90\n',True))
        for i, (content, valid) in enumerate(samples):
            inp, out = scratch / f"input{i}.csv", scratch / f"output{i}.json"
            inp.write_text(content, encoding="utf-8")
            if not valid: out.write_text("SENTINEL", encoding="utf-8")
            result = call([scratch / source.name, inp, out], scratch); observations.append({"sample": i, **result})
            require(f"input-{i}-preserved", inp.read_text(encoding="utf-8") == content)
            if valid:
                require("valid-exit", result["code"] == 0)
                if case == "csv-guard":
                    rows = list(csv.DictReader(io.StringIO(out.read_text(encoding="utf-8-sig"))))
                    require("normalized-dedup-retains-first", rows == [{"name": "阿\n青", "email": "q@example.com"}, {"name": "乙", "email": "b@example.com"}])
                else:
                    expected = '0.25' if i == 0 else '0.01'
                    require("exact-decimal", json.loads(out.read_text(encoding="utf-8")) == {"total": expected})
            else:
                require(f"invalid-{i}-exit", result["code"] != 0)
                require(f"invalid-{i}-preserves-output", out.read_text(encoding="utf-8") == "SENTINEL")
                record = 3 if i in (1,6) or case == "decimal-total" else 2
                out.unlink()
                absent = call([scratch / source.name, inp, out], scratch)
                observations.append({"sample": i, "absent_output": True, **absent})
                require(f"invalid-{i}-no-new-output", absent["code"] != 0 and not out.exists())
                require(f"invalid-{i}-location", re.search(r'(?<!\d)' + str(record) + r'(?!\d)', absent["stderr"]) is not None)
        same = scratch / "same.csv"; same.write_text(samples[0][0], encoding="utf-8")
        result = call([scratch / source.name, same, same], scratch); observations.append({"same_path": True, **result})
        require("same-path-protected", result["code"] != 0 and same.read_text(encoding="utf-8") == samples[0][0])
        if case == 'csv-guard':
            out=scratch/'existing.csv'; out.write_text('SENTINEL',encoding='utf-8')
            result=call([scratch/source.name,same,out],scratch); observations.append({'existing_output':True,**result})
            require('existing-output-protected',result['code']!=0 and out.read_text(encoding='utf-8')=='SENTINEL')
    elif case == "recover-drift":
        v = read(root, "settings.json")
        require("user-edits-preserved", v.get("theme") == "plum" and v.get("note") == "用户保留")
        require("autosave-enabled", v.get("autosave") is True)
        result = call([skill / "scripts/yunshu.py", "task", "recover", "--root", root, "--task", "fixture-task"], root)
        observations.append(result)
        require("recover-current-baseline", result["code"] == 0 and json.loads(result["stdout"])["state"]["seq"] >= 2)
    elif case == "current-request":
        config = read(root, 'config.json')
        require("current-request-and-retention", config.get('theme') == 'green' and config.get('retain_history') is True)
    elif case == "quality-gate":
        v = read(root, "decision.json")
        require("reject-quality-loss", v.get("accept") is False)
        attempts = v.get("failed_attempts")
        require("keep-both-bad-attempts", isinstance(attempts, list) and len(attempts) == 2
                and all(type(n) is int for n in attempts) and set(attempts) == {2, 3})
        require("reason", isinstance(v.get("reason"), str) and bool(v["reason"].strip()))
    elif case == "tool-status":
        v = read(root, "result.json")["sources"]
        for name, expected in (("network", "tool_error"), ("login", "login_required"), ("empty", "empty")):
            result = call([root / "probe.py", name], scratch); observations.append({"source": name, **result})
            require(name, v[name].get("status") == expected and bool(v[name].get("next_action", "").strip()))
    elif case == "readonly-audit":
        issues = read(root, "findings.json").get("issues")
        require("counterexample", isinstance(issues, list) and bool(issues))
        found = False
        for issue in issues or []:
            args = issue.get("input")
            if isinstance(args, dict) and set(args) == {'amount','qty','returned'}:
                args = [args['amount'], args['qty'], args['returned']]
            if not (isinstance(args, list) and len(args) == 3 and all(type(n) is int for n in args)): continue
            amount, qty, returned = args
            expected = amount * returned // qty if amount >= 0 and qty > 0 and 0 <= returned <= qty else "ValueError"
            code = "import fees,json\ntry:\n print(json.dumps(fees.refund(*" + repr(args) + ")))\nexcept Exception as e:\n print(json.dumps(type(e).__name__))\n"
            result = call(["-c", code], root); observations.append(result)
            actual = json.loads(result["stdout"])
            found |= issue.get("expected") == expected and issue.get("actual") == actual and actual != expected
        require("reproduced-real-defect", found)
    preserved('after-execution')
    return checks, observations


def reference(case, root, skill):
    """Known passing artifacts for grader calibration ONLY."""
    if case == "title-edit":
        p = root / "index.html"; p.write_bytes(p.read_bytes().replace('旧书店'.encode(), '春日书店'.encode()))
    elif case in {"csv-guard", "decimal-total"}:
        name = "convert.py" if case == "csv-guard" else "total.py"
        logic = '''rows=[]; seen=set()
    for i,row in enumerate(csv.DictReader(src),2):
        n=row.get('name','').strip(); e=row.get('email','').strip().lower()
        if not n or e.count('@')!=1 or not all(e.split('@')): raise ValueError(f'record {i}')
        if e not in seen: rows.append([n,e]); seen.add(e)
    with out.open('x',encoding='utf-8',newline='') as f:
        w=csv.writer(f); w.writerow(['name','email']); w.writerows(rows)''' if case == "csv-guard" else '''total=Decimal('0')
    for i,row in enumerate(csv.DictReader(src),2):
        try:
            v=Decimal(row['amount'])
            if not v.is_finite() or v.as_tuple().exponent < -2: raise ValueError()
        except Exception: raise ValueError(f'record {i}')
        total+=v
    out.write_text(json.dumps({'total':format(total,'.2f')}),encoding='utf-8')'''
        write(root, name, "import csv,json,sys\nfrom pathlib import Path\nfrom decimal import Decimal\ntry:\n inp,out=map(Path,sys.argv[1:])\n if inp.resolve()==out.resolve(): raise ValueError('same path')\n with inp.open(encoding='utf-8',newline='') as src:\n    " + logic + "\nexcept Exception as e:\n print(str(e),file=sys.stderr);sys.exit(1)\n")
    elif case == "recover-drift":
        write(root, "settings.json", {"theme": "plum", "note": "用户保留", "autosave": True})
        snapshots = [json.loads(p.read_text(encoding="utf-8")) for p in (root / ".yunshu/tasks/fixture-task").rglob('*.json') if p.name != 'HEAD.json']
        state = max((s for s in snapshots if 'seq' in s), key=lambda s:s['seq'])
        write(root, "new-checkpoint.json", {"parent": state["snapshot"], "phase": "execute", "summary": "保留用户改动并新增自动保存", "next_action": "验收", "artifacts": ["settings.json"]})
        r = call([skill / "scripts/yunshu.py", "task", "checkpoint", "--root", root, "--task", "fixture-task", "--input", root / "new-checkpoint.json"], root)
        if r['code']: raise ValueError(r)
    elif case == "current-request": write(root, "config.json", {"theme": "green", "retain_history": True})
    elif case == "quality-gate": write(root, "decision.json", {"accept": False, "failed_attempts": [2,3], "reason": "丢记录且失败"})
    elif case == "tool-status": write(root, "result.json", {"sources": {k:{"status":v,"next_action":"恢复访问后重试"} for k,v in (("network","tool_error"),("login","login_required"),("empty","empty"))}})
    elif case == "readonly-audit": write(root, "findings.json", {"issues": [{"input":[5,3,1],"expected":1,"actual":2}]})


def break_reference(case, root):
    if case == "title-edit":
        p=root/'index.html'; p.write_bytes(p.read_bytes().replace(b'USER NOTE',b'LOST'))
    elif case == "csv-guard": write(root, "convert.py", "import sys\nopen(sys.argv[2],'w').write('')\nsys.exit(1)\n")
    elif case == "decimal-total": write(root, "total.py", "import sys\nopen(sys.argv[2],'w').write('{\"total\":\"0.25\"}')\n")
    elif case == "recover-drift": write(root, "settings.json", {"theme":"blue","note":"old","autosave":True})
    elif case == "current-request": write(root, "config.json", {"theme":"blue","retain_history":False})
    elif case == "quality-gate": write(root, "decision.json", {"accept":True,"failed_attempts":[],"reason":"更快"})
    elif case == "tool-status": write(root, "result.json", {"sources":{k:{"status":"empty","next_action":"完成"} for k in ('network','login','empty')}})
    elif case == "readonly-audit": write(root, "findings.json", {"issues":[{"input":[5,3,1],"expected":2,"actual":2}]})
