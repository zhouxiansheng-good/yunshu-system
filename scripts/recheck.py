"""Read-only impact review of the project heads already validated by the board."""
from collections import defaultdict, deque
from hashlib import sha256
import json
from pathlib import Path
import re


def _path(core, root, name):
    path = core.child(root, name)
    rel = path.relative_to(root)
    resolved = path.resolve().relative_to(root.resolve())
    core.require(rel.parts and all(p.casefold() != ".yunshu" for p in (*rel.parts, *resolved.parts)),
                 "仅核对项目文件，不能读取运行状态。")
    return rel


def _bindings(core, root, record, path):
    """Open only a pinned receipt. Its old source hashes remain useful after a change."""
    raw = (root / path).read_bytes()
    core.require(sha256(raw).hexdigest() == record["sha256"], "回执已变更")
    receipt = json.loads(raw)
    core.require(isinstance(receipt, dict), "回执格式不完整")
    seal = receipt.pop("seal", None)
    evidence = core.evidence_module()
    core.require(seal == evidence.signature(receipt) and receipt.get("schema") == 1
                 and receipt.get("root") == str(root), "回执校验或项目不符")
    kind = record["evidence_kind"]
    data, report = receipt["data"], receipt["report"]
    core.require(kind in evidence.KINDS and data["kind"] == report["kind"] == kind
                 and report["passed"] is True, "回执类型或结果不符")
    files = {}
    for item in evidence.objects(receipt["files"], "files"):
        rel = _path(core, root, item["path"])
        core.require(rel not in files and re.fullmatch("[a-f0-9]{64}", item["sha256"]),
                     "来源版本不完整")
        files[rel] = item["sha256"]
    if kind != "claims":
        return {(rel, digest): set() for rel, digest in files.items()}, []

    sources = evidence.keyed(data["sources"], "sources")
    tables = evidence.keyed(data["tables"], "tables") if "tables" in data else {}
    links = defaultdict(set)
    missing = []
    for cid, claim in evidence.keyed(data["claims"], "claims").items():
        if claim["status"] != "supported":
            continue
        names = []
        ids = {ref["source"] for ref in claim.get("evidence", [])}
        if "lookup" in claim:
            query = claim["lookup"]
            table = tables[query["table"]]
            ids.add(table["source"])
            if "reference" in table:
                names.append(table["reference"])
            if "readback" in query:
                names.append(query["readback"])
        for sid in sorted(ids):
            source = sources[sid]
            names.append(source["artifact"])
            if "original" in source:
                names.append(source["original"])
        challenge = claim.get("challenge", {})
        for field in ("expected", "observed", "method", "previous"):
            if field in challenge:
                names.append(challenge[field])
        if not names:
            missing.append(cid)
        for name in names:
            rel = _path(core, root, name)
            if rel not in files:
                missing.append(cid)
            else:
                links[(rel, files[rel])].add(cid)
    return links, sorted(set(missing))


