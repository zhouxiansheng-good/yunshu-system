"""Run the approved gate against a disposable read-only copy in local Docker Desktop."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import shutil
import stat
import subprocess
import tempfile
from threading import Thread
from urllib.parse import quote
import uuid


_TIMEOUT_SECONDS = 60
_OUTPUT_BYTES = 16_000
_DOCKER_HOST = "npipe:////./pipe/dockerDesktopLinuxEngine"
_RESULT_PREFIX = b"\n__YUNSHU_GATE_RESULT__ "
_CONTAINER_RUNNER = """
import json
from pathlib import Path
import subprocess
import sys

runner, test_path = sys.argv[1:]
result_path = Path("/tmp/gate-result.json")
child = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", "-c", runner,
                        "/work", test_path, str(result_path)], check=False)
reported = False
if result_path.is_file():
    try:
        with result_path.open("rb") as stream:
            data = json.loads(stream.read(512))
        tests = data["tests"]
        passed = data["passed"]
        if type(tests) is int and type(passed) is int and 0 <= passed <= tests:
            print("\\n__YUNSHU_GATE_RESULT__ " + json.dumps({"tests": tests, "passed": passed}),
                  flush=True)
            reported = True
    except (OSError, ValueError, TypeError, KeyError):
        pass
sys.exit(child.returncode if reported or child.returncode else 2)
"""
# Node counts an empty file as one passing file. Its per-file summary contains
# only actual test cases. Keep this reporter outside the submitted project.
_NODE_REPORTER = """
import { tap } from 'node:test/reporters';

