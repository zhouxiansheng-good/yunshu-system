"""Old conclusions are matched only by recorded project artifacts and sealed evidence."""
import hashlib
import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import test_runtime

core = test_runtime.yunshu
SPEC = importlib.util.spec_from_file_location("yunshu_recheck", Path(core.__file__).with_name("recheck.py"))
recheck = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(recheck)


class ImpactTests(unittest.TestCase):
    setUp = test_runtime.RuntimeTests.setUp
    tearDown = test_runtime.RuntimeTests.tearDown
    call = test_runtime.RuntimeTests.call
    init = test_runtime.RuntimeTests.init
    task = test_runtime.RuntimeTests.task
    success = test_runtime.RuntimeTests.success

    def put(self, name, value="approved"):
        path = self.root / name
        path.write_text(value if isinstance(value, str) else json.dumps(value), encoding="utf-8")
        return path

    def finish(self, name, sources, claims, project="p1", **other):
        start = self.init(name, project)
        record = name + "-proof.json"
        self.put(name+".txt")
        data = dict(kind="claims", sources=sources, claims=claims, **other)
        capture = self.call("evidence", "capture", "--root", str(self.root), "--output", record, data=data)
        self.assertTrue(capture["passed"], capture)
        return self.task("checkpoint", name, dict(parent=start["snapshot"], phase="done", summary=name,
            next_action="none", acceptance_met=["Works"], learning="test", artifacts=[name+".txt"],
            verification=[dict(artifact=record, evidence_kind="claims", method="verify", result="pass")]))

    @staticmethod
    def source(path, sid="doc", **kwargs):
        return dict(id=sid, artifact=path, origin="fixture-"+sid, date="unknown",
                    independence=sid, type="primary", **kwargs)

    @staticmethod
    def claim(cid="main", sid="doc", **kwargs):
        return dict(id=cid, required=True, statement="approved "+cid, status="supported",
                    evidence=[dict(source=sid, relation="supports", quote="approved",
                                   line_start=1, line_end=1, locator="p.1")], **kwargs)

    def product(self, name, path, project="p1", **kwargs):
        return self.finish(name, [self.source(path)], [self.claim(**kwargs)], project)

    def review(self, *heads, **kwargs):
        def image():
            return {p.relative_to(self.root): (p.stat().st_mtime_ns, p.read_bytes())
                    for p in self.root.rglob("*") if p.is_file()}
        before = image()
        report = recheck.review(core, self.root, "p1", heads, **kwargs)
        self.assertEqual(image(), before)
        return report

    def test_drift_recovery_shared_sources_and_project_boundary(self):
        source = self.put("shared.txt")
        self.put("copy.txt")
        a = self.product("alpha", "shared.txt")
        b = self.product("beta", "shared.txt")
        u = self.product("unrelated", "copy.txt")
        foreign = self.product("foreign", "shared.txt", "p2")
        heads = (a,b,u,foreign)
        self.assertEqual(self.review(*heads)["affected_count"], 0)
        targets = self.review(*heads, paths=["shared.txt"])
        self.assertEqual([x["task"] for x in targets["affected"]], ["alpha","beta"])
        source.write_text("changed", encoding="utf-8")
        with patch.object(core, "artifact", wraps=core.artifact) as cache:
            hits = self.review(*heads, detail=True)
            self.assertEqual(sum(c.args[1]=="shared.txt" for c in cache.call_args_list), 1)
            self.assertFalse(any("foreign" in c.args[1] for c in cache.call_args_list))
        self.assertEqual(hits["tasks_checked"], 3)
        self.assertEqual(hits["uncovered_count"], 0)
        self.assertEqual([x["task"] for x in hits["affected"]], ["alpha","beta"])
        for row in hits["affected"]:
            self.assertEqual(row["claims"], ["main"])
            self.assertEqual(row["paths"], ["shared.txt"])
        self.put("shared.txt")
        self.assertEqual(self.review(*heads)["affected_count"], 0)
        with self.assertRaises(core.YunshuError):
            self.review(*heads, task="foreign")

    def test_transitive_consumers_are_version_specific(self):
        original = self.put("rule.txt")
        a = self.product("source", "rule.txt")
        b = self.product("consumer", "source.txt")
        c = self.product("final", "consumer.txt")
        self.put("source.txt","approved newer version")
        d = self.product("other", "source.txt")
        chains = self.review(a,b,c,d,paths=["rule.txt"],detail=True)
        self.assertEqual(chains["affected_count"], 3)
        self.assertEqual([row["task"] for row in chains["affected"]], ["source","consumer","final"])
        self.assertEqual(chains["affected"][2]["matches"][0]["via"],"consumer")
        self.put("source.txt")
        original.unlink()
        changed = self.review(a,b,c,d,task="source",detail=True)
        self.assertEqual(changed["affected_count"],3)
        self.assertEqual(changed["affected"][0]["paths"], ["rule.txt"])
        self.assertGreater(changed["uncovered_count"],0)
        self.put("rule.txt")
        self.assertEqual(self.review(a,b,c,d,task="source")["affected_count"],3)

    def test_both_kinds_of_source_and_which_claim(self):
        for p in ["s.txt", "counter.txt", "second.txt", "base.pdf"]:
            self.put(p)
        sources=[self.source("s.txt",original="base.pdf"),self.source("counter.txt","c"),
                 self.source("second.txt","b")]
        claim=self.claim(resolution=dict(reason="different editions",sources=["doc","c"]))
        claim["evidence"].append(dict(claim["evidence"][0], source="c",relation="contradicts"))
        state=self.finish("findings",sources,[claim,self.claim("second","b")])
        for name, cid in [("base.pdf","main"), ("s.txt","main"), ("counter.txt","main"), ("second.txt","second")]:
            with self.subTest(name=name):
                match, = self.review(state, paths=[name])["affected"]
                self.assertEqual(match["claims"],[cid])

    def test_untrusted_or_plain_receipts_and_paths(self):
        self.put("source.txt")
        h = self.product("first","source.txt")
        generic = self.success("plain")
        for path in ("../escape", "/etc/file", "C:/outside", ".yunshu/tasks/first", ".YUNSHU/private"):
            with self.subTest(path=path), self.assertRaises(core.YunshuError):
                self.review(h, paths=[path])
        self.put("first-proof.json", {"schema":1, "files":[{"path":"other.txt"}]})
        result = self.review(h,generic,paths=["other.txt"])
        self.assertGreaterEqual(result["uncovered_count"], 3)
        self.assertFalse(result["affected"])
        actual = self.review(h, generic)
        self.assertEqual(actual["affected"][0]["task"], "first")
        self.assertGreaterEqual(actual["uncovered_count"],2)
        self.assertTrue(self.review(generic,paths=["plain.txt"])["affected"])

    def test_lookup_reference_and_consumer_bind_to_the_claim(self):
        raw="| Type | A |\n| Size L | 5 |"
        raw_path = self.put("source.txt",raw)
        self.put("reference.json",dict(headers=[dict(cells=["Type","A"])],rows=[["Size L","5"]]))
        expected=dict(table="data",where={"Type":"A"},measure="Size",unit="L",value="5",column=1)
        self.put("used.json",dict(expected, source_sha256=hashlib.sha256(raw_path.read_bytes()).hexdigest()))
        c=self.claim(lookup=dict(expected,readback="used.json"))
        c["statement"]="Size 5 L"
        c["evidence"][0].update(quote=raw.splitlines()[1],line_start=2,line_end=2)
        h=self.finish("table",[self.source("source.txt")],[c],tables=[
            dict(id="data", source="doc", headers=[dict(line=1)],rows=[2],reference="reference.json")])
        for path in ("reference.json","used.json"):
            self.assertEqual(self.review(h,paths=[path])["affected"][0]["claims"],["main"])

    def test_method_change_and_two_independent_observations(self):
        self.put("sheet.txt")
        method = self.put("rule.py","test")
        self.put("expected.json",dict(control=dict(input=1,expected="ok"),probe=dict(input=2,expected="bad")))
        method_sha256=hashlib.sha256(method.read_bytes()).hexdigest()
        self.put("actual.json",dict(control=dict(input=1,actual="ok"),probe=dict(input=2,actual="bad"),
                                    method_sha256=method_sha256))
        self.put("previous.json",dict(control=dict(input=1,actual="ok"),probe=dict(input=2,actual="ok")))
        c = dict(against="wrong result for case two",expected="expected.json",observed="actual.json",
                 method="rule.py",previous="previous.json")
        a=self.product("one","sheet.txt",challenge=c)
        b=self.product("two","sheet.txt",challenge=c)
        for path in ("rule.py","expected.json","actual.json","previous.json"):
            report=self.review(a,b,paths=[path])
            self.assertEqual(report["affected_count"],2)
        self.put("rule.py", "changed")
        report=self.review(a,b,task="one")
        self.assertEqual(report["affected_count"],2)
        self.assertEqual(report["affected"][0]["paths"],["rule.py"])

    def test_summary_is_bounded_and_unrelated_proof_files_are_not_read(self):
        self.put("core.txt")
        states=[self.product(f"case-{n}", "core.txt") for n in range(7)]
        with patch.object(core, "artifact", wraps=core.artifact) as cache:
            compact = self.review(*states,paths=["core.txt"])
            self.assertEqual([c.args[1] for c in cache.call_args_list], ["core.txt"])
        self.assertEqual(compact["affected_count"],7)
        self.assertEqual(len(compact["affected"]),5)
        self.assertNotIn("matches",compact["affected"][0])
        full=self.review(*states,paths=["core.txt"],detail=True)
        self.assertEqual(len(full["affected"]),7)
        self.assertTrue(all(x["matches"] for x in full["affected"]))

    def test_changed_receipt_seal_or_root_is_never_an_index(self):
        self.put("s.txt")
        state=self.product("original", "s.txt")
        path=self.root/"original-proof.json"
        original=json.loads(path.read_bytes())
        for change in [dict(root=str(self.base)), dict(seal="0"*64)]:
            modified={**original, **change}
            if "root" in change:
                modified.pop("seal")
                modified["seal"]=core.evidence_module().signature(modified)
            self.put("original-proof.json", modified)
            state["verification"][0]["sha256"]=hashlib.sha256(path.read_bytes()).hexdigest()
            result=self.review(state,paths=["s.txt"])
            self.assertFalse(result["affected"])
            self.assertGreater(result["uncovered_count"],0)
