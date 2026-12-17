"""Derive project-local trials and a single review from the original task history."""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile


ALIGNMENT_TYPES = ("intent", "subject", "example", "criterion")
EVENTS = ("observe", "trial", "propose", "asked", "withdraw", "confirmed")


def feedback(core, raw):
    core.require(isinstance(raw, list), "feedback must be an array.")
    events = []
    for row in raw:
        core.require(isinstance(row, dict), "Each feedback entry must be an object.")
        action = row.get("action")
        core.require(action in EVENTS, "Unknown feedback action.")
        event = {"action": action, "group": core.text_field(row.get("group"), "feedback.group")}
        if action == "observe":
            event["change"] = core.text_field(row.get("change"), "feedback.change")
            event["example"] = core.text_field(row.get("example"), "feedback.example")
            event["triggers"] = core.strings(row.get("triggers"), "feedback.triggers", nonempty=True)
            if "issue" in row:
                event["issue"] = core.text_field(row["issue"], "feedback.issue")
                core.require(event["issue"] in ALIGNMENT_TYPES, "Unknown feedback.issue.")
                core.identifier(event["group"])
                core.require(len(event["change"]) <= 140 and len(event["example"]) <= 240,
                             "Use a short, non-sensitive correction and example.")
                if "exclude" in row:
                    event["exclude"] = core.strings(row["exclude"], "feedback.exclude")
                for key in ("triggers", "exclude"):
                    if key in event:
                        event[key] = list(dict.fromkeys(w.strip() for w in event[key]))
                        core.require(len(event[key]) <= 16 and all(2 <= len(w) <= 48 for w in event[key]),
                                     "Use up to 16 specific phrases of 2-48 characters for feedback." + key)
                core.require(not {x.casefold() for x in event["triggers"]}.intersection(
                    x.casefold() for x in event.get("exclude", [])), "Conflicting triggers and exclusions.")
        elif action == "confirmed":
            event["card"] = core.text_field(row.get("card"), "feedback.card")
            core.require(re.fullmatch(r"[0-9a-f]{24}", event["card"]), "Expected a preference card id.")
        core.require(not (row.keys() - event.keys()), "Unknown fields for feedback." + action)
        if event not in events:
            events.append(event)
    return events


def fold(events, validate=None):
    """A different direction resets its group. Replays do not create examples."""
    groups = {}
    for entry in sorted(events, key=lambda x: (x["at"], x["task"], x["seq"])):
        group, action = entry["group"], entry["action"]
        item = groups.get(group)
        if action == "observe":
            issue = entry.get("issue")
            if item and validate and entry.get("new"):
                validate(item.get("issue") == issue, "Use a separate feedback group for a different issue.")
            if not item or item["change"] != entry["change"] or item.get("issue") != issue:
                item = groups[group] = dict(group=group, change=entry["change"], examples={},
                                            triggers=set(), status="observed", issue=issue)
            if issue:
                # The most recent explicit scope replaces old triggers and exceptions.
                item["latest"] = entry
                item.setdefault("sources", {})
                item["triggers"] = set(entry["triggers"])
                item["exclude"] = set(entry.get("exclude", ()))
            else:
                item["triggers"].update(entry["triggers"])
            item["examples"].setdefault(entry["example"], entry["task"])
            distinct = len(item["examples"])
            if issue:
                item["sources"][entry["task"]] = entry
                distinct = min(distinct, len(item["sources"]))
            if distinct >= 2 and item["status"] == "observed":
                item["status"] = "try"
        else:
            if validate and entry.get("new"):
                needed = {"trial": "try", "propose": "trial", "asked": "propose"}
                validate(item and item["status"] not in ("withdraw", "confirmed") and
                         (action not in needed or needed[action] == item["status"]),
                         f"Review current project feedback before {action}: {group}")
            if item:
                item["status"] = action
                if action == "trial":
                    item["trial_task"] = entry["task"]
    return groups


