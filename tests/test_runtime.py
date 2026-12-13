"""Behavioral checks using real temporary projects; no network or global state."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "yunshu.py"
SPEC = importlib.util.spec_from_file_location("yunshu", SCRIPT)
yunshu = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(yunshu)


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name).resolve()
        self.root = self.base / "project"
        self.root.mkdir()
        self.library = self.base / "experience"
        self.counter = 0

    def tearDown(self):
        self.temp.cleanup()

    def call(self, *args, data=None, ok=True):
        arguments = list(args)
        if data is not None:
            self.counter += 1
            path = self.base / f"input-{self.counter}.json"
            path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            arguments += ["--input", str(path)]
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = yunshu.main(arguments)
        value = json.loads(output.getvalue())
        self.assertEqual(result, 0 if ok else 2, value)
        return value

    def task(self, action, task, data=None, ok=True, extra=()):
        return self.call("task", action, "--root", str(self.root), "--task", task, *extra, data=data, ok=ok)

    def init(self, task="t1", project="p1", domains=None):
        return self.task("init", task, {"goal": "Deliver a checked result", "acceptance": ["Works"],
                                       "project": project, "domains": domains or ["code"]})

    def success(self, task, project="p1"):
        start = self.init(task, project)
        (self.root / f"{task}.txt").write_text(f"Deliverable {task}", encoding="utf-8")
        (self.root / f"{task}-check.txt").write_text(f"Observed behavior for {task}: passes acceptance", encoding="utf-8")
        return self.task("checkpoint", task, {"parent": start["snapshot"], "phase": "done", "summary": "Completed",
                    "next_action": "Capture reusable lessons", "artifacts": [f"{task}.txt"], "acceptance_met": ["Works"],
                    "learning": "none: this test checks checkpoint evidence only",
                    "verification": [{"artifact": f"{task}-check.txt", "method": "Inspect actual output", "result": "pass"}]})

    def card(self, tasks=(), **overrides):
        data = {"type": "workflow", "key": "verify-output", "scope": "project:p1", "domains": ["code"],
                "triggers": ["build"], "exclude": ["brainstorm"], "instruction": "Inspect the output before delivery.",
                "exceptions": [], "basis": "Repeated successful delivery", "evidence": [
                    {"task": task, "artifact": f"{task}-check.txt", "result": "pass"} for task in tasks]}
        data.update(overrides)
        return data

    def capture(self, data):
        return self.call("learn", "capture", "--library", str(self.library), "--root", str(self.root), data=data)

    def promote(self, card_id, ok=True):
        return self.call("learn", "promote", "--library", str(self.library), "--card", card_id, ok=ok)

    def recall(self, project="p1", domain="code", query="build the application"):
        return self.call("learn", "recall", "--library", str(self.library), "--project", project,
                         "--domain", domain, "--query", query)["cards"]

    def test_two_successes_dedup_promote_recall_and_deprecate(self):
        self.success("t1")
        self.success("t2")
        first = self.capture(self.card(["t1"]))
        card_id = first["card"]["id"]
        self.assertEqual(self.recall(), [])
        self.promote(card_id, ok=False)
        second = self.capture(self.card(["t1", "t2"]))
        self.assertTrue(second["deduplicated"])
        self.assertEqual(len(second["card"]["evidence"]), 2)
        self.promote(card_id)
        self.init("t3")
        recalled = self.recall()
        self.assertEqual([c["id"] for c in recalled], [card_id])
        self.assertEqual(recalled[0]["match"]["triggers"], ["build"])
        self.assertEqual(self.recall(project="unrelated"), [])
        self.assertEqual(self.recall(domain="design"), [])
        self.assertEqual(self.recall(query="brainstorm a build"), [])
        self.call("learn", "deprecate", "--library", str(self.library), "--card", card_id,
                  data={"reason": "The user changed their preferred workflow"})
        self.assertEqual(self.recall(), [])
        self.promote(card_id, ok=False)
        self.assertEqual(self.capture(self.card(["t1"]))["card"]["status"], "deprecated")

    def test_workflow_promotes_with_one_success_plus_user_endorsement(self):
        self.success("t1")
        (self.root / "endorse.txt").write_text("用户原话：这个做法很好，以后都这样做", encoding="utf-8")
        endorsement = {"task": "t1", "artifact": "endorse.txt", "kind": "user_instruction",
                       "quote": "以后都这样做", "endorses": "t1-check.txt"}
        quote_only = self.capture(self.card(key="quote-only", evidence=[endorsement]))["card"]["id"]
        self.promote(quote_only, ok=False)
        card_id = self.capture(self.card(["t1"]))["card"]["id"]
        self.promote(card_id, ok=False)
        self.capture(self.card(evidence=[{"task": "t1", "artifact": "t1-check.txt", "result": "pass"}, endorsement]))
        self.assertEqual(self.promote(card_id)["card"]["status"], "active")

    def test_unrelated_user_quote_cannot_endorse_workflow(self):
        self.success("t1")
        self.init("t2")
        (self.root / "user.txt").write_text("自然的中文称呼", encoding="utf-8")
        for task, extra in [("t1", {}), ("t2", {"endorses": "t1-check.txt"})]:
            with self.subTest(task=task):
                card = self.capture(self.card(["t1"], key=f"unrelated-{task}", evidence=[
                    {"task": "t1", "artifact": "t1-check.txt"},
                    {"task": task, "artifact": "user.txt", "kind": "user_instruction",
                     "quote": "自然的中文称呼", **extra}]))["card"]["id"]
                self.assertIn("endorses", self.promote(card, ok=False)["error"])

    def test_conflicting_candidates_are_visible_but_not_offered_for_trial(self):
        self.success("t1")
        first = self.capture(self.card(["t1"]))["card"]["id"]
        second = self.capture(self.card(["t1"], instruction="Do not inspect output."))["card"]["id"]
        for extra in [(), ("--trial-limit", "0")]:
            result = self.call("start", "--library", str(self.library), "--project", "p1", "--domain", "code",
                               "--query", "build", "--offline", *extra)
            self.assertEqual(result["trial"], [])
            self.assertEqual({cid for c in result["conflicts"] for cid in c["cards"]}, {first, second})

    def test_trial_cannot_bypass_applicable_active_card_using_other_trigger(self):
        self.success("t1")
        self.success("t2")
        active = self.capture(self.card(["t1", "t2"], triggers=["release"]))["card"]["id"]
        self.promote(active)
        self.capture(self.card(["t1"], instruction="Alternative to the active rule."))
        result = self.call("start", "--library", str(self.library), "--project", "p1", "--domain", "code",
                           "--query", "build", "--offline")
        self.assertEqual(result["trial"], [])

    def test_trial_omissions_are_counted_for_limit_and_budget(self):
        self.success("t1")
        for n in range(3):
            self.capture(self.card(["t1"], key=f"trial-{n}"))
        args = ("start", "--library", str(self.library), "--project", "p1", "--domain", "code",
                "--query", "build", "--offline")
        limited = self.call(*args, "--trial-limit", "1")
        self.assertEqual(limited["omitted_trial"], 2)
        minimal = self.call(*args, "--trial-limit", "0")
        size = len(yunshu.render_result({k: v for k, v in minimal.items() if k != "ok"}, compact=True))
        budgeted = self.call(*args, "--max-chars", str(size))
        self.assertEqual(budgeted["trial"], [])
        self.assertEqual(budgeted["omitted_trial"], 3)

    def test_start_offers_matched_candidates_for_trial_only(self):
        self.success("t1")
        card_id = self.capture(self.card(["t1"]))["card"]["id"]

        def start(query, *extra):
            return self.call("start", "--library", str(self.library), "--project", "p1", "--domain", "code",
                             "--query", query, "--offline", *extra)

        offered = start("build the application")
        self.assertEqual([c["id"] for c in offered["trial"]], [card_id])
        self.assertEqual(offered["experience"], [])
        self.assertIn("不是默认规则", offered["trial_rule"])
        self.assertEqual(start("build it", "--trial-limit", "0")["trial"], [])
        unmatched = start("write docs")
        self.assertEqual(unmatched["trial"], [])
        self.assertNotIn("trial_rule", unmatched)
        self.success("t2")
        self.capture(self.card(["t1", "t2"]))
        self.promote(card_id)
        promoted = start("build the application")
        self.assertEqual(promoted["trial"], [])
        self.assertEqual([c["id"] for c in promoted["experience"]], [card_id])

    def test_missing_evidence_and_bare_pass_do_not_promote(self):
        card_id = self.capture(self.card())["card"]["id"]
        self.promote(card_id, ok=False)
        self.init()
        (self.root / "t1-check.txt").write_text("pass", encoding="utf-8")
        card_id = self.capture(self.card(["t1"], type="domain"))["card"]["id"]
        self.promote(card_id, ok=False)

    def test_source_drift_blocks_promotion_and_recovery(self):
        self.success("t1")
        card_id = self.capture(self.card(["t1"], type="domain"))["card"]["id"]
        (self.root / "t1-check.txt").write_text("changed after verification", encoding="utf-8")
        self.promote(card_id, ok=False)
        result = self.task("recover", "t1", ok=False)
        self.assertIn("drift", result["error"].lower())

    def test_parent_conflict_recovery_fork_and_completion_guard(self):
        initial = self.init()
        failed = self.task("checkpoint", "t1", {"parent": initial["snapshot"], "phase": "done", "summary": "Done",
                          "next_action": "Deliver"}, ok=False)
        self.assertIn("evidence", failed["error"])
        checkpoint = self.task("checkpoint", "t1", {"parent": initial["snapshot"], "phase": "plan",
                                                    "summary": "Plan ready", "next_action": "Build"})
        self.task("checkpoint", "t1", {"parent": initial["snapshot"], "phase": "execute", "summary": "Stale",
                                      "next_action": "Build"}, ok=False)
        recovered = self.task("recover", "t1")
        self.assertEqual(recovered["state"]["snapshot"], checkpoint["snapshot"])
        self.task("recover", "t1", extra=("--snapshot", initial["snapshot"]), ok=False)
        fork = self.task("recover", "t1", extra=("--snapshot", initial["snapshot"], "--fork-to", "branch"))
        self.assertEqual(fork["state"]["source"]["task"], "t1")
        self.assertEqual(fork["state"]["phase"], "plan")
        self.assertEqual(self.task("recover", "t1")["state"]["snapshot"], checkpoint["snapshot"])

    def test_preference_original_quote_and_explicit_replacement(self):
        self.init()
        quote = "请先给我看结果，再解释过程。"
        (self.root / "user.txt").write_text(quote, encoding="utf-8")
        data = self.card(type="preference", basis="Explicit user instruction", evidence=[
            {"task": "t1", "artifact": "user.txt", "kind": "user_instruction", "quote": quote}])
        first = self.capture(data)["card"]["id"]
        self.promote(first)
        replacement = {**data, "instruction": "Lead with the working result, followed by a brief explanation."}
        conflicting = self.capture(replacement)["card"]["id"]
        self.promote(conflicting, ok=False)
        replacement["supersedes"] = [first]
        new_id = self.capture(replacement)["card"]["id"]
        self.promote(new_id)
        self.assertEqual([c["id"] for c in self.recall()], [new_id])

    def test_expired_candidate_and_scope_do_not_leak(self):
        self.success("t1")
        expired = self.capture(self.card(["t1"], type="domain", expires_at="2000-01-01T00:00:00Z"))["card"]["id"]
        self.promote(expired, ok=False)
        mismatch = self.capture(self.card(["t1"], type="domain", scope="project:p2"))["card"]["id"]
        self.promote(mismatch, ok=False)
        domain = self.capture(self.card(["t1"], type="domain", scope="domain:code"))["card"]["id"]
        self.promote(domain)
        self.assertEqual(len(self.recall(project="p2")), 1)
        self.assertEqual(self.recall(domain="writing"), [])

    def test_path_traversal_rejected(self):
        initial = self.init()
        (self.base / "outside.txt").write_text("outside", encoding="utf-8")
        for relative in ["../outside.txt", str(self.base / "outside.txt"), "..\\outside.txt", "C:\\outside.txt"]:
            with self.subTest(relative=relative):
                self.task("checkpoint", "t1", {"parent": initial["snapshot"], "phase": "execute", "summary": "Work",
                                              "next_action": "Verify", "artifacts": [relative]}, ok=False)
        self.task("init", "../escape", {"goal": "bad", "acceptance": ["bad"]}, ok=False)

    def test_symlink_escape_rejected_if_supported(self):
        self.init()
        outside = self.base / "outside"
        outside.mkdir()
        try:
            (self.root / "escape").symlink_to(outside, target_is_directory=True)
        except OSError:
            self.skipTest("Symlink creation is not permitted on this host")
        (outside / "file.txt").write_text("outside", encoding="utf-8")
        with self.assertRaises(yunshu.YunshuError):
            yunshu.artifact(self.root, "escape/file.txt")

    def test_fault_during_atomic_write_preserves_state_and_releases_lock(self):
        self.success("t1")
        card_id = self.capture(self.card(["t1"], type="domain"))["card"]["id"]
        before = (self.library / "library.json").read_bytes()
        with patch.object(yunshu.os, "replace", side_effect=OSError("simulated disk error")):
            self.promote(card_id, ok=False)
        self.assertEqual((self.library / "library.json").read_bytes(), before)
        self.assertFalse((self.library / ".yunshu.lock").exists())
        self.assertEqual(list(self.library.glob(".pending-*")), [])
        self.promote(card_id)

    def test_lock_is_explicit_and_corrupt_history_rejected(self):
        self.init()
        directory = self.root / ".yunshu" / "tasks" / "t1"
        lock = directory / ".yunshu.lock"
        lock.write_text("other writer", encoding="utf-8")
        self.assertIn("locked", self.task("recover", "t1", ok=False)["error"])
        lock.unlink()
        state_path = next(directory.glob("*.json"))
        state = json.loads(state_path.read_text(encoding="utf-8"))
        state["next_action"] = "Corrupt edit"
        state_path.write_text(json.dumps(state), encoding="utf-8")
        self.assertIn("Corrupt", self.task("recover", "t1", ok=False)["error"])

    def test_cli_argument_errors_are_json(self):
        self.assertIn("required", self.call("task", "init", ok=False)["error"])
        process = subprocess.run([sys.executable, str(SCRIPT), "task", "init"], capture_output=True, text=True)
        self.assertEqual(process.returncode, 2)
        self.assertFalse(json.loads(process.stdout)["ok"])
        help_result = subprocess.run([sys.executable, str(SCRIPT), "learn", "capture", "--help"], capture_output=True, text=True)
        self.assertEqual(help_result.returncode, 0)
        self.assertIn("--library", help_result.stdout)

    def test_failed_checkpoint_keeps_previous_immutable_head(self):
        initial = self.init()
        data = {"parent": initial["snapshot"], "phase": "plan", "summary": "Plan", "next_action": "Execute"}
        with patch.object(yunshu.os, "replace", side_effect=OSError("simulated disk error")):
            self.task("checkpoint", "t1", data, ok=False)
        recovered = self.task("recover", "t1")
        self.assertEqual(recovered["state"]["snapshot"], initial["snapshot"])
        self.assertEqual(len(list((self.root / ".yunshu" / "tasks" / "t1").glob("*.json"))), 1)
        self.task("checkpoint", "t1", data)

    def test_copied_evidence_does_not_count_as_two_cases(self):
        successful = self.success("t1")
        second = self.init("t2")
        self.task("checkpoint", "t2", {"parent": second["snapshot"], "phase": "done", "summary": "Copied case",
                  "next_action": "Capture", "artifacts": ["t1.txt"], "acceptance_met": ["Works"],
                  "learning": "none: intentionally duplicated evidence",
                  "verification": [{"artifact": "t1-check.txt", "method": "Inspect", "result": "pass"}]})
        card_id = self.capture(self.card(evidence=[
            {"task": "t1", "snapshot": successful["snapshot"], "artifact": "t1-check.txt"},
            {"task": "t2", "artifact": "t1-check.txt"}]))["card"]["id"]
        self.assertIn("independent", self.promote(card_id, ok=False)["error"])

    def test_preferences_do_not_need_trigger_words_but_keep_filters(self):
        self.init()
        quote = "Please show the result first."
        (self.root / "user.txt").write_text(quote, encoding="utf-8")
        data = self.card(type="preference", scope="global", domains=[], evidence=[
            {"task": "t1", "artifact": "user.txt", "kind": "user_instruction", "quote": quote}])
        card_id = self.capture(data)["card"]["id"]
        self.promote(card_id)
        self.assertEqual(self.recall(query="write a poem"), [])
        result = self.call("learn", "recall", "--library", str(self.library), "--preferences")
        self.assertEqual([c["id"] for c in result["cards"]], [card_id])
        self.assertEqual(result["cards"][0]["match"]["mode"], "preferences")
        excluded = self.call("learn", "recall", "--library", str(self.library), "--preferences", "--query", "brainstorm")
        self.assertEqual(excluded["cards"], [])
        project_data = {**data, "key": "private-preference", "scope": "project:p1", "domains": ["code"]}
        project_id = self.capture(project_data)["card"]["id"]
        self.promote(project_id)
        without_scope = self.call("learn", "recall", "--library", str(self.library), "--preferences")
        self.assertEqual([c["id"] for c in without_scope["cards"]], [card_id])
        with_scope = self.call("learn", "recall", "--library", str(self.library), "--preferences",
                               "--project", "p1", "--domain", "code")
        self.assertEqual({c["id"] for c in with_scope["cards"]}, {card_id, project_id})

    def test_candidate_discovery_is_explicit_and_compact(self):
        self.success("t1")
        card_id = self.capture(self.card(["t1"]))["card"]["id"]
        self.assertEqual(self.recall(), [])
        result = self.call("learn", "recall", "--library", str(self.library), "--project", "p1",
                           "--domain", "code", "--query", "build", "--include-candidates")
        card = result["cards"][0]
        self.assertEqual(card["id"], card_id)
        self.assertEqual(card["status"], "candidate")
        self.assertEqual(set(card), {"id", "type", "key", "scope", "status", "instruction", "exceptions", "match", "evidence_count"})
        self.assertNotIn(str(self.root), json.dumps(result))
        self.assertNotIn("evidence", card)
        self.assertEqual(card["evidence_count"], 1)
        self.assertEqual(result["total_matches"], 1)
        self.assertFalse(result["truncated"])

    def test_recall_limits_compact_results_after_matching(self):
        self.success("t1")
        for index in range(12):
            card_id = self.capture(self.card(["t1"], type="domain", key=f"rule-{index:02d}"))["card"]["id"]
            self.promote(card_id)
        args = ("learn", "recall", "--library", str(self.library), "--project", "p1", "--domain", "code", "--query", "build")
        default = self.call(*args)
        self.assertEqual(len(default["cards"]), 10)
        self.assertEqual(default["total_matches"], 12)
        self.assertTrue(default["truncated"])
        limited = self.call(*args, "--limit", "1")
        self.assertEqual(len(limited["cards"]), 1)
        self.assertEqual(limited["total_matches"], 12)
        complete = self.call(*args, "--limit", "20")
        self.assertEqual(len(complete["cards"]), 12)
        self.assertFalse(complete["truncated"])
        self.assertEqual(self.call(*args, "--preferences")["cards"], [])
        self.call(*args, "--limit", "0", ok=False)

    def test_limit_does_not_hide_conflicts_and_candidates_do_not_replace_active(self):
        self.init(domains=["code", "design"])
        quote = "Please show the result first."
        (self.root / "user.txt").write_text(quote, encoding="utf-8")
        base = self.card(type="preference", domains=[], evidence=[
            {"task": "t1", "artifact": "user.txt", "kind": "user_instruction", "quote": quote}])
        for domain in ("code", "design"):
            card_id = self.capture({**base, "scope": f"domain:{domain}"})["card"]["id"]
            self.promote(card_id)
        active_data = {**base, "scope": "global", "key": "other-rule"}
        active_id = self.capture(active_data)["card"]["id"]
        self.promote(active_id)
        candidate_id = self.capture({**active_data, "instruction": "An unvalidated alternative."})["card"]["id"]
        args = ("learn", "recall", "--library", str(self.library), "--domain", "code", "--domain", "design", "--preferences")
        limited = self.call(*args, "--limit", "1")
        complete = self.call(*args, "--limit", "20")
        self.assertEqual(limited["conflicts"], complete["conflicts"])
        self.assertEqual(len(complete["conflicts"]), 1)
        self.assertEqual([c["id"] for c in complete["cards"]], [active_id])
        review = self.call(*args, "--include-candidates")
        self.assertEqual([c["id"] for c in review["cards"]], [active_id, candidate_id])
        self.assertEqual(len(review["conflicts"]), 2)

    def test_active_promotion_is_idempotent_without_rewriting_history(self):
        self.success("t1")
        card_id = self.capture(self.card(["t1"], type="domain"))["card"]["id"]
        first = self.promote(card_id)
        before = (self.library / "library.json").read_bytes()
        second = self.promote(card_id)
        self.assertFalse(first["already_active"])
        self.assertTrue(second["already_active"])
        self.assertEqual(first["card"]["history"], second["card"]["history"])
        self.assertEqual((self.library / "library.json").read_bytes(), before)

    def test_repeat_closure_does_not_inflate_independent_evidence_count(self):
        first = self.success("t1")
        card_id = self.capture(self.card(["t1"]))["card"]["id"]
        second = self.task("checkpoint", "t1", {"parent": first["snapshot"], "phase": "done", "summary": "Repeated closure",
            "next_action": "Finish", "artifacts": ["t1.txt"], "acceptance_met": ["Works"],
            "verification": [{"artifact": "t1-check.txt", "method": "Inspect", "result": "pass"}]})
        self.assertNotEqual(first["snapshot"], second["snapshot"])
        repeated = self.capture(self.card(["t1"]))
        self.assertEqual(len(repeated["card"]["evidence"]), 1)
        self.assertEqual(repeated["card"]["evidence"][0]["snapshot"], second["snapshot"])
        self.assertEqual(repeated["card"]["history"][-1]["previous"]["snapshot"], first["snapshot"])
        self.assertEqual(repeated["card"]["id"], card_id)
        self.promote(card_id, ok=False)
        result = self.call("learn", "recall", "--library", str(self.library), "--project", "p1",
                           "--domain", "code", "--query", "build", "--include-candidates")
        self.assertEqual(result["cards"][0]["evidence_count"], 1)

    def test_authorization_and_learning_are_retained_and_done_needs_learning(self):
        start = self.task("init", "t1", {"goal": "Deliver", "acceptance": ["Works"], "project": "p1",
                           "authorization": "Local edits and checks only.", "learning": ""})
        (self.root / "result.txt").write_text("checked output", encoding="utf-8")
        completion = {"parent": start["snapshot"], "phase": "done", "summary": "Complete", "next_action": "Deliver",
                       "artifacts": ["result.txt"], "acceptance_met": ["Works"], "verification": [
                           {"artifact": "result.txt", "method": "Inspect actual output", "result": "pass"}]}
        self.assertIn("learning", self.task("checkpoint", "t1", completion, ok=False)["error"])
        completion["learning"] = "none: no reusable lesson was demonstrated."
        final = self.task("checkpoint", "t1", completion)
        self.assertEqual(final["authorization"], start["authorization"])
        self.assertEqual(final["learning"], completion["learning"])
        recovered = self.task("recover", "t1")
        self.assertEqual(recovered["state"]["learning"], completion["learning"])

    def test_capture_before_completion_can_mature_and_recall_in_new_project(self):
        initial = self.init()
        (self.root / "t1.txt").write_text("Actual output", encoding="utf-8")
        (self.root / "t1-check.txt").write_text("Actual output verified", encoding="utf-8")
        checkpoint = {"parent": initial["snapshot"], "phase": "verify", "summary": "Verified",
            "next_action": "Capture", "artifacts": ["t1.txt"], "acceptance_met": ["Works"],
            "verification": [{"artifact": "t1-check.txt", "method": "Inspect output", "result": "pass"}]}
        verified = self.task("checkpoint", "t1", checkpoint)
        data = self.card(["t1"], type="domain", scope="domain:code")
        card_id = self.capture(data)["card"]["id"]
        self.promote(card_id, ok=False)
        completed = self.task("checkpoint", "t1", {**checkpoint, "parent": verified["snapshot"],
            "phase": "done", "learning": f"candidate: {card_id}; promote after business completion"})
        updated = self.capture(data)["card"]
        self.assertEqual(updated["id"], card_id)
        self.assertEqual(updated["evidence"][0]["snapshot"], completed["snapshot"])
        self.promote(card_id)
        new_project = self.base / "another-project"
        new_project.mkdir()
        self.call("task", "init", "--root", str(new_project), "--task", "next-task", data={
            "goal": "Build another result", "acceptance": ["Works"], "project": "p2", "domains": ["code"]})
        result = self.recall(project="p2")
        self.assertEqual([c["id"] for c in result], [card_id])
        self.assertEqual(result[0]["evidence_count"], 1)

    def test_old_evidence_cannot_undo_reviewed_new_checkpoint(self):
        first = self.success("t1")
        card_id = self.capture(self.card(["t1"], type="domain"))["card"]["id"]
        self.task("checkpoint", "t1", {"parent": first["snapshot"], "phase": "done", "summary": "Rechecked",
            "next_action": "Finish", "artifacts": ["t1.txt"], "acceptance_met": ["Works"],
            "verification": [{"artifact": "t1-check.txt", "method": "Inspect", "result": "pass"}]})
        self.capture(self.card(["t1"], type="domain"))
        before = (self.library / "library.json").read_bytes()
        data = self.card(type="domain", evidence=[{"task": "t1", "artifact": "t1-check.txt", "snapshot": first["snapshot"]}])
        result = self.call("learn", "capture", "--root", str(self.root), "--library", str(self.library), data=data, ok=False)
        self.assertIn("Stale evidence", result["error"])
        self.assertEqual((self.library / "library.json").read_bytes(), before)
        self.promote(card_id)

    def test_request_json_and_unpublished_partial_file_are_not_snapshots(self):
        directory = self.root / ".yunshu" / "tasks" / "t1"
        directory.mkdir(parents=True)
        (directory / "request.json").write_text('{"goal":"request input"}', encoding="utf-8")
        (directory / ".pending-interrupted.json").write_text('{"partial":', encoding="utf-8")
        initial = self.init()
        recovered = self.task("recover", "t1")
        self.assertEqual(recovered["state"]["snapshot"], initial["snapshot"])
        self.assertTrue((directory / "request.json").exists())
        self.assertTrue((directory / ".pending-interrupted.json").exists())


    def test_rejected_options_are_append_only_and_survive_recovery(self):
        initial = self.init()
        first = {"option": "regex the whole CSV", "reason": "quoted newlines split rows"}
        planned = self.task("checkpoint", "t1", {"parent": initial["snapshot"], "phase": "plan",
            "summary": "Plan ready", "next_action": "Build", "rejected": [first]})
        self.assertEqual(planned["rejected"],
                         [{"option": "regex the whole CSV", "reason": "quoted newlines split rows", "revisit_when": ""}])

        # A later checkpoint may add entries and move revisit_when; repeats stay single.
        grown = self.task("checkpoint", "t1", {"parent": planned["snapshot"], "phase": "execute",
            "summary": "Tried alternatives", "next_action": "Verify", "rejected": [
                {**first, "revisit_when": "input is known to have no quoted newlines"},
                {"option": "shell out to awk", "reason": "not portable on this host"}]})
        self.assertEqual([e["option"] for e in grown["rejected"]], ["regex the whole CSV", "shell out to awk"])
        self.assertEqual(grown["rejected"][0]["revisit_when"], "input is known to have no quoted newlines")

        # Omitting the field inherits the whole list, so deletion by silence is impossible.
        omitted = self.task("checkpoint", "t1", {"parent": grown["snapshot"], "phase": "verify",
                                                 "summary": "Verified", "next_action": "Deliver"})
        self.assertEqual(omitted["rejected"], grown["rejected"])

        # Rewriting why an option was rejected is refused, and the head does not move.
        refused = self.task("checkpoint", "t1", {"parent": omitted["snapshot"], "phase": "verify",
            "summary": "Rewrite attempt", "next_action": "Deliver",
            "rejected": [{"option": "regex the whole CSV", "reason": "on reflection it was fine"}]}, ok=False)
        self.assertIn("append-only", refused["error"])
        self.assertEqual(self.task("recover", "t1")["state"]["snapshot"], omitted["snapshot"])

        # Deletion is not expressible at all: a bare list cannot drop the surviving entry.
        self.assertIn("Duplicate rejected option",
                      self.task("checkpoint", "t1", {"parent": omitted["snapshot"], "phase": "verify",
                        "summary": "Duplicate", "next_action": "Deliver",
                        "rejected": [first, first]}, ok=False)["error"])

        # Recovery surfaces the dead ends beside next_action so they are not re-tried.
        recovered = self.task("recover", "t1")
        self.assertEqual(recovered["rejected"], omitted["rejected"])
        self.assertEqual(recovered["state"]["rejected"], omitted["rejected"])
        self.assertEqual(recovered["state"]["next_action"], "Deliver")


if __name__ == "__main__":
    unittest.main()
