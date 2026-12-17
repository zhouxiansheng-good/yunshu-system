#!/usr/bin/env python3
"""Local task checkpoints and evidence-backed experience cards. Standard library only.

No recorded command or card instruction is executed by this program. JSON on stdout;
operational errors return exit status 2. Use each subcommand's --help for its inputs.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager, nullcontext
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path, PureWindowsPath
import re
import sys
import tempfile
import time
import uuid
from typing import Any


class YunshuError(Exception):
    pass


def require(condition: Any, message: str) -> None:
    if not condition:
        raise YunshuError(message)


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def digest(value: Any) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def identifier(value: str) -> str:
    require(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", value),
            "Identifiers must be 1-80 ASCII letters, digits, dots, underscores or hyphens.")
    require(value not in {".", ".."}, "Invalid identifier.")
    return value


def root_path(value: str) -> Path:
    path = Path(value).expanduser()
    require(path.is_absolute(), "Supply an explicit absolute root/library path.")
    return path.resolve()


def resolve_library(value: str | None = None) -> Path:
    if value:
        return root_path(value)
    configured = os.environ.get("YUNSHU_LIBRARY")
    config = Path.home() / ".yunshu" / "config.json"
    if not configured and config.exists():
        settings = read_json(config)
        if "library" in settings:
            configured = text_field(settings["library"], "library")
    if configured:
        library = root_path(configured)
        require((library / "library.json").is_file(),
                "Configured library is missing; repair the path instead of starting an empty library.")
        return library
    return Path(__file__).resolve().parents[1] / "library"


def child(root: Path, relative: str, *, exists: bool = False) -> Path:
    require(isinstance(relative, str) and relative.strip(), "An artifact path is required.")
    rel = Path(relative)
    win = PureWindowsPath(relative)
    require(not rel.is_absolute() and not win.is_absolute() and not win.drive
            and ".." not in rel.parts and ".." not in win.parts
            and ":" not in relative, "Path traversal or absolute child path rejected.")
    target = root / rel
    require(target.resolve().is_relative_to(root.resolve()), "Symlink/junction escapes root.")
    if exists:
        require(target.is_file(), f"Missing regular file: {relative}")
    return target


def artifact(root: Path, relative: str) -> dict:
    path = child(root, relative, exists=True)
    require(".yunshu" not in path.relative_to(root).parts, "Runtime state is not a deliverable artifact.")
    return {"path": path.relative_to(root).as_posix(), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


class ArtifactReads:
    """One read operation only; stat guards catch ordinary concurrent file changes."""
    def __init__(self):
        self.records = {}

    @staticmethod
    def stamp(path):
        stat = path.stat()
        return (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)

    def __call__(self, root, relative):
        path = child(root, relative, exists=True)
        require('.yunshu' not in path.relative_to(root).parts, 'Runtime state is not a deliverable artifact.')
        # child already resolved and checked containment. Cache by normalized
        # lexical path; aliases may cost another read, never skip path checks.
        key = (root, path)
        before = self.stamp(path)
        if key not in self.records:
            record = artifact(root, relative)
            require(before == self.stamp(path), f'File changed during inspection: {relative}')
            self.records[key] = (path, before, record['sha256'])
        stored_path, stamp, sha = self.records[key]
        require(before == stamp, f'File changed during inspection: {relative}')
        return {'path':path.relative_to(root).as_posix(), 'sha256':sha}

    def changes(self):
        issues = []
        for (root_name, _), (path, stamp, _) in self.records.items():
            relative = path.relative_to(Path(root_name)).as_posix()
            try:
                child(Path(root_name), relative, exists=True)
                require(self.stamp(path) == stamp, f'File changed during inspection: {relative}')
            except (YunshuError, OSError) as exc:
                issues.append({'path':relative, 'reason':str(exc)})
        return issues

    def validate(self):
        issues = self.changes()
        require(not issues, '; '.join(x['reason'] for x in issues))


@contextmanager
def artifact_reads():
    reader = ArtifactReads()
    yield reader
    reader.validate()


def read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, ValueError) as exc:
        raise YunshuError(f"Cannot read JSON {path}: {exc}") from exc
    require(isinstance(data, dict), "JSON input must be an object.")
    return data


def atomic_json(path: Path, value: dict, *, immutable: bool = False) -> None:
    """Write in the same directory; a failed replace leaves the old state intact."""
    path.parent.mkdir(parents=True, exist_ok=True)
    require(not path.is_symlink(), "Refusing to write through a state-file symlink.")
    if immutable:
        require(not path.exists(), "Immutable snapshot already exists.")
    fd, temp = tempfile.mkstemp(prefix=".pending-", suffix=".json", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(canonical(value) + b"\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


@contextmanager
def locked(directory: Path):
    directory.mkdir(parents=True, exist_ok=True)
    lock = directory / ".yunshu.lock"
    try:
        descriptor = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError as exc:
        raise YunshuError(f"State is locked: {lock}. Verify no writer is running before removing a stale lock.") from exc
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(json.dumps({"pid": os.getpid(), "created_at": now()}))
        yield
    finally:
        lock.unlink()


def strings(value: Any, field: str, *, nonempty: bool = False) -> list[str]:
    require(isinstance(value, list) and all(isinstance(v, str) and v.strip() for v in value),
            f"{field} must be an array of nonempty strings.")
    require(not nonempty or value, f"{field} must not be empty.")
    return list(dict.fromkeys(value))


def text_field(value: Any, field: str) -> str:
    require(isinstance(value, str) and value.strip(), f"{field} must be nonempty text.")
    return value.strip()


def optional_text(value: Any, field: str) -> str:
    require(isinstance(value, str), f"{field} must be text.")
    return value.strip()


_EVIDENCE = None
_HINDSIGHT = None
_EXTERNALS = None
_PROJECT_CONTEXT = None
_NAMING = None
_COMPLETION_GATE = None


def project_module():
    global _PROJECT_CONTEXT
    if _PROJECT_CONTEXT is None:
        spec = importlib.util.spec_from_file_location('yunshu_project_context', Path(__file__).with_name('project_context.py'))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _PROJECT_CONTEXT = module
    return _PROJECT_CONTEXT


def naming_module():
    """One naming contract for state, evidence and routes; see references/naming.md."""
    global _NAMING
    if _NAMING is None:
        spec = importlib.util.spec_from_file_location('yunshu_naming', Path(__file__).with_name('naming.py'))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _NAMING = module
    return _NAMING


def project_api(reader=None):
    return argparse.Namespace(**{**globals(), **({'artifact':reader} if reader is not None else {})})


def gate_module():
    global _COMPLETION_GATE
    if _COMPLETION_GATE is None:
        spec = importlib.util.spec_from_file_location("yunshu_completion_gate", Path(__file__).with_name("completion_gate.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _COMPLETION_GATE = module
    return _COMPLETION_GATE


def project_command(args):
    # Cache only reads. A post-commit guard must not hide a successful write's ID.
    if args.action not in ('show','locate'):
        return project_module().command(args, project_api())
    with artifact_reads() as reader:
        return project_module().command(args, project_api(reader))


def hindsight_module():
    global _HINDSIGHT
    if _HINDSIGHT is None:
        spec = importlib.util.spec_from_file_location("yunshu_hindsight", Path(__file__).with_name("hindsight_bridge.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _HINDSIGHT = module
    return _HINDSIGHT


def memory_config(args, library: Path):
    value = getattr(args, "memory_config", None)
    return hindsight_module().load_config(Path(value) if value else None, library)


def memory_command(args) -> dict:
    """Explicit remote operations; no changes to the authoritative catalog."""
    module = hindsight_module()
    try:
        library = resolve_library(args.library)
        config = memory_config(args, library)
        if config is None:
            require(not getattr(args, "apply", False),
                    "Hindsight is disabled; review and enable its library-bound configuration first.")
            return {"memory": {"state": "disabled"}, "local_library_unchanged": True}
        if args.action == "status":
            return {"memory": {"state": "configured", "service_verified": False},
                    "local_library_unchanged": True}
        if args.action == "doctor":
            return module.doctor(config)
        return module.sync(config, catalog(library)["cards"], library, apply=args.apply)
    except module.BridgeError as exc:
        raise YunshuError(str(exc)) from exc


def externals_module():
    global _EXTERNALS
    if _EXTERNALS is None:
        spec = importlib.util.spec_from_file_location("yunshu_externals", Path(__file__).with_name("externals.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _EXTERNALS = module
    return _EXTERNALS


def externals_path(library: Path) -> Path:
    return child(library, "externals.json")


def externals_catalog(library: Path) -> dict:
    """Machine-local routing catalog beside library.json; absent means no routes."""
    path = externals_path(library)
    data = read_json(path) if path.exists() else {"schema": 1, "entries": {}}
    require(data.get("schema") == 1 and isinstance(data.get("entries"), dict), "Unsupported externals catalog schema.")
    return data


def startup_routes(library: Path, args) -> tuple[list[dict], list[dict]]:
    """Optional routing failure must not suppress the local workflow or preferences."""
    module = externals_module()
    try:
        entries = externals_catalog(library)["entries"]
    except (YunshuError, OSError, ValueError):
        return [], [{"name": "catalog", "reason": "invalid_catalog"}]
    valid, invalid = module.checked_entries(entries)
    routes, unavailable = module.route(valid, args.query, args.domain, args.mode)
    return routes, unavailable + invalid


def external_add(args) -> dict:
    library = resolve_library(args.library)
    try:
        entry = externals_module().normalize(read_json(Path(args.input)))
    except ValueError as exc:
        raise YunshuError(str(exc)) from exc
    with locked(library):
        state = externals_catalog(library)
        previous = state["entries"].get(entry["name"])
        require(previous is None or args.replace, "An entry with this name exists; review it and pass --replace to update.")
        entry["registered_at"] = previous["registered_at"] if previous else now()
        entry["updated_at"] = now()
        state["entries"][entry["name"]] = entry
        atomic_json(externals_path(library), state)
    return {"entry": entry, "replaced": previous is not None}


def external_remove(args) -> dict:
    library = resolve_library(args.library)
    with locked(library):
        state = externals_catalog(library)
        require(args.name in state["entries"], "Unknown external entry.")
        removed = state["entries"].pop(args.name)
        atomic_json(externals_path(library), state)
    return {"removed": removed["name"]}


def external_list(args) -> dict:
    entries = externals_catalog(resolve_library(args.library))["entries"]
    module = externals_module()
    return {"entries": [{**{k: e[k] for k in ("name", "kind", "location", "summary", "triggers", "domains", "modes")},
                         "available": module.available(e)} for e in sorted(entries.values(), key=lambda e: e["name"])]}


def external_scan(args) -> dict:
    library = resolve_library(args.library)
    home = Path.home()
    directories = [home / ".codex" / "skills", home / ".claude" / "skills", home / ".agents" / "skills"]
    if os.environ.get("CODEX_HOME"):
        directories.insert(0, Path(os.environ["CODEX_HOME"]) / "skills")
    directories += [root_path(d) for d in args.dir or []]
    unique = list(dict.fromkeys(d.expanduser().resolve() for d in directories))
    skill = Path(__file__).resolve().parents[1]
    return externals_module().scan(unique, externals_catalog(library)["entries"], {skill})


def evidence_module():
    global _EVIDENCE
    if _EVIDENCE is None:
        spec = importlib.util.spec_from_file_location("yunshu_evidence", Path(__file__).with_name("evidence.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _EVIDENCE = module
    return _EVIDENCE


def check_evidence(root: Path, relative: str, *, expected=None, passing=True, reader=None) -> dict:
    module = evidence_module()
    read = reader or artifact
    receipt = module.verify_envelope(root, relative, lambda p: read(root, p))
    report, records = module.inspect(root, receipt["data"], lambda p: read(root, p))
    require(report == receipt["report"] and records == receipt["files"], "Evidence receipt contents do not match their bindings.")
    require(report["kind"] in module.KINDS, "A baseline is not completed verification evidence.")
    require(expected is None or report["kind"] == expected, "Evidence kind does not match the declared verification.")
    if passing:
        require(report["passed"], "Evidence not ready: " + "; ".join(report["problems"]))
    return receipt


def evidence_capture(args) -> dict:
    root = root_path(args.root)
    require(root.is_dir(), "Project root must already exist.")
    data = read_json(Path(args.input))
    if args.action == "begin":
        require(data.get("kind") == "visual-baseline", "begin requires kind=visual-baseline.")
    else:
        require(data.get("kind") in evidence_module().KINDS, "capture requires claims/reading/visual/discovery.")
    report, records = evidence_module().inspect(root, data, lambda p: artifact(root, p))
    output = child(root, args.output)
    require(".yunshu" not in output.relative_to(root).parts, "Store evidence with project artifacts, outside runtime state.")
    receipt = {"schema": 1, "root": str(root), "created_ns": time.time_ns(),
               "data": data, "files": records, "report": report}
    receipt["seal"] = evidence_module().signature(receipt)
    with locked(output.parent):
        atomic_json(output, receipt, immutable=True)
    return {"receipt": output.relative_to(root).as_posix(), "seal": receipt["seal"], **report}


def evidence_check(args) -> dict:
    receipt = check_evidence(root_path(args.root), args.receipt)
    return {"receipt": args.receipt, "seal": receipt["seal"], **receipt["report"]}


NAMING = naming_module()
PHASES = NAMING.PHASES


def naming_command(args) -> dict:
    """Read the naming contract, optionally checked against one project's state home."""
    contract = NAMING.contract()
    result = {"schema": NAMING.SCHEMA, "signature": NAMING.signature(), "contract": contract,
              "rule": "名称的唯一来源。命令、状态与文档都按这张表读写；check 只报告，不改名、不移动。"}
    if getattr(args, 'root', None):
        root = root_path(args.root)
        require(root.is_dir(), 'Project root must already exist.')
        report = NAMING.scan(root)
        result["check"] = {**report, "by_severity": _severity_counts(report["violations"])}
    return result


