"""Exercise project completion gates through separate CLI runs."""
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


CLI = Path(__file__).resolve().parents[1] / "scripts" / "yunshu.py"
ACCEPTANCE = "The delivered package greets the configured reader."
TEST_PATH = "tests/test_greeting.py"
ALT_TEST_PATH = "tests/test_greeting_alternate.py"
OUTPUT_PATH = "output/greeting.txt"
CONFIG_PATH = "settings/name.txt"
TEST_BODY = """\
from pathlib import Path
from unittest import TestCase


class GreetingTests(TestCase):
    def test_uses_the_configured_name(self):
        name = Path("settings/name.txt").read_text(encoding="utf-8").strip()
        greeting = Path("output/greeting.txt").read_text(encoding="utf-8").strip()
        self.assertEqual(greeting, "Hello " + name)
"""


class CompletionGateTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="yunshu-completion-test-")
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name).resolve()
        self.root = self.base / "project"
        self.root.mkdir()
        self.write(TEST_PATH, TEST_BODY)
        self.write(ALT_TEST_PATH, TEST_BODY)
        self.write(CONFIG_PATH, "Ada\n")
        self.write(OUTPUT_PATH, "Hello Ada\n")
        self.write("manual.txt", "Claimed pass without an automated test result.\n")

    def write(self, name, body):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")

    def cli(self, *args, data=None, ok=True):
        command = [sys.executable, "-B", "-X", "utf8", str(CLI), *args, "--root", str(self.root)]
        if data is not None:
            packet = self.base / "request.json"
            packet.write_text(json.dumps(data), encoding="utf-8")
            command.extend(("--input", str(packet)))
        process = subprocess.run(command, capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(process.returncode, 0 if ok else 2, process.stdout + process.stderr)
        response = json.loads(process.stdout)
        self.assertEqual(response["ok"], ok, response)
        return response

    def initialize_project(self, completion_gate=None, ok=True):
        profile = {
            "purpose": "Generate greeting packages.",
            "success": [ACCEPTANCE],
            "constraints": [],
            "non_goals": [],
            "focus": "deliver",
            "focus_reason": "Ship the configured greeting.",
            "reason": "Register the greeting project."
        }
        if completion_gate is not None:
            profile["completion_gate"] = completion_gate
        return self.cli("project", "init", "--project", "greetings", data=profile, ok=ok)

    def configured_task(self, task="delivery"):
        profile = self.initialize_project({"test": TEST_PATH, "inputs": [CONFIG_PATH]})["profile"]
        state = self.initialize_task(task)
        return profile, state

    def initialize_task(self, task):
        return self.cli("task", "init", "--task", task, data={
            "project": "greetings", "goal": "Build greeting package.", "acceptance": [ACCEPTANCE]
        })

    def gate(self, state, artifacts=(OUTPUT_PATH,), ok=True):
        artifact_args = [argument for path in artifacts for argument in ("--artifact", path)]
        return self.cli("task", "gate", "--task", state["task"], "--parent", state["snapshot"],
                        *artifact_args, ok=ok)

    def check_passed(self, result):
        self.assertIs(result["passed"], True, result)
        self.assertRegex(result["receipt"], re.compile(r"^[0-9a-f]{64}$"))
        return result["receipt"]

    def complete(self, state, receipt=None, artifacts=(OUTPUT_PATH,), ok=True):
        request = {
            "parent": state["snapshot"], "phase": "done", "summary": "Delivered the greeting.",
            "next_action": "Use the greeting package.", "artifacts": list(artifacts),
            "acceptance_met": [ACCEPTANCE], "learning": "none: Exercise the delivery contract",
            "verification": [{"artifact": "manual.txt", "method": "manual readback", "result": "pass"}]
        }
        if receipt is not None:
            request["gate_receipt"] = receipt
        return self.cli("task", "checkpoint", "--task", state["task"], data=request, ok=ok)

    def recover(self, state, ok=True):
        result = self.cli("task", "recover", "--task", state["task"], ok=ok)
        if ok:
            self.assertEqual(result["state"]["snapshot"], state["snapshot"])
        return result

    def advance(self, state):
        return self.cli("task", "checkpoint", "--task", state["task"], data={
            "parent": state["snapshot"], "phase": "verify", "summary": "Record current files.",
            "next_action": "Verify the new task snapshot.", "artifacts": [OUTPUT_PATH]
        })

    def update_policy(self, profile, policy, ok=True):
        return self.cli("project", "update", data={
            "parent": profile["snapshot"], "completion_gate": policy,
            "reason": "Choose the current project test."
        }, ok=ok)

    def test_real_unittest_result_controls_completion(self):
        _, state = self.configured_task()
        self.complete(state, ok=False)
        self.recover(state)
        self.write(OUTPUT_PATH, "Hello someone else\n")
        failed = self.gate(state)
        self.assertIs(failed["passed"], False, failed)
        self.assertFalse(failed.get("receipt"), failed)
        invented_receipt = hashlib.sha256(b"claimed pass").hexdigest()
        self.complete(state, invented_receipt, ok=False)
        self.recover(state)

        self.write(OUTPUT_PATH, "Hello Ada\n")
        passed = self.check_passed(self.gate(state))
        done = self.complete(state, passed)
        self.assertEqual(done["phase"], "done")
        self.recover(done)

        fork = self.cli("task", "recover", "--task", done["task"], "--fork-to", "forked")["state"]
        self.assertEqual(fork["phase"], "plan")
        self.complete(fork, passed, ok=False)
        self.assertEqual(self.complete(fork, self.check_passed(self.gate(fork)))["phase"], "done")

        self.write(CONFIG_PATH, "Grace\n")
        self.recover(done, ok=False)

    def test_changed_test_input_or_output_requires_a_fresh_receipt(self):
        _, state = self.configured_task()
        receipt = self.check_passed(self.gate(state))
        self.write(CONFIG_PATH, "Grace\n")
        self.complete(state, receipt, ok=False)
        self.recover(state)
        self.write(OUTPUT_PATH, "Hello Grace\n")
        refreshed = self.check_passed(self.gate(state))
        self.assertNotEqual(refreshed, receipt)
        self.write(TEST_PATH, TEST_BODY + "\n# Test has a new version.\n")
        self.complete(state, refreshed, ok=False)
        self.recover(state)
        newest = self.check_passed(self.gate(state))
        self.write(OUTPUT_PATH, "Hello Grace\n\n")
        self.complete(state, newest, ok=False)
        self.recover(state)
        self.complete(state, self.check_passed(self.gate(state)))

    def test_latest_failed_run_supersedes_prior_pass_even_if_files_are_restored(self):
        _, state = self.configured_task()
        receipt = self.check_passed(self.gate(state))
        self.write(OUTPUT_PATH, "Hello someone else\n")
        bad = self.gate(state)
        self.assertFalse(bad["passed"])
        self.write(OUTPUT_PATH, "Hello Ada\n")
        self.complete(state, receipt, ok=False)
        self.recover(state)
        self.complete(state, self.check_passed(self.gate(state)))

    def test_receipt_is_bound_to_task_snapshot_policy_and_deliverable_paths(self):
        profile, state = self.configured_task()
        self.write("output/other.txt", "Hello Ada\n")
        receipt = self.check_passed(self.gate(state))
        self.complete(state, receipt, artifacts=("output/other.txt",), ok=False)
        self.complete(state, receipt, artifacts=(OUTPUT_PATH, "output/other.txt"), ok=False)
        other_task = self.initialize_task("other")
        self.complete(other_task, receipt, ok=False)
        self.recover(other_task)
        advanced = self.advance(state)
        self.gate(state, ok=False)
        self.complete(advanced, receipt, ok=False)

        first_policy = self.check_passed(self.gate(advanced))
        self.update_policy(profile, {"test": ALT_TEST_PATH, "inputs": [CONFIG_PATH]})
        self.complete(advanced, first_policy, ok=False)
        self.recover(advanced)
        self.complete(advanced, self.check_passed(self.gate(advanced)))

    def test_disabled_project_policy_does_not_release_an_already_gated_task(self):
        profile, state = self.configured_task()
        self.update_policy(profile, None)
        self.complete(state, ok=False)
        self.recover(state)
        fresh = self.initialize_task("fresh")
        self.assertEqual(self.complete(fresh)["phase"], "done")

    def test_project_requires_a_project_relative_test_and_inputs(self):
        outside = self.base / "test_outside.py"
        outside.write_text(TEST_BODY, encoding="utf-8")
        policy = {"test": TEST_PATH, "inputs": [CONFIG_PATH]}
        for changed in (
            {**policy, "test": "../test_outside.py"},
            {**policy, "test": str(outside)},
            {**policy, "inputs": ["../test_outside.py"]},
            {**policy, "command": "unexpected"}
        ):
            with self.subTest(changed=changed):
                self.initialize_project(changed, ok=False)
        self.initialize_project(policy)

    def test_tasks_without_a_project_gate_keep_the_existing_flow(self):
        self.initialize_project()
        state = self.initialize_task("plain")
        self.gate(state, ok=False)
        self.assertEqual(self.complete(state)["phase"], "done")

    def test_empty_and_skipped_suites_do_not_pass(self):
        _, state = self.configured_task()
        for source in (
            "# No tests defined.\n",
            "from unittest import TestCase, skip\n"
            "class Skipped(TestCase):\n"
            "    @skip('No verification performed')\n"
            "    def test_skipped(self):\n"
            "        pass\n",
        ):
            with self.subTest(source=source):
                self.write(TEST_PATH, source)
                result = self.gate(state)
                self.assertIs(result["passed"], False, result)
                self.assertFalse(result.get("receipt"), result)
        self.recover(state)


if __name__ == "__main__":
    unittest.main()
