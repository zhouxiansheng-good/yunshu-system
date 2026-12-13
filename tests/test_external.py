"""External skill/tool routing: registration, scan, startup matching and budgets, in isolated homes."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from test_runtime import yunshu


class ExternalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name).resolve()
        self.library = self.home / "shared"
        yunshu.atomic_json(self.library / "library.json", {"schema": 1, "cards": {}})
        home_patch = patch.object(yunshu.Path, "home", return_value=self.home)
        home_patch.start()
        self.addCleanup(home_patch.stop)
        env_patch = patch.dict(yunshu.os.environ, {}, clear=True)
        env_patch.start()
        self.addCleanup(env_patch.stop)
        self.skill = self.make_skill(self.home / ".codex" / "skills", "frontend-design",
                                     "---\nname: frontend-design\ndescription: >\n  Distinctive visual design\n  for new UI.\nlicense: MIT\n---\n# Body\n")

    def make_skill(self, directory, name, content):
        path = directory / name / "SKILL.md"
        path.parent.mkdir(parents=True)
        path.write_text(content, encoding="utf-8")
        return path

    def call(self, args, ok=True):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = yunshu.main(args)
        value = json.loads(output.getvalue())
        self.assertEqual(code, 0 if ok else 2, value)
        return value

    def entry(self, **overrides):
        value = dict(name="frontend-design", kind="skill", location=str(self.skill), summary="Visual direction for new UI",
                     use_when="新建或重做界面视觉", avoid_when="只改后端逻辑", invoke="读取 location 的 SKILL.md 并按其设计原则执行",
                     basis="已读 SKILL.md 全文", triggers=["界面", "页面"], domains=["web"])
        value.update(overrides)
        return value

    def add(self, *extra, ok=True, **overrides):
        path = self.home / "entry.json"
        path.write_text(json.dumps(self.entry(**overrides), ensure_ascii=False), encoding="utf-8")
        return self.call(["external", "add", "--library", str(self.library), "--input", str(path), *extra], ok=ok)

    def start(self, query, *extra, domain="web", ok=True):
        return self.call(["start", "--library", str(self.library), "--project", "p1", "--domain", domain,
                          "--query", query, "--offline", *extra], ok=ok)

    def test_matched_route_carries_rule_and_unmatched_does_not(self):
        self.add()
        hit = self.start("做一个首页页面")
        self.assertEqual([e["name"] for e in hit["external"]], ["frontend-design"])
        self.assertEqual(hit["external"][0]["match"], {"triggers": ["页面"], "domains": ["web"]})
        self.assertIn("用户当前要求", hit["external_rule"])
        miss = self.start("修数据库索引")
        self.assertEqual(miss["external"], [])
        self.assertNotIn("external_rule", miss)

    def test_filters_are_conjunctive(self):
        self.add(exclude=["只讨论"], modes=["execute"])
        self.assertEqual(self.start("做个页面", domain="data")["external"], [])
        self.assertEqual(self.start("只讨论页面方案")["external"], [])
        self.assertEqual(self.start("做个页面", "--mode", "review")["external"], [])
        self.assertEqual(len(self.start("做个页面")["external"]), 1)

    def test_domain_only_entry_matches_every_task_in_domain(self):
        self.add(triggers=[])
        self.assertEqual(len(self.start("随便什么任务")["external"]), 1)

    def test_invalid_entries_are_rejected(self):
        self.assertIn("absolute", self.add(location="skills/SKILL.md", ok=False)["error"])
        self.assertIn("SKILL.md", self.add(location=str(self.home), ok=False)["error"])
        self.assertIn("triggers or domains", self.add(triggers=[], domains=[], ok=False)["error"])
        self.assertIn("Unknown fields", self.add(command="rm -rf /", ok=False)["error"])
        self.assertIn("modes", self.add(modes=["deploy"], ok=False)["error"])
        self.assertIn("itself", self.add(name="yunshu-system", ok=False)["error"])
        # Only tools may point at a URL; a skill must be a readable local SKILL.md.
        self.assertIn("absolute local path", self.add(location="https://example.com/x", ok=False)["error"])

    def test_tool_may_be_url_and_duplicate_requires_replace(self):
        self.add(name="ponytail", kind="tool", location="https://github.com/example/ponytail")
        self.assertIn("--replace", self.add(name="ponytail", kind="tool", location="https://github.com/example/ponytail", ok=False)["error"])
        replaced = self.add("--replace", name="ponytail", kind="tool", location="https://github.com/example/ponytail", summary="new")
        self.assertTrue(replaced["replaced"])
        self.assertEqual(replaced["entry"]["summary"], "new")

    def test_missing_location_is_reported_not_routed(self):
        self.add()
        self.skill.unlink()
        result = self.start("做个页面")
        self.assertEqual(result["external"], [])
        self.assertEqual(result["external_unavailable"][0]["name"], "frontend-design")
        listed = self.call(["external", "list", "--library", str(self.library)])
        self.assertFalse(listed["entries"][0]["available"])

    def test_scan_is_read_only_and_marks_registration(self):
        self.make_skill(self.home / ".claude" / "skills", "yunshu-system", "---\nname: yunshu-system\ndescription: self\n---\n")
        self.make_skill(self.home / ".claude" / "skills", "no-front", "# no frontmatter\n")
        before = self.call(["external", "scan", "--library", str(self.library)])
        self.assertFalse((self.library / "externals.json").exists())
        names = {s["name"]: s for s in before["skills"]}
        self.assertEqual(set(names), {"frontend-design", "no-front"})
        self.assertEqual(names["frontend-design"]["description"], "Distinctive visual design for new UI.")
        self.assertEqual(before["unregistered"], 2)
        self.add()
        after = self.call(["external", "scan", "--library", str(self.library)])
        self.assertEqual({s["name"]: s["registered_as"] for s in after["skills"]}["frontend-design"], "frontend-design")

    def test_remove(self):
        self.add()
        self.assertEqual(self.call(["external", "remove", "--library", str(self.library), "--name", "frontend-design"])["removed"],
                         "frontend-design")
        self.assertEqual(self.start("做个页面")["external"], [])

    def test_corrupt_optional_entry_preserves_valid_routes_and_local_start(self):
        self.add()
        self.add(name="broken")
        path = self.library / "externals.json"
        catalog = json.loads(path.read_text(encoding="utf-8"))
        del catalog["entries"]["broken"]["exclude"]
        path.write_text(json.dumps(catalog), encoding="utf-8")
        before = path.read_bytes()
        result = self.start("做个页面")
        self.assertEqual([e["name"] for e in result["external"]], ["frontend-design"])
        self.assertEqual(result["external_unavailable"], [{"name": "broken", "reason": "invalid_entry"}])
        self.assertTrue(result["workflow"]["content"])
        self.assertEqual(path.read_bytes(), before)

    def test_corrupt_optional_catalog_falls_back_without_repairing_file(self):
        baseline = self.start("做个页面")
        path = self.library / "externals.json"
        for raw in [b'{broken', b'{"schema":2,"entries":{}}']:
            path.write_bytes(raw)
            result = self.start("做个页面")
            for key in ("workflow", "preferences", "experience", "trial"):
                self.assertEqual(result[key], baseline[key])
            self.assertEqual(result["external"], [])
            self.assertEqual(result["external_unavailable"], [{"name": "catalog", "reason": "invalid_catalog"}])
            self.assertEqual(path.read_bytes(), raw)

    def test_budget_and_limit_drop_routes_before_failing(self):
        for index in range(3):
            self.add(name=f"skill-{index}", use_when="界面" * 200)
        self.assertEqual(self.start("做个页面", "--external-limit", "1")["omitted_external"], 2)
        full = self.start("做个页面")
        minimal = self.start("修数据库索引")
        size = len(yunshu.render_result({k: v for k, v in minimal.items() if k != "ok"}, compact=True))
        trimmed = self.start("做个页面", "--max-chars", str(size + 50))
        self.assertEqual(len(full["external"]), 3)
        self.assertEqual(trimmed["external"], [])
        self.assertEqual(trimmed["omitted_external"], 3)
        self.assertNotIn("external_rule", trimmed)


if __name__ == "__main__":
    unittest.main()
