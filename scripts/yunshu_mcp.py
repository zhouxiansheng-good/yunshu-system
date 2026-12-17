"""Local stdio MCP transport for the Yunshu task runtime."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys
import tempfile

import boot
import yunshu as core


VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
TEXT = {"type": "string", "minLength": 1}
TEXTS = {"type": "array", "items": TEXT}
BASE = {"root": TEXT, "project": TEXT, "task": TEXT}
VERIFY = {
    "type": "array", "items": {
        "type": "object",
        "properties": {
            "artifact": TEXT, "method": TEXT, "result": {"enum": ["pass", "fail"]},
            "evidence_kind": {"enum": list(core.evidence_module().KINDS)},
        },
        "required": ["artifact", "method", "result"], "additionalProperties": False,
    },
}
OPERATION = {
    "type": "object", "additionalProperties": False,
    "properties": {"action": {"enum": ["discover", "reuse"]}, "artifact": TEXT, "card": TEXT,
                   "key": TEXT, "triggers": TEXTS, "instruction": TEXT, "exceptions": TEXTS},
    "required": ["action", "artifact"],
}
FEEDBACK = {"type": "array", "items": {
    "type": "object", "additionalProperties": False,
    "properties": {"action": {"enum": list(core.continuity_module().EVENTS)}, "group": TEXT,
                   "change": TEXT, "example": TEXT, "triggers": TEXTS, "card": TEXT,
                   "issue": {"enum": list(core.continuity_module().ALIGNMENT_TYPES)}, "exclude": TEXTS},
    "required": ["action", "group"],
}}
CHANGE = {**BASE, "parent": TEXT, "summary": TEXT, "next_action": TEXT, "feedback": FEEDBACK,
          "artifacts": TEXTS, "verification": VERIFY, "blockers": TEXTS, "resumed_from": TEXT,
          "decisions": TEXTS, "remember": TEXTS, "resolve": TEXTS}
CHANGE_REQUIRED = ["root", "project", "task", "parent", "summary", "next_action"]
INITIAL = {"goal": TEXT, "acceptance": TEXTS, "authorization": TEXT, "domains": TEXTS}


def tool(name, description, properties, required, readonly=False):
    return {"name": name, "description": description,
            "inputSchema": {"type": "object", "properties": properties, "required": required,
                            "additionalProperties": False},
            "annotations": {"readOnlyHint": readonly, "openWorldHint": False}}


TOOLS = {row["name"]: row for row in (
    tool("boot", "按项目读目标、决定、未履行承诺、偏好与可用技能。问过往交付或进展用原问句查 related_work，按 task 核对原单，接续传原 task。重要结论看 self_check。纠错时查看 impact，已知受影响文件可用 recheck 传项目相对路径列表。专业资料取值时看 table-lookup。用户要求复盘项目误解时传 review_corrections=true。detail_required 为真时加 detail=true 取完整依据。",
         {**BASE, "query": TEXT, "domain": TEXTS, "mode": {"enum": ["execute", "review", "recover", "skill-authoring"]},
          "detail": {"type": "boolean"}, "recheck": TEXTS, "review_corrections": {"type": "boolean"}}, ["root", "project", "query"], True),
    tool("growth", "仅限本工作区本人日常对话。传 root 和本轮用户原文 text，帮忙整理明确自述、按日接续、查看、更正或撤回。工作任务不用。session、turn、hook_event_name 仅供宿主钩子。",
         {"root": TEXT, "text": TEXT, "session": TEXT, "turn": TEXT,
          "hook_event_name": {"enum": ["UserPromptSubmit"]}}, ["root", "text"]),
    tool("step", "首次用 parent=new、phase=frame、goal 和 acceptance 保存目标。续做传当前版本。remember 追加承诺，resolve 销项，decisions 是当前决定全表，feedback 记录偏好或用户纠正过的误解，按 issue 区分。",
         {**CHANGE, **INITIAL, "phase": {"enum": ["frame", "plan", "execute", "verify", "deliver", "blocked"]},
           "planned_new_paths": TEXTS, "acceptance_met": TEXTS},
         [*CHANGE_REQUIRED, "phase"]),
    tool("gate", "在已登记的任务上运行项目配置的 unittest 或 node:test，使用固定的离线 Docker 镜像。",
         {**BASE, "parent": TEXT, "artifacts": TEXTS}, ["root", "project", "task", "parent", "artifacts"]),
    tool("close", "核对承诺和验收。可附 operation，用通过的证据登记项目方法 discover 或复验 reuse。原请求重放可补写学习。",
         {**CHANGE, "acceptance_met": TEXTS, "learning": TEXT, "gate_receipt": TEXT, "operation": OPERATION},
         [*CHANGE_REQUIRED, "artifacts", "verification", "acceptance_met", "learning"]),
    tool("delivery", "自主交付。start 传目标 goal 与稳定请求编号 request。status 查原单。其余操作用 task 与最新 parent。register、record、recheck 的 payload 是本次操作的 JSON 字符串。advance 只推进一步。",
         {**BASE, "parent":TEXT,"goal":TEXT,"request":TEXT,"payload":TEXT,
          "action":{"enum":["start","adopt","status","advance","pause","resume","register","record","recheck","recover-test"]}},
         ["root","project","action"]),
)}


def validate(value, schema, path="arguments"):
    if "enum" in schema:
        core.require(value in schema["enum"], f"{path} is unsupported.")
        return
    kind = schema["type"]
    if kind == "object":
        core.require(isinstance(value, dict), f"{path} must be an object.")
        props = schema["properties"]
        core.require(not (value.keys() - props.keys()), f"{path} contains unsupported fields.")
        core.require(set(schema["required"]) <= value.keys(), f"{path} is missing required fields.")
        for key, item in value.items():
            validate(item, props[key], f"{path}.{key}")
    elif kind == "array":
        core.require(isinstance(value, list) and len(value) <= 64, f"{path} requires at most 64 entries.")
        for item in value:
            validate(item, schema["items"], path)
    elif kind == "string":
        core.require(isinstance(value, str) and value.strip() and len(value) <= 16000,
                     f"{path} must be nonempty text up to 16000 characters.")
    elif kind == "boolean":
        core.require(type(value) is bool, f"{path} must be a boolean.")


def root_for(value, allowed):
    root = core.root_path(value)
    core.require(root.is_dir() and any(root.is_relative_to(base) for base in allowed),
                 "Project root is outside this MCP server's configured workspaces.")
    return root


def response(state):
    result = {key: state[key] for key in
            ("task", "phase", "parent", "snapshot", "summary", "next_action", "resume_digest",
             "organization_warning", "path_tracking", "path_audit", "commitments", "decisions",
             "blockers", "operation_learning", "project_skill", "skill_pending", "trial_notice")
            if key in state}
    if state["phase"] in ("frame", "verify", "blocked") or state.get("feedback"):
        current = "\n".join([state["goal"], state["summary"], *state["acceptance"]])
        advice = core.evidence_module().review_module("self_check").plan(current)
        if advice:
            result["self_check"] = advice
    return result


def handle(name, values, allowed, image, node_image=None, meta=None):
    core.require(isinstance(name, str) and name in TOOLS, "Unknown tool.")
    if name == "growth" and isinstance(values, dict) and values.get("hook_event_name") == "UserPromptSubmit":
        text = values.get("text")
        if not isinstance(text, str) or not text.strip() or len(text) > 16000:
            return {}
    validate(values, TOOLS[name]["inputSchema"])
    if name == "growth":
        import growth
        return growth.codex(values, meta, allowed)
    root = root_for(values["root"], allowed)
    project = core.identifier(values["project"])
    task = values.get("task")
    if name == "delivery":
        import delivery
        action=values["action"]
        if action=="start":
            core.require(values.get("goal") and values.get("request") and not task,"请提供原目标和请求编号。")
        else:
            core.identifier(task)
            core.require(action=="status" or values.get("parent"),"请先读取当前任务版本。")
        args=argparse.Namespace(root=str(root),project=project,task=task,parent=values.get("parent"),
                                action=action,goal=values.get("goal"),request=values.get("request"),owner=None,input=None)
        if "payload" not in values:
            return delivery.command(core,args)
        core.require(action in ("start","adopt","register","record","recheck"),"此操作无需额外内容。")
        payload=json.loads(values["payload"])
        core.require(isinstance(payload,dict),"请传入 JSON 对象。")
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"request.json"
            core.atomic_json(path,payload)
            args.input=str(path)
            return delivery.command(core,args)
    if name == "boot":
        args = argparse.Namespace(root=str(root), project=project, task=task, query=values["query"],
                                  mode=values.get("mode", "execute"), domain=values.get("domain", []),
                                  detail=values.get("detail", False), recheck=values.get("recheck", []),
                                  review_corrections=values.get("review_corrections", False))
        return boot.run(core, args)
    task = core.identifier(task)
    if name == "step" and values["parent"] == "new":
        core.require(values["phase"] == "frame" and values.get("goal") and values.get("acceptance"),
                     "New task requires phase=frame, goal and acceptance.")
        core.require(not {"artifacts", "verification", "acceptance_met", "resumed_from", "resolve", "feedback"} & values.keys(),
                     "Save progress against an existing snapshot.")
        state = core.task_init(argparse.Namespace(root=str(root), task=task), data=values)
        return {**response(state), "replayed": state.get("mcp_replayed", False)}
    core.require(not INITIAL.keys() & values.keys(), "Initial fields require a new task.")
    head = core.snapshots(root, task)[-1]
    core.require(head["project"] == project, "Task belongs to another Yunshu project.")
    if name == "gate":
        core.require(image or node_image, "Set the pinned Docker image for this test kind when registering the MCP server.")
        core.require(head["phase"] not in ("queued", "done"), "Gate requires an open task.")
        core.require(values["parent"] == head["snapshot"], "Task version changed. Call boot again.")
        profile = core.project_module().current(root, core.project_api(), project)
        policy = (profile or {}).get("completion_gate") or head.get("completion_gate")
        core.require(policy, "This task does not have a configured completion gate.")
        image = node_image if policy.get("kind") == "node-test" else image
        core.require(image, "Set the pinned Docker image for this test kind when registering the MCP server.")
        receipt_path = core.gate_path(root, task, head["snapshot"])
        files = values["artifacts"]
        if receipt_path.is_file():
            record = core.read_json(receipt_path)
            result = record.get("result", {})
            if result.get("status") == "pass" and result.get("runner", {}).get("image") == image:
                try:
                    run_id = core.digest(record)
                    core.check_task_gate(root, head, policy, (profile or {}).get("snapshot"), files, run_id)
                    return {"passed": True, "receipt": run_id, "tests": result["tests"],
                            "passed_tests": result["passed"], "replayed": True}
                except core.YunshuError:
                    pass  # Recheck with the same approved runner if the old pass cannot be reused.
        report = core.task_gate(argparse.Namespace(root=str(root), task=task, parent=head["snapshot"],
                                                    artifact=files, isolation_image=image))
        if report["passed"]:
            result = report["result"]
            return {"passed": True, "receipt": report["receipt"], "tests": result["tests"],
                    "passed_tests": result["passed"]}
        return report
    data = {key: value for key, value in values.items() if key not in BASE}
    data["phase"] = "done" if name == "close" else data["phase"]
    state = core.commit_checkpoint(root, argparse.Namespace(task=task, library=None, mcp_project=project), data)
    if not state.get("mcp_replayed"):
        state = core.organized_commit(state, root)
    return {**response(state), "replayed": state.get("mcp_replayed", False)}


def send(payload):
    print(json.dumps({"jsonrpc": "2.0", **payload}, ensure_ascii=False, separators=(",", ":")), flush=True)


def rpc_error(identifier, code, message):
    send({"id": identifier, "error": {"code": code, "message": message}})


def serve(allowed, image, node_image=None):
    initialized = False
    for line in sys.stdin.buffer:
        if len(line) > 256_000:
            rpc_error(None, -32600, "Request too large")
            continue
        if not line.strip():
            continue
        try:
            request = json.loads(line)
        except (UnicodeError, ValueError):
            rpc_error(None, -32700, "Parse error")
            continue
        if (not isinstance(request, dict) or request.get("jsonrpc") != "2.0" or
                not isinstance(request.get("method"), str)):
            rpc_error(None, -32600, "Invalid request")
            continue
        if "id" not in request:
            continue
        identifier = request["id"]
        if type(identifier) not in (int, str):
            rpc_error(None, -32600, "Invalid request id")
            continue
        method, params = request["method"], request.get("params", {})
        if not isinstance(params, dict):
            rpc_error(identifier, -32602, "Invalid parameters")
            continue
        if method == "initialize" and isinstance(params.get("protocolVersion"), str):
            initialized = True
            selected = params["protocolVersion"] if params["protocolVersion"] in VERSIONS else VERSIONS[0]
            result = {"protocolVersion": selected, "capabilities": {"tools": {}},
                      "serverInfo": {"name": "yunshu-runtime", "version": "4.5.0"}}
        elif method == "ping":
            result = {}
        elif not initialized:
            rpc_error(identifier, -32000, "Initialize the server first")
            continue
        elif method == "tools/list":
            result = {"tools": list(TOOLS.values())}
        elif method == "tools/call":
            try:
                value = handle(params.get("name"), params.get("arguments", {}), allowed, image, node_image, params.get("_meta"))
                result = {"content": [{"type": "text", "text": json.dumps(value, ensure_ascii=False, separators=(",", ":"))}]}
            except (core.YunshuError, OSError, ValueError, KeyError, TypeError, RuntimeError) as error:
                result = {"isError": True, "content": [{"type": "text", "text": str(error)}]}
        else:
            rpc_error(identifier, -32601, "Method not found")
            continue
        send({"id": identifier, "result": result})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-root", required=True, action="append")
    parser.add_argument("--isolation-image")
    parser.add_argument("--node-isolation-image")
    args = parser.parse_args()
    allowed = [core.root_path(value) for value in args.allow_root]
    if any(not base.is_dir() or base == Path(base.anchor) for base in allowed):
        parser.error("--allow-root must select an existing workspace directory")
    for image in (args.isolation_image, args.node_isolation_image):
        if image and not re.fullmatch(r"sha256:[0-9a-f]{64}", image):
            parser.error("Isolation images require the full local sha256 image ID")
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    serve(allowed, args.isolation_image, args.node_isolation_image)


if __name__ == "__main__":
    main()
