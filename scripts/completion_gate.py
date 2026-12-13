"""Bind a project unittest run to a task revision and its deliverable files."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile


_TIMEOUT_SECONDS = 60
_OUTPUT_BYTES = 16_000
# An explicit gate invocation runs one selected test module. It uses the
# Python standard library and never interprets project data as a shell command.
_TEST_RUNNER = """
import importlib.util
import json
from pathlib import Path
import sys
import unittest

root, test_path, result_path = map(Path, sys.argv[1:4])
sys.path[:0] = [str(root), str(test_path.parent)]

class Result(unittest.TextTestResult):
    passed = 0

    def addSuccess(self, test):
        super().addSuccess(test)
        self.passed += 1

spec = importlib.util.spec_from_file_location(test_path.stem, test_path)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)
suite = unittest.TestLoader().loadTestsFromModule(module)
result = unittest.TextTestRunner(verbosity=2, resultclass=Result).run(suite)
result_path.write_text(json.dumps({"tests": result.testsRun, "passed": result.passed}),
                       encoding="utf-8")
if not result.testsRun:
    print("The gate discovered no tests.", file=sys.stderr)
elif not result.passed and result.wasSuccessful():
    print("The gate recorded no passing tests.", file=sys.stderr)
sys.exit(0 if result.wasSuccessful() and result.passed else 1)
"""


def _file(root, relative, api):
    path = api.child(root, relative, exists=True)
    api.require(path.resolve() == path, f"Gate file must be an ordinary project path: {relative}")
    api.require(not any(part.casefold() == ".yunshu" for part in path.relative_to(root).parts),
                "Task state cannot be a gate input or deliverable.")
    return path


def normalize(root, raw, api):
    api.require(isinstance(raw, dict) and set(raw) in ({"test", "inputs"}, {"kind", "test", "inputs"}),
                "Completion gate requires a test file and an inputs array, with optional kind.")
    kind = raw.get("kind", "unittest")
    api.require(kind in ("unittest", "node-test"), "Completion gate kind must be unittest or node-test.")
    test = _file(root, raw["test"], api)
    suffixes = {"unittest": (".py",), "node-test": (".mjs", ".cjs")}
    api.require(test.suffix.lower() in suffixes[kind], f"Test file extension does not match {kind}.")
    inputs = raw["inputs"]
    api.require(isinstance(inputs, list), "Completion gate inputs must be an array of file paths.")
    input_files = [_file(root, path, api) for path in inputs]
    api.require(test not in input_files and len(set(input_files)) == len(input_files),
                "Completion gate test and inputs must be unique.")
    policy = {"test": test.relative_to(root).as_posix(),
              "inputs": sorted(path.relative_to(root).as_posix() for path in input_files)}
    # Keep the original Python form so pre-upgrade Python receipts still match.
    return {**policy, "kind": kind} if kind == "node-test" else policy


def _fingerprints(root, paths, api):
    resolved = [_file(root, path, api) for path in paths]
    api.require(len(set(resolved)) == len(resolved), "Completion gate file paths must be unique.")
    return [api.artifact(root, path.relative_to(root).as_posix())
            for path in sorted(resolved, key=lambda path: path.as_posix())]


def _binding(root, state, policy, artifacts, api):
    api.require(str(root) == state["root"], "Completion gate task belongs to another project root.")
    policy = normalize(root, policy, api)
    api.require(isinstance(artifacts, list) and artifacts, "Completion gate needs the deliverable file list.")
    paths = []
    for value in artifacts:
        if isinstance(value, dict):
            paths.append(value.get("path"))
        else:
            paths.append(value)
    deliverables = _fingerprints(root, paths, api)
    existing = {value.get("path"): value.get("sha256")
                for value in artifacts if isinstance(value, dict)}
    for row in deliverables:
        if row["path"] in existing:
            api.require(existing[row["path"]] == row["sha256"],
                        f"Deliverable changed during completion check: {row['path']}")
    return {"root": state["root"], "task": state["task"], "parent": state["snapshot"],
            "policy": policy, "files": _fingerprints(root, [policy["test"], *policy["inputs"]], api),
            "artifacts": deliverables}


def _invoke(root, test):
    log = ""
    tests = passed = 0
    with tempfile.TemporaryDirectory(prefix="yunshu-gate-") as directory:
        result_path = Path(directory) / "test-result.json"
        # Spool subprocess output to disk so a verbose test does not fill RAM.
        # The persisted receipt contains only the trailing bytes.
        with tempfile.TemporaryFile() as stdout:
            try:
                process = subprocess.run(
                    [sys.executable, "-I", "-B", "-X", "utf8", "-c", _TEST_RUNNER,
                     str(root), str(root / test), str(result_path)],
                    cwd=root, stdin=subprocess.DEVNULL, stdout=stdout, stderr=subprocess.STDOUT,
                    timeout=_TIMEOUT_SECONDS, check=False)
                exit_code = process.returncode
            except subprocess.TimeoutExpired:
                exit_code = None
            end = stdout.seek(0, 2)
            stdout.seek(max(0, end - _OUTPUT_BYTES))
            log = stdout.read(_OUTPUT_BYTES).decode("utf-8", errors="replace")
        if result_path.is_file():
            result = json.loads(result_path.read_text(encoding="utf-8"))
            tests, passed = result["tests"], result["passed"]
    if exit_code is None:
        status = "timeout"
        log = f"Test run exceeded {_TIMEOUT_SECONDS} seconds.\n" + log
    elif exit_code == 0 and passed > 0:
        status = "pass"
    else:
        status = "fail"
    return {"status": status, "exit_code": exit_code, "tests": tests, "passed": passed, "output": log}


def run(root, state, policy, artifacts, api, *, invoke=None):
    binding = _binding(root, state, policy, artifacts, api)
    is_node = binding["policy"].get("kind") == "node-test"
    api.require(not is_node or invoke is not None, "node-test requires a pinned offline Node.js image.")
    if invoke is None:
        result = _invoke(root, binding["policy"]["test"])
    else:
        files = {record["path"]: record for record in binding["files"] + binding["artifacts"]}
        result = invoke(root, binding["policy"]["test"], list(files.values()), None if is_node else _TEST_RUNNER)
    api.require(_binding(root, state, policy, artifacts, api) == binding,
                "Gate inputs or deliverables changed during testing. Run the gate again.")
    body = {"schema": 1, **binding, **result}
    return {**body, "seal": api.digest(body)}


def check(root, state, policy, artifacts, receipt, api):
    binding = _binding(root, state, policy, artifacts, api)
    api.require(isinstance(receipt, dict) and type(receipt.get("schema")) is int and receipt["schema"] == 1,
                "A completion gate receipt is required. Run the gate for this task and deliverables.")
    body = {key: value for key, value in receipt.items() if key != "seal"}
    api.require(receipt.get("seal") == api.digest(body), "Completion gate receipt integrity check failed.")
    for key, label in (("root", "project root"), ("task", "task"), ("parent", "task revision"),
                       ("policy", "project gate policy"), ("files", "test or input files"),
                       ("artifacts", "deliverable files")):
        api.require(receipt.get(key) == binding[key],
                    f"Completion gate receipt does not match the current {label}. Run the gate again.")
    api.require(receipt.get("status") == "pass" and type(receipt.get("exit_code")) is int
                and receipt["exit_code"] == 0 and type(receipt.get("tests")) is int
                and type(receipt.get("passed")) is int and receipt["tests"] >= receipt["passed"] > 0,
                "Completion gate did not pass. Review the gate output, then rerun it.")
    return receipt
