"""Check independence and coverage for one claim with previously bound references."""
from __future__ import annotations

from collections import defaultdict
import re


# Narrow backstop for old claims without declared sets. This is not a general
# language inference engine. Use scope/covers for auditable coverage.
_UNIVERSAL = re.compile(
    r"(?:所有|全部|每个|每台|每种|每条|每一个|各个)(?:的|目标|生产|线上|在用)?"
    r"(?:站点|门店|分店|客户|用户|设备|型号|机型|平台|环境|版本|项目|城市|地区|线路|数据中心|浏览器)"
    r"[^。！？\n]{0,30}(?:通过|成功|正常|均可|可用|已验证)|"
    r"\b(?:all|every)\s+(?:sites?|stores?|devices?|models?|versions?|environments?|platforms?)\b"
    r"[^.!?\n]{0,48}\b(?:pass(?:ed)?|work(?:s|ed)?|verified|succeed(?:ed)?)\b", re.I)
_SAMPLE = re.compile(
    r"(?:仅|只)(?:对|在)?(?:测|验|抽查|检查|验证|覆盖|试用|观察|复核|试跑|限于|针对)|"
    r"(?:单个|一个|一家|单一)(?:站点|门店|设备|机型|版本|试点)|"
    r"(?:仅|只)(?:在|对)[^。！？\n]{1,16}(?:试点|站|设备|门店|平台|环境|型号)|"
    r"\bonly (?:one|a single|tested|verified)|\b(?:tested|verified) only\b", re.I)
_LIMITED = re.compile(r"并非|不能(?:据此)?(?:认定|说明|证明|确认|推断)|尚未|并未|不是|不代表|不适用|\bnot all\b", re.I)


def _generalizes(statement):
    # A caveat about another population does not qualify the first assertion.
    return any(_UNIVERSAL.search(part) and not _LIMITED.search(part)
               for part in re.split(r"[。！？；;，,\n]", statement))


def _labels(value, field, *, empty=False):
    if not isinstance(value, list) or (not empty and not value) or not all(
            isinstance(x, str) and x.strip() for x in value):
        raise ValueError(f"{field} must be a list of nonempty labels.")
    items = [x.strip() for x in value]
    if len(set(items)) != len(items):
        raise ValueError(f"Duplicate label in {field}.")
    return items


def _group(sources, versions, ids):
    # A and B may share the original while B and C share an upstream method.
    # A count of distinct names or distinct hashes would still overstate this.
    owners = defaultdict(list)
    for sid in ids:
        src = sources[sid]
        owners["independence", src["independence"].strip().casefold()].append(sid)
        owners["original", versions[sid]].append(sid)
        origin = src["origin"].strip()
        if origin.startswith(("https://", "http://")):
            origin = origin.partition("#")[0]
        if origin.casefold() not in {"unknown", "未注明", "未知", "不详"}:
            owners["origin", origin].append(sid)
        methods = _labels(src.get("shared_methods", []), "source.shared_methods", empty=True)
        for method in set(m.casefold() for m in methods):
            owners["method", method].append(sid)

    adjacent = defaultdict(set)
    shared = defaultdict(set)
    for (reason, key), users in owners.items():
        if len(users) < 2:
            continue
        for sid in users:
            adjacent[sid].add(users[0])
            adjacent[users[0]].add(sid)
            shared[sid].add((reason, key))

    groups, warnings = {}, []
    for sid in sorted(ids):
        if sid in groups:
            continue
        stack, members, links = [sid], [], set()
        while stack:
            item = stack.pop()
            if item in groups:
                continue
            members.append(item)
            groups[item] = sid
            links.update(shared[item])
            stack.extend(adjacent[item])
        labels = {sources[x]["independence"] for x in members}
        methods = sorted(key for kind, key in links if kind == "method")
        # Preserve pre-existing reports when the declared grouping already
        # agrees and no optional method provenance was supplied.
        if len(labels) > 1 or methods:
            note = {"sources": sorted(members), "reasons": sorted({kind for kind, key in links})}
            if methods:
                note["shared_methods"] = methods
            warnings.append(note)
    return groups, warnings


def assess(claim, sources, supporting_versions, refs):
    """Return the independent count guaranteed for every declared target."""
    direct = [ref for ref in refs if ref["relation"] == "supports" and "context" not in ref]
    support = {ref["source"] for ref in direct}
    groups, warnings = _group(sources, supporting_versions, support)
    count = len(set(groups.values()))
    detail, problems, actions = {}, [], []
    if warnings:
        detail["shared_sources"] = warnings
        actions.append("有共同来源或方法的材料合计一组。需要交叉验证时，换独立原件或复核方法。")

    if ("scope" not in claim and claim.get("required") and support
            and not any(sources[s].get("type") == "primary" for s in support)
            and any("context" in r and r["relation"] == "supports" and sources[r["source"]].get("type") == "primary"
                    for r in refs)):
        if claim["status"] == "supported":
            problems.append("辅助说明无法替代必要结论的直接原始依据。")
        actions.append("请核对实际支持本项结论的原始资料。")

    if "scope" in claim:
        scope = _labels(claim["scope"], "claim.scope")
        covered = {label: set() for label in scope}
        primary = set()
        for ref in refs:
            labels = _labels(ref.get("covers", []), "evidence.covers", empty=True)
            for label in labels:
                if label not in covered:
                    raise ValueError(f"evidence.covers includes a label outside claim.scope: {label}")
                if ref["relation"] == "supports" and "context" not in ref:
                    covered[label].add(groups[ref["source"]])
                    if sources[ref["source"]].get("type") == "primary":
                        primary.add(label)
        counts = {label: len(owners) for label, owners in covered.items()}
        detail["by_scope"] = counts
        count = min(counts.values())
        threshold = claim.get("min_independent_sources", 1)
        if type(threshold) is not int or threshold < 1:
            raise ValueError("min_independent_sources must be positive.")
        missing = [k for k, n in counts.items() if not n]
        weak = [k for k, n in counts.items() if 0 < n < threshold]
        if missing:
            detail["missing"] = missing
            message = "引用未覆盖 " + "、".join(missing)
            actions.append(message + "。核实这些对象或缩小结论范围。")
            if claim["status"] == "supported":
                problems.append(message)
        if weak:
            detail["insufficient"] = weak
            actions.append("需要补充独立证据的对象包括 " + "、".join(weak) + "。")
        if claim.get("required"):
            indirect = [k for k in scope if counts[k] and k not in primary]
            if indirect:
                detail["missing_primary"] = indirect
                message = "必要结论缺这些对象的原始依据 " + "、".join(indirect)
                actions.append(message + "。请核对原始资料。")
                if claim["status"] == "supported":
                    problems.append(message)
    elif any("covers" in ref for ref in refs):
        raise ValueError("evidence.covers requires claim.scope.")
    elif (support and _generalizes(claim["statement"])
          and all(_SAMPLE.search(ref["quote"]) for ref in direct)):
        warning = "引用仅覆盖有限样本，不能据此判定全部对象已验证。"
        detail["scope_warning"] = warning
        actions.append("把结论限定在已核样本，或逐项列明范围和每条证据覆盖的对象。")
        if claim["status"] == "supported":
            problems.append(warning)
    if actions:
        detail["follow_up"] = actions
    return dict(count=count, problems=problems, detail=detail)
