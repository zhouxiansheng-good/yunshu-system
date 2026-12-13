"""Run one bounded repair of a Python artifact through the project completion gate."""
from __future__ import annotations

import argparse
import ast
from contextlib import contextmanager
from functools import partial
import hashlib
import importlib.util
import os
from pathlib import Path
import tempfile


def _namespace(**fields):
    return argparse.Namespace(**fields)


@contextmanager
def _run_lock(path):
    # OS locks are released if the controller is interrupted or killed.
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as handle:
        if os.name == "nt":
            import msvcrt
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def _load_sibling(name):
    spec = importlib.util.spec_from_file_location(
        "yunshu_" + name, Path(__file__).with_name(name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _replace_source(path, original, replacement, core):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        stream.write(replacement)
        stream.flush()
        os.fsync(stream.fileno())
    try:
        core.require(path.read_bytes() == original, "Deliverable changed before the repair was applied.")
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def drive(args, core, proposer=None, after_proposal=None):
    root = core.root_path(args.root)
    task = core.identifier(args.task)
    core.require(core.task_dir(root, task).is_dir(), "Unknown task.")
    source = core.child(root, args.artifact, exists=True)
    artifact = source.relative_to(root).as_posix()
    core.require(source == source.resolve() and source.suffix == ".py",
                 "Select one ordinary project Python file as the repair target.")
    core.artifact(root, artifact)
    core.require(type(args.timeout) is int and 1 <= args.timeout <= 480,
                 "Repair timeout must be between 1 and 480 seconds.")
    image = getattr(args, "isolation_image", None)
    worker = getattr(args, "worker", "chatgpt")
    core.require(image or proposer is not None, "The autonomous command requires an isolated Python test runner.")

    def invoke_isolated(root, test, paths, runner_source):
        return _load_sibling("autonomous_isolation").invoke(root, test, paths, image, runner_source)

    work = core.child(root, f".yunshu/tasks/{task}/autonomous")
    journal = core.child(root, f".yunshu/tasks/{task}/autonomous/run.json")
    proposal_path = core.child(root, f".yunshu/tasks/{task}/autonomous/proposal.json")
    lock = core.child(root, f".yunshu/tasks/{task}/autonomous/run.lock")
    report_path = f"evidence/{task}-autonomous.json"
    sha = lambda data: hashlib.sha256(data).hexdigest()

    with _run_lock(lock):
        head = core.snapshots(root, task)[-1]
        profile = core.project_module().current(root, core.project_api(), head["project"], required=True)
        policy = profile.get("completion_gate") or head.get("completion_gate")
        core.require(not policy or policy.get("kind", "unittest") == "unittest",
                     "The single-file Python repair runner requires a unittest gate.")
        core.require(policy and policy["test"] != artifact and artifact not in policy["inputs"],
                     "Enable a completion gate whose tests and immutable inputs are separate from the deliverable.")
        if journal.exists():
            state = core.read_json(journal)
            core.require(state["artifact"] == artifact, "This task already has a different autonomous deliverable.")
            core.require(state.get("isolation_image") == image, "This task is bound to a different test runner image.")
            core.require(state.get("worker", "chatgpt") == worker, "This task is bound to a different proposal worker.")
        else:
            state = {"schema": 1, "artifact": artifact, "parent": head["snapshot"],
                     "profile": profile["snapshot"], "attempts": 0, "gates": [], "stage": "initial",
                     "isolation_image": image, "worker": worker}
        if head["phase"] == "done" and state.get("close_summary") == head["summary"]:
            bound = core.snapshots(root, task)[-1]
            core.require(bound["parent"] == state["parent"] and bound.get("gate_receipt") == state.get("pass"),
                         "The current completed checkpoint does not match this run.")
            core.verify_drift(root, bound)
            return {"status": "done", "task": task, "attempts": state["attempts"], "evidence": report_path}
        if head["phase"] == "blocked" and state.get("close_summary") == head["summary"]:
            core.require(head["parent"] == state["parent"], "The current blocked checkpoint does not match this run.")
            return {"status": "blocked", "task": task, "attempts": state["attempts"],
                    "evidence": report_path, "reason": state["reason"]}

        core.require(head["phase"] not in ("queued", "done", "blocked"),
                     "Start or explicitly resume this task before running autonomous delivery.")
        core.require(head["snapshot"] == state["parent"] and profile["snapshot"] == state["profile"],
                     "The task or project changed. Inspect the current task before applying any proposal.")
        protected = [policy["test"], *policy["inputs"]]
        current_inputs = [core.artifact(root, p) for p in protected]
        current_source = source.read_bytes()
        core.require(len(current_source) <= 48_000, "The pilot accepts Python deliverables up to 48000 bytes.")
        if "inputs" in state:
            core.require(current_inputs == state["inputs"], "The configured gate inputs changed during this run.")
        else:
            state.update(inputs=current_inputs, original_sha256=sha(current_source))
            core.atomic_json(journal, state)

        def store(**fields):
            state.update(fields)
            core.atomic_json(journal, state)

        def checkpoint(status, reason=""):
            summary = ("Autonomous gate passed for " if status == "done" else "Autonomous run stopped for ") + artifact
            store(close_summary=summary, reason=reason, stage="closing")
            report = {"schema": 1, "task": task, "parent": state["parent"], "artifact": artifact,
                      "status": status, "attempts": state["attempts"], "gates": state["gates"],
                      "reason": reason, "host": state.get("host"), "usage": state.get("usage"),
                      "isolation_image": image}
            core.atomic_json(core.child(root, report_path), report)
            data = {"parent": state["parent"], "phase": status, "summary": summary,
                    "next_action": ("Use the verified deliverable and its gate receipt."
                                    if status == "done" else reason),
                    "artifacts": [artifact] if status == "done" else [],
                    "verification": [{"artifact": report_path, "method": "Configured project unittest",
                                      "result": "pass" if status == "done" else "fail"}],
                    "learning": "none: recorded the actual delivery attempt and test result"}
            if status == "done":
                data.update(gate_receipt=state["pass"], acceptance_met=head["acceptance"])
            else:
                data["blockers"] = [reason]
            core.organized_commit(core.commit_checkpoint(root, _namespace(task=task, library=None), data), root)
            store(stage=status)
            result = {"status": status, "task": task, "attempts": state["attempts"], "evidence": report_path}
            if reason:
                result["reason"] = reason
            return result

        def gate():
            try:
                result = core.task_gate(_namespace(root=str(root), task=task, parent=state["parent"],
                                                   artifact=[artifact], invoke=invoke_isolated if image else None))
            except (RuntimeError, core.YunshuError, OSError) as exc:
                outcome = {"status": "unavailable", "tests": 0, "passed": 0,
                           "output": str(exc)[-1600:], "receipt": None}
                store(gates=state["gates"] + [outcome], stage="checked")
                return outcome
            value = result["result"]
            stamp = {"status": value["status"], "tests": value["tests"], "passed": value["passed"],
                     "output": value["output"], "receipt": result["receipt"]}
            if value.get("runner"):
                stamp["runner"] = value["runner"]
            store(gates=state["gates"] + [stamp], stage="checked")
            return stamp

        if state["stage"] == "closing":
            return checkpoint("done" if state.get("pass") else "blocked", state["reason"])
        if not state["gates"]:
            core.require(sha(current_source) == state["original_sha256"], "Deliverable changed before its initial gate.")
            gate()
        last = state["gates"][-1]
        if last["status"] == "pass":
            store(pass_marker=True, **{"pass": last["receipt"]})
            return checkpoint("done")
        if last["status"] != "fail":
            return checkpoint("blocked", "The project gate could not run: " + last["output"][-1000:])
        if last["tests"] == 0 or "FAIL: " not in last["output"]:
            return checkpoint("blocked", "The gate produced no repairable assertion failure. Inspect setup and discovery.")
        if len(state["gates"]) > 1:
            return checkpoint("blocked", "The project gate still fails after the single repair attempt.")

        if state["stage"] == "dispatching" and not proposal_path.is_file():
            return checkpoint("blocked", "Repair outcome is unknown. Check the prior dispatch before starting another task.")
        if state["attempts"] == 0 or state["stage"] == "dispatching":
            core.require(sha(current_source) == state["original_sha256"], "Deliverable changed before proposing a repair.")
            store(stage="dispatching", attempts=1)
            try:
                if proposer is None:
                    proposer = partial(_load_sibling("autonomous_repair").propose, worker=worker)
                proposal = proposer(root, artifact, current_source.decode("utf-8"), head["goal"],
                                    head["acceptance"], last["output"], proposal_path, args.timeout)
                replacement = proposal["replacement"]
                core.require(isinstance(replacement, str), "Expected one proposed Python file.")
                encoded = replacement.encode("utf-8")
                core.require(0 < len(encoded) <= 48_000, "Proposed source size is outside the pilot limit.")
                ast.parse(replacement, filename=artifact)
            except (OSError, UnicodeError, ValueError, RuntimeError, SyntaxError, ImportError, KeyError, TypeError, core.YunshuError) as exc:
                return checkpoint("blocked", "Repair worker did not supply an applicable proposal: " + str(exc)[-1000:])
            store(stage="proposed", replacement=replacement, replacement_sha256=sha(encoded),
                  host=proposal.get("host"), usage=proposal.get("usage"))
            if after_proposal is not None:
                after_proposal()

        core.require([core.artifact(root, p) for p in protected] == state["inputs"],
                     "The configured gate inputs changed before applying the proposal.")
        core.require(core.snapshots(root, task)[-1]["snapshot"] == state["parent"]
                     and core.project_module().current(root, core.project_api(), head["project"], required=True)["snapshot"] == state["profile"],
                     "The task or project changed before the proposal could be applied.")
        current_source = source.read_bytes()
        if sha(current_source) == state["original_sha256"]:
            _replace_source(source, current_source, state["replacement"].encode("utf-8"), core)
        else:
            core.require(sha(current_source) == state["replacement_sha256"],
                         "Deliverable changed during repair. Inspect the edit before continuing.")
        store(stage="applied")
        last = gate()
        if last["status"] != "pass":
            return checkpoint("blocked", "The project gate did not pass after the single repair attempt.")
        store(**{"pass": last["receipt"]})
        return checkpoint("done")