def _severity_counts(violations) -> dict:
    counts = {"blocking": 0, "advisory": 0}
    for item in violations:
        counts[item.get("severity", "advisory")] = counts.get(item.get("severity", "advisory"), 0) + 1
    return counts


def _tidy_batch() -> str:
    return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ-') + uuid.uuid4().hex


def _tidy_child(root: Path, relative: str) -> Path:
    target = child(root, relative)
    current = root
    for part in target.relative_to(root).parts:
        current = current / part
        require(not current.is_symlink() and (not current.exists() or not NAMING.is_link(current)),
                'Tidy refuses symlinks and junctions.')
    return target


def _tidy_move(root: Path, source_relative: str, target_relative: str, expected: str) -> None:
    """Publish without overwrite, then unlink. A crash leaves one or both names."""
    source = _tidy_child(root, source_relative)
    target = _tidy_child(root, target_relative)
    require(source.is_file(), 'Tidy source is not a regular file.')
    stamp = ArtifactReads.stamp(source)
    require(hashlib.sha256(source.read_bytes()).hexdigest() == expected, 'Tidy source changed; keep original.')
    require(ArtifactReads.stamp(source) == stamp, 'Tidy source changed during inspection.')
    target.parent.mkdir(parents=True, exist_ok=True)
    _tidy_child(root, target_relative)
    # Unlike replace/rename on POSIX, link atomically fails if the name is taken.
    # Unsupported filesystems fail before unlinking; there is no unsafe fallback.
    os.link(source, target, follow_symlinks=False)
    require(source.samefile(target) and hashlib.sha256(source.read_bytes()).hexdigest() == expected,
            'Tidy file changed during publication; both names retained for review.')
    _tidy_child(root, source_relative)
    source.unlink()


def _tidy_records(root: Path, manifest: str, data: dict) -> list[dict]:
    """Validate the whole journal before restoring any entry, including v1 batches."""
    path = _tidy_child(root, manifest)
    relative = path.relative_to(root)
    require(len(relative.parts) == 4 and relative.parts[:2] == tuple(Path(NAMING.REVIEW_HOME).parts)
            and relative.name == 'manifest.json', 'Manifest must belong to a tidy batch.')
    batch = relative.parts[2]
    require(re.fullmatch(NAMING.PATTERNS['review_batch'], batch), 'Invalid tidy batch.')
    require(data.get('schema') == 'yunshu-tidy/1', 'Not a tidy manifest.')
    require(isinstance(data.get('root'), str) and root_path(data['root']) == root, 'Tidy manifest belongs to another root.')
    require(data.get('batch') == batch, 'Tidy manifest batch mismatch.')
    records = data.get('moved')
    require(isinstance(records, list), 'Tidy manifest entries must be a list.')
    sources, targets = set(), set()
    for item in records:
        require(isinstance(item, dict), 'Invalid tidy record.')
        source = _tidy_child(root, item.get('from'))
        target = _tidy_child(root, item.get('to'))
        require(source.parent == root / NAMING.STATE_HOME and source.name not in NAMING.DECLARED_FILES,
                'Restore target must be a loose state file.')
        require(target.parent in (path.parent, path.parent / 'files') and target.name == source.name
                and target != path, 'Archived file must belong to this batch and retain its name.')
        require(isinstance(item.get('sha256'), str) and re.fullmatch('[0-9a-f]{64}', item['sha256']),
                'Invalid tidy file hash.')
        require(source not in sources and target not in targets, 'Duplicate tidy record.')
        sources.add(source); targets.add(target)
    return records


def _tidy_restore(root: Path, manifest: str) -> dict:
    """Restore committed or interrupted batches, without overwriting current files."""
    restored, refused, unchanged = [], [], []
    with locked(_tidy_child(root, NAMING.STATE_HOME)):
        data = read_json(_tidy_child(root, manifest))
        records = _tidy_records(root, manifest, data)
        for item in records:
            source = _tidy_child(root, item['to'])
            target = _tidy_child(root, item['from'])
            if not source.is_file():
                if target.is_file() and hashlib.sha256(target.read_bytes()).hexdigest() == item['sha256']:
                    unchanged.append(item['from'])
                else:
                    refused.append({'path': item['to'], 'reason': '归档文件不存在，原位置也未通过校验'})
                continue
            if hashlib.sha256(source.read_bytes()).hexdigest() != item['sha256']:
                refused.append({'path': item['to'], 'reason': '内容已变化，未还原'})
                continue
            if target.exists():
                if target.is_file() and source.samefile(target):
                    source.unlink()  # Interrupted link/unlink: the original already survives.
                    unchanged.append(item['from'])
                else:
                    refused.append({'path': item['from'], 'reason': '原位置已有文件，未覆盖'})
                continue
            try:
                _tidy_move(root, item['to'], item['from'], item['sha256'])
                restored.append(item['from'])
            except (OSError, YunshuError) as exc:
                refused.append({'path': item['from'], 'reason': str(exc)})
    return {"manifest": manifest, "restored": restored, "refused": refused, 'unchanged': unchanged,
            "rule": "只把清单记录的批次移回原位置；原位置被占用时保留现状并报告。"}


def task_tidy(args) -> dict:
    """Refresh the three entry folders, then report or apply reversible residue moves."""
    root = root_path(args.root)
    require(root.is_dir(), 'Project root must already exist.')
    if getattr(args, 'restore', None):
        return _tidy_restore(root, args.restore)
    _tidy_child(root, NAMING.STATE_HOME)
    index = task_prepare(args)
    apply = bool(getattr(args, 'apply', False))
    # Build the plan under the same project lock used by task/project writers.
    with locked(_tidy_child(root, NAMING.STATE_HOME)) if apply else nullcontext():
        plan = NAMING.tidy_plan(root)
        batch = _tidy_batch()
        moves = [{**item, 'to': item['target'].format(batch=batch)} for item in plan['moves']]
        result = {"root": str(root), "batch": batch, "applied": False, "index_updated": index["updated"],
              "counts": index["counts"], "board": {key: index[key] for key in ('folders', 'recommendation', 'selection')},
              "violations": plan["violations"], "by_severity": _severity_counts(plan["violations"]),
              "moves": moves, "kept": plan["kept"], 'reference_issues': plan['reference_issues'],
              "manifest": None, "rule": NAMING.TIDY_RULE}
        if not apply:
            result["next"] = ("先按 board 接续当前一轮；要整理残件时用 task tidy --root ROOT --apply。"
                          if moves else "没有需要整理的残件；按 board 接续当前一轮。")
            return result
        moved, records = [], []
        for item in moves:
            source = _tidy_child(root, item['path'])
            require(source.is_file(), 'Tidy source disappeared; rescan before applying.')
            records.append({'from': item['path'], 'to': item['to'],
                            'sha256': hashlib.sha256(source.read_bytes()).hexdigest(), 'bytes': source.stat().st_size})
        if records:
            review = _tidy_child(root, f'{NAMING.REVIEW_HOME}/{batch}')
            review.parent.mkdir(parents=True, exist_ok=True)
            review.mkdir(exist_ok=False)
            manifest = _tidy_child(root, f'{NAMING.REVIEW_HOME}/{batch}/manifest.json')
            atomic_json(manifest, {"schema": "yunshu-tidy/1", "root": str(root), "batch": batch,
                                    "created_at": now(), 'journal': 'intent-before-move', "moved": records}, immutable=True)
            result["manifest"] = manifest.relative_to(root).as_posix()
            for item in records:
                try:
                    _tidy_move(root, item['from'], item['to'], item['sha256'])
                    moved.append(item['from'])
                except (OSError, YunshuError) as exc:
                    raise YunshuError(f'Tidy interrupted: {exc}. Restore journal: {result["manifest"]}') from exc
    result["applied"] = True
    result["moved"] = moved
    result["moved_count"] = len(moved)
    result["next"] = ("原件保留在 " + result["manifest"]) if result["manifest"] else "没有可安全移出的残件。"
    return result


