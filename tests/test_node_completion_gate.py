"""Exercise the Node.js project completion gate from the Yunshu CLI."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


CLI = Path(__file__).resolve().parents[1] / "scripts" / "yunshu.py"
IMAGE = os.environ.get("YUNSHU_NODE_TEST_IMAGE", "")
MODULE = "tests/greeting.test.mjs"
COMMONJS = "tests/greeting.test.cjs"
DELIVERABLE = "product.mjs"
ACCEPTANCE = "The exported greeting is Hello."
ESM_TEST = """\
import {strictEqual} from 'node:assert';
import {test} from 'node:test';
import {greeting} from '../product.mjs';
test('renders the greeting', () => strictEqual(greeting, 'Hello'));
"""
COMMONJS_TEST = """\
const {strictEqual} = require('node:assert');
const {test} = require('node:test');
test('renders the greeting', async () => {
    const {greeting} = await import('../product.mjs');
    strictEqual(greeting, 'Hello');
});
"""


class NodeCompletionGateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="ys-node-gate-test-")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.root = self.base / "workspace"
        self.root.mkdir()
        self.write(MODULE, ESM_TEST)
        self.write(COMMONJS, COMMONJS_TEST)
        self.write("tests/not-a-node-test.py", "# The extension selects a different runner.\n")
        self.write(DELIVERABLE, "export const greeting = 'Hello';\n")
        self.write("readback.txt", "The product was read back after running its configured test.\n")

    def write(self, relative, text):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def invoke(self, *args, data=None, okay=True):
        command = [sys.executable, "-B", "-X", "utf8", str(CLI), *args, "--root", str(self.root)]
        if data is not None:
            request = self.base / "request.json"
            request.write_text(json.dumps(data), encoding="utf-8")
            command += ["--input", str(request)]
        run = subprocess.run(command, encoding="utf-8", capture_output=True, timeout=100)
        self.assertEqual(run.returncode, 0 if okay else 2, run.stdout + run.stderr)
        reply = json.loads(run.stdout)
        self.assertIs(reply["ok"], okay, reply)
        return reply

    def profile(self, policy, okay=True):
        return self.invoke("project", "init", "--project", "node-greeting", okay=okay, data={
            "purpose": "Deliver a checked greeting.",
            "success": [ACCEPTANCE],
            "focus": "deliver",
            "focus_reason": "Verify the greeting implementation.",
            "reason": "Exercise one existing Node.js gate.",
            "completion_gate": policy,
        })

    @staticmethod
    def policy(test=MODULE):
        return {"kind": "node-test", "test": test, "inputs": []}

    def task(self):
        return self.invoke("task", "init", "--task", "greeting", data={
            "goal": "Deliver the greeting.",
            "acceptance": [ACCEPTANCE],
            "project": "node-greeting",
        })

    def gate(self, state, image=None, okay=True):
        args = ["task", "gate", "--task", state["task"], "--parent", state["snapshot"],
                "--artifact", DELIVERABLE]
        if image is not None:
            args.extend(("--isolation-image", image))
        return self.invoke(*args, okay=okay)

    def close(self, state, receipt=None, okay=True):
        data = {
            "parent": state["snapshot"],
            "phase": "done",
            "summary": "Delivered the greeting.",
            "next_action": "Use the exported greeting.",
            "artifacts": [DELIVERABLE],
            "verification": [{"artifact": "readback.txt", "method": "Read the current export and test result.",
                              "result": "pass"}],
            "acceptance_met": [ACCEPTANCE],
            "learning": "none: exercised the project gate.",
        }
        if receipt is not None:
            data["gate_receipt"] = receipt
        return self.invoke("task", "checkpoint", "--task", state["task"], data=data, okay=okay)

    def test_node_config_accepts_commonjs_and_rejects_mismatched_runner_fields(self):
        config = self.policy(COMMONJS)
        failures = (
            (self.policy("tests/not-a-node-test.py"), "extension"),
            ({**self.policy(), "command": ["node", MODULE]}, "optional kind"),
            ({**self.policy(), "kind": "custom-shell"}, "unittest or node-test"),
        )
        for policy, error in failures:
            with self.subTest(policy=policy):
                result = self.profile(policy, okay=False)
                self.assertIn(error, result["error"])
        result = self.profile(config)
        self.assertEqual(result["profile"]["completion_gate"], config)

    def test_node_gate_requires_an_image_and_checkpoint_requires_a_node_receipt(self):
        config = self.policy()
        self.assertEqual(self.profile(config)["profile"]["completion_gate"], config)
        state = self.task()
        missing = self.gate(state, okay=False)
        self.assertIn("pinned offline Node.js image", missing["error"])
        result = self.close(state, okay=False)
        self.assertIn("receipt", result["error"].lower())
        current = self.invoke("task", "recover", "--task", state["task"])["state"]
        self.assertEqual(current["snapshot"], state["snapshot"])

    @unittest.skipUnless(IMAGE, "Set YUNSHU_NODE_TEST_IMAGE to an approved local Node.js image ID.")
    def test_node_docker_requires_at_least_one_executed_passing_assertion(self):
        self.profile(self.policy())
        state = self.task()
        for text in (
            "// No node:test test cases registered.\n",
            "import {test} from 'node:test';\ntest('only skipped test', {skip:true}, () => {});\n",
            "import {test} from 'node:test';\ntest.todo('only todo test');\n",
        ):
            with self.subTest(suite=text):
                self.write(MODULE, text)
                output = self.gate(state, image=IMAGE)
                self.assertIs(output["passed"], False, output)
                self.assertIsNone(output["receipt"], output)
                self.assertEqual(output["result"]["passed"], 0, output)
                self.assertEqual(output["result"]["status"], "fail", output)
                self.close(state, okay=False)

        self.write(MODULE, ESM_TEST)
        accepted = self.gate(state, image=IMAGE)
        self.assertIs(accepted["passed"], True, accepted)
        self.assertEqual(accepted["result"]["passed"], 1, accepted)
        self.assertRegex(accepted["receipt"], r"^[0-9a-f]{64}$")
        done = self.close(state, accepted["receipt"])
        self.assertEqual(done["phase"], "done")
        current = self.invoke("task", "recover", "--task", state["task"])["state"]
        self.assertEqual(current["snapshot"], done["snapshot"])


if __name__ == "__main__":
    unittest.main()
