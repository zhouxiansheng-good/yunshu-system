"""Bounded views of corrections already reduced from the project's task snapshots."""
from __future__ import annotations


def review(groups, request, task=None, *, audit=False):
    """Suggestions only. Never search a previous goal to interpret a fresh request."""
    query = request.casefold()
    hits = []
    for group, row in groups.items():
        if not row.get("issue") or row["status"] in {"withdraw", "confirmed"}:
            continue
        local = row["status"] == "observed"
        source = row["sources"].get(task, row["latest"]) if local and not audit else row["latest"]
        if not audit:
            if local and source["task"] != task:
                continue
            if any(term.casefold() in query for term in source.get("exclude", [])):
                continue
            if not any(term.casefold() in query for term in source["triggers"]):
                continue
        # A checkpoint number addresses an immutable snapshot under this project.
        item = {"group": group, "issue": row["issue"], "change": row["change"],
                "status": "task" if local and not audit else row["status"],
                "source": {"task": source["task"], "seq": source["seq"]}}
        if audit:
            item.update(example=source["example"], examples=len(row["examples"]),
                        tasks=len(row["sources"]),
                        triggers=sorted(row["triggers"]), exclude=sorted(row["exclude"]))
        hits.append((source["task"] == task, source["at"], source["seq"], item))
    if not hits and not audit:
        return {}
    hits.sort(key=lambda hit: hit[:3], reverse=True)
    limit = 8 if audit else 3
    result = {"scope": "project", "checks": [hit[-1] for hit in hits[:limit]],
              "rule": "历史纠正仅供核对。本次目标和范围优先。"}
    if audit:
        result["audit"] = True
    else:
        proposals = [c["group"] for c in result["checks"] if c["status"] == "propose"]
        if proposals:
            result["review"] = {"groups": proposals, "limit": 1}
    if len(hits) > limit:
        result["omitted"] = len(hits) - limit
    return result
