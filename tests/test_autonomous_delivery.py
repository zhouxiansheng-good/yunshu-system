"""Exercise autonomous delivery with a real project gate and a local test proposer."""
from argparse import Namespace
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from test_runtime import yunshu


CONTROLLER = Path(__file__).resolve().parents[1] / "scripts" / "autonomous_delivery.py"
SPEC = importlib.util.spec_from_file_location("autonomous_delivery", CONTROLLER)
autonomous_delivery = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(autonomous_delivery)

TASK = "delivery"
PROJECT = "counter"
ARTIFACT = "quantity.py"
TEST = "tests/test_quantity.py"
GOAL = "Correct the very small order rules."
ACCEPTANCE = ["A small order returns twice the quantity and clamps negative quantities to zero."]
BROKEN = "def total(quantity):\n    return quantity\n"
STILL_BROKEN = "def total(quantity):\n    return quantity + 1\n"
FIXED = "def total(quantity):\n    return max(0, quantity) * 2\n"
TEST_SOURCE = """\
import unittest

from quantity import total


class QuantityTest(unittest.TestCase):
    def test_positive_quantity(self):
        self.assertEqual(total(4), 8)

    def test_negative_quantity(self):
        self.assertEqual(total(-4), 0)
"""


class Interrupted(RuntimeError):
    pass


class AutonomousDeliveryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="yunshu-autonomous-test-")
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.root = self.base / "project"
        self.root.mkdir()
        self.subject = self.root / ARTIFACT
        self.subject.write_bytes(BROKEN.encode("utf-8"))
        self.test_file = self.root / TEST
        self.test_file.parent.mkdir()
        self.test_file.write_text(TEST_SOURCE, encoding="utf-8")

        profile = {
            "purpose": "Verify and deliver a simple quantity rule.",
            "reason": "Create an isolated integration fixture.",
            "focus": "deliver",
            "focus_reason": "Validate the declared quantity rule.",
            "success": ACCEPTANCE,
            "completion_gate": {"test": TEST, "inputs": []},
        }
        yunshu.project_command(Namespace(
            action="init", root=str(self.root), project=PROJECT, input=self.packet("project", profile)
        ))
        self.start = yunshu.task_init(Namespace(
            root=str(self.root), task=TASK,
            input=self.packet("task", {
                "project": PROJECT, "goal": GOAL, "acceptance": ACCEPTANCE,
                "authorization": "Run the gate and make one repair to quantity.py.",
            })
        ))
        self.args = Namespace(root=str(self.root), task=TASK, artifact=ARTIFACT, timeout=5)

    def packet(self, name, data):
        path = self.base / f"{name}.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return str(path)

    def history(self):
        return yunshu.snapshots(self.root, TASK)

    def drive(self, proposer, **kwargs):
        return autonomous_delivery.drive(self.args, yunshu, proposer=proposer, **kwargs)

    def assert_success(self, result):
        self.assertEqual(result["status"], "done", result)
        self.assertEqual(result["task"], TASK, result)
        self.assertEqual(result["attempts"], 1, result)
        done = self.history()[-1]
        self.assertEqual(done["phase"], "done", done)
        self.assertEqual(done["artifacts"], [yunshu.artifact(self.root, ARTIFACT)])
        self.assertEqual(done["acceptance_met"], ACCEPTANCE)
        self.assertTrue(done["gate_receipt"])
        recovery = yunshu.task_recover(Namespace(
            root=str(self.root), task=TASK, snapshot=None, fork_to=None
        ))
        self.assertEqual(recovery["state"]["snapshot"], done["snapshot"])
        self.assertEqual(self.subject.read_text(encoding="utf-8"), FIXED)
        self.assertEqual(self.test_file.read_text(encoding="utf-8"), TEST_SOURCE)

    def test_red_gate_leads_to_one_repair_and_real_completion(self):
        def propose(root, artifact, original, goal, acceptance, diagnostic, proposal_path, timeout):
            self.assertEqual(Path(root), self.root)
            self.assertEqual(artifact, ARTIFACT)
            self.assertEqual(original, BROKEN)
            self.assertEqual(goal, GOAL)
            self.assertEqual(acceptance, ACCEPTANCE)
            self.assertIn("test_positive_quantity", diagnostic)
            self.assertIn("4 != 8", diagnostic)
            return {"replacement": FIXED}

        proposer = Mock(side_effect=propose)
        self.assert_success(self.drive(proposer))
        proposer.assert_called_once()

        done = self.history()[-1]
        self.assert_success(self.drive(proposer))
        self.assertEqual(self.history()[-1]["snapshot"], done["snapshot"])
        proposer.assert_called_once()

    def test_second_red_gate_blocks_and_reentry_does_not_spend_again(self):
        proposer = Mock(return_value={"replacement": STILL_BROKEN})
        result = self.drive(proposer)
        self.assertEqual(result["status"], "blocked", result)
        self.assertEqual(result["task"], TASK)
        self.assertEqual(result["attempts"], 1)
        history = self.history()
        self.assertEqual(history[-1]["phase"], "blocked")
        self.assertTrue(history[-1]["blockers"])
        self.assertNotIn("done", [state["phase"] for state in history])
        self.assertEqual(self.test_file.read_text(encoding="utf-8"), TEST_SOURCE)
        proposer.assert_called_once()

        result = self.drive(proposer)
        self.assertEqual(result["status"], "blocked", result)
        self.assertEqual(self.history()[-1]["snapshot"], history[-1]["snapshot"])
        proposer.assert_called_once()

    def test_resume_uses_durable_proposal_without_redispatch(self):
        proposer = Mock(return_value={"replacement": FIXED})

        def interrupt():
            raise Interrupted("Simulated stop between saving a proposal and applying it.")

        with self.assertRaises(Interrupted):
            self.drive(proposer, after_proposal=interrupt)
        self.assertEqual(self.subject.read_text(encoding="utf-8"), BROKEN)
        self.assertNotIn("done", [state["phase"] for state in self.history()])
        proposer.assert_called_once()

        new_proposer = Mock(side_effect=AssertionError("A stored proposal must be used on resume."))
        self.assert_success(self.drive(new_proposer))
        new_proposer.assert_not_called()

    def test_resume_preserves_external_edit_since_proposal(self):
        proposer = Mock(return_value={"replacement": FIXED})

        def interrupt():
            raise Interrupted("Durable proposal is ready to test against a changed deliverable.")

        with self.assertRaises(Interrupted):
            self.drive(proposer, after_proposal=interrupt)
        external_edit = "# A parallel editor is working here.\n" + BROKEN
        self.subject.write_bytes(external_edit.encode("utf-8"))
        before = self.history()[-1]["snapshot"]

        with self.assertRaisesRegex(yunshu.YunshuError, "Deliverable changed"):
            self.drive(proposer)
        self.assertEqual(self.subject.read_text(encoding="utf-8"), external_edit)
        self.assertEqual(self.history()[-1]["snapshot"], before)
        proposer.assert_called_once()

    def test_same_task_cannot_dispatch_while_first_controller_owns_run(self):
        other_proposer = Mock(return_value={"replacement": FIXED})

        def verify_exclusive_run():
            with self.assertRaises(OSError):
                self.drive(other_proposer)
            other_proposer.assert_not_called()

        self.assert_success(self.drive(
            Mock(return_value={"replacement": FIXED}),
            after_proposal=verify_exclusive_run,
        ))


if __name__ == "__main__":
    unittest.main()