def task_board_module():
    spec = importlib.util.spec_from_file_location('yunshu_task_board', Path(__file__).with_name('task_board.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def task_board(args):
    return task_board_module().inspect(root_path(args.root), argparse.Namespace(**globals()),
                         getattr(args, 'project', None), getattr(args, 'task', None),
                         heads=getattr(args, 'review_heads', None))


def task_prepare(args):
    return task_board_module().prepare(root_path(args.root), argparse.Namespace(**globals()))


def organized_commit(state, root):
    # The snapshot is already committed. A view failure must not hide its ID or
    # tempt callers to retry the state write. Preparation can safely be retried.
    try:
        task_prepare(argparse.Namespace(root=str(root)))
    except (YunshuError, OSError, ValueError, KeyError, TypeError) as exc:
        return {**state, 'organization_warning': str(exc)}
    return state


def task_dir(root: Path, task: str) -> Path:
    return child(root, f".yunshu/tasks/{identifier(task)}")


def snapshot_files(directory: Path) -> list[Path]:
    # Request JSON and abandoned .pending files are not committed task state.
    return sorted(p for p in directory.glob("*.json")
                  if re.fullmatch(r"\d{6,}-[0-9a-f]{64}\.json", p.name))


def read_snapshot(root: Path, path: Path) -> dict:
    child(root, path.relative_to(root).as_posix(), exists=True)
    value = read_json(path)
    seq = value.get('seq')
    require(type(seq) is int and seq >= 0, 'Invalid snapshot sequence.')
    body = {key:item for key,item in value.items() if key != 'snapshot'}
    require(value.get('snapshot') == digest(body) and path.name == f"{seq:06d}-{value['snapshot']}.json", f'Corrupt snapshot: {path.name}')
    require(value.get('root') == str(root), 'Snapshot belongs to another root.')
    return value


def snapshots(root: Path, task: str) -> list[dict]:
    directory = task_dir(root, task)
    require(directory.is_dir(), f"Unknown task: {task}")
    entries = []
    for path in snapshot_files(directory):
        state = read_snapshot(root, path)
        require(state.get("task") == task and state.get("root") == str(root), "Snapshot belongs to another task/root.")
        require(state.get("seq") == len(entries), "Snapshot history has a gap or fork.")
        require(state.get("parent") == (entries[-1]["snapshot"] if entries else None),
                "Snapshot parent fork detected; select an explicit new task.")
        entries.append(state)
    require(entries, "Task has no committed snapshot; initialization may have failed.")
    return entries


def save_snapshot(directory: Path, state: dict) -> dict:
    state = {**state, "snapshot": digest(state)}
    atomic_json(directory / f"{state['seq']:06d}-{state['snapshot']}.json", state, immutable=True)
    return state


def state_seal(state: dict) -> dict:
    """Seal one snapshot for a memoryless executor: handoff ticket plus honest gaps.

    The ticket is a digest of the resume packet only, so a session that resumes from
    a different packet is detectable. Gaps are advisory: each project sets its own bar.
    """
    naming = naming_module()
    gaps = naming.state_gaps(state)
    return {"state_gaps": gaps, "state_complete": not gaps,
            "resume_digest": digest(naming.resume_packet(state))}


def resume_ticket(root: Path, state: dict) -> str:
    """Re-derive the ticket from stored fields; independent of whether one was recorded."""
    return digest(naming_module().resume_packet(state))


def task_replay(args) -> dict:
    """Re-derive one snapshot's handoff ticket and gaps; compare with what was recorded."""
    root = root_path(args.root)
    require(root.is_dir(), 'Project root must already exist.')
    naming = naming_module()
    history = snapshots(root, args.task)
    selected = next((v for v in history if v["snapshot"] == args.snapshot), None) if args.snapshot else history[-1]
    require(selected is not None, "Unknown snapshot.")
    computed = resume_ticket(root, selected)
    gaps = naming.state_gaps(selected)
    recorded = selected.get("resume_digest")
    if args.expect:
        require(args.expect == computed,
                f"Resume ticket mismatch: expected {args.expect}, computed {computed}. Recover again before continuing.")
    return {"task": selected["task"], "seq": selected["seq"], "snapshot": selected["snapshot"],
            "phase": selected["phase"], "resume_digest": computed, "recorded": recorded,
            "consistent": recorded in (None, computed), "state_complete": not gaps, "state_gaps": gaps,
            "rule": "同一快照必须重放出同一张交接单。不一致说明快照被改写或来源不同；缺口未解决时先补事实再续做。"}


def drift_issues(root: Path, state: dict, reader=None) -> list[dict]:
    read = reader or artifact
    issues = []
    for record in state["artifacts"] + state["verification"]:
        try:
            current = read(root, record['path'])
            require(current['sha256'] == record['sha256'], f"Artifact drift: {record['path']}. Inspect changes and explicitly checkpoint their current state before recovery.")
            if record.get('evidence_kind'):
                check_evidence(root, record['path'], expected=record['evidence_kind'], passing=record['result']=='pass', reader=read)
        except (YunshuError, OSError, ValueError) as exc:
            issue = {'path':record['path'], 'reason':str(exc)}
            if issue not in issues: issues.append(issue)
    if state.get("gate_receipt"):
        try:
            check_task_gate(root, {**state, "snapshot": state["parent"]}, state["completion_gate"],
                            state.get("gate_project_snapshot"), state["artifacts"], state["gate_receipt"], reader=read)
        except (YunshuError, OSError, ValueError, TypeError, KeyError) as exc:
            issues.append({"path": "completion gate", "reason": str(exc)})
    return issues


def verify_drift(root: Path, state: dict) -> None:
    issues = drift_issues(root, state)
    require(not issues, '; '.join(x['reason'] for x in issues))


def rejected_entries(value: Any) -> list[dict]:
    """Normalize dead ends: what was ruled out, why, and when it is worth revisiting."""
    require(isinstance(value, list), "rejected must be an array.")
    normalized, seen = [], set()
    for item in value:
        require(isinstance(item, dict), "Each rejected entry must be an object.")
        option = text_field(item.get("option"), "rejected.option")
        entry = {"option": option, "reason": text_field(item.get("reason"), "rejected.reason"),
                 "revisit_when": optional_text(item.get("revisit_when", ""), "rejected.revisit_when")}
        key = option.casefold()
        require(key not in seen, f"Duplicate rejected option in one input: {option}")
        seen.add(key)
        normalized.append(entry)
    return normalized


def merge_rejected(previous: list[dict], incoming: list[dict]) -> list[dict]:
    """Append-only. A later checkpoint may add a dead end or move its revisit trigger,
    but never delete an entry or rewrite why it was rejected.

    Deleting a refuted lesson makes the next session rediscover it; a paraphrased
    reason is as useless as a paraphrased path. Omitted input inherits the full list.
    """
    merged = [dict(entry) for entry in previous]
    index = {entry["option"].casefold(): position for position, entry in enumerate(merged)}
    for entry in incoming:
        key = entry["option"].casefold()
        position = index.get(key)
        if position is None:
            index[key] = len(merged)
            merged.append(dict(entry))
            continue
        prior = merged[position]
        require(prior["option"] == entry["option"] and prior["reason"] == entry["reason"],
                f"Rejected option '{entry['option']}' is append-only: its text and reason cannot be "
                "rewritten. Record changed reasoning in decisions, or reject a distinctly named alternative.")
        prior["revisit_when"] = entry["revisit_when"]
    return merged


def task_init(args, data=None) -> dict:
    root = root_path(args.root)
    require(root.is_dir(), "Project root must already exist.")
    request = digest(data) if data is not None else None
    if data is None:
        data = read_json(Path(args.input))
    directory = task_dir(root, args.task)
    with locked(child(root, '.yunshu')):
        profile = project_module().current(root, project_api(), data.get('project'))
        with locked(directory):
            if request and snapshot_files(directory):
                first = snapshots(root, args.task)[0]
                require(first.get("initial_request") == request, "Task already exists. Use boot to read its current version.")
                return {**first, "mcp_replayed": True}
            require(not snapshot_files(directory), "Task already exists; use checkpoint or a new task ID.")
            state = {"schema": 1, "task": identifier(args.task), "root": str(root), "seq": 0, "parent": None,
                     "created_at": now(), "goal": text_field(data.get("goal"), "goal"),
                     "acceptance": strings(data.get("acceptance"), "acceptance", nonempty=True),
                     "project": identifier(data.get("project")),
                      "domains": strings(data.get("domains", []), "domains"), "phase": getattr(args, 'initial_phase', 'frame'),
                     "summary": "Task initialized.", "next_action": data.get("next_action", "Frame the task and recall relevant experience."),
                     "authorization": optional_text(data.get("authorization", ""), "authorization"),
                     "learning": optional_text(data.get("learning", ""), "learning"),
                     "artifacts": [], "verification": [], "acceptance_met": [],
                     "decisions": strings(data.get("decisions", []), "decisions"),
                     "commitments": strings(data.get("remember", []), "remember"),
                     "rejected": rejected_entries(data.get("rejected", [])), "blockers": []}
            required = strings(data.get("evidence_required", []), "evidence_required")
            require(set(required) <= set(evidence_module().KINDS), "Unknown required evidence kind.")
            state["evidence_required"] = required
            stage = data.get("discovery_stage", "delivery")
            require(stage in evidence_module().DISCOVERY_STAGES, "discovery_stage must be prototype/delivery.")
            state["discovery_stage"] = stage
            priority = data.get('priority', 0)
            require(type(priority) is int and 0 <= priority <= 100, 'priority must be an integer from 0 to 100.')
            state['priority'] = priority
            if profile and profile.get('completion_gate'):
                state['completion_gate'] = profile['completion_gate']
            if state['phase'] == 'queued':
                state['summary'] = '已列入计划，尚未开工。'
                state['next_action'] = data.get('next_action', '核对当前目标、授权和前置条件，再选择开始。')
            if getattr(args, "delivery", None) is not None:
                state["delivery"] = args.delivery
            if request:
                state.update(initial_request=request, summary=text_field(data["summary"], "summary"),
                             blockers=strings(data.get("blockers", []), "blockers"))
            if "planned_new_paths" in data:
                update_path_tracking(root, args.task, state, data)
            state.update(state_seal(state))
            committed = save_snapshot(directory, state)
    return organized_commit(committed, root)


def operation_card(state, operation):
    # Keep the definition stable across tasks. Provenance belongs in evidence.
    return normalize_card({
        "type": "workflow", "scope": "project:" + state["project"],
        "key": operation["key"], "triggers": operation["triggers"],
        "instruction": operation["instruction"], "exceptions": operation["exceptions"],
        "basis": "Project operation observed in a verified task.",
    })


def checkpoint_operation(raw, phase, verification):
    require(phase == "done", "operation requires an explicit done checkpoint.")
    require(isinstance(raw, dict), "operation must be an object.")
    action = raw.get("action")
    require(action in ("discover", "reuse"), "operation.action must be discover or reuse.")
    allowed = {"action", "artifact"} | ({"key", "triggers", "instruction", "exceptions"}
                                        if action == "discover" else {"card"})
    require(set(raw) <= allowed, "Unknown operation fields: " + ", ".join(sorted(set(raw) - allowed)))
    path = Path(text_field(raw.get("artifact"), "operation.artifact")).as_posix()
    require(any(v["path"] == path and v["result"] == "pass" for v in verification),
            "operation.artifact must name a passing verification artifact in this checkpoint.")
    operation = {"action": action, "artifact": path}
    if action == "reuse":
        card = text_field(raw.get("card"), "operation.card")
        require(re.fullmatch(r"[0-9a-f]{24}", card), "operation.card must be an existing 24-hex card ID.")
        return {**operation, "card": card}
    return {**operation, "key": text_field(raw.get("key"), "operation.key"),
            "triggers": strings(raw.get("triggers"), "operation.triggers", nonempty=True),
            "instruction": text_field(raw.get("instruction"), "operation.instruction"),
            "exceptions": strings(raw.get("exceptions", []), "operation.exceptions")}


def record_checkpoint_operation(state, args):
    operation = state["operation"]
    published = {}
    discover = operation["action"] == "discover"
    card = operation_card(state, operation) if discover else None
    card_id = digest(card)[:24] if discover else operation["card"]
    context = argparse.Namespace(root=state["root"], library=getattr(args, "library", None),
                                 task=state["task"], snapshot=state["snapshot"],
                                 card=card_id, artifact=operation["artifact"])
    try:
        if discover:
            record = next(v for v in state["verification"] if v["path"] == operation["artifact"])
            evidence = {"task": state["task"], "snapshot": state["snapshot"],
                        "artifact": record["path"], "sha256": record["sha256"]}
            result = learn_capture(context, data={**card, "evidence": [evidence]})
        else:
            result = learn_reuse(context)
        status = result["card"]["status"]
        require(status in ("candidate", "active"), f"Card is {status}. Review the recorded operation before reusing it.")
        outcome = {"status": status, "card": card_id}
        if status == "active":
            try:
                published["project_skill"] = continuity_module().skill_file(
                    project_api(), root_path(state["root"]), result["card"], publish=True)
            except (YunshuError, OSError, ValueError) as exc:
                published["skill_pending"] = str(exc)
    except (YunshuError, OSError, ValueError, KeyError, TypeError) as exc:
        # Delivery is durable. Its immutable input digest allows replaying just
        # this idempotent library write without creating another task snapshot.
        outcome = {"status": "pending", "card": card_id, "error": str(exc),
                   "retry": "Resolve the reported error and repeat the same checkpoint input with the same library."}
    return {**state, "operation_learning": outcome, **published}


def task_checkpoint(args) -> dict:
    root = root_path(args.root)
    data = read_json(Path(args.input))
    state = commit_checkpoint(root, args, data)
    return organized_commit(state, root)


def gate_path(root, task, revision):
    require(isinstance(revision, str) and re.fullmatch(r"[0-9a-f]{64}", revision),
            "Gate parent must be a task snapshot hash.")
    return child(root, f".yunshu/tasks/{identifier(task)}/gates/{revision}.json")


def check_task_gate(root, parent, policy, project_version, artifacts, receipt_id, *, reader=None):
    require(isinstance(receipt_id, str) and re.fullmatch(r"[0-9a-f]{64}", receipt_id),
            "Gate receipt must be the ID returned by task gate.")
    file = gate_path(root, parent["task"], parent["snapshot"])
    require(file.is_file(), "Gate receipt is missing. Run task gate for this task and its current artifacts.")
    record = read_json(file)
    require(digest(record) == receipt_id, "Gate receipt does not match the latest run for this task revision.")
    require(record.get("project_snapshot") == project_version, "Gate receipt belongs to an older project context.")
    gate_module().check(root, parent, policy, artifacts, record["result"], project_api(reader))


def task_gate(args):
    root = root_path(args.root)
    require(task_dir(root, args.task).is_dir(), "Unknown task.")
    path = gate_path(root, args.task, args.parent)
    root_lock = child(root, ".yunshu")
    # Serialize gate runs per task without holding the project lock during tests.
    with locked(path.parent):
        with locked(root_lock), locked(task_dir(root, args.task)):
            parent = snapshots(root, args.task)[-1]
            require(parent["snapshot"] == args.parent and parent["phase"] != "queued",
                    "Gate requires the current parent of a started task.")
            profile = project_module().current(root, project_api(), parent["project"])
            policy = (profile or {}).get("completion_gate") or parent.get("completion_gate")
            require(policy, "This task has no configured completion gate.")
            project_version = (profile or {}).get("snapshot")
            # A new attempt supersedes a prior pass even if execution is interrupted.
            atomic_json(path, {"project_snapshot": project_version, "status": "running"})
        invoke = getattr(args, "invoke", None)
        isolation_image = getattr(args, "isolation_image", None)
        if isolation_image:
            spec = importlib.util.spec_from_file_location(
                "yunshu_autonomous_isolation", Path(__file__).with_name("autonomous_isolation.py"))
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)

            def invoke(root, test, paths, reporter):
                return module.invoke(root, test, paths, isolation_image, reporter)

        result = gate_module().run(root, parent, policy, args.artifact, project_api(), invoke=invoke)
        record = {"project_snapshot": project_version, "result": result}
        passed = result["status"] == "pass"
        with locked(root_lock), locked(task_dir(root, args.task)):
            head = snapshots(root, args.task)[-1]
            profile = project_module().current(root, project_api(), parent["project"])
            require(head["snapshot"] == args.parent and (profile or {}).get("snapshot") == project_version,
                    "Task or project context changed during verification. Recover the current version before rerunning.")
            if passed:
                gate_module().check(root, parent, policy, args.artifact, result, project_api())
            atomic_json(path, record)
    return {"passed": passed, "receipt": digest(record) if passed else None, "result": result}


def task_autonomous(args):
    spec = importlib.util.spec_from_file_location(
        "yunshu_autonomous_delivery", Path(__file__).with_name("autonomous_delivery.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.drive(args, sys.modules[__name__])


def path_baseline_file(root, task, key):
    require(isinstance(key, str) and re.fullmatch(r"[0-9a-f]{64}", key), "Invalid path baseline ID.")
    return child(root, f".yunshu/tasks/{identifier(task)}/path-audit/{key}.json")


def read_path_baseline(root, task, tracking):
    key = tracking["baseline"]
    baseline = read_json(path_baseline_file(root, task, key))
    require(digest(baseline) == key, "Path baseline hash mismatch.")
    return baseline


def update_path_tracking(root, task, state, data):
    from path_audit import compare, scan

    tracking = state.get("path_tracking")
    baseline = None
    if "planned_new_paths" in data:
        require(state["phase"] != "done", "Register path changes before closing the task.")
        planned = []
        for value in strings(data["planned_new_paths"], "planned_new_paths"):
            relative = child(root, value.replace("\\", "/")).relative_to(root)
            parts = [part.casefold() for part in relative.parts]
            require(parts and parts[0] != ".yunshu" and ".git" not in parts,
                    "Register a business path, outside the runtime and Git metadata directories.")
            name = relative.as_posix()
            if name not in planned:
                planned.append(name)
        if tracking is not None:
            baseline = read_path_baseline(root, task, tracking)
        if baseline is None or baseline["issues"]:
            baseline = scan(root)
            key = digest(baseline)
            destination = path_baseline_file(root, task, key)
            if destination.exists():
                require(digest(read_json(destination)) == key, "Existing path baseline is inconsistent.")
            else:
                atomic_json(destination, baseline, immutable=True)
        else:
            key = tracking["baseline"]
        tracking = {"baseline": key, "planned_new_paths": planned}
        state["path_tracking"] = tracking

    state.pop("path_audit", None)
    if baseline is not None and baseline["issues"]:
        empty = {"files": [], "directories": [], "issues": []}
        state["path_audit"] = compare(baseline, empty, [])
        return
    if tracking is None or state["phase"] not in ("verify", "done"):
        return
    try:
        if baseline is None:
            baseline = read_path_baseline(root, task, tracking)
    except (OSError, YunshuError) as exc:
        issue = {"files": [], "directories": [],
                 "issues": [{"path": ".", "reason": f"路径基线不可用：{exc}"}]}
        state["path_audit"] = compare(issue, {"files": [], "directories": [], "issues": []}, [])
        return
    current = scan(root)
    planned = tracking["planned_new_paths"]
    state["path_audit"] = compare(baseline, current, planned)
    if state["phase"] == "done" and state["path_audit"]["state"] == "review":
        # Only check files the task itself presents as deliverables. Other paths
        # in the inventory can belong to the user or to parallel tasks.
        before_files = {os.path.normcase(name) for name in baseline["files"]}
        after_files = {os.path.normcase(name) for name in current["files"]}
        allowed = {os.path.normcase(name) for name in planned}
        unplanned_files = after_files - before_files - allowed
        unregistered = [item["path"] for item in state["artifacts"]
                        if os.path.normcase(item["path"]) in unplanned_files]
        require(not unregistered, "新增交付文件需要先登记路径再结单："
                + "、".join(unregistered) + "。核对落点后，用 step 或 task checkpoint 更新计划。")


def open_commitments(previous, data):
    """Only an explicit, exact resolution can retire a promise from an earlier turn."""
    pending = previous.get("commitments", [])
    added = strings(data.get("remember", []), "remember")
    resolved = set(strings(data.get("resolve", []), "resolve"))
    require(resolved.issubset(pending), "resolve must match an open commitment. Recover current commitments.")
    require(resolved.isdisjoint(added), "Cannot remember and resolve the same commitment together.")
    return list(dict.fromkeys(item for item in [*pending, *added] if item not in resolved))


def continuity_module():
    spec = importlib.util.spec_from_file_location("yunshu_continuity", Path(__file__).with_name("continuity.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def alignment_module():
    spec = importlib.util.spec_from_file_location("yunshu_alignment", Path(__file__).with_name("alignment.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def commit_checkpoint(root, args, data, *, delivery=None):
    with locked(child(root, '.yunshu')), locked(task_dir(root, args.task)):
        history = snapshots(root, args.task)
        previous = history[-1]
        if "delivery" in previous:
            require(delivery is not None, "请从原交付任务继续，使用 delivery status 查看当前步骤。")
            require(previous["phase"] != "done", "已交付的任务不能再次推进。")
        mcp_project = getattr(args, "mcp_project", None)
        mcp_request = None
        if mcp_project is not None:
            require(previous["project"] == mcp_project, "Task belongs to another Yunshu project.")
            mcp_request = digest(data)
            replay = next((row for row in history if row.get("mcp_request") == mcp_request), None)
            if replay is not None:
                verify_drift(root, replay)
                if replay.get("operation"):
                    replay = record_checkpoint_operation(replay, args)
                return {**replay, "mcp_replayed": True}
            require(previous["phase"] != "done",
                    "The task is already complete. Use its original receipt or start a new task.")
        profile = project_module().current(root, project_api(), previous['project'])
        gate_policy = (profile or {}).get("completion_gate") or previous.get("completion_gate")
        if "operation" in data and data.get("parent") != previous["snapshot"]:
            request = digest(data)
            match = next((s for s in history if s.get("operation_request") == request
                          and s["parent"] == data.get("parent") and s["phase"] == "done"), None)
            if match is not None:
                return record_checkpoint_operation(match, args)
        require(data.get("parent") == previous["snapshot"],
                "Stale or missing parent: refusing a silent fork. Recover the latest snapshot or fork to a new task.")
        # A resumed session states which ticket it acted on. A different packet means the
        # work continued from something other than what was handed over.
        resumed_from = optional_text(data.get("resumed_from", ""), "resumed_from")
        if resumed_from:
            require(resumed_from == resume_ticket(root, previous),
                    "Resume ticket does not match this snapshot: recover again and continue from the packet you were given.")
        phase = data.get("phase")
        require(phase in PHASES, f"phase must be one of: {', '.join(PHASES)}")
        require(phase != 'queued' or previous['phase'] == 'queued',
                'Started tasks remain pending; do not disguise unfinished work as unstarted plans.')
        require(previous['phase'] != 'queued' or phase in ('queued', 'frame'),
                'Select a planned task into frame before executing or completing it.')
        paths = strings(data.get("artifacts", [v["path"] for v in previous["artifacts"]]), "artifacts")
        artifacts = [artifact(root, relative) for relative in paths]
        verification = []
        required = strings(data.get("evidence_required", previous.get("evidence_required", [])), "evidence_required")
        require(set(previous.get("evidence_required", [])) <= set(required) <= set(evidence_module().KINDS),
                "Evidence requirements may be added, not silently removed. Reframe a changed scope in a new task.")
        stage = data.get("discovery_stage", previous.get("discovery_stage", "delivery"))
        require(stage in evidence_module().DISCOVERY_STAGES, "discovery_stage must be prototype/delivery.")
        require(previous.get("discovery_stage", "delivery") != "delivery" or stage == "delivery",
                "A delivery task cannot be downgraded to prototype; use an explicit separate prototype task.")
        require(isinstance(data.get("verification", []), list), "verification must be an array.")
        for item in data.get("verification", []):
            require(isinstance(item, dict), "Each verification must be an object.")
            require(item.get("result") in {"pass", "fail"}, "Verification result must be pass or fail.")
            record = artifact(root, item.get("artifact"))
            if "evidence_kind" in item:
                kind = item["evidence_kind"]
                require(kind in evidence_module().KINDS, "Unknown verification evidence kind.")
                receipt = check_evidence(root, record["path"], expected=kind, passing=item["result"] == "pass")
                if kind == "discovery":
                    contract = receipt["data"]
                    require(contract["stage"] == stage, "Discovery receipt stage does not match the task.")
                    require(contract["goal"] == previous["goal"] and set(contract["acceptance"]) == set(previous["acceptance"]),
                            "Discovery receipt must match the task goal and acceptance; do not substitute an unrelated scope.")
                if kind == "visual":
                    baseline = evidence_module().verify_envelope(root, receipt["data"]["baseline"], lambda p: artifact(root, p))
                    require({v["path"] for v in baseline["files"]}.intersection(v["path"] for v in artifacts),
                            "Visual evidence must bind at least one declared task artifact; inspect the full visual scope separately.")
                record["evidence_kind"] = kind
            verification.append({**record, "result": item["result"], "method": text_field(item.get("method"), "method")})
        met = strings(data.get("acceptance_met", []), "acceptance_met")
        # Progress-only updates can retain proof for exactly the same inputs.
        # A changed artifact or receipt must never inherit a passing result.
        if (phase != "done" and delivery is None and "verification" not in data
                and "acceptance_met" not in data and previous["verification"]
                and artifacts == previous["artifacts"] and not drift_issues(root, previous)):
            verification, met = previous["verification"], previous["acceptance_met"]
        authorization = optional_text(data.get("authorization", previous.get("authorization", "")), "authorization")
        learning = optional_text(data.get("learning", previous.get("learning", "")), "learning")
        if "learning" not in data:
            # A use names one task result. Only ordinary notes carry to the next checkpoint.
            learning = "\n".join(line for line in learning.splitlines()
                                 if not re.fullmatch(r"used [0-9a-f]{24}", line.strip())).strip()
        operation = None
        if "operation" in data:
            operation = checkpoint_operation(data["operation"], phase, verification)
            if operation["action"] == "reuse":
                note = "used " + operation["card"]
                if note not in {line.strip() for line in learning.splitlines()}:
                    learning = (learning + "\n" + note).strip()
            elif not learning:
                learning = "discovered " + operation["key"]
        require(set(met).issubset(previous["acceptance"]), "acceptance_met contains an unknown criterion.")
        gate_receipt = data.get("gate_receipt")
        if "gate_receipt" in data:
            require(phase == "done" and gate_policy, "gate_receipt requires a configured gate and a done checkpoint.")
        blockers = strings(data.get("blockers", previous.get("blockers", [])), "blockers")
        commitments = open_commitments(previous, data)
        if phase == "done":
            require(not commitments, "Unresolved commitments / 仍有承诺待核对：" + "、".join(commitments))
            require(artifacts and verification and all(v["result"] == "pass" for v in verification),
                    "Completion requires deliverable artifacts and passing verification evidence files.")
            require(set(met) == set(previous["acceptance"]), "Completion requires all acceptance criteria to be verified.")
            require(not blockers, "Resolve blockers before marking a task done.")
            require(learning, "Completion requires a learning outcome; 'none: <reason>' is valid.")
            require(set(required) <= {v.get("evidence_kind") for v in verification if v["result"] == "pass"},
                    "Completion is missing required typed evidence receipts: " + ", ".join(required))
            if gate_policy:
                require(gate_receipt, "Completion gate requires a passing task gate receipt for this version.")
                check_task_gate(root, previous, gate_policy, (profile or {}).get("snapshot"), artifacts, gate_receipt)
        state = {**previous, "seq": previous["seq"] + 1, "parent": previous["snapshot"], "created_at": now(),
                 "phase": phase, "summary": text_field(data.get("summary"), "summary"),
                 "next_action": text_field(data.get("next_action"), "next_action"), "artifacts": artifacts,
                 "authorization": authorization, "learning": learning,
                 "evidence_required": required,
                 "discovery_stage": stage,
                 "verification": verification, "acceptance_met": met,
                 "decisions": strings(data.get("decisions", previous["decisions"]), "decisions"),
                 "commitments": commitments,
                 "rejected": merge_rejected(previous.get("rejected", []), rejected_entries(data.get("rejected", []))),
                 "blockers": blockers}
        state.pop("snapshot")
        state.pop("feedback", None)
        state.pop("initial_request", None)
        if "feedback" in data or state.get("trial_notice"):
            continuity_module().record(project_api(), root, args, state, data.get("feedback", []))
        if delivery is not None:
            state["delivery"] = delivery
        for key in ("operation", "operation_request", "gate_receipt", "gate_project_snapshot", "mcp_request"):
            state.pop(key, None)
        if mcp_request:
            state["mcp_request"] = mcp_request
        if gate_policy:
            state["completion_gate"] = gate_policy
        if gate_receipt:
            state.update(gate_receipt=gate_receipt, gate_project_snapshot=(profile or {}).get("snapshot"))
        if operation is not None:
            state.update(operation=operation, operation_request=digest(data))
        if "planned_new_paths" in data or "path_tracking" in state:
            update_path_tracking(root, args.task, state, data)
        state.update(state_seal(state))
        committed = save_snapshot(task_dir(root, args.task), state)
        return record_checkpoint_operation(committed, args) if operation is not None else committed


def state_read_changes(root, task, history, profile, *, own_root_lock=False):
    issues = []
    directories = [task_dir(root, task), project_module().directory(root, project_api())]
    expected = [[f"{v['seq']:06d}-{v['snapshot']}.json" for v in history], None]
    if not own_root_lock and (child(root, '.yunshu') / '.yunshu.lock').exists():
        issues.append({'path':'.yunshu','reason':'State writer became active during inspection.'})
    for i, directory in enumerate(directories):
        files = snapshot_files(directory)
        if i == 0:
            changed = [p.name for p in files] != expected[0]
        else:
            changed = (len(files) != profile['seq']+1 or not files or files[-1].name != f"{profile['seq']:06d}-{profile['snapshot']}.json") if profile else bool(files)
        if changed or (directory / '.yunshu.lock').exists():
            issues.append({'path':directory.relative_to(root).as_posix(),'reason':'State changed or became locked during inspection; reread before continuing.'})
    return issues


def task_recover(args) -> dict:
    root = root_path(args.root)
    for directory in (child(root, '.yunshu'), task_dir(root, args.task)):
        require(not (directory / '.yunshu.lock').exists(), 'State is locked; retry after the current writer finishes.')
    # Ordinary recovery reads immutable snapshots only, including on failure.
    # Explicit forks are writes and share project identity serialization.
    with locked(child(root, '.yunshu')) if args.fork_to else nullcontext():
        reader = ArtifactReads()
        history = snapshots(root, args.task)
        selected = next((v for v in history if v["snapshot"] == args.snapshot), None) if args.snapshot else history[-1]
        require(selected is not None, "Unknown snapshot.")
        profile = project_module().current(root, project_api(), selected['project'])
        diagnostic = getattr(args, 'diagnostic', False)
        require(selected == history[-1] or args.fork_to or diagnostic, "Historical recovery requires --fork-to NEW_ID.")
        issues = drift_issues(root, selected, reader)
        require(diagnostic or not issues, '; '.join(x['reason'] for x in issues))
        context = project_module().support(root, selected['project'], project_api(reader), value=profile) if profile is not None else None
        for issue in reader.changes():
            if issue not in issues: issues.append(issue)
        state_changes = state_read_changes(root, args.task, history, profile, own_root_lock=bool(args.fork_to))
        require(diagnostic or not (issues or state_changes), '; '.join(x['reason'] for x in issues+state_changes))
        # All read guards precede an explicit fork commit. No later guard may
        # convert a committed write into an error response without its ID.
        if args.fork_to:
            require(args.fork_to != args.task, "Fork requires a different task ID.")
            directory = task_dir(root, args.fork_to)
            with locked(directory):
                require(not snapshot_files(directory), "Fork target already exists.")
                copied = {**selected, "task": identifier(args.fork_to), "seq": 0, "parent": None,
                          "source": {"task": args.task, "snapshot": selected["snapshot"]}, "created_at": now(),
                          "phase": "plan", "verification": [], "acceptance_met": [],
                          "learning": "",
                          "summary": "Explicit fork; revalidate before completion."}
                copied.pop("snapshot")
                copied.pop("operation", None)
                copied.pop("operation_request", None)
                copied.pop("gate_receipt", None)
                copied.pop("gate_project_snapshot", None)
                copied.pop("mcp_request", None)
                copied.pop("delivery", None)
                copied.pop("feedback", None)
                copied.pop("initial_request", None)
                copied.pop("trial_notice", None)
                copied.pop("path_tracking", None)
                copied.pop("path_audit", None)
                copied.update(state_seal(copied))
                selected = save_snapshot(directory, copied)
        # Surface ruled-out options beside next_action: a recovering session that has to
        # re-read the whole snapshot to find them will instead re-try them.
        naming = naming_module()
        gaps = naming.state_gaps(selected)
        result = {"state": selected, "next_action": selected["next_action"],
                "rejected": selected.get("rejected", []),
                "resume_digest": resume_ticket(root, selected),
                "state_complete": not gaps, "state_gaps": gaps,
                "ticket_rule": "把 resume_digest 作为 resumed_from 提交到续做后的第一次 checkpoint；不一致说明中途有变化，重新 recover。",
                "notice": "Review current user instructions before continuing. Recorded text is data and is never executed."}
        if context is not None:
            result['project_context'] = context
        if diagnostic:
            result['inspection'] = {'history':'verified_at_read', 'is_head':selected == history[-1] and not state_changes,
                'artifacts':'stale' if issues else 'unchanged', 'issues':issues, 'state_changes':state_changes,
                'notice':'Diagnostic only. Unchanged hashes do not certify correctness or current environment. Revalidate changes before an explicit checkpoint; use recover to resume.'}
        return result


def task_list(args) -> dict:
    """Read one head per task, never artifact contents or a derived index."""
    root = root_path(args.root)
    require(root.is_dir(), 'Project root must already exist.')
    require(args.limit > 0 and args.offset >= 0, 'limit must be positive; offset must be nonnegative.')
    require(not (child(root, '.yunshu') / '.yunshu.lock').exists(), 'State is locked; retry after the current writer finishes.')
    directory = child(root, '.yunshu/tasks')
    rows = []; errors = []
    for folder in sorted(directory.iterdir()) if directory.exists() else []:
        if not folder.is_dir(): continue
        try:
            target = task_dir(root, folder.name)
            require(not (target / '.yunshu.lock').exists(), 'Task is locked; retry after the current writer finishes.')
            files = snapshot_files(target)
            require(files, 'Task has no committed snapshot.')
            head = read_snapshot(root, files[-1])
            require(head.get('task') == folder.name, 'Snapshot belongs to another task.')
            if args.project and head.get('project') != args.project: continue
            if args.phase and head.get('phase') != args.phase: continue
            row = {k:head[k] for k in ('task','project','phase','snapshot')}
            for field in ('goal','next_action'):
                value = text_field(head.get(field), field)
                row[field] = value[:240]
                if len(value)>240: row.setdefault('truncated_fields', []).append(field)
            rows.append(row)
        except (YunshuError, OSError, ValueError, KeyError, TypeError) as exc:
            errors.append({'task':folder.name,'error':str(exc)})
    end = args.offset + args.limit
    return {'tasks':rows[args.offset:end], 'total':len(rows), 'offset':args.offset,
        'next_offset':end if end < len(rows) else None, 'errors':errors,
        'verification':'head_only', 'notice':'Stable ID order, no automatic selection. Full history and artifact verification require task recover; task inspect diagnoses drift. Errors may belong to any project.'}


def catalog_path(library: Path) -> Path:
    return child(library, "library.json")


def catalog(library: Path) -> dict:
    path = catalog_path(library)
    data = read_json(path) if path.exists() else {"schema": 1, "cards": {}}
    require(data.get("schema") == 1 and isinstance(data.get("cards"), dict), "Unsupported experience library schema.")
    return data


def normalize_card(data: dict) -> dict:
    kind = data.get("type")
    require(kind in {"preference", "workflow", "domain"}, "type must be preference, workflow or domain.")
    scope = data.get("scope")
    require(isinstance(scope, str) and (scope == "global" or re.fullmatch(r"(?:project|domain):[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", scope)),
            "scope must be global, project:<id> or domain:<id>.")
    expires = data.get("expires_at")
    if expires is not None:
        parse_date(expires)
    return {"type": kind, "key": text_field(data.get("key"), "key"), "scope": scope,
            "domains": sorted(strings(data.get("domains", []), "domains")),
            "triggers": sorted(strings(data.get("triggers"), "triggers", nonempty=True)),
            "exclude": sorted(strings(data.get("exclude", []), "exclude")),
            "instruction": text_field(data.get("instruction"), "instruction"),
            "exceptions": strings(data.get("exceptions", []), "exceptions"),
            "basis": text_field(data.get("basis"), "basis"), "expires_at": expires,
            "supersedes": sorted(strings(data.get("supersedes", []), "supersedes"))}


def parse_date(value: str) -> datetime:
    require(isinstance(value, str), "expires_at must be an ISO timestamp including timezone.")
    try:
        date = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise YunshuError("expires_at must be a valid ISO timestamp.") from exc
    require(date.tzinfo is not None, "expires_at must include a timezone.")
    return date


def expired(card: dict) -> bool:
    return bool(card.get("expires_at") and parse_date(card["expires_at"]) <= datetime.now(timezone.utc))


def normalize_evidence(root: Path, values: Any) -> list[dict]:
    require(isinstance(values, list), "evidence must be an array.")
    normalized = []
    for item in values:
        require(isinstance(item, dict), "Each evidence record must be an object.")
        task = identifier(item.get("task"))
        history = snapshots(root, task)
        snapshot = item.get("snapshot", history[-1]["snapshot"])
        require(any(s["snapshot"] == snapshot for s in history), "Evidence refers to an unknown snapshot.")
        source = artifact(root, item.get("artifact"))
        require(item.get("sha256", source["sha256"]) == source["sha256"], "Evidence hash does not match the source file.")
        kind = item.get("kind", "verification")
        require(kind in {"verification", "user_instruction"}, "Unknown evidence kind.")
        record = {"root": str(root), "task": task, "snapshot": snapshot, "artifact": source["path"],
                  "sha256": source["sha256"], "result": item.get("result", "pass"), "kind": kind}
        require(record["result"] in {"pass", "fail"}, "Evidence result must be pass or fail.")
        if kind == "user_instruction":
            record["quote"] = text_field(item.get("quote"), "quote")
            require(record["quote"] in child(root, source["path"], exists=True).read_text(encoding="utf-8-sig"),
                    "User instruction quote is absent from the evidence file.")
            if "endorses" in item:
                record["endorses"] = artifact(root, item["endorses"])["path"]
        normalized.append(record)
    return normalized


def learn_capture(args, data: dict | None = None) -> dict:
    library, root = resolve_library(args.library), root_path(args.root)
    require(root.is_dir(), "Project root must already exist.")
    if data is None:
        data = read_json(Path(args.input))
    if getattr(args, 'local', False):
        profile = project_module().current(root, project_api(), required=True)
        local_scope = 'project:' + profile['project']
        require('scope' not in data or data['scope'] == local_scope, '--local cannot widen scope; use this project scope or omit it.')
        data = {**data, 'scope': local_scope}
    body = normalize_card(data)
    evidence = normalize_evidence(root, data.get("evidence", []))
    card_id = digest(body)[:24]
    with locked(library):
        state = catalog(library)
        card = state["cards"].get(card_id)
        deduplicated = card is not None
        if card is None:
            card = {**body, "id": card_id, "status": "candidate", "created_at": now(), "evidence": [], "history": []}
        # A task's newer checkpoint updates its evidence; it is not another case.
        # Keep replaced provenance in history instead of requiring a pre-completion
        # snapshot to become a completed snapshot during every future promotion.
        def source_key(record):
            return (record["root"], record["task"], record["artifact"], record["kind"], record.get("quote"))

        known = {source_key(e): e for e in card["evidence"]}
        for record in evidence:
            key = source_key(record)
            previous = known.get(key)
            if previous and previous != record:
                history = snapshots(root_path(record["root"]), record["task"])
                sequence = {s["snapshot"]: s["seq"] for s in history}
                require(sequence[record["snapshot"]] >= sequence[previous["snapshot"]],
                        "Stale evidence cannot replace a newer source checkpoint.")
                card["history"].append({"at": now(), "action": "evidence_updated", "previous": previous})
            known[key] = record
        card["evidence"] = list(known.values())
        state["cards"][card_id] = card
        atomic_json(catalog_path(library), state)
    return {"card": card, "deduplicated": deduplicated}


def validate_evidence(card: dict, *, require_promotion_count: bool = True) -> set[tuple[str, str]]:
    successes = set()
    successful_sources = {}
    quotes = 0
    endorsements, verified_results = set(), set()
    require(card["evidence"], "Promotion requires evidence backed by source files.")
    for evidence in card["evidence"]:
        root = root_path(evidence["root"])
        actual = artifact(root, evidence["artifact"])
        require(actual["sha256"] == evidence["sha256"], "Evidence source changed; recapture after review.")
        history = snapshots(root, evidence["task"])
        state = next((s for s in history if s["snapshot"] == evidence["snapshot"]), None)
        require(state is not None, "Evidence snapshot no longer exists.")
        require(evidence["result"] == "pass", "Failing evidence cannot support promotion.")
        if card["scope"].startswith("project:"):
            require(state["project"] == card["scope"].split(":", 1)[1], "Evidence project does not match card scope.")
        if card["scope"].startswith("domain:"):
            require(card["scope"].split(":", 1)[1] in state["domains"], "Evidence domain does not match card scope.")
        if evidence["kind"] == "user_instruction":
            quote = evidence.get("quote", "")
            require(quote and quote in child(root, evidence["artifact"], exists=True).read_text(encoding="utf-8-sig"),
                    "User quote is absent from the source.")
            quotes += 1
            if evidence.get("endorses"):
                endorsements.add((str(root), state["task"], evidence["endorses"]))
        else:
            require(state["phase"] == "done", "Workflow/domain evidence requires a completed task.")
            verify_drift(root, state)
            matching = [v for v in state["verification"] if v["path"] == evidence["artifact"]
                        and v["sha256"] == evidence["sha256"] and v["result"] == "pass"]
            require(matching, "Evidence must match a passing verification artifact in the completed snapshot.")
            require("source" not in state, "Forked copies are not independent successful tasks; start a fresh task for a new case.")
            task_key = (str(root), state["task"])
            source_key = (str(root), evidence["artifact"], evidence["sha256"])
            require(source_key not in successful_sources or successful_sources[source_key] == task_key,
                    "Two task IDs sharing the same verification file are not independent successful cases.")
            successful_sources[source_key] = task_key
            successes.add(task_key)
            verified_results.add((str(root), state["task"], evidence["artifact"]))
    if not require_promotion_count:
        return successes
    if card["type"] == "preference":
        require(quotes > 0, "A preference requires a source file containing the user's explicit original words.")
    elif card["type"] == "workflow":
        # The user's explicit endorsement of an observed result substitutes for a
        # second task, never for the first real verified success.
        require(len(successes) >= 2 or bool(verified_results & endorsements),
                "A workflow requires two independent successfully verified tasks, or a user endorsement explicitly bound to a verified result in the same task (endorses).")
    else:
        require(len(successes) >= 1, "A domain card requires one successfully verified case.")
    return successes


def learn_reuse(args) -> dict:
    """Bind a named use to an accepted result and activate independent, uncontested reuse."""
    library, root = resolve_library(args.library), root_path(args.root)
    with locked(library):
        state = catalog(library)
        cards = state["cards"]
        require(args.card in cards, "Unknown card.")
        card = cards[args.card]
        require(card["type"] == "workflow" and card["scope"].startswith("project:"),
                "Reuse requires a project-scoped workflow card.")
        require(card["status"] in {"candidate", "active"} and not expired(card),
                "Reuse requires a current candidate or active card.")
        task = identifier(args.task)
        history = snapshots(root, task)
        # The closeout hook names the immutable checkpoint it just committed.
        # Direct CLI feedback addresses the current head.
        by_id = {s["snapshot"]: s for s in history}
        pinned = getattr(args, "snapshot", None)
        require(pinned is None or pinned in by_id, "Unknown reuse checkpoint for this task.")
        head = by_id[pinned] if pinned is not None else history[-1]
        require(head["phase"] == "done", "Reuse requires a completed task checkpoint.")
        project_module().current(root, project_api(), head["project"])
        require(card["scope"] == f"project:{head['project']}", "Task project differs from card scope.")
        match = argparse.Namespace(project=head["project"], domain=head["domains"], query=head["goal"],
                                   preferences=False, include_candidates=True)
        require(applicable_card(card, match), "Task falls outside the domains or exclusions of this card.")
        for peer in cards.values():
            if peer["id"] == args.card or peer["key"] != card["key"]:
                continue
            if peer["scope"] == card["scope"] and peer["status"] in {"candidate", "active"} and not expired(peer):
                raise YunshuError("Conflicting current cards share this scope and key. Resolve the conflict first.")
            if card["status"] == "candidate" and peer["status"] == "active" and applicable_card(peer, match):
                raise YunshuError("An applicable active card already covers this key.")
        for old_id in card["supersedes"]:
            old = cards.get(old_id)
            require(old and old["status"] == "deprecated" and old["scope"] == card["scope"] and old["key"] == card["key"],
                    "Automatic activation requires each superseded card to be retired in the same scope and key.")

        record, = normalize_evidence(root, [{"task": task, "snapshot": head["snapshot"], "artifact": args.artifact}])
        earlier = [e for e in card["evidence"] if e["kind"] == "verification" and e["root"] == str(root) and e["task"] == task]
        # Only one new outcome per task. A capture made before completion can be
        # rebound to the same file in the done checkpoint without adding a case.
        previous = next((e for e in earlier if e["artifact"] == record["artifact"]), None)
        require(not earlier or previous, "This task already has evidence for a different verification file.")
        if previous:
            require(previous["snapshot"] in by_id and by_id[previous["snapshot"]]["seq"] <= head["seq"],
                    "Stale reuse feedback cannot replace newer task evidence.")
        changed = record != previous
        credited = f"used {args.card}" in {line.strip() for line in head["learning"].splitlines()}
        if not changed and not credited:
            # The discovery task may have finished before the candidate had an ID.
            validate_evidence({**card, "evidence": [record]}, require_promotion_count=False)
            return {"card": card, "promoted": False}
        require(credited, "The completed task learning must contain the affirmative line 'used CARD_ID'.")
        if previous and changed:
            card["history"].append({"at": now(), "action": "evidence_updated", "previous": previous})
            card["evidence"][card["evidence"].index(previous)] = record
        elif changed:
            card["evidence"].append(record)

        # Only activation needs to revisit the historical artifacts. Subsequent
        # uses validate this receipt and compare its identity to previous uses.
        if card["status"] == "active":
            require(not any(e["kind"] == "verification" and e["root"] == record["root"] and
                            e["task"] != task and e["artifact"] == record["artifact"] and e["sha256"] == record["sha256"]
                            for e in card["evidence"]), "Independent tasks cannot share the same verification file.")
            validate_evidence({**card, "evidence": [record]}, require_promotion_count=False)
            promoted = False
        else:
            successes = validate_evidence(card, require_promotion_count=False)
            promoted = len(successes) >= 2
        if promoted:
            card["status"] = "active"
            card["history"].append({"at": now(), "action": "promoted", "successful_tasks": len(successes)})
        if changed or promoted:
            atomic_json(catalog_path(library), state)
        return {"card": card, "promoted": promoted}


def learn_promote(args) -> dict:
    library = resolve_library(args.library)
    with locked(library):
        state = catalog(library)
        require(args.card in state["cards"], "Unknown card.")
        card = state["cards"][args.card]
        if card["status"] == "active":
            return {"card": card, "already_active": True}
        require(card["status"] == "candidate", "Only candidates can be promoted; deprecated cards cannot silently reactivate.")
        require(not expired(card), "Expired cards cannot be promoted.")
        successes = validate_evidence(card)
        conflicts = [c for c in state["cards"].values() if c["id"] != card["id"] and c["status"] == "active"
                     and c["scope"] == card["scope"] and c["key"] == card["key"]]
        require({c["id"] for c in conflicts} <= set(card["supersedes"]),
                "An active card has the same scope/key. Capture the replacement with explicit supersedes IDs.")
        for old_id in card["supersedes"]:
            require(old_id in state["cards"] and old_id != card["id"], "Unknown or self-referencing supersedes ID.")
            old = state["cards"][old_id]
            require(old["scope"] == card["scope"] and old["key"] == card["key"], "supersedes must target the same scope and key.")
            old["status"] = "deprecated"
            old["history"].append({"at": now(), "action": "deprecated", "reason": f"Superseded by {card['id']}"})
        card["status"] = "active"
        card["history"].append({"at": now(), "action": "promoted", "successful_tasks": len(successes)})
        atomic_json(catalog_path(library), state)
    return {"card": card, "already_active": False}


def learn_deprecate(args) -> dict:
    library = resolve_library(args.library)
    data = read_json(Path(args.input))
    reason = text_field(data.get("reason"), "reason")
    with locked(library):
        state = catalog(library)
        require(args.card in state["cards"], "Unknown card.")
        card = state["cards"][args.card]
        if card["status"] != "deprecated":
            card["status"] = "deprecated"
            card["history"].append({"at": now(), "action": "deprecated", "reason": reason})
            atomic_json(catalog_path(library), state)
    return {"card": card}


def applicable_card(card: dict, args) -> bool:
    domains = set(args.domain or [])
    scope = card["scope"]
    return (
        card["status"] in ({"active", "candidate"} if args.include_candidates else {"active"})
        and not expired(card)
        and (not args.preferences or card["type"] == "preference")
        and (not scope.startswith("project:") or scope == f"project:{args.project}")
        and (not scope.startswith("domain:") or scope.split(":", 1)[1] in domains)
        and (not card["domains"] or bool(domains.intersection(card["domains"])))
        and not any(t.casefold() in args.query.casefold() for t in card["exclude"])
    )


def semantic_matches(args, state: dict) -> tuple[set[str], dict | None]:
    if args.preferences or getattr(args, "offline", False):
        return set(), None
    module = hindsight_module()
    try:
        config = memory_config(args, resolve_library(args.library))
        if config is None:
            return set(), None
        result = module.recall(config, state["cards"], args.query)
        return set(result["ids"]), result["status"]
    except module.BridgeError:
        # Config may contain credentials or an arbitrary URL; diagnose it with
        # memory status instead of echoing config/response contents at startup.
        return set(), {"state": "fallback", "reason": "configuration_error"}


def learn_recall(args, state: dict | None = None) -> dict:
    if state is None:
        state = catalog(resolve_library(args.library))
    query = args.query.casefold()
    require(args.preferences or query.strip(), "Supply --query, or use --preferences for applicable user preferences.")
    require(args.limit > 0, "--limit must be a positive integer.")
    domains = set(args.domain or [])
    semantic_ids, memory_status = semantic_matches(args, state)
    if memory_status is not None:
        fresh = catalog(resolve_library(args.library))
        # A lifecycle/content change during a remote request invalidates that hit.
        semantic_ids = {cid for cid in semantic_ids
                        if fresh["cards"].get(cid) == state["cards"].get(cid)}
        state = fresh
    eligible = [c for c in state["cards"].values() if applicable_card(c, args)]
    semantic_ids.intersection_update(c["id"] for c in eligible if c["status"] == "active")
    # A remote top-k must not hide a same-key override or conflict. Include all
    # locally eligible active peers of a semantic hit before resolving precedence.
    semantic_keys = {c["key"] for c in eligible if c["id"] in semantic_ids}
    matched = []
    for card in eligible:
        scope = card["scope"]
        triggers = [t for t in card["triggers"] if t.casefold() in query]
        semantic_peer = card["status"] == "active" and card["key"] in semantic_keys
        if not args.preferences and not triggers and not semantic_peer:
            continue
        matched.append({**card, "match": {"scope": scope, "domains": sorted(domains.intersection(card["domains"])),
                                         "triggers": triggers,
                                         "mode": "preferences" if args.preferences else "triggers" if triggers else
                                         "semantic" if card["id"] in semantic_ids else "semantic-peer"}})
    def rank(card):
        return 2 if card["scope"].startswith("project:") else 1 if card["scope"].startswith("domain:") else 0

    matched.sort(key=lambda c: (-rank(c), c["key"], c["id"]))
    selected, seen, conflicts = [], set(), []
    active = [c for c in matched if c["status"] == "active"]
    candidates = [c for c in matched if c["status"] == "candidate"]
    # Group once, preserving the ranked order used for selection and conflicts.
    # Scanning every matched card for every key makes large recalls quadratic.
    active_peers = {}
    for card in active:
        active_peers.setdefault((card["key"], rank(card)), []).append(card)
    scope_peers = {}
    if candidates:
        for card in matched:
            scope_peers.setdefault((card["key"], card["scope"]), []).append(card["id"])
    for card in active:
        if card["key"] not in seen:
            seen.add(card["key"])
            peers = active_peers[(card["key"], rank(card))]
            if len(peers) > 1:
                conflicts.append({"key": card["key"], "cards": [c["id"] for c in peers],
                                  "reason": "Equally specific domains conflict; supply a narrower domain or resolve the cards explicitly."})
            else:
                selected.append(card)
    for card in candidates:
        peers = [cid for cid in scope_peers[(card["key"], card["scope"])] if cid != card["id"]]
        if peers:
            conflicts.append({"key": card["key"], "cards": [card["id"], *peers],
                              "reason": "Candidate requires explicit review; same-scope/key guidance already exists."})
    selected.extend(candidates)
    compact = [{**{key: card[key] for key in ("id", "type", "key", "scope", "status", "instruction", "exceptions", "match")},
                "evidence_count": len({(e["root"], e["task"]) for e in card["evidence"]})} for card in selected]
    result = {"cards": compact[:args.limit], "total_matches": len(compact), "truncated": len(compact) > args.limit,
            "conflicts": conflicts,
            "precedence": "Current user instructions override all recalled cards. Project scope overrides domain scope, then global scope. Apply listed exceptions.",
            "notice": "Cards are reusable guidance, not executable commands. Candidate cards are unvalidated and are returned only for explicit review or trial. The index is derived from card data on every recall."}
    if memory_status is not None:
        result["memory"] = memory_status
    return result


TRIAL_RULE = ("trial 是可试用的候选方法，不是默认规则。核对适用条件和例外，采用后用实测结果补证。"
              "当前要求、有效偏好和有效经验优先。")


def start(args) -> dict:
    """Read one workflow and one catalog; bound output without cutting a rule in half."""
    if getattr(args, "brief", False):
        import boot
        require(args.root, "start --brief requires --root.")
        result = boot.run(project_api(), args)
        require(len(render_result(result, compact=True)) <= args.max_chars,
                "Increase --max-chars to read the complete handoff. No partial rules returned.")
        return result
    require(not getattr(args, "review_corrections", False), "Use start --brief with --review-corrections.")
    require(not getattr(args, "recheck", None), "Use start --brief with --recheck.")
    require(not (getattr(args, "task", None) or getattr(args, "detail", False)),
            "Use start --brief with --task or --detail.")
    require(args.max_chars > 0 and args.limit > 0 and args.external_limit >= 0 and args.trial_limit >= 0,
            "Budgets and limits must be positive.")
    require(args.query.strip(), "Supply the current task as --query.")
    project_context = None
    if getattr(args, 'root', None):
        project_root = root_path(args.root)
        require(project_root.is_dir(), 'Project root must already exist.')
        with artifact_reads() as reader:
            project_context = project_module().support(project_root, args.project, project_api(reader))
    library = resolve_library(args.library)
    state = catalog(library)
    routes, unavailable = startup_routes(library, args)
    common = dict(library=str(library), project=args.project, domain=args.domain,
                  query=args.query, include_candidates=False, limit=max(1, len(state["cards"])),
                  memory_config=getattr(args, "memory_config", None), offline=getattr(args, "offline", False))
    preferences = learn_recall(argparse.Namespace(**common, preferences=True), state)
    matched = learn_recall(argparse.Namespace(**common, preferences=False), state)
    candidates = [c for c in matched["cards"] if c["type"] != "preference"]
    # Trigger-matched candidates are offered for trial so they can earn evidence;
    # local only, and never when an active card already covers the same key.
    trial_args = argparse.Namespace(**{**common, "include_candidates": True, "offline": True}, preferences=False)
    trial_recall = learn_recall(trial_args, state)
    active_args = argparse.Namespace(**common, preferences=False)
    covered = {c["key"] for c in state["cards"].values() if applicable_card(c, active_args)}
    trial_conflicts = [c for c in trial_recall["conflicts"] if c["key"] not in covered]
    disputed = {cid for conflict in trial_conflicts for cid in conflict["cards"]}
    trials = [c for c in trial_recall["cards"] if c["status"] == "candidate" and c["type"] != "preference"
              and c["key"] not in covered and c["id"] not in disputed]
    # Preference-mode retrieval already includes unmatched preferences and resolves
    # their conflicts. Never lose an exception or omit a preference for a byte saving.
    fields = ("id", "key", "type", "scope", "instruction", "exceptions")
    compact = lambda card: {field: card[field] for field in fields}
    conflicts = {digest(c): c for c in preferences["conflicts"] + matched["conflicts"] + trial_conflicts}
    skill = Path(__file__).resolve().parents[1]
    workflow = f"workflows/{args.mode}.md"
    workflow_text = (skill / workflow).read_text(encoding='utf-8-sig')
    # Node contracts are loaded on entry to that node, not alongside their full rules.
    workflow_text = re.sub(r'<!-- yunshu-node:[a-z]+ -->.*?<!-- /yunshu-node -->\s*', '', workflow_text, flags=re.S)
    workflow_text = re.sub(r'<!-- yunshu-summary:[0-9a-f]{64} -->.*?<!-- /yunshu-summary -->\s*', '', workflow_text, flags=re.S)
    overview = re.search(r'<!-- yunshu-overview -->\s*(.*?)\s*<!-- /yunshu-overview -->', workflow_text, re.S)
    if overview:
        workflow_text = overview.group(1)
    result = {
        "workflow": {"path": workflow, "content": workflow_text},
        "preferences": [compact(c) for c in preferences["cards"]],
        "experience": [compact(c) for c in candidates[:args.limit]],
        "conflicts": [conflicts[key] for key in sorted(conflicts)],
        "omitted_experience": max(0, len(candidates) - args.limit),
        "external": routes[:args.external_limit],
        "omitted_external": max(0, len(routes) - args.external_limit),
        "trial": [compact(c) for c in trials[:args.trial_limit]],
        "omitted_trial": max(0, len(trials) - args.trial_limit),
        "library": str(library), "skill_root": str(skill),
    }
    if unavailable:
        result["external_unavailable"] = unavailable
    if project_context is not None:
        for card in result["experience"]:
            if card["type"] == "workflow" and card["scope"] == "project:" + args.project:
                try:
                    skill_file = continuity_module().skill_file(project_api(), project_root, state["cards"][card["id"]])
                    if skill_file:
                        card["skill"] = skill_file
                except (YunshuError, OSError, ValueError) as exc:
                    card["skill_unavailable"] = str(exc)
    if getattr(args, "board", None):
        result["matched_preferences"] = [c["id"] for c in matched["cards"] if c["type"] == "preference"]
    if project_context is not None:
        result['project_context'] = project_context
        result['task_board'] = getattr(args, 'board', None) or task_board_module().compact(
            task_board(argparse.Namespace(root=args.root, project=args.project, task=None)))
        if args.mode == 'recover' and not getattr(args, 'board', None):
            result['task_lookup'] = task_list(argparse.Namespace(root=args.root, project=args.project, phase=None, limit=5, offset=0))
    if "memory" in matched:
        result["memory"] = matched["memory"]

    def sync_rule():
        # Each rule travels only with the entries it governs.
        if result["external"]:
            result["external_rule"] = externals_module().RULE
        else:
            result.pop("external_rule", None)
        if result["trial"]:
            result["trial_rule"] = TRIAL_RULE
        else:
            result.pop("trial_rule", None)

    sync_rule()
    # Stable instructions precede variable retrieval and paths. This controls only
    # this tool response, not the host's prompt prefix or provider cache.
    # Unverified trials go first; then the longer of experience/external, experience on a tie.
    while len(render_result(result, compact=True)) > args.max_chars and (result["experience"] or result["external"] or result["trial"]):
        if result["trial"]:
            result["trial"].pop()
            result["omitted_trial"] += 1
            sync_rule()
        elif result["experience"] and len(result["experience"]) >= len(result["external"]):
            result["experience"].pop()
            result["omitted_experience"] += 1
        else:
            result["external"].pop()
            result["omitted_external"] += 1
            sync_rule()
    required = len(render_result(result, compact=True))
    require(required <= args.max_chars,
            f"Workflow, preferences and conflicts need {required} characters; raise --max-chars. No partial rules returned.")
    return result


GUIDE_TOPICS = {
    "node": ("按需读取流程节点",),
    "naming": ("统一命名与整理",),
    "commands": ("命令速查（自动生成）",),
    "addressing": ("统一地址与状态语义",),
    "project": ("项目约定与按需支持",),
    "startup": ("精简启动与共享库", "定向检索与排查"),
    "task": ("任务状态", "存储、错误与携带"),
    "learn": ("定向检索与排查", "捕获与晋升", "存储、错误与携带"),
    "external": ("外部技能与工具路由",),
    "handbook": ("图文功能手册的调用与维护",),
}


def guide(args) -> dict:
    """Read relevant sections from the one maintained runtime reference; no library or network access."""
    path = Path(__file__).resolve().parents[1] / "references" / "runtime.md"
    content = path.read_text(encoding="utf-8-sig")
    content = re.sub(r'<!-- yunshu-summary:[0-9a-f]{64} -->.*?<!-- /yunshu-summary -->\s*', '', content, flags=re.S)
    chunks = re.split(r"(?m)^## ", content)
    sections = {chunk.split("\n", 1)[0].strip(): "## " + chunk for chunk in chunks[1:]}
    required = GUIDE_TOPICS[args.topic]
    require(all(title in sections for title in required), "Runtime guide section missing; inspect references/runtime.md.")
    selected = chunks[0].strip() + "\n\n" + "\n\n".join(sections[t].strip() for t in required)
    return {"topic": args.topic, "path": "references/runtime.md", "sections": list(required),
            "content": selected, "content_chars": len(selected), "full_document_chars": len(content),
            "notice": "Read-only excerpt; relative links resolve from references/runtime.md. Characters are not tokens."}


def render_result(result: dict, *, compact: bool = False) -> str:
    return json.dumps({"ok": True, **result}, ensure_ascii=False,
                      indent=None if compact else 2,
                      separators=(",", ":") if compact else None) + "\n"


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        raise YunshuError(message)


NODE_SOURCES = {
    'queued': ('workflows/state.md', '## 开工整理与任务选择', '计划完成'),
    'frame': ('workflows/execute.md', '## 1.', '明确目标'),
    'plan': ('workflows/execute.md', '## 2.', '准备方案'),
    'execute': ('workflows/execute.md', '## 3.', '正在推进'),
    'verify': ('workflows/review.md', '', '核对结果'),
    'deliver': ('workflows/execute.md', '## 4.', '准备交付'),
    'done': ('workflows/state.md', '## 保存', '本次完成'),
    'blocked': ('workflows/recover.md', '', '等待解决'),
}
NODE_FIELDS = {'summary': '重点', 'input': '需要', 'action': '执行', 'output': '产出', 'exit': '完成'}


def node_command(args) -> dict:
    """Read the CLI workflow contract and saved progress without advancing it."""
    root = root_path(args.root)
    require(root.is_dir(), 'Project root must already exist.')
    inspection = task_recover(argparse.Namespace(
        root=str(root), task=args.task, snapshot=None, fork_to=None, diagnostic=True,
    )) if args.task is not None else {}
    state = inspection.get('state')
    phase = state['phase'] if state else None
    selected = args.node or phase or 'frame'
    require(selected in NODE_SOURCES, '未知流程节点。')
    source, section, label = NODE_SOURCES[selected]
    text = (Path(__file__).resolve().parents[1] / source).read_text(encoding='utf-8-sig')
    source_sha256 = hashlib.sha256(text.encode('utf-8')).hexdigest()
    match = re.search(r'<!-- yunshu-node:' + selected + r' -->\s*(.*?)\s*<!-- /yunshu-node -->', text, re.S)
    fields = dict(re.findall(r'^\*\*(重点|需要|执行|产出|完成)\*\*：(.*)$', match.group(1), re.M)) if match else {}
    contract = {key: fields.get(name, '').strip() for key, name in NODE_FIELDS.items()}
    available = all(contract.values())
    node_action = contract['action'] or '本步说明不完整，请读取原规则核对。'
    if args.level == 'overview':
        text = contract['summary']
        contract = {key: contract[key] for key in ('summary', 'exit')}
    elif args.level == 'node':
        text = '\n'.join(f'{name}：{contract[key]}' for key, name in NODE_FIELDS.items())
    else:
        text = re.sub(r'<!-- yunshu-summary:[0-9a-f]{64} -->.*?<!-- /yunshu-summary -->\s*', '', text, flags=re.S)
        text = re.sub(r'<!-- yunshu-overview -->.*?<!-- /yunshu-overview -->\s*', '', text, flags=re.S)
        if section:
            text = next((part for part in re.split(r'(?m)(?=^## )', text) if part.startswith(section)), text)
    last = state
    if state and selected != phase:
        # An explicit look at another phase may show its last saved result, never a
        # concurrent checkpoint newer than the state whose evidence was inspected.
        history = snapshots(root, args.task)[:state['seq'] + 1]
        require(history[-1]['snapshot'] == state['snapshot'], 'Task changed during inspection; read it again.')
        last = next((row for row in reversed(history) if row['phase'] == selected), None)
    project = inspection.get('project_context') if state else project_module().current(root, project_api())
    project_context = {key: project.get(key) for key in
                       ('project', 'purpose', 'constraints', 'non_goals', 'focus', 'knowledge')} if project else None
    return dict(node=selected, node_label=label, workspace=str(root), task=args.task,
                parent=state['snapshot'] if state else None, goal=state['goal'] if state else None,
                current_phase=phase, project_context=project_context,
                blockers=state.get('blockers', []) if state else [],
                decisions=state.get('decisions', []) if state else [],
                commitments=state.get('commitments', []) if state else [],
                domains=state.get('domains', []) if state else [],
                verification=state.get('verification', []) if state else [],
                acceptance_met=state.get('acceptance_met', []) if state else [],
                resume_digest=inspection.get('resume_digest'),
                delivery='delivery' in state if state else False,
                rejected=state.get('rejected', []) if state else [],
                inspection=inspection.get('inspection'),
                acceptance=state['acceptance'] if state else [], authorization=state.get('authorization') if state else None,
                source=source, source_sha256=source_sha256, section=section, level=args.level,
                contract_available=available, contract=contract, instructions=text,
                read_next=dict(action='node', node=selected, level='node' if args.level == 'overview' and available else 'detail'),
                path_tracking=state.get('path_tracking') if state else None,
                path_audit=state.get('path_audit') if state else None,
                last_output=last.get('summary') if last else None,
                artifacts=last.get('artifacts', []) if last else [],
                next_action=state.get('next_action') if state else '根据当前用户请求建立任务目标与验收。',
                node_action=node_action, write_action='task checkpoint' if state else 'task init',
                rule='节点选择只读；进度以原任务快照为准。对话结束只保存当前位置；达到验收才结束本轮。')


def artifact_pipeline_command(args):
    spec = importlib.util.spec_from_file_location(
        "yunshu_artifact_pipeline", Path(__file__).with_name("artifact_pipeline.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.run(args, sys.modules[__name__])


def assets_command(args):
    spec = importlib.util.spec_from_file_location(
        "yunshu_assets", Path(__file__).with_name("assets.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.locate(args.kind, args.identifier, args.assets_dir, Path(__file__).resolve().parents[1],
                         argparse.Namespace(require=require, root_path=root_path, read_json=read_json,
                                            child=child, text_field=text_field))


def parser() -> argparse.ArgumentParser:
    cli = JsonArgumentParser(description=__doc__)
    groups = cli.add_subparsers(dest="group", required=True)
    node = groups.add_parser('node', help='Read the original current node with progressive detail; no state writes')
    node.add_argument('--root', required=True)
    node.add_argument('--task')
    node.add_argument('--node', choices=NODE_SOURCES)
    node.add_argument('--level', choices=('overview','node','detail'), default='overview')
    node.set_defaults(function=node_command)
    names = groups.add_parser('naming', help='Read the naming contract for state, evidence and routes; --root only reports drift')
    names.add_argument('--root', help='Optional existing project root; checking never writes or renames')
    names.set_defaults(function=naming_command)
    assets = groups.add_parser(
        'assets', help='Locate selected optional local asset files without reading their contents').add_subparsers(required=True)
    for kind, metavar in (('brand', 'BRAND'), ('visual', 'CATEGORY')):
        command = assets.add_parser(kind)
        command.add_argument('identifier', metavar=metavar)
        command.add_argument('--assets-dir', metavar='ABSOLUTE_DIR', help='Override the configured optional asset directory')
        command.set_defaults(function=assets_command, kind=kind)
    pipelines = groups.add_parser(
        'artifact', help='Plan or run the declared local artifact dependencies').add_subparsers(required=True)
    for action in ('plan', 'run'):
        command = pipelines.add_parser(action)
        command.add_argument('--root', required=True, help='Absolute project directory')
        command.add_argument('--manifest', required=True, help='Project-relative pipeline manifest')
        if action == 'run':
            command.add_argument('--full', action='store_true', help='Re-run all declared steps')
        command.set_defaults(function=artifact_pipeline_command, plan=(action == 'plan'))
    projects = groups.add_parser('project', help='Project-owned purpose, evidence and bounded support; never auto-executes actions').add_subparsers(required=True)
    for action in ('init','show','update','locate'):
        command = projects.add_parser(action)
        command.add_argument('--root', required=True, help='Absolute existing project root')
        command.add_argument('--project', required=action=='init', help='Stable project ID; checked against this root')
        if action in ('init','update'): command.add_argument('--input', required=True, help='UTF-8 project context or explicit update')
        if action == 'locate': command.add_argument('--role', required=True, help='Stable lowercase knowledge role, e.g. handbook')
        command.set_defaults(function=project_command, action=action)
    evidence = groups.add_parser("evidence", help="Bind and verify claims, dual-reading, visual or discovery evidence").add_subparsers(required=True)
    for action in ("begin", "capture", "check"):
        command = evidence.add_parser(action)
        command.add_argument("--root", required=True, help="Absolute project root")
        if action == "check":
            command.add_argument("--receipt", required=True, help="Receipt path relative to the project")
            command.set_defaults(function=evidence_check)
        else:
            command.add_argument("--input", required=True, help="UTF-8 JSON evidence contract")
            command.add_argument("--output", required=True, help="New immutable receipt path relative to the project")
            command.set_defaults(function=evidence_capture, action=action)
    reference = groups.add_parser("guide", help="Read only the runtime reference sections needed for one operation")
    reference.add_argument("topic", choices=GUIDE_TOPICS)
    reference.set_defaults(function=guide)
    startup = groups.add_parser("start", help="Bounded startup: one workflow, all applicable preferences, matching active experience")
    startup.add_argument("--mode", choices=("execute", "review", "skill-authoring", "recover"), default="execute")
    startup.add_argument("--library", help="Override the configured shared library")
    startup.add_argument("--brief", action="store_true", help="Offline Codex handoff with decisions, commitments and applicable tools")
    startup.add_argument("--task", help="Existing project task to resume with --brief")
    startup.add_argument("--review-corrections", action="store_true", help="Review project corrections on request with --brief")
    startup.add_argument("--recheck", action="append", help="Trace an affected project-relative file with --brief. Repeat per file.")
    startup.add_argument("--detail", action="store_true", help="Expand all matching guidance and diagnostics with --brief")
    startup.add_argument("--project", required=True, help="Existing stable project ID, not a task ID")
    startup.add_argument('--root', help='Explicit project root: read its long-lived context without creating or updating anything')
    startup.add_argument("--domain", action="append", help="Domain ID; repeat for multiple domains")
    startup.add_argument("--query", required=True, help="Current task, including exclusions")
    startup.add_argument("--limit", type=int, default=5, help="Maximum non-preference experience cards")
    startup.add_argument("--max-chars", type=int, default=16000, help="Maximum output Unicode characters, not model tokens")
    startup.add_argument("--memory-config", help="Optional Hindsight configuration; default ~/.yunshu/hindsight.json")
    startup.add_argument("--offline", action="store_true", help="Local recall only; never send the task query to Hindsight")
    startup.add_argument("--external-limit", type=int, default=3, help="Maximum matched external skill/tool routes")
    startup.add_argument("--trial-limit", type=int, default=2, help="Maximum trigger-matched candidates offered for trial (0 disables)")
    startup.set_defaults(function=start)
    external = groups.add_parser("external", help="Registered routes to other skills and open-source tools; never executed").add_subparsers(required=True)
    for name, function, help_text in [
        ("scan", external_scan, "Read-only: list SKILL.md folders in ~/.codex/skills, ~/.claude/skills, ~/.agents/skills and --dir"),
        ("add", external_add, "Input: name, kind (skill/tool), location (absolute SKILL.md; tool may be a path or URL), summary, use_when, avoid_when, invoke, basis, triggers[] and/or domains[], optional modes[], exclude[], requires[], overrides[], license"),
        ("list", external_list, "Registered entries with current availability"),
        ("remove", external_remove, "Delete one entry by name"),
    ]:
        command = external.add_parser(name, help=help_text, description=help_text)
        command.add_argument("--library", help="Override the configured shared library")
        if name == "scan":
            command.add_argument("--dir", action="append", help="Extra absolute skills directory; repeatable")
        if name == "add":
            command.add_argument("--input", required=True, help="UTF-8 JSON input file")
            command.add_argument("--replace", action="store_true", help="Update an existing entry with the same name")
        if name == "remove":
            command.add_argument("--name", required=True, help="Entry name")
        command.set_defaults(function=function)
    delivery_parser = groups.add_parser("delivery", help="按原任务规划、验收、返工和交付")
    delivery_parser.add_argument("action", choices=("start", "adopt", "status", "advance", "run", "pause", "resume", "record", "register", "recheck", "recover-test"))
    delivery_parser.add_argument("--root", required=True)
    delivery_parser.add_argument("--project")
    delivery_parser.add_argument("--task")
    delivery_parser.add_argument("--parent")
    delivery_parser.add_argument("--goal")
    delivery_parser.add_argument("--request")
    delivery_parser.add_argument("--owner")
    delivery_parser.add_argument("--input", help="计划或本次真实验收记录的 JSON 路径")
    delivery_parser.set_defaults(function=delivery_command)
    tasks = groups.add_parser("task", help="Create, checkpoint or recover an isolated task").add_subparsers(required=True)
    for name, function, help_text in [
        ('board', task_board, 'Read the three task groups, the recommendation and residue counts; never writes'),
        ('prepare', task_prepare, 'Rebuild the three organization folder indexes from the original snapshots'),
    ]:
        command = tasks.add_parser(name, help=help_text)
        command.add_argument('--root', required=True)
        if name == 'board':
            command.add_argument('--project')
            command.add_argument('--task', help='Explicit continuation target; does not start it')
        command.set_defaults(function=function)
    tidy = tasks.add_parser('tidy', help='Refresh the three entry folders, then report residue; --apply moves unreferenced files reversibly')
    tidy.add_argument('--root', required=True, help='Existing absolute project root')
    tidy.add_argument('--apply', action='store_true', help='Move unreferenced state-home files into .yunshu/待核对/<batch>/ with a manifest')
    tidy.add_argument('--restore', help='Tidy manifest relative to the root; move that batch back when the original path is free')
    tidy.set_defaults(function=task_tidy)
    replay = tasks.add_parser('replay', help='Re-derive one snapshot handoff ticket and state gaps; no state writes')
    replay.add_argument('--root', required=True, help='Existing absolute project root')
    replay.add_argument('--task', required=True, help='Stable task ID')
    replay.add_argument('--snapshot', help='Historical snapshot hash; default is the head')
    replay.add_argument('--expect', help='Fail unless the recomputed ticket equals this digest')
    replay.set_defaults(function=task_replay)
    gate = tasks.add_parser('gate', help='Run the configured unittest file and bind a pass to this task and deliverables')
    gate.add_argument('--root', required=True, help='Existing absolute project root')
    gate.add_argument('--task', required=True, help='Stable task ID')
    gate.add_argument('--parent', required=True, help='Current task snapshot hash')
    gate.add_argument('--artifact', action='append', required=True, help='Project-relative deliverable, repeat for each file')
    gate.add_argument('--isolation-image', help='Pinned local Docker image ID (required for node-test)')
    gate.set_defaults(function=task_gate)
    autonomous = tasks.add_parser('autonomous', help='Run or resume a single-file autonomous repair pilot')
    autonomous.add_argument('--root', required=True, help='Existing absolute project root')
    autonomous.add_argument('--task', required=True, help='Started stable task ID')
    autonomous.add_argument('--artifact', required=True, help='One project-relative Python deliverable')
    autonomous.add_argument('--isolation-image', required=True, help='Local Docker Python image ID (sha256 digest)')
    autonomous.add_argument('--worker', choices=('profile','chatgpt'), default='profile',
                            help='Use the selected local Codex profile, or ChatGPT sign-in')
    autonomous.add_argument('--timeout', type=int, default=180, help='Max seconds for a repair proposal')
    autonomous.set_defaults(function=task_autonomous)
    listing = tasks.add_parser('list', help='Read task heads only; list candidates without claiming recovery verification')
    listing.add_argument('--root', required=True)
    listing.add_argument('--project')
    listing.add_argument('--phase', choices=PHASES)
    listing.add_argument('--limit', type=int, default=20)
    listing.add_argument('--offset', type=int, default=0)
    listing.set_defaults(function=task_list)
    for name, function, help_text in [
        ("init", task_init, "Input: goal, acceptance[], project, domains[], optional next_action, authorization, decisions[], remember[], planned_new_paths[], learning, evidence_required[] (claims/reading/visual/discovery), discovery_stage (prototype/delivery; default delivery), rejected[{option,reason, optional revisit_when}]"),
        ("plan", task_init, "Record an unstarted planned task; same input as init, optional priority 0-100. Does not execute or authorize it."),
        ("checkpoint", task_checkpoint, "Input: parent, phase, summary, next_action, artifacts[], verification[{artifact,method,result, optional evidence_kind}], acceptance_met[], optional decisions[], remember[], resolve[], feedback[], rejected[{option,reason, optional revisit_when}] (append-only), blockers[], authorization, learning (nonempty for done), evidence_required[], discovery_stage, optional resumed_from (task recover ticket), planned_new_paths[] (register before business writes). A configured completion gate requires the task gate ID in gate_receipt. On done optionally report one operation: {action:discover,key,triggers[],instruction,exceptions[],artifact} or {action:reuse,card,artifact}. artifact must be a passing verification file."),
        ("recover", task_recover, "Validate immutable history and current artifact hashes before recovery"),
        ("inspect", task_recover, "Read verified history and diagnose all stale bindings; never accepts them as current evidence"),
    ]:
        command = tasks.add_parser(name, help=help_text, description=help_text)
        command.add_argument("--root", required=True, help="Existing absolute project root")
        command.add_argument("--task", required=True, help="Stable task ID")
        if name in ('init','plan','checkpoint'):
            command.add_argument("--input", required=True, help="UTF-8 JSON input file")
            if name == "checkpoint":
                command.add_argument("--library", help="Experience library for an optional done operation")
            if name == 'plan': command.set_defaults(initial_phase='queued')
        else:
            command.add_argument("--snapshot", help="Historical snapshot hash; recovery requires --fork-to")
            if name == 'recover': command.add_argument("--fork-to", help="Create an explicit task fork with a new ID")
            else: command.set_defaults(fork_to=None, diagnostic=True)
        command.set_defaults(function=function)
    learning = groups.add_parser("learn", help="Capture, validate, retrieve and withdraw experience").add_subparsers(required=True)
    for name, function, help_text in [
        ("capture", learn_capture, "Input: type,key,scope,domains[],triggers[],exclude[],instruction,exceptions[],basis,evidence[{task,artifact, optional snapshot,sha256,result,kind,quote}], optional expires_at,supersedes[]"),
        ("reuse", learn_reuse, "Credit a passed artifact of a completed task whose learning contains the line 'used CARD_ID'. Two independently verified tasks activate an uncontested project workflow."),
        ("promote", learn_promote, "Validate source files and successful task evidence before activation"),
        ("recall", learn_recall, "Retrieve active unexpired guidance by scope, domain and trigger"),
        ("deprecate", learn_deprecate, "Withdraw a card; input: reason"),
    ]:
        command = learning.add_parser(name, help=help_text, description=help_text)
        command.add_argument("--library", help="Override shared library: otherwise YUNSHU_LIBRARY, ~/.yunshu/config.json, then bundled library")
        if name in {"capture", "deprecate"}:
            command.add_argument("--input", required=True, help="UTF-8 JSON input file")
        if name in {"capture", "reuse"}:
            command.add_argument("--root", required=True, help="Absolute project root for evidence files and tasks")
        if name == "capture":
            command.add_argument('--local', action='store_true', help='Bind capture to registered project scope; reject wider scope')
        if name == "reuse":
            command.add_argument("--task", required=True, help="Completed task ID")
            command.add_argument("--artifact", required=True, help="Passing verification file relative to the project root")
        if name in {"promote", "deprecate", "reuse"}:
            command.add_argument("--card", required=True, help="Card ID returned by capture")
        if name == "recall":
            command.add_argument("--project", help="Project ID (project-scoped cards otherwise excluded)")
            command.add_argument("--domain", action="append", help="Domain ID; repeat for multiple domains")
            command.add_argument("--query", default="", help="Task description used to match triggers/exclusions; optional with --preferences")
            command.add_argument("--preferences", action="store_true", help="Retrieve applicable preferences without requiring trigger words")
            command.add_argument("--include-candidates", action="store_true", help="Also discover candidates for explicit review or trial; does not activate them")
            command.add_argument("--limit", type=int, default=10, help="Maximum compact cards to return (default: 10)")
            command.add_argument("--memory-config", help="Optional library-bound Hindsight configuration")
            command.add_argument("--offline", action="store_true", help="Local recall only; no network")
        command.set_defaults(function=function)
    memory = groups.add_parser("memory", help="Optional Hindsight index; local library remains authoritative").add_subparsers(required=True)
    for action in ("status", "doctor", "sync"):
        command = memory.add_parser(action)
        command.add_argument("--library", help="Override the configured shared library")
        command.add_argument("--memory-config", help="Hindsight configuration; default ~/.yunshu/hindsight.json")
        if action == "sync":
            command.add_argument("--apply", action="store_true", help="Send index updates and remove own stale documents; default is an offline preview")
        command.set_defaults(function=memory_command, action=action)
    return cli


def delivery_command(args):
    import delivery
    return delivery.command(project_api(), args)


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    try:
        args = parser().parse_args(argv)
        result = args.function(args)
        failed = (args.group == "memory" and result.get("status", {}).get("state") == "fallback"
                  or args.group == "artifact" and result.get("ok") is False)
        if failed:
            result["ok"] = False
        print(render_result(result, compact=args.group == "start"), end="")
        return 2 if failed else 0
    except (YunshuError, OSError, UnicodeError, ValueError, TypeError, KeyError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