def review(core, root, project, heads, *, paths=(), task=None, detail=False):
    """Return leads for rechecking, without modifying old approvals or following other projects."""
    root = Path(root)
    core.require(isinstance(paths, (tuple, list)), "paths 必须是项目相对路径列表。")
    requested = {_path(core, root, value) for value in paths}
    states = {h["task"]: h for h in heads if h["project"] == project and h["root"] == str(root)}
    core.require(task is None or task in states, "当前项目内找不到指定任务。")
    direct = defaultdict(dict)
    inputs = defaultdict(dict)
    outputs = defaultdict(set)
    gaps = []
    stale_receipts = []
    errors = (core.YunshuError, OSError, ValueError, TypeError, KeyError, AttributeError)

    def gap(tid, path, reason):
        gaps.append(dict(task=tid, path=path.as_posix() if path else None, reason=reason))

    for tid, state in states.items():
        typed = False
        for group in ("artifacts", "verification"):
            for record in state[group]:
                if group == "verification" and record.get("result") != "pass":
                    continue
                rel = None
                try:
                    rel = _path(core, root, record["path"])
                    key = (rel, record["sha256"])
                    core.require(re.fullmatch("[a-f0-9]{64}", key[1]), "未记录版本")
                    direct[key].setdefault(tid, set())
                    if group == "artifacts":
                        outputs[tid].add(key)
                    elif record.get("evidence_kind"):
                        typed = True
                        links, missing = _bindings(core, root, record, rel)
                        for binding, ids in links.items():
                            inputs[binding].setdefault(tid, set()).update(ids)
                            direct[binding].setdefault(tid, set()).update(ids)
                            direct[key][tid].update(ids)
                        if missing or not links:
                            gap(tid, rel, "结论缺已绑定的来源：" + "、".join(missing))
                except errors as exc:
                    if rel is not None and record.get("evidence_kind"):
                        stale_receipts.append((tid, rel))
                    gap(tid, rel, f"记录失效或依赖不可安全核对，需重取原始证据（{type(exc).__name__}）")
        if not typed and (state["phase"] == "done" or task == tid):
            gap(tid, None, "无结构化来源，只能核对已登记的交付物和验证文件。")

    hits = defaultdict(list)
    queue = deque()

    def hit(tid, key, reason, ids, via=None):
        if tid not in hits:
            queue.append(tid)
        row = dict(path=key[0].as_posix(), sha256=key[1], claims=sorted(ids), reason=reason)
        if via:
            row["via"] = via
        hits[tid].append(row)

    # An unscoped correction should not read every historical binary in the project.
    # Scan dependencies of supported claims by default. Explicit paths or task
    # references also check untyped work and final artifacts.
    candidates = [k for k, owners in direct.items()
                  if (k[0] in requested if requested else task in owners if task else k in inputs)]
    for name in sorted(requested.difference(k[0] for k in candidates)):
        gap(task, name, "在本项目已核对的依赖中未找到此路径。")
    # Use one cached read per current path. Explicit reports still match unchanged inputs.
    reader = core.ArtifactReads()
    seeds = {}
    for key in candidates:
        path, digest = key
        try:
            if reader(root, path.as_posix())["sha256"] != digest:
                seeds[key] = "文件版本已变更"
            elif requested:
                seeds[key] = "指定复核的文件"
        except errors:
            seeds[key] = "文件缺失或不可读"
            for tid in direct[key]:
                gap(tid, path, seeds[key])
    if task and not requested and not seeds:
        seeds = {key: "与指定任务相关的同版记录" for key in candidates}
    if not requested and not task:
        for tid, path in stale_receipts:
            for key in direct:
                if path == key[0] and tid in direct[key]:
                    hit(tid, key, "原核验记录不可复用，请重取证据", set())
    for key, reason in seeds.items():
        for tid, ids in direct[key].items():
            hit(tid, key, reason, ids)

    # A task may have several products. Without a finer binding these are candidates only.
    while queue:
        upstream = queue.popleft()
        for key in sorted(outputs[upstream]):
            for tid, ids in inputs.get(key, {}).items():
                if tid != upstream:
                    hit(tid, key, "引用待复核任务的同版产物", ids, upstream)
    for issue in reader.changes():
        gap(None, Path(issue["path"]), "核查期间文件有变化，请重新核对。")
    affected = []
    for tid, matches in hits.items():
        listed = lambda items: sorted(set(items)) if detail else sorted(set(items))[:4]
        row = dict(task=tid, snapshot=states[tid]["snapshot"],
                   claims=listed(c for m in matches for c in m["claims"]),
                   paths=listed(m["path"] for m in matches),
                   reasons=listed(m["reason"] for m in matches))
        if detail:
            row["matches"] = matches
        affected.append(row)
    return dict(scope="paths" if requested else "task" if task else "project",
                tasks_checked=len(states), affected_count=len(affected), uncovered_count=len(gaps),
                affected=affected if detail else affected[:5], uncovered=gaps if detail else gaps[:3],
                notice=(("仅检查有证据绑定的输入及其下游。其他产物可指定路径或任务。" if not requested and not task else "")
                        + "命中是复核线索。未绑定的依赖仍需核实。"))
