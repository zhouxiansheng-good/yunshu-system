"""Exercise project-local corrections through the real stdio MCP interface."""
import json
import subprocess
import sys
import unittest

import test_continuity as continuity


GROUP = "request-intent"
CHANGE = "先核对是评估还是实施"
FIRST = "把询问索引价值当作同意开发"
SECOND = "把比较两种目录当作同意替换"


def observe(example=FIRST, **fields):
    return {"action": "observe", "issue": "intent", "group": GROUP, "change": CHANGE,
            "example": example, "triggers": ["值得", "网站"], "exclude": ["直接做"], **fields}


def action(name, group=GROUP, **fields):
    return dict(action=name, group=group, **fields)


class AlignmentReviewTests(unittest.TestCase):
    # Reuse the isolated library and protocol helpers without discovering other test cases.
    setUp = continuity.ContinuityTests.setUp
    write = continuity.ContinuityTests.write
    start_client = continuity.ContinuityTests.start_client
    initialize = continuity.ContinuityTests.initialize
    call = continuity.ContinuityTests.call
    inventory = continuity.ContinuityTests.inventory
    connect = continuity.ContinuityTests.connect
    start = continuity.ContinuityTests.start
    step = continuity.ContinuityTests.step
    finish = continuity.ContinuityTests.finish

    def boot(self, query="值得做吗", **fields):
        args = dict(root=str(self.root), project="books", query=query)
        return self.call(self.client, "boot", {**args, **fields})

    def audit(self, **fields):
        result = self.boot("复盘误解", review_corrections=True, detail=True, **fields)
        view = result["startup"]["alignment"]
        self.assertTrue(view["audit"])
        return view["checks"]

    def two_cases(self):
        self.start()
        self.step(feedback=[observe()])
        self.start("catalog")
        self.step(feedback=[observe(SECOND)])

    def test_one_case_requires_explicit_task_and_current_request(self):
        self.start()
        self.step(feedback=[observe()])
        self.step(remember=["看看是否值得"])
        self.connect()
        before = self.inventory()
        self.assertNotIn("alignment", self.boot()["support"])
        self.assertNotIn("alignment", self.boot("继续", task="book", mode="recover")["support"])
        self.assertNotIn("alignment", self.boot("值得，直接做", task="book")["support"])
        brief = self.boot(task="book")
        full = self.boot(task="book", detail=True)
        view = brief["support"]["alignment"]
        self.assertEqual(view, full["startup"]["alignment"])
        self.assertEqual(view["checks"], [dict(group=GROUP, issue="intent", status="task",
                                               change=CHANGE, source=dict(task="book", seq=1))])
        for response in (brief, full):
            self.assertNotIn(FIRST, json.dumps(response, ensure_ascii=False))
        self.assertNotIn("preference_review", brief["support"])
        item, = self.audit()
        self.assertEqual((item["status"], item["example"], item["tasks"], item["examples"]),
                         ("observed", FIRST, 1, 1))
        self.assertEqual(item["exclude"], ["直接做"])
        self.assertEqual(item["source"], view["checks"][0]["source"])
        self.assertEqual(self.inventory(), before)
        self.start("other")
        self.assertNotIn("alignment", self.boot(task="other")["support"])

    def test_different_examples_on_one_task_do_not_promote(self):
        self.start()
        self.step(feedback=[observe()])
        self.step(feedback=[observe(SECOND)])
        self.step(feedback=[action("trial")], error="feedback")
        item, = self.audit()
        self.assertEqual((item["tasks"], item["examples"], item["status"]), (1, 2, "observed"))
        self.assertNotIn("alignment", self.boot()["support"])

    def test_cli_and_mcp_review_the_same_four_kinds_of_corrections(self):
        self.start()
        kinds = ["intent", "subject", "example", "criterion"]
        self.step(feedback=[observe(issue=kind, group=kind) for kind in kinds])
        before = self.inventory()
        cli = continuity.mcp.StdioTests.cli(self, "start", "--brief", "--review-corrections",
                                           "--library", str(self.library), "--project", "books",
                                           "--query", "复盘误解")
        checks = cli["support"]["alignment"]["checks"]
        self.assertCountEqual([item["issue"] for item in checks], kinds)
        self.assertEqual(checks, self.audit())
        self.assertEqual(self.inventory(), before)

    def test_repeated_example_across_tasks_keeps_each_local_source(self):
        self.start()
        self.step(feedback=[observe()])
        self.start("catalog")
        self.step(feedback=[observe(triggers=["参考"])])
        self.step(feedback=[action("trial")], error="feedback")
        self.assertNotIn("alignment", self.boot()["support"])
        self.assertNotIn("alignment", self.boot(task="catalog")["support"])
        for task, query in (("book", "值得"), ("catalog", "参考")):
            item, = self.boot(query, task=task)["support"]["alignment"]["checks"]
            self.assertEqual((item["status"], item["source"]), ("task", dict(task=task, seq=1)))
        item, = self.audit()
        self.assertEqual((item["tasks"], item["examples"]), (2, 1))

    def test_two_cases_allow_project_trial_and_replace_scope(self):
        self.two_cases()
        item, = self.boot()["support"]["alignment"]["checks"]
        self.assertEqual((item["status"], item["source"]), ("try", dict(task="catalog", seq=1)))
        self.assertNotIn("trial_notice", self.head)
        self.assertEqual(self.audit(project="other"), [])
        self.assertNotIn("alignment", self.boot(project="other")["support"])
        self.step(feedback=[observe(SECOND, triggers=["Review"], exclude=["Deploy"])])
        self.assertNotIn("alignment", self.boot(task="book")["support"])
        self.assertNotIn("alignment", self.boot("review and DEPLOY")["support"])
        self.assertEqual(self.boot("review")["support"]["alignment"]["checks"][0]["status"], "try")
        item, = self.audit()
        self.assertEqual((item["triggers"], item["exclude"], item["tasks"], item["examples"]),
                         (["Review"], ["Deploy"], 2, 2))
        notice = self.step(feedback=[action("trial")])["trial_notice"]
        self.assertIn(CHANGE, notice)
        self.assertIn("当前项目", notice)
        self.assertEqual(self.finish()["trial_notice"], notice)

    def test_reversal_and_withdrawal_retire_the_old_trial(self):
        self.two_cases()
        self.step(feedback=[action("trial")])
        self.start("editor")
        self.step(feedback=[observe("明确说按已选方案做", change="沿用已选方案")])
        self.assertNotIn("alignment", self.boot(task="catalog")["support"])
        self.assertNotIn("trial_notice", self.boot(task="catalog")["task"])
        item, = self.audit()
        self.assertEqual((item["status"], item["change"], item["tasks"]), ("observed", "沿用已选方案", 1))
        self.step(feedback=[action("withdraw")])
        self.assertEqual(self.audit(), [])
        self.assertNotIn("alignment", self.boot(task="editor")["support"])

    def test_legacy_preferences_keep_their_own_examples_and_share_one_review(self):
        self.two_cases()
        self.step(feedback=[action("trial"), action("propose")])
        single = self.boot()["support"]
        self.assertEqual(single["alignment"]["review"], {"groups": [GROUP], "limit": 1})
        self.assertNotIn("preference_review", single)
        legacy = dict(action="observe", group="density", change="突出主操作", triggers=["值得"])
        self.step(feedback=[dict(legacy, example="首页收起筛选"), dict(legacy, example="详情收起统计"),
                            action("trial", "density"), action("propose", "density")])
        view = self.boot()["support"]
        self.assertNotIn("review", view["alignment"])
        review = view["preference_review"]["review"]
        self.assertEqual(review["limit"], 1)
        self.assertCountEqual(review["groups"], ["density", GROUP])
        self.assertEqual(review["representative"], "详情收起统计")
        self.assertEqual([v["group"] for v in view["preference_review"]["changes"]], ["density"])
        self.assertEqual([v["group"] for v in self.audit()], [GROUP])
        for example in (FIRST, SECOND):
            self.assertNotIn(example, json.dumps(view, ensure_ascii=False))
        self.step(feedback=[action("asked", group) for group in review["groups"]])
        self.connect()
        support = self.boot()["support"]
        for key in ("alignment", "preference_review"):
            self.assertNotIn("review", support[key])

    def test_limits_and_unreadable_history(self):
        self.start()
        self.step(feedback=[observe(group=f"case-{i}") for i in range(10)])
        for view, limit in ((self.boot(task="book")["support"]["alignment"], 3),
                            (self.boot(detail=True, review_corrections=True)["startup"]["alignment"], 8)):
            self.assertEqual(len(view["checks"]), limit)
            self.assertEqual(view["omitted"], 10 - limit)
        self.write(self.root / ".yunshu/tasks/book/.yunshu.lock", "busy")
        unavailable = self.boot(detail=True, review_corrections=True)
        self.assertTrue(unavailable["corrections_unavailable"])
        self.assertTrue(unavailable["board"]["errors"])
        self.assertNotIn("alignment", unavailable["startup"])

    def test_invalid_input_never_advances_the_task(self):
        self.start()
        self.step(feedback=[observe()])
        before = self.inventory()
        self.call(self.client, "boot", dict(self.scope, query="复盘", review_corrections="yes"),
                  error="boolean")
        for fields, error in [
            (dict(issue="other"), "feedback.issue"),
            (dict(group="not a key"), "Identifiers"),
            (dict(change="长" * 141), "short"),
            (dict(example="长" * 241), "short"),
            (dict(triggers=[]), "feedback.triggers"),
            (dict(triggers=["测"]), "feedback.triggers"),
            (dict(exclude=["长" * 49]), "feedback.exclude"),
            (dict(triggers=[f"词{i}" for i in range(17)]), "feedback.triggers"),
            (dict(triggers=["Review"], exclude=[" review "]), "Conflicting"),
            (dict(issue="criterion"), "separate feedback group"),
        ]:
            with self.subTest(fields=fields):
                self.step(feedback=[observe(**fields)], error=error)
        self.step(feedback=[action("trial", issue="subject")], error="Unknown fields")
        self.assertEqual(self.inventory(), before)

    def preference(self, key, quote):
        path = key + ".txt"
        self.write(self.root / path, quote)
        data = dict(type="preference", key=key, scope="project:books", triggers=["值得"],
                    instruction=quote, basis="用户原话", evidence=[
                        dict(task="book", artifact=path, kind="user_instruction", quote=quote)])
        captured = continuity.mcp.StdioTests.cli(self, "learn", "capture", "--library", str(self.library),
                                                  data=data)
        card = captured["card"]["id"]
        subprocess.run([sys.executable, "-B", "-X", "utf8", str(continuity.mcp.SCRIPTS / "yunshu.py"),
                        "learn", "promote", "--library", str(self.library), "--card", card],
                       capture_output=True, check=True, timeout=30)
        return card

    def test_confirmation_needs_matching_active_card_and_intact_quote(self):
        self.start()
        self.step(feedback=[observe()])
        self.step(feedback=[action("confirmed", card="a" * 24)], error="original user quote")
        other = self.preference("style", "本项目统一用短标题")
        self.step(feedback=[action("confirmed", card=other)], error="same correction")
        quote = "本项目以后先核对是评估还是实施"
        card = self.preference(GROUP, quote)
        source = self.root / (GROUP + ".txt")
        self.write(source, "原文已变")
        self.step(feedback=[action("confirmed", card=card)], error="Evidence source changed")
        self.write(source, quote)
        self.step(feedback=[action("confirmed", card=card)])
        self.assertEqual(self.audit(), [])
        self.assertNotIn("alignment", self.boot(task="book")["support"])
        self.assertIn(GROUP, [p["key"] for p in self.boot()["support"]["preferences"]])


if __name__ == "__main__":
    unittest.main()
