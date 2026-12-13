"""Readiness contracts against real saved requests, observations and task state."""
import copy
import json
import unittest

import test_runtime


class DiscoveryTests(unittest.TestCase):
    tearDown = test_runtime.RuntimeTests.tearDown
    call = test_runtime.RuntimeTests.call
    task = test_runtime.RuntimeTests.task

    def setUp(self):
        test_runtime.RuntimeTests.setUp(self)
        self.serial = 0
        self.file("request.txt", "Build a read-only stock prototype.\nDo not modify the source.\n")
        self.file("observation.txt", "CSV has sku and quantity columns.\nLookup preserved the source bytes.\n")

    def file(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def ref(self, artifact="observation.txt", kind="observation", quote="CSV has sku and quantity columns.", line=1):
        return {"artifact":artifact, "kind":kind, "quote":quote, "line_start":line, "line_end":line,
                "locator":f"saved source line {line}"}

    def contract(self):
        return {"kind":"discovery", "stage":"prototype", "goal":"Read-only stock lookup",
                "user_request":self.ref("request.txt", "user", "Build a read-only stock prototype."),
                "scope":{"in":["Read sample stock CSV"], "out":["Live inventory writes"]},
                "journey":["Choose a sample CSV", "Find SKU and show its source row"],
                "acceptance":["Original bytes preserved and lookup matches the sample"],
                "gaps":[{"id":"columns", "question":"Which columns hold the key and quantity?", "category":"fact",
                         "impact":"high", "blocks":["prototype","delivery"], "strategy":"inspect", "status":"resolved",
                         "reason":"Inspecting the sample answers this without a user questionnaire.",
                         "conclusion":"Use sku and quantity.", "method":"Read the actual CSV header and inspect rows.",
                         "evidence":[self.ref()]}],
                "next_action":"Build the lookup; stop when a row is traceable and original bytes remain unchanged."}

    def business_gap(self):
        return {"id":"negative", "question":"May outgoing stock become negative?", "category":"business",
                "impact":"high", "blocks":["delivery"], "strategy":"ask", "status":"open",
                "reason":"Only the owner can settle the business tradeoff; the read-only prototype does not write stock.",
                "why_user":"No approved stock policy exists in the available files.",
                "recommendation":"Keep the prototype read-only until the outgoing policy is known.",
                "options":["Block: require stock correction before outgoing.", "Allow: mark records for reconciliation."],
                "next_action":"Obtain the stock owner's decision before implementing outgoing writes."}

    def capture(self, data, ok=True):
        self.serial += 1
        return self.call("evidence", "capture", "--root", str(self.root), "--output", f"evidence/d-{self.serial}.json",
                         data=data, ok=ok)

    def check(self, receipt, ok=True):
        return self.call("evidence", "check", "--root", str(self.root), "--receipt", receipt, ok=ok)

    def init(self, data):
        return self.task("init", "discover", {"goal":data["goal"], "acceptance":data["acceptance"], "project":"p1",
                         "evidence_required":["discovery"], "discovery_stage":data["stage"]})

    def done(self, state, receipt, **changes):
        self.file("lookup.txt", "Observed sample lookup output")
        return {"parent":state["snapshot"], "phase":"done", "summary":"Read-only sample lookup checked",
                "next_action":"Present prototype, retain the explicit open business decision", "artifacts":["lookup.txt"],
                "acceptance_met":state["acceptance"], "learning":"none: isolated fixture",
                "verification":[{"artifact":receipt, "evidence_kind":"discovery", "result":"pass",
                                 "method":"Source quotes and declared readiness checked"}], **changes}

    def test_actual_inspection_allows_current_scope_and_binds_sources(self):
        receipt = self.capture(self.contract())
        self.assertEqual(receipt["disposition"], "ready_for_prototype")
        self.assertEqual(receipt["user_questions"], [])
        self.check(receipt["receipt"])
        self.file("observation.txt", "Header changed after readiness review.")
        self.assertIn("drift", self.check(receipt["receipt"], ok=False)["error"])

    def test_declared_experiment_needs_observation_not_a_planned_command(self):
        data = self.contract()
        gap = data["gaps"][0]
        gap.update(category="technical", strategy="experiment")
        gap["evidence"][0]["kind"] = "reference"
        self.assertFalse(self.capture(data)["passed"])
        gap["evidence"][0]["kind"] = "observation"
        self.check(self.capture(data)["receipt"])

    def test_resolved_fact_cannot_be_supported_only_by_user_assertion(self):
        data = self.contract()
        data["gaps"][0]["evidence"][0]["kind"] = "user"
        self.assertFalse(self.capture(data)["passed"])

    def test_unresolved_current_gap_blocks_even_if_result_text_says_done(self):
        data = self.contract()
        data["gaps"][0].update(status="open", next_action="Read the sample header.", conclusion="Everything is ready")
        receipt = self.capture(data)
        self.assertFalse(receipt["passed"])
        self.assertEqual(receipt["disposition"], "needs_evidence")
        self.check(receipt["receipt"], ok=False)
        self.assertEqual(receipt["next_actions"][0]["id"], "columns")

    def test_future_business_question_does_not_block_prototype_but_blocks_delivery(self):
        data = self.contract()
        data["gaps"].append(self.business_gap())
        prototype = self.capture(data)
        self.assertTrue(prototype["passed"])
        self.assertFalse(prototype["user_questions"][0]["blocks_current_stage"])
        data["stage"] = "delivery"
        delivery = self.capture(data)
        self.assertFalse(delivery["passed"])
        self.assertEqual(delivery["disposition"], "needs_user")

    def test_real_user_correction_resolves_question_without_asking_again(self):
        data = self.contract()
        data["stage"] = "delivery"
        gap = self.business_gap()
        data["gaps"].append(gap)
        self.assertFalse(self.capture(data)["passed"])
        self.file("correction.txt", "Reject outgoing transactions that make stock negative.\n")
        gap.update(status="resolved", conclusion="Reject negative resulting stock.", method="Use the owner's explicit correction.",
                   evidence=[self.ref("correction.txt", "user", "Reject outgoing transactions that make stock negative.")])
        updated = self.capture(data)
        self.assertTrue(updated["passed"])
        self.assertEqual(updated["user_questions"], [])
        self.file("correction.txt", "A newer decision replaces the old one.")
        self.check(updated["receipt"], ok=False)

    def test_business_resolution_without_user_source_does_not_pass(self):
        data = self.contract()
        gap = self.business_gap()
        gap.update(status="resolved", conclusion="Allow negative stock.", method="AI selected it.", evidence=[self.ref()])
        data["gaps"].append(gap)
        self.assertFalse(self.capture(data)["passed"])

    def test_low_impact_reversible_default_remains_an_explicit_assumption(self):
        data = self.contract()
        gap = {"id":"storage", "question":"Where does the prototype keep its lookup?", "category":"technical",
               "impact":"low", "blocks":["prototype","delivery"], "strategy":"assume", "status":"assumed",
               "reason":"Read-only lookup needs no persistent service.", "conclusion":"Use in-memory storage.",
               "reversible":True, "rollback":"Replace the storage adapter.", "revisit_when":"Persistent edits are requested."}
        data["gaps"].append(gap)
        receipt = self.capture(data)
        self.assertTrue(receipt["passed"])
        self.assertEqual(receipt["assumptions"][0]["id"], "storage")
        for change in ({"impact":"high"}, {"reversible":False}, {"category":"fact"}):
            wrong = copy.deepcopy(data)
            wrong["gaps"][-1].update(change)
            self.assertFalse(self.capture(wrong)["passed"])
        del gap["rollback"]
        self.capture(data, ok=False)

    def test_deferral_has_a_trigger_and_blocks_its_declared_stage(self):
        data = self.contract()
        gap = self.business_gap()
        gap.update(strategy="defer", status="deferred")
        data["gaps"].append(gap)
        self.assertTrue(self.capture(data)["passed"])
        data["stage"] = "delivery"
        self.assertFalse(self.capture(data)["passed"])
        del gap["next_action"]
        self.capture(data, ok=False)

    def test_technical_design_questions_cannot_be_sent_to_user(self):
        data = self.contract()
        gap = self.business_gap()
        gap.update(category="technical", question="Choose a database engine.")
        data["gaps"].append(gap)
        self.assertIn("technical", self.capture(data, ok=False)["error"])

    def test_request_quote_and_readiness_shape_are_checked(self):
        data = self.contract()
        data["user_request"]["quote"] = "The owner agreed to delete live data."
        self.capture(data, ok=False)
        for key, value in (("stage","launch"), ("journey",[]), ("acceptance",[])):
            wrong = self.contract()
            wrong[key] = value
            self.capture(wrong, ok=False)
        data = self.contract()
        data["gaps"] = []
        self.assertTrue(self.capture(data)["passed"])

    def test_task_scope_stage_and_required_receipt_are_bound(self):
        data = self.contract()
        data["stage"] = "delivery"
        start = self.init(data)
        prototype = {**data, "stage":"prototype"}
        receipt = self.capture(prototype)
        self.task("checkpoint", "discover", self.done(start, receipt["receipt"]), ok=False)
        for change in ({"goal":"Different project"}, {"acceptance":["Unrelated acceptance"]}):
            unrelated = self.capture({**data, **change})
            self.task("checkpoint", "discover", self.done(start, unrelated["receipt"]), ok=False)
        actual = self.capture(data)
        bare = self.done(start, actual["receipt"])
        del bare["verification"][0]["evidence_kind"]
        self.task("checkpoint", "discover", bare, ok=False)
        self.task("checkpoint", "discover", self.done(start, actual["receipt"]))
        self.task("recover", "discover")
        self.file("request.txt", "A revised user goal.")
        self.task("recover", "discover", ok=False)

    def test_delivery_cannot_downgrade_to_hide_an_open_decision(self):
        data = self.contract()
        data["stage"] = "delivery"
        start = self.init(data)
        data["stage"] = "prototype"
        data["gaps"].append(self.business_gap())
        receipt = self.capture(data)
        self.assertTrue(receipt["passed"])
        self.assertIn("downgraded", self.task("checkpoint", "discover",
                      self.done(start, receipt["receipt"], discovery_stage="prototype"), ok=False)["error"])

    def test_prototype_can_advance_only_with_delivery_ready_evidence(self):
        data = self.contract()
        start = self.init(data)
        data["gaps"].append(self.business_gap())
        ready = self.capture(data)
        state = self.task("checkpoint", "discover", self.done(start, ready["receipt"]))
        self.task("checkpoint", "discover", self.done(state, ready["receipt"], discovery_stage="delivery"), ok=False)
        data["stage"] = "delivery"
        pending = self.capture(data)
        self.task("checkpoint", "discover", self.done(state, pending["receipt"], discovery_stage="delivery"), ok=False)
        self.file("policy.txt", "Outgoing stock must never become negative.\n")
        data["gaps"][-1].update(status="resolved", conclusion="Reject outgoing stock below zero.", method="Read approved policy.",
            evidence=[self.ref("policy.txt", "user", "Outgoing stock must never become negative.")])
        delivery = self.capture(data)
        final = self.task("checkpoint", "discover", self.done(state, delivery["receipt"], discovery_stage="delivery"))
        self.assertEqual(final["discovery_stage"], "delivery")

    def test_older_snapshot_without_discovery_stage_defaults_to_delivery(self):
        data = self.contract()
        data["stage"] = "delivery"
        start = self.init(data)
        path = self.root / ".yunshu/tasks/discover" / f"000000-{start['snapshot']}.json"
        body = json.loads(path.read_text(encoding="utf-8"))
        del body["discovery_stage"]
        del body["evidence_required"]
        del body["snapshot"]
        body["snapshot"] = test_runtime.yunshu.digest(body)
        path.unlink()
        (path.parent / f"000000-{body['snapshot']}.json").write_text(json.dumps(body), encoding="utf-8")
        old = self.task("recover", "discover")["state"]
        receipt = self.capture(data)
        final = self.task("checkpoint", "discover", self.done(old, receipt["receipt"], evidence_required=["discovery"]))
        self.assertEqual(final["discovery_stage"], "delivery")

    def test_missing_capability_can_be_saved_and_recovered_without_fake_success(self):
        data = self.contract()
        gap = data["gaps"][0]
        gap.update(category="technical", strategy="experiment", status="open", evidence=[],
                   next_action="Run the lookup on a machine with the required runtime; current host cannot execute it.")
        start = self.init(data)
        pending = self.capture(data)
        request = self.done(start, pending["receipt"], phase="blocked", acceptance_met=[],
                            blockers=["Required runtime unavailable"])
        request["verification"][0]["result"] = "fail"
        blocked = self.task("checkpoint", "discover", request)
        recovered = self.task("recover", "discover")["state"]
        self.assertEqual(recovered["phase"], "blocked")
        self.assertEqual(recovered["verification"][0]["result"], "fail")
        gap.update(status="resolved", method="Actually ran the lookup and compared source bytes.",
                   conclusion="The read-only operation preserved the input.",
                   evidence=[self.ref(quote="Lookup preserved the source bytes.", line=2)])
        ready = self.capture(data)
        self.task("checkpoint", "discover", self.done(blocked, ready["receipt"], blockers=[]))
