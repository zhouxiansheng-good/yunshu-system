"""Real files and CLI receipts: stale, missing, contradictory or incomplete evidence cannot pass."""
import copy
import json
import os
from pathlib import Path
import struct
import unittest
import zlib

import test_runtime


def png(width=2, height=2):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress((b"\x00" + b"\x20\x80\xc0" * width) * height)) + chunk(b"IEND", b""))


class EvidenceTests(unittest.TestCase):
    # Reuse fixture helpers, not the parent's test suite.
    tearDown = test_runtime.RuntimeTests.tearDown
    call = test_runtime.RuntimeTests.call
    task = test_runtime.RuntimeTests.task
    init = test_runtime.RuntimeTests.init

    def setUp(self):
        test_runtime.RuntimeTests.setUp(self)
        self.serial = 0

    def file(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
        return path

    def capture(self, data, action="capture", ok=True):
        self.serial += 1
        output = f"evidence/receipt-{self.serial}.json"
        return self.call("evidence", action, "--root", str(self.root), "--output", output, data=data, ok=ok)

    def check(self, receipt, ok=True):
        return self.call("evidence", "check", "--root", str(self.root), "--receipt", receipt, ok=ok)

    def reference(self, source=None, quote="Limit is 10.", line=1):
        value = {"quote": quote, "line_start": line, "line_end": line, "locator": f"section 1, line {line}"}
        if source:
            value.update(source=source, relation="supports")
        return value

    def claims(self):
        self.file("official.txt", "Limit is 10.\nApplicable to version 2.\n")
        return {"kind": "claims", "sources": [{"id": "official", "artifact": "official.txt", "origin": "https://example.org/spec",
                "date": "2026-09-17", "type": "primary", "independence": "publisher-A"}],
                "claims": [{"id": "limit", "statement": "Version 2 permits 10.", "required": True,
                            "status": "supported", "evidence": [self.reference("official")]}]}

    def visual(self):
        self.file("app.html", "<h1>Accepted page</h1>")
        baseline = self.capture({"kind": "visual-baseline", "artifacts": ["app.html"],
                                 "views": ["desktop", "mobile"]}, action="begin")
        receipt = json.loads((self.root / baseline["receipt"]).read_text(encoding="utf-8"))
        for name in ("desktop", "mobile"):
            image = self.file(f"shots/{name}.png", png())
            log = self.file(f"shots/{name}.txt", f"Rendered {name} from local app.html")
            # Some temporary filesystems have coarser timestamps; fixtures set
            # an explicit post-baseline time. Real captures must actually render.
            for path in (image, log):
                os.utime(path, ns=(receipt["created_ns"] + 1000000, receipt["created_ns"] + 1000000))
        return {"kind": "visual", "baseline": baseline["receipt"], "views": [
            {"view": name, "image": f"shots/{name}.png", "render_log": f"shots/{name}.txt", "target": f"app.html, {name}",
             "render_result": "pass", "reviewer": "independent-reviewer", "assessment": "Checked required heading and readable layout.",
             "verdict": "pass", "issues": []} for name in ("desktop", "mobile")]}

    def reading(self):
        self.file("document.txt", "Limit is 10.\nException: legacy projects use 20.\n")
        for reader in ("primary", "independent"):
            self.file(f"{reader}.txt", f"{reader}: The base limit is 10; legacy is 20.")
        return {"kind": "reading", "document": "document.txt", "questions": [
            {"id": "limits", "question": "What limit and exceptions apply?", "required": True}],
            "reads": [{"reader": name, "report": f"{name}.txt", "coverage": "lines 1-2; no unread portion", "answers": [
                {"question": "limits", "status": "found", "answer": "The base limit is 10; legacy is 20.",
                 "evidence": [self.reference(), self.reference(quote="Exception: legacy projects use 20.", line=2)]}]
                } for name in ("primary", "independent")],
            "comparisons": [{"question": "limits", "classification": "match", "confirmed": True,
                             "resolution": "Both limits confirmed in the original.", "evidence": [self.reference(),
                              self.reference(quote="Exception: legacy projects use 20.", line=2)]}]}

    def test_claims_real_quotes_and_changed_source(self):
        record = self.capture(self.claims())
        self.check(record["receipt"])
        self.file("official.txt", "Limit changed to 8.")
        self.assertIn("drift", self.check(record["receipt"], ok=False)["error"])

    def test_claims_wrong_line_cannot_support_real_quote(self):
        data = self.claims()
        data["claims"][0]["evidence"][0]["line_start"] = 2
        data["claims"][0]["evidence"][0]["line_end"] = 2
        self.assertIn("absent", self.capture(data, ok=False)["error"])

    def test_conflict_kept_and_requires_resolution_or_explicit_uncertainty(self):
        data = self.claims()
        self.file("older.txt", "Limit is 5.")
        data["sources"].append({**data["sources"][0], "id": "older", "artifact": "older.txt"})
        claim = data["claims"][0]
        claim["evidence"].append({**self.reference("older", "Limit is 5."), "relation": "contradicts"})
        receipt = self.capture(data)
        self.assertFalse(receipt["passed"])
        self.check(receipt["receipt"], ok=False)
        claim["resolution"] = {"reason": "Primary spec version 2 supersedes version 1 for this task.", "sources": ["official", "older"]}
        self.check(self.capture(data)["receipt"])
        claim["status"] = "disputed"
        claim["required"] = False
        report = self.check(self.capture(data)["receipt"])
        self.assertEqual(report["unresolved"], [{"id": "limit", "status": "disputed"}])

    def test_reprints_do_not_count_as_independent_sources(self):
        data = self.claims()
        data["sources"].append({**data["sources"][0], "id": "reprint", "origin": "https://example.net/reprint"})
        data["claims"][0]["evidence"].append(self.reference("reprint"))
        data["claims"][0]["min_independent_sources"] = 2
        report = self.capture(data)
        self.assertEqual(report["independent_sources"], {"limit": 1})
        self.assertFalse(report["passed"])

    def test_unknown_required_claim_and_duplicate_statement(self):
        data = self.claims()
        data["claims"][0].update(status="unknown", evidence=[])
        self.check(self.capture(data)["receipt"], ok=False)
        data["claims"].append({**data["claims"][0], "id": "duplicate"})
        self.assertIn("Duplicate claim", self.capture(data, ok=False)["error"])

    def test_dual_read_records_and_original_confirmation(self):
        data = self.reading()
        self.check(self.capture(data)["receipt"])
        data["comparisons"][0].update(classification="conflict", confirmed=False)
        self.check(self.capture(data)["receipt"], ok=False)
        data["comparisons"] = []
        self.capture(data, ok=False)

    def test_dual_read_rejects_same_report_missing_question_or_fabricated_answer(self):
        data = self.reading()
        wrong = copy.deepcopy(data)
        wrong["reads"][1]["report"] = wrong["reads"][0]["report"]
        self.capture(wrong, ok=False)
        wrong = copy.deepcopy(data)
        wrong["reads"][1]["answers"] = []
        self.capture(wrong, ok=False)
        wrong = copy.deepcopy(data)
        wrong["reads"][1]["answers"][0]["answer"] = "Unsupported new conclusion"
        self.assertIn("original report", self.capture(wrong, ok=False)["error"])

    def test_dual_read_document_and_report_drift(self):
        data = self.reading()
        record = self.capture(data)
        self.file("independent.txt", "Edited after acceptance")
        self.assertIn("drift", self.check(record["receipt"], ok=False)["error"])

    def test_visual_missing_fake_old_image_and_missing_view(self):
        data = self.visual()
        wrong = copy.deepcopy(data)
        wrong["views"][0]["image"] = "missing.png"
        self.capture(wrong, ok=False)
        self.file("shots/desktop.png", b"not an image")
        self.capture(data, ok=False)
        self.file("shots/desktop.png", png())
        os.utime(self.root / "shots/desktop.png", (1, 1))
        self.assertIn("predates", self.capture(data, ok=False)["error"])
        wrong = copy.deepcopy(data)
        wrong["views"].pop()
        self.assertIn("declared views", self.capture(wrong, ok=False)["error"])

    def test_visual_failed_render_unverified_or_open_issues_block(self):
        data = self.visual()
        self.check(self.capture(data)["receipt"])
        for field, value in (("render_result", "fail"), ("verdict", "unverified"), ("issues", ["Heading clipped"])):
            wrong = copy.deepcopy(data)
            wrong["views"][0][field] = value
            self.check(self.capture(wrong)["receipt"], ok=False)

    def test_visual_code_or_image_changes_invalidate_receipt(self):
        data = self.visual()
        receipt = self.capture(data)
        self.file("shots/mobile.png", png(3, 3))
        self.check(receipt["receipt"], ok=False)
        self.file("app.html", "<h1>Changed layout</h1>")
        self.assertIn("drift", self.capture(data, ok=False)["error"])

    def test_visual_truncated_png_and_wrong_crc_rejected(self):
        data = self.visual()
        for image in (png()[:-12], png()[:-1] + b"X"):
            self.file("shots/desktop.png", image)
            self.capture(data, ok=False)

    def test_visual_baseline_cannot_drop_a_declared_input_binding(self):
        data = self.visual()
        baseline = self.root / data["baseline"]
        stored = json.loads(baseline.read_text(encoding="utf-8"))
        self.file("style.css", "body { color: navy; }")
        stored["data"]["artifacts"].append("style.css")
        # Recomputing an unsigned checksum must not bypass declared-input checks.
        stored["seal"] = test_runtime.yunshu.evidence_module().signature({k: v for k, v in stored.items() if k != "seal"})
        baseline.write_text(json.dumps(stored), encoding="utf-8")
        self.assertIn("bindings", self.capture(data, ok=False)["error"])

    def test_existing_snapshot_without_evidence_requirements_still_recovers(self):
        start = self.init()
        path = self.root / ".yunshu" / "tasks" / "t1" / f"000000-{start['snapshot']}.json"
        body = json.loads(path.read_text(encoding="utf-8"))
        del body["evidence_required"]
        del body["snapshot"]
        body["snapshot"] = test_runtime.yunshu.digest(body)
        path.unlink()
        (path.parent / f"000000-{body['snapshot']}.json").write_text(json.dumps(body), encoding="utf-8")
        recovered = self.task("recover", "t1")["state"]
        self.assertNotIn("evidence_required", recovered)
        next_state = self.task("checkpoint", "t1", {"parent":recovered["snapshot"], "phase":"execute",
                                                     "summary":"Continue old task", "next_action":"Build"})
        self.assertEqual(next_state["evidence_required"], [])

    def test_tampering_traversal_and_receipt_overwrite_rejected(self):
        data = self.claims()
        receipt = self.capture(data)
        file = self.root / receipt["receipt"]
        stored = json.loads(file.read_text(encoding="utf-8"))
        stored["data"]["claims"][0]["statement"] = "Tampered"
        file.write_text(json.dumps(stored), encoding="utf-8")
        self.assertIn("Corrupt", self.check(receipt["receipt"], ok=False)["error"])
        self.call("evidence", "capture", "--root", str(self.root), "--output", receipt["receipt"], data=data, ok=False)
        data["sources"][0]["artifact"] = "../outside.txt"
        self.capture(data, ok=False)

    def test_done_requires_typed_receipt_and_recovery_checks_bound_inputs(self):
        start = self.task("init", "guarded", {"goal": "Verify limit", "acceptance": ["Works"], "project": "p1",
                                             "evidence_required": ["claims"]})
        self.file("delivery.txt", "Use version 2 limit")
        self.file("bare-pass.txt", "pass")
        request = {"parent": start["snapshot"], "phase": "done", "summary": "Verified", "next_action": "Deliver",
                   "artifacts": ["delivery.txt"], "acceptance_met": ["Works"], "learning": "none: fixture",
                   "verification": [{"artifact": "bare-pass.txt", "result": "pass", "method": "claimed pass"}]}
        self.assertIn("typed evidence", self.task("checkpoint", "guarded", request, ok=False)["error"])
        self.task("checkpoint", "guarded", {**request, "evidence_required": []}, ok=False)
        receipt = self.capture(self.claims())
        request["verification"] = [{"artifact": receipt["receipt"], "evidence_kind": "claims", "result": "pass", "method": "source check"}]
        self.task("checkpoint", "guarded", request)
        self.task("recover", "guarded")
        self.file("official.txt", "Limit changed")
        self.assertIn("drift", self.task("recover", "guarded", ok=False)["error"])

    def test_visual_receipt_must_relate_to_declared_task_artifacts(self):
        start = self.init()
        receipt = self.capture(self.visual())
        self.file("unrelated.txt", "Different deliverable")
        self.task("checkpoint", "t1", {"parent": start["snapshot"], "phase": "verify", "summary": "Inspect",
                  "next_action": "Deliver", "artifacts": ["unrelated.txt"], "verification": [
                      {"artifact": receipt["receipt"], "evidence_kind": "visual", "result": "pass", "method": "viewed"}]}, ok=False)

    def volume(self, *, raw="32.00", with_note=False):
        data = self.claims()
        lines = ["| 系列 | A | B |", "| 型号 | 小 | 大 | 小 | 大 |",
                 "| 标称量 L | 20 | 40 | 20 | 40 |",
                 f"| 可用量 L | 0 | 32.00 | 10 | {raw} |", "〔1〕有附件时需另扣占用体积。"]
        self.file("official.txt", "\n".join(lines))
        data["tables"] = [dict(id="capacity", source="official",
                               headers=[dict(line=1, spans=[2, 2]), dict(line=2)],
                               rows=[3, 4], complete=True)]
        ref = self.reference("official", lines[3], 4)
        claim = data["claims"][0]
        claim.update(statement="可用量的原始读数为 32.00 L。", evidence=[ref],
                     lookup=dict(table="capacity", where={"系列":"B", "型号":"大"},
                                 measure="可用量", unit="L", value="32.00", column=4))
        if with_note:
            claim["evidence"].append(dict(self.reference("official", lines[4], 5),
                                          context="〔1〕", applies=True, reason="本件装有附件"))
        return data

    def assess(self, data, state, *, passing=False):
        report = self.capture(data)
        self.assertEqual(report["passed"], passing, report)
        item = report["lookups"]["limit"]
        self.assertEqual(item["state"], state, item)
        self.check(report["receipt"], ok=passing)
        return item

    def test_coordinate_binds_object_unit_conditions_and_even_equal_values(self):
        data = self.volume()
        self.assertEqual(self.assess(data, "verified", passing=True)["column"], 4)
        for changes, state in [
            (dict(column=2), "column_mismatch"), (dict(value="40"), "value_mismatch"),
            (dict(value="32"), "value_mismatch"), (dict(unit="mL"), "measure_unverified"),
            (dict(measure="剩余量"), "measure_unverified"), (dict(where={"系列": "A"}), "missing_condition"),
            (dict(where={"系列": "B", "型号": "中"}), "not_listed")]:
            item = copy.deepcopy(data)
            item["claims"][0]["lookup"].update(changes)
            self.assess(item, state)
        item["tables"][0]["complete"] = False
        self.assess(item, "not_extracted")
        data["claims"][0]["evidence"] = [self.reference("official", "| 标称量 L | 20 | 40 | 20 | 40 |", 3)]
        self.assess(data, "row_unverified")

    def test_human_reading_uses_source_and_blocks_a_different_asserted_number(self):
        data = self.volume()
        hit = self.assess(data, "verified", passing=True)
        self.assertIn("可用量原表读数为 32.00 L", hit["reading"])
        self.assertIn("第 4 个数据列", hit["reading"])
        for wrong in ("40 L", "132.00 L", "-32.00 L", "32.00 Lbs"):
            data["claims"][0]["statement"] = f"可用量是 {wrong}。"
            reply = self.capture(data)
            self.assertFalse(reply["passed"])
            self.assertIn("32.00 L", reply["lookups"]["limit"]["reading"])
            self.check(reply["receipt"], ok=False)

    def test_merged_cells_and_unknowns_do_not_authorize_substitution(self):
        data = self.volume()
        data["tables"][0]["headers"][0]["spans"] = [1, 3]
        self.assess(data, "ambiguous")
        data["tables"][0]["headers"][0]["spans"] = [3, 2]
        self.assess(data, "layout_conflict")
        for raw in ("", "—", "(0)", "≤2.5", "4–6"):
            data = self.volume(raw=raw)
            data["claims"][0]["lookup"]["value"] = "0"
            self.assertEqual(self.assess(data, "symbol" if raw else "blank")["raw"], raw)
        for raw in ("0", "-0.01", "+1.5"):
            data = self.volume(raw=raw)
            data["claims"][0]["lookup"]["value"] = raw
            data["claims"][0]["statement"] = f"可用量原始读数为 {raw} L。"
            self.assertEqual(self.assess(data, "verified", passing=True)["value"], raw)

    def test_marker_alone_is_not_a_note_and_missing_context_keeps_the_cell(self):
        data = self.volume(raw="32.00〔1〕", with_note=True)
        self.assess(data, "verified", passing=True)
        ref = data["claims"][0]["evidence"][1]
        ref["applies"] = False
        self.assertFalse(self.assess(data, "verified", passing=True)["context"]["〔1〕"]["applies"])
        ref.update(quote="〔1〕", line_start=4, line_end=4)
        self.assertEqual(self.assess(data, "missing_note")["raw"], "32.00〔1〕")
        ref.update(line_start=5, line_end=5)
        self.assess(data, "missing_note")
        data = self.volume()
        data["tables"][0]["requires"] = ["对象"]
        self.assertEqual(self.assess(data, "missing_context")["raw"], "32.00")
        duplicate = copy.deepcopy(data)
        quotes = duplicate["claims"][0]["evidence"]
        quotes.append(dict(quotes[0], context="对象", applies=True, reason="误将数据本身作说明"))
        self.assess(duplicate, "missing_context")
        data["claims"][0]["evidence"].append(dict(self.reference("official", "〔1〕有附件时需另扣占用体积。", 5),
                                                  context="对象", applies=False, reason="项目判定不适用"))
        self.assess(data, "inapplicable")

    def test_optional_unknown_and_legacy_receipts(self):
        old = self.capture(self.claims())
        self.assertNotIn("lookups", old)
        self.check(old["receipt"])
        data = self.volume(raw="—")
        data["claims"][0].update(required=False, status="unknown")
        report = self.capture(data)
        self.assertEqual(report["unresolved"], [dict(id="limit",status="unknown")])
        self.assertEqual(report["lookups"]["limit"]["state"], "symbol")
        self.check(report["receipt"])
        del data["claims"][0]["lookup"]
        self.capture(data, ok=False)

    def test_original_and_actual_consumer_are_both_bound(self):
        import hashlib
        data = self.volume()
        data["sources"][0]["original"] = "original.bin"
        src = self.file("original.bin", b"version one")
        sha = hashlib.sha256(src.read_bytes()).hexdigest()
        data["tables"][0]["source_sha256"] = sha
        record = dict(data["claims"][0]["lookup"], source_sha256=sha)
        data["claims"][0]["lookup"]["readback"] = "used.json"
        for changed in [{"value":"40"}, {"measure":"标称量"}, {"column":2}, {"unit":"mL"},
                        {"where":{"型号":"大"}}, {"source_sha256":"other"}, {"context":{"extra":True}}]:
            self.file("used.json", json.dumps({**record, **changed}))
            self.assess(data, "readback_mismatch")
        used = self.file("used.json", json.dumps(record))
        report = self.capture(data)
        self.assertTrue(report["passed"])
        self.check(report["receipt"])
        used.write_text("{}", encoding="utf-8")
        self.assertIn("drift", self.check(report["receipt"], ok=False)["error"])
        used.write_text(json.dumps(record), encoding="utf-8")
        src.write_bytes(b"version two")
        self.assertIn("drift", self.check(report["receipt"], ok=False)["error"])
        self.assess(data, "source_changed")

    def test_receipt_cannot_use_a_secondary_table_with_an_unrelated_primary_quote(self):
        data = self.volume()
        data["sources"][0]["type"] = "secondary"
        self.file("notes.txt", "See table 4.")
        data["sources"].append(dict(data["sources"][0], id="manual", artifact="notes.txt", type="primary"))
        data["claims"][0]["evidence"].append(self.reference("manual", "See table 4."))
        report = self.capture(data)
        self.assertFalse(report["passed"])
        self.check(report["receipt"], ok=False)

    def test_independent_header_witness_catches_consistent_transcription_errors(self):
        data = self.volume()
        witness = {"headers": [{"cells": ["系列","A","B"],"spans":[2,2]},
                               {"cells":["型号","小","大","小","大"]}],
                   "rows": [["标称量 L","20","40","20","40"], ["可用量 L","0","32.00","10","32.00"]]}
        self.file("manual.json", json.dumps(witness))
        data["tables"][0]["reference"] = "manual.json"
        good = self.capture(data)
        self.check(good["receipt"])
        data["claims"][0]["lookup"]["where"] = {"系列":"B", "型亏":"大"}
        path = self.root / "official.txt"
        original = path.read_bytes()
        path.write_bytes(original.replace("型号".encode(), "型亏".encode()))
        self.assess(data, "reference_conflict")
        path.write_bytes(original)
        data["claims"][0]["lookup"]["where"] = {"系列":"B", "型号":"大"}
        for value in ("可用量 mL", "实用量 L"):
            wrong = copy.deepcopy(witness)
            wrong["rows"][1][0] = value
            self.file("manual.json", json.dumps(wrong))
            self.assess(data, "reference_conflict")
        wrong = copy.deepcopy(witness)
        wrong["rows"][1][2] = "3 2.00"
        self.file("manual.json", json.dumps(wrong))
        self.assess(data, "reference_conflict")
        self.assertIn("drift", self.check(good["receipt"], ok=False)["error"])
        self.file("manual.json", json.dumps(witness))
        self.check(good["receipt"])
