"""A fresh CLI process at each step checks durable project-operation learning."""
import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


CLI = Path(__file__).resolve().parents[1] / "scripts" / "yunshu.py"


class OperationReuseTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.library = self.base / "experience"
        self.root = self.base / "project"
        self.root.mkdir()

    def cli(self, *args, data=None, ok=True):
        command = [sys.executable, "-X", "utf8", str(CLI), *map(str, args)]
        if data is not None:
            packet = self.base / "request.json"
            packet.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            command.extend(["--input", str(packet)])
        child = subprocess.run(command, capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(child.returncode, 0 if ok else 2, child.stdout + child.stderr)
        response = json.loads(child.stdout)
        self.assertEqual(response["ok"], ok, response)
        return response

    def complete_count(self, root, project, task, csv_text, expected, learning, operation=None, encoding="utf-8-sig"):
        acceptance = "Count CSV records, including quoted multiline fields as one record"
        task_args = ("--root", root, "--task", task)
        initial = self.cli("task", "init", *task_args,
                           data={"project": project, "domains": ["data"], "goal": acceptance,
                                 "acceptance": [acceptance]})
        source = root / f"{task}.csv"
        source.write_bytes(csv_text.encode(encoding))
        with source.open(encoding=encoding, newline="") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(rows, expected)
        output = root / f"{task}.json"
        output.write_text(json.dumps({"records": len(rows)}), encoding="utf-8")
        measured = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(measured, {"records": len(expected)})
        receipt = root / f"{task}-verified.json"
        receipt.write_text(json.dumps({"source": source.name, "rows": expected, "observed": measured}),
                           encoding="utf-8")
        checkpoint = {
            "parent": initial["snapshot"], "phase": "done", "summary": "CSV result read back",
            "next_action": "Deliver the record count", "artifacts": [output.name],
            "acceptance_met": [acceptance], "learning": learning,
            "verification": [{"artifact": receipt.name, "method": acceptance, "result": "pass"}]}
        if operation is not None:
            checkpoint["operation"] = {**operation, "artifact": receipt.name}
        completed = self.cli("task", "checkpoint", *task_args, "--library", self.library, data=checkpoint)
        return receipt.name, completed

    def start(self, root, project, query="count CSV records"):
        return self.cli("start", "--offline", "--project", project, "--root", root, "--domain", "data",
                        "--query", query, "--library", self.library)

    def reuse(self, root, card, task, path, ok=True):
        return self.cli("learn", "reuse", "--task", task, "--root", root, "--library", self.library,
                        "--card", card, "--artifact", path, ok=ok)

    def test_count_operation_across_tasks_and_cli_restarts(self):
        first, discovered = self.complete_count(self.root, "books", "incoming", "id,note\n1,hello\n",
            [{"id": "1", "note": "hello"}], "Candidate for CSV record counts", operation={
                "action": "discover", "key": "csv-record-count", "triggers": ["CSV records"],
                "exceptions": [], "instruction": "Read UTF-8 BOM CSV with a record parser and count the data rows."})
        card = discovered["operation_learning"]["card"]
        self.assertEqual(discovered["operation_learning"]["status"], "candidate")
        trial = self.start(self.root, "books")
        self.assertEqual([entry["id"] for entry in trial["trial"]], [card])
        self.assertEqual(trial["experience"], [])
        self.assertEqual(self.start(self.root, "books", "plan a meeting")["trial"], [])

        repeated = self.reuse(self.root, card, "incoming", first)
        self.assertFalse(repeated["promoted"])
        self.assertEqual(len(repeated["card"]["evidence"]), 1)
        self.assertEqual(repeated["card"]["status"], "candidate")

        other = self.base / "warehouse"
        other.mkdir()
        foreign, closed = self.complete_count(other, "warehouse", "shipment", "id,note\n9,ok\n",
                                              [{"id": "9", "note": "ok"}], f"used {card}")
        self.assertNotIn("operation_learning", closed)
        self.assertEqual(self.start(other, "warehouse")["trial"], [])
        self.reuse(other, card, "shipment", foreign, ok=False)

        # This declared deliverable exists on disk but was not the passing verification receipt.
        self.reuse(self.root, card, "incoming", "incoming.json", ok=False)
        self.assertEqual(self.start(self.root, "books")["experience"], [])
        second, promoted = self.complete_count(self.root, "books", "returns", 'id,note\n2,"line A\nline B"\n3,end\n',
            [{"id": "2", "note": "line A\nline B"}, {"id": "3", "note": "end"}],
            f"used {card}\nChecked the quoted multiline CSV", operation={"action": "reuse", "card": card})
        self.assertEqual(promoted["operation_learning"]["status"], "active")
        self.assertEqual(promoted["operation_learning"]["card"], card)
        replay = self.reuse(self.root, card, "returns", second)
        self.assertFalse(replay["promoted"])
        self.assertEqual({e["task"] for e in replay["card"]["evidence"]}, {"incoming", "returns"})
        after = self.start(self.root, "books")
        self.assertEqual([entry["id"] for entry in after["experience"]], [card])
        self.assertEqual(after["trial"], [])

        utf16 = 'id,note\n4,"多行\n备注"\n'
        rejected_input = self.root / "utf16-export.csv"
        rejected_input.write_bytes(utf16.encode("utf-16"))
        with self.assertRaises(UnicodeDecodeError):
            rejected_input.read_text(encoding="utf-8-sig")
        self.cli("learn", "deprecate", "--library", self.library, "--card", card,
                 data={"reason": "The original broad trigger selected the UTF-8 parser for a UTF-16 export."})
        self.reuse(self.root, card, "returns", second, ok=False)
        stopped = self.start(self.root, "books")
        self.assertEqual((stopped["experience"], stopped["trial"]), ([], []))
        _, fixed = self.complete_count(self.root, "books", "utf16-repair", utf16,
            [{"id": "4", "note": "多行\n备注"}], "Checked UTF-16 BOM decoding on the failing export", operation={
                "action": "discover", "key": "csv-record-count", "triggers": ["UTF-16 CSV records"],
                "exceptions": ["Files without a UTF-16 BOM"],
                "instruction": "Read UTF-16 BOM CSV with a record parser and count data rows."}, encoding="utf-16")
        replacement = fixed["operation_learning"]["card"]
        self.assertNotEqual(replacement, card)
        self.assertEqual(fixed["operation_learning"]["status"], "candidate")
        narrowed = self.start(self.root, "books", "count UTF-16 CSV records")
        self.assertEqual([c["id"] for c in narrowed["trial"]], [replacement])
        self.assertEqual(narrowed["experience"], [])
        self.assertEqual(self.start(self.root, "books", "count UTF-8 CSV records")["trial"], [])

    def test_library_lock_and_replay_of_the_same_closure(self):
        self.library.mkdir()
        lock = self.library / ".yunshu.lock"
        lock.write_text("another writer", encoding="utf-8")
        receipt, pending = self.complete_count(
            self.root, "books", "recovery", "id,note\n8,hello\n", [{"id": "8", "note": "hello"}],
            "Candidate for CSV record counts", operation={
                "action": "discover", "key": "csv-record-count", "triggers": ["CSV records"],
                "exceptions": [], "instruction": "Parse CSV records and count the data rows."})
        self.assertEqual(pending["operation_learning"]["status"], "pending")
        self.assertEqual(pending["phase"], "done")
        request = json.loads((self.base / "request.json").read_text(encoding="utf-8"))
        lock.unlink()
        args = ("task", "checkpoint", "--task", "recovery", "--root", self.root, "--library", self.library)
        completed = self.cli(*args, data=request)
        self.assertEqual((completed["snapshot"], completed["seq"]), (pending["snapshot"], pending["seq"]))
        self.assertEqual(completed["operation_learning"]["status"], "candidate")
        card = completed["operation_learning"]["card"]
        replay = self.cli(*args, data=request)
        self.assertEqual((replay["snapshot"], replay["operation_learning"]["card"]), (pending["snapshot"], card))
        evidence = self.reuse(self.root, card, "recovery", receipt)["card"]["evidence"]
        self.assertEqual(len(evidence), 1)
        self.assertEqual([c["id"] for c in self.start(self.root, "books")["trial"]], [card])


if __name__ == "__main__":
    unittest.main()