export default async function* reporter(source) {
    let entry;
    let run;
    async function* observe() {
        for await (const event of source) {
            if (event.type === 'test:summary') {
                if (event.data.file) entry = event.data;
                else run = event.data;
            }
            yield event;
        }
    }
    yield* tap(observe());
    if (!run) return;
    const counts = entry?.counts ?? { tests: 0, passed: 0, failed: 0,
                                     cancelled: 0, skipped: 0, todo: 0 };
    yield '\\n__YUNSHU_GATE_RESULT__ ' + JSON.stringify({
        tests: counts.tests, passed: counts.passed, failed: counts.failed,
        cancelled: counts.cancelled, skipped: counts.skipped, todo: counts.todo,
        success: run.success === true && entry?.success === true
    }) + '\\n';
}
"""
_NODE_COUNTS = ("tests", "passed", "failed", "cancelled", "skipped", "todo")


def _relative(raw):
    if not isinstance(raw, str) or "\\" in raw or ":" in raw:
        raise ValueError("Expected a project-relative gate file.")
    path = PurePosixPath(raw)
    if (not path.parts or path.is_absolute() or PureWindowsPath(raw).drive
            or ".." in path.parts or ".yunshu" in {part.casefold() for part in path.parts}):
        raise ValueError(f"Gate file is outside the allowed project files: {raw!r}")
    return path


def _copy(root, work, records):
    copied = set()
    for record in records:
        relative = _relative(record.get("path") if isinstance(record, dict) else record)
        expected = record.get("sha256") if isinstance(record, dict) else None
        key = relative.as_posix().casefold()
        if key in copied:
            raise ValueError(f"Duplicate isolated gate file: {relative}")
        copied.add(key)
        source = root.joinpath(*relative.parts)
        for member in (source, *source.parents):
            metadata = member.lstat()
            if stat.S_ISLNK(metadata.st_mode) or getattr(metadata, "st_file_attributes", 0) & 0x400:
                raise ValueError(f"Gate file or parent is a link or junction: {relative}")
            if member == root:
                break
        if not source.is_file() or source.resolve() != source:
            raise ValueError(f"Gate input is not an ordinary file: {relative}")
        target = work.joinpath(*relative.parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256()
        with source.open("rb") as incoming, target.open("xb") as outgoing:
            for chunk in iter(lambda: incoming.read(128 * 1024), b""):
                digest.update(chunk)
                outgoing.write(chunk)
        if expected is not None and digest.hexdigest() != expected:
            raise ValueError(f"Gate input changed before staging: {relative}")
    return copied


def _docker_environment():
    # A fresh Docker config plus stripped DOCKER_* variables prevents client proxies
    # and context selection from adding secrets or choosing another daemon.
    return {name: value for name, value in os.environ.items() if not name.upper().startswith("DOCKER_")}


def _container(base, environment, name, staging, image, test, runner_source):
    if runner_source is None:
        entrypoint = "node"
        reporter = "data:text/javascript," + quote(_NODE_REPORTER, safe="")
        command = ["--test", f"--test-reporter={reporter}", f"/work/{test}"]
    else:
        entrypoint = "python"
        command = ["-I", "-B", "-X", "utf8", "-c", _CONTAINER_RUNNER, runner_source, f"/work/{test}"]
    args = [
        *base, "run", "--rm", "--name", name, "--pull", "never", "--network", "none",
        "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges=true",
        "--pids-limit", "128", "--memory", "256m", "--memory-swap", "256m", "--cpus", "1",
        "--log-driver", "none", "--user", "65534:65534", "--workdir", "/work",
        "--mount", f'type=bind,"source={staging}",target=/work,readonly',
        "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=16m,mode=1777",
        "--env", "HOME=/tmp", "--env", "TMPDIR=/tmp", "--entrypoint", entrypoint,
        image, *command,
    ]
    tail = bytearray()

    def read_output(stream):
        for chunk in iter(lambda: stream.read(8192), b""):
            tail.extend(chunk)
            if len(tail) > _OUTPUT_BYTES:
                del tail[:-_OUTPUT_BYTES]

    with subprocess.Popen(args, env=environment, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT) as proc:
        drain = Thread(target=read_output, args=(proc.stdout,), daemon=True)
        drain.start()
        try:
            exit_code = proc.wait(timeout=_TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            exit_code = None
        finally:
            drain.join(timeout=3)
    if exit_code is None:
        # Killing the Docker client alone does not stop a detached test container.
        try:
            subprocess.run([*base, "rm", "--force", name], env=environment, timeout=10,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        except (OSError, subprocess.TimeoutExpired):
            pass
    return exit_code, bytes(tail)


def invoke(root, test, paths, image, runner_source):
    """Run a Python unittest or Node test through pinned, offline Linux Docker."""
    runner = {"kind": "docker-linux", "image": image, "network": "none", "mount": "readonly"}
    node = runner_source is None
    if node:
        runner["runtime"] = "node"

    def result(status, output, exit_code=None, tests=0, passed=0):
        return {"status": status, "exit_code": exit_code, "tests": tests,
                "passed": passed, "output": output, "runner": runner}

    if not isinstance(image, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", image):
        return result("unavailable", "Isolation requires a locally approved runtime image ID.")
    docker = shutil.which("docker.exe") if os.name == "nt" else None
    if not docker:
        return result("unavailable", "Local Windows Docker Desktop was not found.")
    try:
        root = Path(root).resolve(strict=True)
        test = _relative(test)
        with tempfile.TemporaryDirectory(prefix="ys-gate-", dir=root.parent) as directory:
            staged = Path(directory) / "work"
            staged.mkdir()
            if test.as_posix().casefold() not in _copy(root, staged, paths):
                raise ValueError(f"Gate test is not among the approved files: {test}")
            docker_config = Path(directory) / "docker-config"
            docker_config.mkdir()
            base = [docker, "--host", _DOCKER_HOST, "--config", str(docker_config)]
            exit_code, output = _container(
                base, _docker_environment(), f"ys-gate-{uuid.uuid4().hex}", staged,
                image, test.as_posix(), runner_source)
    except (OSError, ValueError) as exc:
        return result("unavailable", str(exc))

    if exit_code is None:
        return result("timeout", f"Isolated test exceeded {_TIMEOUT_SECONDS} seconds.\n"
                      + output.decode("utf-8", errors="replace"))

    log, found, terminal = output.rpartition(_RESULT_PREFIX)
    if not found:
        status = "unavailable" if exit_code in (125, 126, 127) else "error"
        return result(status, output.decode("utf-8", errors="replace"), exit_code)
    try:
        record = json.loads(terminal)
        tests, passed = record["tests"], record["passed"]
        if type(tests) is not int or type(passed) is not int or not (0 <= passed <= tests):
            raise ValueError("invalid test counts")
        success = True
        if node:
            if (any(type(record[key]) is not int or record[key] < 0 for key in _NODE_COUNTS)
                    or sum(record[key] for key in _NODE_COUNTS[1:]) != tests
                    or type(record["success"]) is not bool):
                raise ValueError("invalid Node test summary")
            success = record["success"] and record["failed"] == record["cancelled"] == 0
    except (KeyError, TypeError, ValueError):
        return result("error", "Malformed isolated test result.\n"
                      + output.decode("utf-8", errors="replace"), exit_code)
    status = "pass" if exit_code == 0 and passed > 0 and success else "fail"
    diagnostic = log.decode("utf-8", errors="replace")
    if node and exit_code == 0 and passed == 0:
        diagnostic += "\nNo Node test case passed. A successful file load does not count as a test."
    return result(status, diagnostic, exit_code, tests, passed)
