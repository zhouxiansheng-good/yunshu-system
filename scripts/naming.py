#!/usr/bin/env python3
"""One naming contract for project state, evidence and routes.

Names live here as data, not prose: commands, project state and documents read
the same table, so a later reader can locate anything without scanning the tree
first. Checking never renames, moves or deletes; tidy only proposes, and
applying a proposal is explicit, reversible and confined to the state home.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from urllib.parse import unquote

SCHEMA = "yunshu-naming/1"

# Task lifecycle. queued is recorded-but-unstarted; blocked is a waiting state.
PHASES = ("queued", "frame", "plan", "execute", "verify", "deliver", "done", "blocked")
PHASE_GROUP = {"queued": "planned", "done": "completed"}
GROUP_DEFAULT = "pending"

# Three rebuildable entry folders. The original snapshot stays the fact source.
GROUPS = {"planned": "计划完成", "pending": "待完成", "completed": "已完成"}
GROUP_INDEX = ".yunshu/{folder}/索引.md"

STATE_HOME = ".yunshu"
TASK_HOME = ".yunshu/tasks"
PROJECT_HOME = ".yunshu/project"
LEARNING_HOME = ".yunshu/learning"
REVIEW_HOME = ".yunshu/待核对"
LOCK_NAME = ".yunshu.lock"
BOARD_MARKER = "<!-- yunshu-board:v1 -->"
BRIEF_MARKER = "<!-- yunshu-summary:"

PATTERNS = {
    "task": r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}",
    "task_canonical": r"\d{8}T\d{6}Z-[0-9a-f]{32}|\d{8}T\d{6}Z-[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}",
    "project": r"[a-z0-9][a-z0-9-]{0,39}",
    "card": r"[0-9a-f]{24}",
    "role": r"[a-z0-9][a-z0-9-]{0,39}",
    "requirement": r"REQ-\d{3,}",
    "feature": r"FEAT-\d{3,}",
    "snapshot": r"\d{6,}-[0-9a-f]{64}\.json",
    "review_batch": r"\d{8}T\d{6}Z(?:-[0-9a-f]{32})?",
}

ROLES = {
    "overview": "项目说明或总体入口",
    "plan": "现有计划或路线",
    "handbook": "操作正文（功能手册）",
    "feature-index": "功能定位索引",
    "verification": "现有验证入口",
}
ROLE_RULE = "小写英文、数字、连字符，1-40 字符，同项目内唯一；role 表示用途，标题改名不改 role。"

EVIDENCE_KINDS = ("claims", "reading", "visual", "discovery")

# State completeness (§1.5): the fields a memoryless executor needs from one
# snapshot alone. Anything outside this set is history, not a resume contract.
RESUME_FIELDS = ("task", "root", "project", "domains", "goal", "acceptance", "phase",
                 "next_action", "authorization", "blockers", "rejected", "artifacts",
                 "verification", "acceptance_met", "evidence_required", "discovery_stage")

# What each phase must carry for a stranger to continue without asking questions.
PHASE_NEEDS = {
    "queued": (),
    "frame": ("goal", "acceptance", "next_action", "authorization"),
    "plan": ("goal", "acceptance", "next_action", "authorization"),
    "execute": ("goal", "acceptance", "next_action", "authorization"),
    "verify": ("goal", "acceptance", "next_action", "verification"),
    "deliver": ("goal", "acceptance", "next_action", "artifacts"),
    "done": ("acceptance_met", "verification"),
    "blocked": ("next_action", "blockers"),
}
GAP_RULE = {
    "goal": "不知道要达成什么",
    "acceptance": "不知道怎样算完成",
    "next_action": "不知道下一步做什么",
    "authorization": "不知道允许做到哪一步",
    "artifacts": "看不到当前产物",
    "verification": "没有可核对的验证记录",
    "acceptance_met": "没有说明哪些验收已满足",
    "blockers": "受阻但没写阻碍是什么",
}

# Directories a project's state home may hold besides tasks and the entry folders.
DECLARED_DIRS = ("tasks", "project", "learning", "待核对", "tmp", "archive", "backups",
                 "knowledge-base", "workflows", "fixtures", "secrets", "artifact-pipelines")
# Loose files allowed directly in the state home.
DECLARED_FILES = (LOCK_NAME, ".gitkeep")

ID_RULE = {
    "task": "ASCII 字母、数字、点、下划线、连字符，1-80 字符；新任务用 UTC 时间加 UUID。",
    "project": "小写 kebab-case，同一项目内稳定，不随任务变化。",
    "card": "经验卡 24 位小写十六进制，由库生成。",
    "role": ROLE_RULE,
    "编号": "沿用已有 ID；新建用 REQ-001 / FEAT-001 形式，重排不改编号。",
}

TIDY_RULE = ("--apply 只整理归属明确的残件：把状态层根目录下没有被任何快照或项目约定引用的文件，"
             "移入 .yunshu/待核对/<批次>/ 并写可还原清单；不删除、不改名、不搬动已被引用的资料。")


def signature() -> str:
    """Stable digest of the whole contract; documents pin it so drift is visible."""
    payload = json.dumps(contract(), ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def contract() -> dict:
    return {
        "schema": SCHEMA,
        "phases": list(PHASES),
        "phase_group": dict(PHASE_GROUP, default=GROUP_DEFAULT),
        "groups": dict(GROUPS),
        "group_index": GROUP_INDEX,
        "homes": {"state": STATE_HOME, "task": TASK_HOME, "project": PROJECT_HOME,
                  "learning": LEARNING_HOME, "review": REVIEW_HOME, "lock": LOCK_NAME},
        "patterns": dict(PATTERNS),
        "roles": dict(ROLES),
        "evidence_kinds": list(EVIDENCE_KINDS),
        "resume_fields": list(RESUME_FIELDS),
        "phase_needs": {key: list(value) for key, value in PHASE_NEEDS.items()},
        "declared_dirs": list(DECLARED_DIRS),
        "declared_files": list(DECLARED_FILES),
        "rules": dict(ID_RULE, **{"整理": TIDY_RULE}),
    }


def group_of(phase: str) -> str:
    return PHASE_GROUP.get(phase, GROUP_DEFAULT)


def resume_packet(state: dict) -> dict:
    """The slice a fresh session receives; a digest of it is the handoff ticket."""
    packet = {field: state.get(field) for field in RESUME_FIELDS}
    packet["artifacts"] = [{k: v.get(k) for k in ("path", "sha256")} for v in packet.get("artifacts") or []]
    packet["verification"] = [{k: v.get(k) for k in ("path", "result", "evidence_kind") if k in v}
                              for v in packet.get("verification") or []]
    packet["rejected"] = [dict(entry) for entry in packet.get("rejected") or []]
    # Old snapshots predate commitments. Their recorded tickets must still replay.
    if "commitments" in state:
        packet.update({key: state[key] for key in ("summary", "decisions", "commitments")})
    if "path_tracking" in state:
        packet["path_tracking"] = state["path_tracking"]
    return packet


def state_gaps(state: dict) -> list[dict]:
    """Fields this phase should carry; advisory, because each project judges its own bar."""
    phase = state.get("phase")
    missing = []
    for field in PHASE_NEEDS.get(phase, ()):
        value = state.get(field)
        if value in (None, "", [], {}):
            missing.append({"field": field, "why": GAP_RULE.get(field, "续做者需要它"), "phase": phase})
    return missing


def index_path(folder: str) -> str:
    return GROUP_INDEX.format(folder=folder)


def is_task_id(name: str) -> bool:
    return bool(re.fullmatch(PATTERNS["task"], name))


def task_id_style(name: str) -> str:
    return "current" if re.fullmatch(PATTERNS["task_canonical"], name) else "legacy"


def check_role(role: str) -> bool:
    return bool(re.fullmatch(PATTERNS["role"], role))


def scan(root) -> dict:
    """Name-only inspection of one project's state home; reads no snapshot contents."""
    root = Path(root)
    home = root / STATE_HOME
    violations = []
    seen = {"tasks": 0, "legacy_tasks": 0, "loose_files": 0, "undeclared_dirs": 0, "task_residue": 0}
    if not home.is_dir():
        return {"state_home": None, "violations": [], "seen": seen}
    for entry in sorted(home.iterdir()):
        name = entry.name
        if entry.is_dir():
            if name == "tasks":
                continue
            if name in DECLARED_DIRS or name in GROUPS.values():
                continue
            seen["undeclared_dirs"] += 1
            violations.append({"kind": "state_dir_undeclared", "severity": "advisory", "path": f"{STATE_HOME}/{name}",
                               "rule": "状态层只保留 tasks、三类入口目录和已声明目录；其他目录属于残件。",
                               "fix": "归入 .yunshu/待核对/ 或登记为已声明目录"})
        else:
            if name in DECLARED_FILES:
                continue
            seen["loose_files"] += 1
            violations.append({"kind": "state_root_file", "severity": "advisory", "path": f"{STATE_HOME}/{name}",
                               "rule": "状态层根目录只放已声明文件；过程文档属于某一轮任务或待核对清单。",
                               "fix": "task tidy --apply 移入 .yunshu/待核对/，或登记到所属任务"})
    tasks = home / "tasks"
    if tasks.is_dir():
        for folder in sorted(tasks.iterdir()):
            if not folder.is_dir():
                continue
            seen["tasks"] += 1
            if not is_task_id(folder.name):
                violations.append({"kind": "task_id_invalid", "severity": "blocking", "path": f"{TASK_HOME}/{folder.name}",
                                   "rule": ID_RULE["task"], "fix": "新建任务使用规范 ID；旧任务保留原名"})
            elif task_id_style(folder.name) == "legacy":
                seen["legacy_tasks"] += 1
                violations.append({"kind": "task_id_legacy", "severity": "advisory", "path": f"{TASK_HOME}/{folder.name}",
                                   "rule": "新任务使用 UTC 时间加 UUID；快照绑定原目录，旧 ID 不重命名。",
                                   "fix": "保留；接续沿用原 ID"})
            for item in sorted(folder.iterdir()):
                if item.is_dir() or re.fullmatch(PATTERNS["snapshot"], item.name) or item.name.startswith("."):
                    continue
                seen["task_residue"] += 1
                violations.append({"kind": "task_residue", "severity": "advisory",
                                   "path": f"{TASK_HOME}/{folder.name}/{item.name}",
                                   "rule": "任务目录保留不可变快照和本轮输入；临时请求文件不长期堆积。",
                                   "fix": "完成轮次后移入 .yunshu/待核对/ 或在交接说明中保留"})
    return {"state_home": STATE_HOME, "violations": violations, "seen": seen}


