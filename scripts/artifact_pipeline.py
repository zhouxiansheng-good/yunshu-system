"""Run an explicitly selected, local project artifact pipeline."""
from __future__ import annotations

from collections import defaultdict
from contextlib import contextmanager
import hashlib
from heapq import heappop, heappush
import os
from pathlib import Path, PureWindowsPath
import stat
import subprocess
import tempfile
from time import monotonic_ns


_SCHEMA = 1
_TIMEOUT_SECONDS = 600
_LOG_BYTES = 8_000


def _key(path):
    return os.path.normcase(path.as_posix()).replace("\\", "/")


def _elapsed(started):
    return (monotonic_ns() - started) // 1_000_000


def _ordinary(path, core, *, directory=False, missing=False):
    try:
        info = path.lstat()
    except FileNotFoundError:
        if missing:
            return None
        raise core.YunshuError(f"Missing {'directory' if directory else 'file'}: {path}") from None
    reparse = getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ordinary = stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode) and info.st_nlink == 1
    core.require(ordinary and not reparse and path.resolve() == path,
                 f"Expected an ordinary {'directory' if directory else 'file'} without links or aliases: {path}")
    return info


def _checked_path(root, path, core, *, directory=False, missing=False):
    current = root
    parts = path.relative_to(root).parts
    for index, part in enumerate(parts):
        current /= part
        last = index == len(parts) - 1
        _ordinary(current, core, directory=directory or not last, missing=missing)
    return path


def _project_path(root, relative, core, *, missing=False):
    core.require(isinstance(relative, str) and "\x00" not in relative,
                 "Artifact paths must be project-relative file names.")
    relative = relative.replace("\\", "/")
    parts = relative.split("/")
    core.require(all(part and part not in (".", "..") and part.casefold() != ".yunshu"
                     for part in parts), f"Invalid artifact path: {relative}")
    if os.name == "nt":
        core.require(all(not part.endswith((".", " ")) and not PureWindowsPath(part).is_reserved()
                         for part in parts), f"Windows path alias or device name rejected: {relative}")
    path = core.child(root, relative)
    return _checked_path(root, path, core, missing=missing)


def _executable(root, value, core):
    path = Path(value)
    core.require(path.is_absolute() and ".." not in path.parts,
                 f"argv[0] must be an explicit absolute executable path: {value}")
    if os.name == "nt":
        core.require(path.suffix.lower() in (".exe", ".com"),
                     f"argv[0] must be an .exe or .com file: {value}")
    resolved = path.resolve(strict=True)
    if path.is_relative_to(root):
        _project_path(root, path.relative_to(root).as_posix(), core)
    if resolved.is_relative_to(root):
        _project_path(root, resolved.relative_to(root).as_posix(), core)
    core.require(resolved.is_file() and os.access(resolved, os.X_OK), f"Not an executable file: {value}")
    return resolved


def _paths(root, values, field, core):
    core.require(isinstance(values, list), f"{field} must be an array of file paths.")
    paths = {}
    for value in values:
        path = _project_path(root, value, core, missing=True).relative_to(root)
        key = _key(path)
        core.require(key not in paths, f"Duplicate file in {field}: {value}")
        paths[key] = path.as_posix()
    return paths


def _order(steps, core):
    children = defaultdict(list)
    missing = {}
    ready = []
    for step_id, step in steps.items():
        missing[step_id] = len(step["after"])
        if not missing[step_id]:
            heappush(ready, step_id)
        for parent in step["after"]:
            core.require(parent in steps, f"Unknown dependency of {step_id}: {parent}")
            children[parent].append(step_id)
    ordered = []
    while ready:
        step_id = heappop(ready)
        ordered.append(step_id)
        for child in children[step_id]:
            missing[child] -= 1
            if not missing[child]:
                heappush(ready, child)
    core.require(len(ordered) == len(steps),
                 "Dependency cycle blocks: " + ", ".join(sorted(set(steps) - set(ordered))))
    return ordered


