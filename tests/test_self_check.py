"""Exercise case pairs, actual file binding, correction and report scope."""
from __future__ import annotations
from hashlib import sha256
import json
import unittest
import subprocess
import sys

import test_runtime

class CountercheckTests(unittest.TestCase):
    setUp = test_runtime.RuntimeTests.setUp
    tearDown = test_runtime.RuntimeTests.tearDown
    call = test_runtime.RuntimeTests.call

    def put(self, name, value):
        p = self.root / name
        p.write_text(value if isinstance(value, str) else json.dumps(value), encoding="utf8")
        return p

    def sample(self, *, sibling=True, previous=True):
        self.put("records.txt", "Sample A")
        method = self.put("calc.py", "raise RuntimeError('a record is never executable')")
        control = dict(input={"count": 1}, expected={"count": 1})
        expected = dict(control=control, probe=dict(input={"count":0},expected={"count":0}))
        if sibling:
            expected["sibling"] = dict(input={"count":0,"other":True},expected={"count":0})
        actual = {k:dict(input=v["input"],actual=v["expected"]) for k,v in expected.items()}
        actual["method_sha256"] = sha256(method.read_bytes()).hexdigest()
        self.put("expected.json",expected)
        self.put("actual.json",actual)
        plan = dict(against="The export can lose zero.",method="calc.py",
                    expected="expected.json",observed="actual.json")
        if previous:
            self.put("before.json",{**actual,"probe":dict(input={"count":0},actual={})})
            plan["previous"]="before.json"
        claim = dict(id="one",statement="A was tested.",required=True,status="supported",challenge=plan,
                     evidence=[dict(source="s",relation="supports",quote="Sample A",line_start=1,line_end=1,locator="test")])
        return dict(kind="claims",sources=[dict(id="s",artifact="records.txt",origin="example",
                    date="unknown",independence="a",type="primary")],claims=[claim])

    def capture(self, data, passed, valid=True):
        result=self.call("evidence","capture","--root",str(self.root),"--output",f"proof-{self.counter}.json",
                         data=data,ok=valid)
        if valid:
            self.assertEqual(result["passed"],passed,result)
            self.call("evidence","check","--root",str(self.root),"--receipt",result["receipt"],ok=passed)
        return result

    def change(self,file,name,field,new):
        obj=json.loads((self.root/file).read_bytes())
        obj[name][field]=new
        self.put(file,obj)

    def test_no_control_breakage_no_repeated_test_and_file_version_guard(self):
        data=self.sample(previous=False)
        receipt=self.capture(data,True)
        self.change("actual.json","control","actual",{})
        self.call("evidence","check","--root",str(self.root),"--receipt",receipt["receipt"],ok=False)
        self.capture(data,False)
        data=self.sample(previous=False)
        for label in ["expected.json","actual.json"]:
            self.change(label,"control","input",{"count":0})
        self.capture(data,False)
        data=self.sample(previous=False)
        self.put("calc.py","changed")
        self.capture(data,False)

    def test_before_after_patterns_and_remaining_defect(self):
        single=self.capture(self.sample(),True)
        self.assertEqual(single["challenges"]["one"]["pattern"],"observed_once")
        data=self.sample()
        self.change("before.json","sibling","actual",{})
        self.change("actual.json","sibling","actual",{})
        failed=self.capture(data,False)["challenges"]["one"]
        self.assertFalse(failed["cases"]["sibling"])
        self.assertEqual(failed["pattern"],"repeated")
        self.change("actual.json","sibling","actual",{"count":0})
        self.capture(data,True)
        self.assertEqual(self.capture(self.sample(sibling=False),True)["challenges"]["one"]["pattern"],"undetermined")

    def test_dont_claim_fix_if_old_problem_not_reproduced(self):
        data=self.sample()
        self.change("before.json","probe","actual",{"count":0})
        self.capture(data,False)
        self.change("actual.json","probe","input",{"count":1})
        self.capture(data,False,False)

    def test_paths_and_types_fail_safely(self):
        data=self.sample()
        self.change("actual.json","probe","actual",{"count":False})
        self.capture(data,False)
        for bad in ("expected.json","../outside.json",".yunshu/protected.json"):
            data["claims"][0]["challenge"]["observed"]=bad
            self.capture(data,False,False)

    def test_start_routes_situations_without_writing_or_reusing_unrelated_tasks(self):
        self.library.mkdir()
        (self.library/"library.json").write_text('{"schema":1,"cards":{}}',encoding="utf8")
        def ask(text,*extra,ok=True):
            result = subprocess.run([sys.executable, "-B", "-X", "utf8", test_runtime.yunshu.__file__,
                                     "start", "--brief", "--offline", "--query", text, "--root", str(self.root),
                                     "--library", str(self.library), "--project", "example", *extra],
                                    capture_output=True, encoding="utf8",timeout=15)
            self.assertEqual(result.returncode, 0 if ok else 2, result.stderr or result.stdout)
            return json.loads(result.stdout)
        for msg in ["你好","只改排版，数据原样保留","把这个文件另存为 PDF",
                    "翻译成中文：所有站点都通过","小区门口有试点公交站，改个站名"]:
            self.assertNotIn("self_check",ask(msg))
        for question,key in [("两份报告结果一致，是独立来源吗","independence"),
                             ("只测了试点，其他设备也可以用？","coverage"),
                             ("我们只在试点做过，能推到所有门店吗？","coverage"),
                             ("之前计算错了，别的报告也受影响吗","diagnose"),
                             ("导出时零值不见了","trace"),("最终验收可以上线了吗","probe")]:
            self.assertIn(key,ask(question)["self_check"])
        self.assertIn("250.01",ask("核对上限为 250.00 时的判断")["self_check"]["probe"])
        self.assertIn("impact",ask("旧结论有哪些需要重验？"))
        self.assertNotIn("impact",ask("正常的文件导出"))
        self.assertEqual(ask("检查","--recheck","unknown.py")["impact"]["uncovered_count"],1)
        ask("检查","--recheck","../outside.txt",ok=False)
        self.assertEqual(list(self.root.iterdir()),[])
