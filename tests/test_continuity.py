"""End-to-end tests with an isolated library and independent stdio processes."""
import json
import subprocess
import sys
import unittest

import test_yunshu_mcp as mcp


class ContinuityTests(unittest.TestCase):
    setUp = mcp.StdioTests.setUp
    write = mcp.StdioTests.write
    start_client = mcp.StdioTests.start_client
    initialize = mcp.StdioTests.initialize
    call = mcp.StdioTests.call
    inventory = mcp.StdioTests.inventory

    def connect(self):
        self.client = self.start_client()
        self.initialize(self.client)

    def start(self, task="book", project="books", **extra):
        self.connect()
        self.scope = dict(root=str(self.root), project=project, task=task)
        self.first = dict(parent="new", phase="frame", goal="给网站交付目录增加图书索引",
                          acceptance=["索引能打开", "保留旧编号"], summary="原件已读",
                          authorization="只改本目录", domains=["web"], next_action="读回目录", **extra)
        self.head = self.call(self.client, "step", {**self.scope, **self.first})
        return self.head

    def step(self, error=None, **extra):
        args = {**self.scope, "phase": "execute", "parent": self.head["snapshot"],
                "summary": "已核对", "next_action": "读回索引", **extra}
        result = self.call(self.client, "step", args, error=error)
        if result:
            self.head = result
        return result

    def resume(self, **extra):
        return self.call(self.client, "boot", {**self.scope, "mode": "recover", "query": "继续", **extra})

    def finish(self, error=None, **extra):
        name = self.scope["task"]
        path = name + ".txt"
        receipt = name + "-proof.txt"
        self.write(self.root / path, f"编号 001 {name}")
        self.assertTrue((self.root / path).read_text(encoding="utf-8").startswith("编号 001"))
        self.write(self.root / receipt, "读回编号 001 " + name)
        self.close_args = {**self.scope, "parent": self.head["snapshot"], "summary": "已打开",
                           "next_action": "交付", "artifacts": [path], "learning": "核对编号",
                           "acceptance_met": self.first["acceptance"],
                           "verification": [dict(artifact=receipt, method="读回", result="pass")], **extra}
        return self.call(self.client, "close", self.close_args, error=error)

    def test_resume_after_change_of_direction_and_process(self):
        first = self.start(remember=["保留排序"], planned_new_paths=["book.txt"])
        repeated = self.call(self.client, "step", {**self.scope, **self.first})
        self.assertTrue(repeated["replayed"])
        self.assertEqual(first["snapshot"], repeated["snapshot"])
        self.call(self.client, "step", {**self.scope, **self.first, "summary": "另一项"}, error="already exists")
        self.step(decisions=["本次交付用英文文件名"], remember=["给出查找示例", "保留排序"])
        self.step(resolve=["保留排序"], decisions=["客户改为双语文件名"])
        self.step(resolve=["找错原文"], error="commitment")
        self.step()
        self.connect()
        before = self.inventory()
        restored = self.resume()
        self.assertFalse(restored["rules"]["detail_required"])
        task = restored["task"]
        self.assertEqual(task["goal"], self.first["goal"])
        self.assertEqual(task["authorization"], "只改本目录")
        self.assertEqual(task["summary"], "已核对")
        self.assertEqual(task["decisions"], ["客户改为双语文件名"])
        self.assertEqual(task["commitments"], ["给出查找示例"])
        self.assertEqual(task["remaining"], self.first["acceptance"])
        self.assertEqual(task["snapshot"], self.head["snapshot"])
        self.assertEqual(self.inventory(), before)
        self.finish(error="给出查找示例")
        self.assertEqual(self.head["snapshot"], self.resume()["task"]["snapshot"])
        finished = self.finish(resolve=["给出查找示例"], resumed_from=task["resume_digest"])
        self.assertEqual(finished["commitments"], [])
        self.assertEqual(self.resume()["task"]["remaining"], [])

    def test_progress_keeps_verified_work_only_for_same_files(self):
        self.start()
        self.write(self.root / "a.txt", "01")
        self.write(self.root / "read.txt", "read 01")
        self.step(artifacts=["a.txt"], verification=[dict(artifact="read.txt", method="打开", result="pass")],
                  acceptance_met=["索引能打开"])
        self.step(remember=["核对导出"])
        task = self.resume()["task"]
        self.assertEqual(task["remaining"], ["保留旧编号"])
        self.assertEqual(task["verification"][0]["path"], "read.txt")
        self.write(self.root / "a.txt", "02")
        self.assertTrue(self.resume()["rules"]["detail_required"])
        self.step()
        task = self.resume()["task"]
        self.assertEqual(task["verification"], [])
        self.assertEqual(task["remaining"], self.first["acceptance"])

    def test_too_large_preserves_exceptions_and_change_in_full(self):
        self.start()
        note = "不可覆盖已确认版本" * 900
        self.step(remember=[note], decisions=["不发到外部"])
        self.assertTrue(self.resume()["rules"]["detail_required"])
        full = self.resume(detail=True)
        self.assertEqual(full["task"]["commitments"], [note])
        self.assertEqual(full["task"]["decisions"], ["不发到外部"])

    def test_preference_grouping_notice_and_question_once(self):
        self.start()
        original = (self.library / "library.json").read_bytes()
        def observe(example, change="只留当前动作", group="density"):
            return dict(action="observe", group=group, change=change, example=example, triggers=["网站"])
        def action(kind, group="density"):
            return dict(group=group, action=kind)
        self.step(feedback=[observe("首页收起筛选")])
        self.step(feedback=[observe("首页收起筛选")])
        self.assertNotIn("preference_review", self.resume()["support"])
        self.step(feedback=[action("trial")], error="feedback")
        self.step(feedback=[observe("详情页收起统计")])
        self.assertEqual(self.resume()["support"]["preference_review"]["changes"][0]["status"], "try")
        self.step(feedback=[action("trial")])
        self.assertIn("只留当前动作", self.head["trial_notice"])
        self.assertNotIn("review", self.resume()["support"]["preference_review"])
        self.step(feedback=[action("propose"), observe("首页去掉长句", "文案简短", "voice"),
                            observe("详情页去掉长句", "文案简短", "voice"), action("trial", "voice"),
                            action("propose", "voice")])
        self.connect()
        review = self.resume()["support"]["preference_review"]["review"]
        self.assertEqual(review["limit"], 1)
        self.assertEqual(set(review["groups"]), {"density", "voice"})
        self.assertIn(review["representative"], {"详情页收起统计", "详情页去掉长句"})
        self.step(feedback=[action("asked", group) for group in review["groups"]])
        self.step(feedback=[observe("再收起侧栏")])
        self.assertNotIn("review", self.resume()["support"]["preference_review"])
        self.step(feedback=[dict(action("confirmed"), card="a"*24)], error="original user quote")
        self.assertIn("文案简短", self.head["trial_notice"])
        self.assertIn("只留当前动作", self.head["trial_notice"])
        self.step(feedback=[action("withdraw", "voice")])
        notice = self.finish()["trial_notice"]
        self.assertIn("当前项目", notice)
        self.assertNotIn("文案简短", notice)
        self.start("other", "other")
        self.assertNotIn("preference_review", self.resume()["support"])
        self.start("next")
        self.assertNotIn("review", self.resume()["support"]["preference_review"])
        self.step(feedback=[observe("对照页展开细节", "方便同时对比")])
        self.assertNotIn("preference_review", self.resume()["support"])
        self.assertEqual(original, (self.library / "library.json").read_bytes())

    def test_other_task_withdraws_trial(self):
        self.check_other_task_change(dict(action="withdraw", group="number"))

    def test_other_task_reverses_trial(self):
        self.check_other_task_change(dict(action="observe", group="number", change="新样式",
                                          triggers=["网站"], example="三号入口"))

    def check_other_task_change(self, change):
        self.start()
        events = []
        for key, label in (("number", "编号在前"), ("color", "红色只用于异常")):
            events.extend(dict(action="observe", group=key, change=label, triggers=["网站"], example=example)
                          for example in ("一号入口", "二号入口"))
            events.append(dict(action="trial", group=key))
        self.step(feedback=events)
        scope, head = self.scope, self.head
        self.start("editor")
        self.step(feedback=[change])
        self.scope, self.head = scope, head
        for response in [self.resume()["task"], self.step(), self.finish()]:
            self.assertIn("红色只用于异常", response["trial_notice"])
            self.assertNotIn("编号在前", response["trial_notice"])

    def test_new_mcp_learning_and_locked_library_replay(self):
        self.start()
        operation = dict(action="discover", key="book-number", triggers=["图书索引"],
                         instruction="按原始编号比对索引。", exceptions=["无编号时用标题核对。"],
                         artifact="book-proof.txt")
        self.finish(error="passing verification", operation={**operation, "artifact": "book.txt"})
        self.write(self.library / ".yunshu.lock", "occupied")
        pending = self.finish(operation=operation)
        self.assertEqual(pending["operation_learning"]["status"], "pending")
        (self.library / ".yunshu.lock").unlink()
        self.connect()
        recovered = self.call(self.client, "close", self.close_args)
        self.assertEqual(pending["snapshot"], recovered["snapshot"])
        card = recovered["operation_learning"]["card"]
        self.assertEqual(recovered["operation_learning"]["status"], "candidate")
        self.start("second")
        support = self.resume()["support"]
        self.assertEqual(support["trial"][0]["id"], card)
        self.assertEqual(support["experience"], [])
        result = self.finish(operation=dict(action="reuse", card=card, artifact="second-proof.txt"))
        learning = result["operation_learning"]
        self.assertEqual(learning["status"], "active")
        self.assertEqual(learning, {"status": "active", "card": card})
        saved = self.root / result["project_skill"]["path"]
        self.assertEqual(saved.name, "SKILL.md")
        self.assertIn("无编号时用标题核对", saved.read_text(encoding="utf-8"))
        self.assertNotIn(str(self.root), saved.read_text(encoding="utf-8"))
        self.assertEqual(self.resume()["support"]["experience"][0]["skill"], result["project_skill"])
        repeat = self.call(self.client, "close", self.close_args)
        self.assertEqual(repeat["operation_learning"], learning)
        self.assertEqual(len(json.loads((self.library / "library.json").read_text())["cards"][card]["evidence"]), 2)
        self.write(saved, "本地修订")
        repeat = self.call(self.client, "close", self.close_args)
        self.assertIn("skill_pending", repeat)
        self.assertEqual(saved.read_text(encoding="utf-8"), "本地修订")
        self.assertNotIn("skill", self.resume()["support"]["experience"][0])
        reason = self.tmp / "reason.json"
        self.write(reason, '{"reason":"Changed input"}')
        subprocess.run([sys.executable, "-B", "-X", "utf8", str(mcp.SCRIPTS / "yunshu.py"), "learn", "deprecate",
                        "--card", card, "--input", str(reason), "--library", str(self.library)],
                       check=True, capture_output=True, timeout=15)
        self.assertEqual(self.resume()["support"]["experience"], [])


if __name__ == "__main__":
    unittest.main()