def _manifest(root, manifest, data, core):
    rows = data.get("steps")
    core.require(set(data) == {"steps"} and isinstance(rows, list) and rows,
                 "The pipeline manifest must contain a nonempty steps array.")
    steps = {}
    producers = {}
    manifest_key = _key(manifest.relative_to(root))
    paths = {manifest_key}
    for row in rows:
        core.require(isinstance(row, dict) and set(row) == {"id", "after", "inputs", "outputs", "argv"},
                     "Every step must contain id, after, inputs, outputs and argv.")
        step_id = core.identifier(row["id"])
        core.require(step_id not in steps, f"Duplicate step id: {step_id}")
        after = row["after"]
        core.require(isinstance(after, list), f"{step_id}.after must be an array of step ids.")
        after = [core.identifier(value) for value in after]
        core.require(len(set(after)) == len(after), f"Duplicate dependency in {step_id}.after")
        argv = row["argv"]
        core.require(isinstance(argv, list) and argv and all(isinstance(arg, str) and "\x00" not in arg for arg in argv),
                     f"{step_id}.argv must be a nonempty array of strings.")
        exe = _executable(root, argv[0], core)
        inputs = _paths(root, row["inputs"], f"{step_id}.inputs", core)
        outputs = _paths(root, row["outputs"], f"{step_id}.outputs", core)
        core.require(outputs, f"{step_id} must declare at least one output file.")
        core.require(manifest_key not in outputs, f"{step_id} cannot produce its own pipeline manifest.")
        paths.update(inputs)
        paths.update(outputs)
        for key, value in outputs.items():
            core.require(key not in producers, f"Duplicate output producer for {value}: {producers.get(key)} and {step_id}")
            producers[key] = step_id
        if exe.is_relative_to(root):
            exe_relative = exe.relative_to(root)
            inputs.setdefault(_key(exe_relative), exe_relative.as_posix())
            paths.add(_key(exe_relative))
        steps[step_id] = {"id": step_id, "after": sorted(after), "argv": argv,
                          "inputs": inputs, "outputs": outputs}
    for key in paths:
        for parent in Path(key).parents:
            core.require(_key(parent) not in paths, f"Artifact path overlaps its parent file: {key}")
    ordered = _order(steps, core)
    ancestors = {}
    for step_id in ordered:
        step = steps[step_id]
        parents = set(step["after"])
        ancestors[step_id] = parents.union(*(ancestors[parent] for parent in parents))
        for key, value in step["inputs"].items():
            producer = producers.get(key)
            if producer is None:
                _project_path(root, value, core)
            else:
                core.require(producer in ancestors[step_id],
                             f"Input {value} for {step_id} needs dependency on its producer {producer}.")
    return [steps[step_id] for step_id in ordered]