def current_notice(groups, task):
    changes = [item["change"] for item in groups.values() if item.get("trial_task") == task
               and item["status"] in ("trial", "propose", "asked")]
    if changes:
        return "本次仅在当前项目试用" + "、".join(dict.fromkeys(changes)) + "。"


def review(groups, query):
    visible = []
    for item in groups.values():
        if item.get("issue") or item["status"] in ("observed", "withdraw", "confirmed"):
            continue
        if not any(word.casefold() in query.casefold() for word in item["triggers"]):
            continue
        visible.append({"group": item["group"], "change": item["change"], "status": item["status"],
                        "examples": len(item["examples"]), "example": next(reversed(item["examples"]))})
    if not visible:
        return {}
    result = {"scope": "project", "changes": visible}
    proposals = [v for v in visible if v["status"] == "propose"]
    if proposals:
        example = max(proposals, key=lambda x: x["examples"])
        result["review"] = {"groups": [x["group"] for x in proposals], "representative": example["example"],
                            "change": example["change"], "limit": 1}
    return result


def record(core, root, args, state, raw):
    events = feedback(core, raw)
    if not events and not state.get("trial_notice"):
        return
    board = core.task_board_module().inspect(root, core, state["project"], own_lock=True,
                                             locked_task=state["task"])
    core.require(not board["errors"], "Resolve task history errors before updating project feedback.")
    prior = board.get("feedback", [])
    current = [dict(row, at=state["created_at"], task=state["task"], seq=state["seq"], new=True)
               for row in events]
    groups = fold(prior + current, core.require)
    for event in events:
        if event["action"] == "confirmed":
            card = core.catalog(core.resolve_library(getattr(args, "library", None)))["cards"].get(event["card"])
            core.require(card and card["type"] == "preference" and card["status"] == "active" and
                         core.applicable_card(card, core.argparse.Namespace(
                             preferences=True, include_candidates=False, query=state["goal"],
                             project=state["project"], domain=state["domains"])),
                         "Confirmation requires the matching active preference and its original user quote.")
            if groups[event["group"]].get("issue"):
                core.require(card["key"] == event["group"], "The preference must address the same correction.")
            core.validate_evidence(card)
    if events:
        state["feedback"] = events
    notice = current_notice(groups, state["task"])
    state.pop("trial_notice", None)
    if notice:
        state["trial_notice"] = notice


def skill_file(core, root, card, *, publish=False):
    """Publish an immutable project copy. Only an active card can route to it."""
    slug = re.sub("[^a-z0-9]+", "-", card["key"].lower())[:32].strip("-") or "operation"
    name = "ys-" + slug + "-" + card["id"]
    relative = f"{core.NAMING.LEARNING_HOME}/skills/{name}/SKILL.md"
    target = core._tidy_child(root, relative)
    description = "项目内使用，适用场景为" + "、".join(card["triggers"]) + "。"
    description = description.replace("<", "＜").replace(">", "＞")
    core.require(len(description) <= 1024, "Skill description is too long. Narrow its triggers.")
    content = ["---", "name: " + name, "description: " + json.dumps(description, ensure_ascii=False),
               "---", "", "# " + card["key"], "", card["instruction"]]
    if card["exceptions"]:
        content += ["", "## 例外", ""] + ["- " + text for text in card["exceptions"]]
    content += ["", "仅在当前项目的有效经验仍命中本卡时采用。当前要求、授权和实际验证优先。", ""]
    expected = "\n".join(content).encode("utf8")
    if publish and not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        core._tidy_child(root, relative)
        stream = tempfile.NamedTemporaryFile(dir=target.parent, delete=False)
        try:
            with stream:
                stream.write(expected)
                stream.flush()
                os.fsync(stream.fileno())
            try:
                os.link(stream.name, target)
            except FileExistsError:
                pass
        finally:
            os.unlink(stream.name)
    if not target.is_file():
        return None
    core.require(target.stat().st_size == len(expected) and target.read_bytes() == expected,
                 f"Project skill changed. Preserving local edits: {relative}")
    return {"path": relative, "sha256": hashlib.sha256(expected).hexdigest()}
