"""Exercise source independence and per-target limits using real temporary receipts."""
import importlib.util
from pathlib import Path
import unittest

import test_runtime


SPEC = importlib.util.spec_from_file_location(
    "claim_scope", Path(test_runtime.yunshu.__file__).with_name("claim_scope.py"))
scope = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(scope)


class Independence(unittest.TestCase):
    def setUp(self):
        self.sources = {s: dict(independence=s, type="primary", origin="https://host/" + s) for s in "abc"}
        self.versions = {s: s * 64 for s in "abc"}
        self.refs = [dict(source=s, relation="supports", quote="Site A is available.") for s in "abc"]
        self.claim = dict(status="supported", required=True, statement="Site A is available.")

    def check(self):
        return scope.assess(self.claim, self.sources, self.versions, self.refs)

    def test_normal_independent_inputs_keep_old_shape(self):
        self.assertEqual(self.check(), dict(count=3, detail={}, problems=[]))
        self.sources["c"]["independence"] = "b"
        self.assertEqual(self.check(), dict(count=2, detail={}, problems=[]))

    def test_transitive_shared_input_then_shared_method(self):
        self.versions["b"] = self.versions["a"]
        self.sources["b"]["shared_methods"] = ["OCR-7"]
        self.sources["c"]["shared_methods"] = ["ocr-7"]
        result = self.check()
        self.assertEqual(result["count"], 1)
        shared, = result["detail"]["shared_sources"]
        self.assertEqual(shared["sources"], ["a", "b", "c"])
        self.assertEqual(shared["reasons"], ["method", "original"])
        self.assertTrue(shared["shared_methods"])

    def test_same_source_two_anchors_count_once(self):
        self.sources["b"]["origin"] = "https://host/a#appendix"
        self.assertEqual(self.check()["count"], 2)

    def test_a_primary_footnote_cannot_make_a_secondary_account_primary(self):
        self.sources["a"]["type"] = "secondary"
        self.refs[1]["context"] = "note"
        self.refs[2]["relation"] = "contradicts"
        self.assertTrue(self.check()["problems"])

    def test_notes_and_opposing_quotations_do_not_prove_coverage(self):
        self.refs[1]["context"] = "note"
        self.refs[2]["relation"] = "contradicts"
        self.assertEqual(self.check()["count"], 1)
        self.claim["scope"] = ["A", "B"]
        for index, ref in enumerate(self.refs):
            ref["covers"] = ["B" if index else "A"]
        result = self.check()
        self.assertEqual(result["count"], 0)
        self.assertEqual(result["detail"]["missing"], ["B"])
        self.assertTrue(result["problems"])
        self.claim.update(required=False, status="unknown")
        self.assertEqual(self.check()["problems"], [])

    def test_every_target_needs_its_own_independent_coverage(self):
        self.claim.update(scope=["A", "B"], min_independent_sources=2)
        self.refs[0]["covers"] = ["A"]
        self.refs[1]["covers"] = ["B"]
        self.refs[2]["covers"] = ["A"]
        result = self.check()
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["detail"]["by_scope"], {"A": 2, "B": 1})
        self.assertEqual(result["detail"]["insufficient"], ["B"])
        self.refs[2]["covers"].append("B")
        self.assertEqual(self.check()["count"], 2)
        self.sources["a"]["shared_methods"] = ["shared"]
        self.sources["c"]["shared_methods"] = ["shared"]
        self.assertEqual(self.check()["detail"]["by_scope"], {"A": 1, "B": 2})

    def test_primary_source_for_one_object_cannot_vouch_for_another(self):
        self.claim.update(scope=["A", "B"])
        self.refs[0]["covers"] = ["A"]
        self.refs[1]["covers"] = ["B"]
        self.sources["b"]["type"] = "secondary"
        result = self.check()
        self.assertTrue(result["problems"])
        self.assertEqual(result["detail"]["missing_primary"], ["B"])

    def test_explicit_labels_require_declared_scope_and_valid_lists(self):
        self.refs[0]["covers"] = ["A"]
        with self.assertRaises(ValueError):
            self.check()
        for labels in [[], [" "], ["B"], ["A", " A "], "A", [0]]:
            self.claim["scope"] = labels
            with self.subTest(labels=labels), self.assertRaises(ValueError):
                self.check()
        self.claim["scope"] = ["A"]
        self.sources["a"]["shared_methods"] = "shared"
        with self.assertRaises(ValueError):
            self.check()

    def test_old_generalization_guard_responds_only_to_strong_mismatch(self):
        self.refs = self.refs[:1]
        self.refs[0]["quote"] = "只测了试点甲，导出成功。"
        for statement in ["甲站成功。", "仅确认甲站，不能认定所有站点都通过。"]:
            self.claim.update(statement=statement)
            self.assertFalse(self.check()["problems"])
        self.claim.update(statement="所有站点导出功能均已验证通过。")
        self.assertTrue(self.check()["detail"].get("scope_warning"))
        self.claim.update(statement="所有站点已验证通过，不代表所有设备都正常。")
        self.assertTrue(self.check()["problems"])
        self.refs[0]["quote"] = "所有站点逐个全量测试后均通过。"
        self.assertFalse(self.check()["problems"])
        self.claim.update(statement="All devices passed the export test.")
        self.refs[0]["quote"] = "Only one device tested."
        self.assertTrue(self.check()["problems"])


class ScopeReceipts(unittest.TestCase):
    setUp = test_runtime.RuntimeTests.setUp
    tearDown = test_runtime.RuntimeTests.tearDown
    call = test_runtime.RuntimeTests.call

    def capture(self, same, grouped):
        sources, refs = [], []
        for i in (1, 2):
            name, sid = f"{i}.txt", f"s{i}"
            quote = f"甲乙站均正常。第 {i} 次采样。"
            (self.root/name).write_text(quote, encoding="utf8")
            original = f"origin{i}.txt"
            (self.root/original).write_text("snapshot 1" if same else f"snapshot {i}", encoding="utf8")
            sources.append(dict(id=sid, artifact=name, original=original, type="primary",
                                date="unknown", origin="manual " + sid, independence=sid))
            refs.append(dict(source=sid, relation="supports", quote=quote, line_start=1, line_end=1,
                             locator="first line", covers=["甲", "乙"] if grouped else ["甲" if i == 1 else "乙"]))
        claim = dict(id="sites", required=True, status="supported", scope=["甲", "乙"], evidence=refs,
                     min_independent_sources=2, statement="甲乙站各经两次独立核对。")
        data = dict(kind="claims", claims=[claim], sources=sources)
        key = f"receipt-{same}-{grouped}.json"
        report = self.call("evidence", "capture", "--root", str(self.root), "--output", key, data=data)
        self.call("evidence", "check", "--root", str(self.root), "--receipt", key, ok=grouped and not same)
        return report

    def test_capture_and_recheck_only_accept_independent_coverage_for_each_object(self):
        for same, grouped, expected in [(True, True, 1), (False, False, 1), (False, True, 2)]:
            with self.subTest(same=same, grouped=grouped):
                report = self.capture(same, grouped)
                self.assertEqual(report["independent_sources"]["sites"], expected)
                self.assertEqual(report["boundaries"]["sites"]["by_scope"], {"甲": expected, "乙": expected})
                self.assertEqual(report["passed"], expected == 2)