def _stamp(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _hash(path, core):
    digest = hashlib.sha256()
    path_before = _stamp(path.stat())
    with path.open("rb") as stream:
        before = _stamp(os.fstat(stream.fileno()))
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
        # On Windows, ctime from fstat and path.stat can refer to different times.
        core.require(before == _stamp(os.fstat(stream.fileno())) and path_before == _stamp(path.stat())
                     and before[:4] == path_before[:4],
                     f"File changed while being read: {path}")
    return digest.hexdigest()


def _file_hashes(root, paths, core, *, missing=False):
    hashes = {}
    for key, relative in sorted(paths.items()):
        path = _project_path(root, relative, core, missing=missing)
        try:
            hashes[key] = _hash(path, core)
        except FileNotFoundError:
            if not missing:
                raise
            hashes[key] = None
    return hashes


def _binding(root, step, results, environment_digest, core):
    executable = _executable(root, step["argv"][0], core)
    return {"schema": _SCHEMA, "id": step["id"], "argv_sha256": core.digest(step["argv"]),
            "executable": {"path": str(executable), "sha256": _hash(executable, core)},
            "environment_sha256": environment_digest, "inputs": _file_hashes(root, step["inputs"], core),
            "outputs": sorted(step["outputs"]),
            "predecessors": {parent: results[parent] for parent in step["after"]}}


def _decision(receipt, fingerprint, outputs, full):
    if full:
        return "full"
    if receipt is None:
        return "no_receipt"
    if receipt.get("status") != "complete":
        return "incomplete"
    if receipt.get("fingerprint") != fingerprint:
        return "fingerprint_changed"
    if any(value is None for value in outputs.values()) or receipt.get("outputs") != outputs:
        return "output_changed"
    return "match"


def _tail(stream):
    end = stream.seek(0, os.SEEK_END)
    stream.seek(max(0, end - _LOG_BYTES))
    return stream.read(_LOG_BYTES).decode("utf-8", errors="replace")


def _invoke(root, argv, environment):
    with tempfile.TemporaryFile() as stdout, tempfile.TemporaryFile() as stderr:
        try:
            completed = subprocess.run(argv, cwd=root, env=environment, shell=False, check=False,
                                       stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr,
                                       timeout=_TIMEOUT_SECONDS)
            result = {"returncode": completed.returncode}
            if completed.returncode:
                result["error"] = f"Command exited with status {completed.returncode}."
        except subprocess.TimeoutExpired:
            result = {"returncode": None, "error": f"Command exceeded {_TIMEOUT_SECONDS} seconds."}
        except OSError as exc:
            result = {"returncode": None, "error": str(exc)}
        return {**result, "stdout": _tail(stdout), "stderr": _tail(stderr)}


@contextmanager
def _fresh_outputs(root, step, state_dir, core):
    # Give executed steps a clean output set. A zero exit alone cannot certify
    # an old file, and copying an unchanged result is still a valid new output.
    planned = [(value, _project_path(root, value, core, missing=True))
               for value in step["outputs"].values()]
    _checked_path(root, state_dir, core, directory=True)
    backup = Path(tempfile.mkdtemp(prefix="rollback-", dir=state_dir))
    journal = backup / "restore.json"
    entries = [(relative, source, backup / str(index))
               for index, (relative, source) in enumerate(planned) if source.exists()]
    moved = []
    try:
        core.atomic_json(journal, {"step": step["id"], "files": {entry.name: relative
                         for relative, _, entry in entries}})
        for relative, _, entry in entries:
            os.replace(_project_path(root, relative, core), entry)
            moved.append((relative, entry))
        try:
            yield
        except BaseException:
            # Files that had no predecessor are partial outputs of the failed
            # command. Remove only this step's exact, validated output paths.
            old = {relative for relative, _ in moved}
            for relative, _ in planned:
                if relative not in old:
                    try:
                        _project_path(root, relative, core, missing=True).unlink(missing_ok=True)
                    except (OSError, core.YunshuError):
                        # The pending receipt prevents reuse even if an unsafe
                        # path has to remain for someone to inspect.
                        continue
            raise
    except BaseException as error:
        problems = []
        for relative, entry in moved:
            try:
                source = _project_path(root, relative, core, missing=True)
                _checked_path(root, entry, core)
                source.parent.mkdir(parents=True, exist_ok=True)
                os.replace(entry, source)
            except (OSError, core.YunshuError) as exc:
                problems.append(str(exc))
        if problems:
            raise core.YunshuError(f"{error} Previous outputs remain in {backup}: {'; '.join(problems)}") from error
        journal.unlink(missing_ok=True)
        backup.rmdir()
        raise
    else:
        for _, entry in moved:
            _checked_path(root, entry, core).unlink()
        journal.unlink()
        backup.rmdir()


def _state(root, state_path, manifest_key, core):
    _checked_path(root, state_path, core, missing=True)
    empty = {"schema": _SCHEMA, "root": str(root), "manifest": manifest_key, "steps": {}}
    if not state_path.exists():
        return empty
    saved = core.read_json(state_path)
    if any(saved.get(key) != value for key, value in empty.items() if key != "steps"):
        return empty
    core.require(isinstance(saved.get("steps"), dict) and
                 all(isinstance(receipt, dict) for receipt in saved["steps"].values()),
                 f"Invalid pipeline receipt store: {state_path}")
    return saved


def _process(root, manifest, manifest_sha, steps, state_path, args, core, started):
    manifest_relative = manifest.relative_to(root)
    manifest_key = _key(manifest_relative)
    state = _state(root, state_path, manifest_key, core)
    full = getattr(args, "full", False)
    environment = dict(os.environ)
    environment_digest = core.digest(environment)
    results = {}
    rows = []
    dirty = set()
    failed = False

    def check_manifest():
        path = _project_path(root, manifest_relative.as_posix(), core)
        core.require(_hash(path, core) == manifest_sha, "Pipeline manifest changed during evaluation.")

    def write_state():
        _checked_path(root, state_path, core, missing=True)
        core.atomic_json(state_path, state)

    check_manifest()
    for step in steps:
        step_id = step["id"]
        if failed:
            rows.append({"id": step_id, "status": "blocked", "reason": "prior_failure", "elapsed_ms": 0})
            continue
        before = monotonic_ns()
        row = {"id": step_id}
        try:
            check_manifest()
            if args.plan and (full or dirty.intersection(step["after"])):
                row.update(status="would_run", reason="full" if full else "dependency_changed")
                dirty.add(step_id)
            else:
                binding = _binding(root, step, results, environment_digest, core)
                fingerprint = core.digest(binding)
                outputs = _file_hashes(root, step["outputs"], core, missing=True)
                receipt = state["steps"].get(step_id)
                reason = _decision(receipt, fingerprint, outputs, full)
                row["reason"] = reason
                if reason == "match":
                    row.update(status="reused", outputs=outputs)
                    results[step_id] = core.digest({"fingerprint": fingerprint, "outputs": outputs})
                elif args.plan:
                    row["status"] = "would_run"
                    dirty.add(step_id)
                else:
                    # Write intent first; a crash or partial output never revives the old receipt.
                    state["steps"][step_id] = {"status": "pending", "fingerprint": fingerprint, "binding": binding}
                    write_state()
                    with _fresh_outputs(root, step, state_path.parent, core):
                        command_start = monotonic_ns()
                        row.update(_invoke(root, step["argv"], environment))
                        row["command_ms"] = _elapsed(command_start)
                        core.require(row["returncode"] == 0, row.get("error", "Command failed."))
                        check_manifest()
                        core.require(_binding(root, step, results, environment_digest, core) == binding,
                                     f"Inputs or executable changed while running {step_id}.")
                        outputs = _file_hashes(root, step["outputs"], core)
                    state["steps"][step_id] = {"status": "complete", "fingerprint": fingerprint,
                                               "binding": binding, "outputs": outputs}
                    write_state()
                    row.update(status="ran", outputs=outputs)
                    results[step_id] = core.digest({"fingerprint": fingerprint, "outputs": outputs})
        except (OSError, core.YunshuError) as exc:
            failed = True
            row.update(status="failed", error=str(exc))
            row.setdefault("reason", "evaluation_failed")
        row["elapsed_ms"] = _elapsed(before)
        rows.append(row)
    return {"ok": not failed, "mode": "plan" if args.plan else "run", "manifest": manifest_relative.as_posix(),
            "full": full, "steps": rows, "elapsed_ms": _elapsed(started)}


def run(args, core):
    started = monotonic_ns()
    root = core.root_path(args.root)
    manifest = _project_path(root, args.manifest, core)
    manifest_sha = _hash(manifest, core)
    steps = _manifest(root, manifest, core.read_json(manifest), core)
    state_dir = root / ".yunshu" / "artifact-pipelines" / core.digest(_key(manifest.relative_to(root)))
    _checked_path(root, state_dir, core, directory=True, missing=True)
    state_path = state_dir / "state.json"
    parameters = (root, manifest, manifest_sha, steps, state_path, args, core, started)
    if args.plan:
        return _process(*parameters)
    # Distinct manifests may share an output in the same project.
    with core.locked(state_dir.parent):
        return _process(*parameters)