def is_link(path: Path) -> bool:
    """Also reject Windows junctions on Python versions without is_junction."""
    return path.is_symlink() or bool(getattr(path.lstat(), 'st_file_attributes', 0) & 0x400)


def _reference_texts(root: Path, home: Path) -> tuple[list[str], list[dict]]:
    """Decode references once; an incomplete scan never authorizes a move."""
    texts, issues = [], []
    if home.is_symlink() or (home.exists() and is_link(home)):
        return [], [{'path': str(home), 'reason': 'Linked state home was not scanned.'}]
    def strings(value):
        if isinstance(value, str):
            # Percent escapes can be URL syntax or literal filename characters.
            yield value.replace('\\', '/').casefold()
            yield unquote(value).replace('\\', '/').casefold()
        elif isinstance(value, dict):
            for key, item in value.items():
                yield from strings(key)
                yield from strings(item)
        elif isinstance(value, list):
            for item in value:
                yield from strings(item)
    def error(path, reason):
        issues.append({'path': str(path), 'reason': reason})
    for base in (home / "tasks", home / "project"):
        if base.is_symlink() or (base.exists() and is_link(base)):
            error(base, 'Reference directory is a link; keep loose files.')
            continue
        if not base.is_dir():
            continue
        for directory, dirs, files in os.walk(base, followlinks=False, onerror=lambda exc: error(base, str(exc))):
            for name in list(dirs):
                path = Path(directory, name)
                try:
                    if is_link(path):
                        dirs.remove(name)
                        error(path, 'Linked reference directory was not scanned.')
                except OSError as exc:
                    dirs.remove(name)
                    error(path, str(exc))
            for name in files:
                if not name.lower().endswith('.json'):
                    continue
                path = Path(directory, name)
                try:
                    if is_link(path) or not path.resolve().is_relative_to(root.resolve()):
                        raise ValueError('Linked reference file was not read.')
                    before = path.stat()
                    if before.st_size > 2_000_000:
                        raise ValueError('Reference exceeds read limit; keep loose files.')
                    value = json.loads(path.read_text(encoding='utf-8-sig'))
                    after = path.stat()
                    if (before.st_ino, before.st_size, before.st_mtime_ns) != (after.st_ino, after.st_size, after.st_mtime_ns):
                        raise ValueError('Reference changed during inspection.')
                    texts.extend(strings(value))
                except (OSError, UnicodeError, ValueError, RecursionError) as exc:
                    error(path, str(exc))
    return texts, issues


def tidy_plan(root) -> dict:
    """Propose reversible moves for unreferenced residue in the state home."""
    root = Path(root)
    home = root / STATE_HOME
    report = scan(root)
    moves, kept = [], []
    texts, issues = _reference_texts(root, home)
    if home.is_dir():
        for entry in sorted(home.iterdir()):
            if entry.is_dir() or entry.name in DECLARED_FILES:
                continue
            record = {"path": f"{STATE_HOME}/{entry.name}", "bytes": entry.lstat().st_size}
            if is_link(entry) or not entry.is_file():
                record['reason'] = '链接或非常规文件，保留原位'
                kept.append(record)
            elif issues:
                record['reason'] = '引用检查不完整，保留原位'
                kept.append(record)
            elif any(entry.name.casefold() in text for text in texts):
                record["reason"] = "被快照或项目约定引用"
                kept.append(record)
            else:
                record["target"] = f"{REVIEW_HOME}/{{batch}}/files/{entry.name}"
                moves.append(record)
    return {"moves": moves, "kept": kept, "violations": report["violations"], "reference_issues": issues,
            "batch": None, "rule": TIDY_RULE}
