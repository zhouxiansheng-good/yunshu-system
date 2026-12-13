"""Startup transport and cross-copy storage, using isolated catalogs and user homes."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from test_runtime import yunshu


class StartupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name).resolve()
        self.library = self.home / "shared"
        self.library.mkdir()
        self.home_patch = patch.object(yunshu.Path, "home", return_value=self.home)
        self.home_patch.start()
        self.addCleanup(self.home_patch.stop)
        # Child processes on Windows cannot start without SYSTEMROOT; keep only OS-level
        # variables, never YUNSHU_* or a user config that would bypass the isolated library.
        self.child_env = {k: v for k, v in yunshu.os.environ.items()
                          if k.upper() in {"SYSTEMROOT", "WINDIR", "PATH", "PATHEXT", "COMSPEC", "TEMP", "TMP"}}
        self.child_env["USERPROFILE"] = self.child_env["HOME"] = str(self.home)
        self.env_patch = patch.dict(yunshu.os.environ, {}, clear=True)
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)
        self.save([])

    def save(self, cards):
        yunshu.atomic_json(self.library / "library.json", {"schema": 1, "cards": {c["id"]: c for c in cards}})

    def card(self, name, **overrides):
        value = dict(id=name, key=name, scope="global", type="workflow", status="active",
                     instruction=f"Apply {name} only after checking the input.", exceptions=["Preserve the original."],
                     domains=[], triggers=["build"], exclude=[], evidence=[], expires_at=None)
        value.update(overrides)
        return value

    def call(self, args, ok=True):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = yunshu.main(args)
        raw = output.getvalue()
        value = json.loads(raw)
        self.assertEqual(code, 0 if ok else 2, value)
        return raw, value

    def start(self, *extra, ok=True):
        return self.call(["start", "--library", str(self.library), "--project", "p1", "--domain", "software",
                          "--query", "build this", *extra], ok=ok)

    def test_library_precedence_and_no_silent_fallback(self):
        config = self.home / ".yunshu" / "config.json"
        yunshu.atomic_json(config, {"library": str(self.library)})
        self.assertEqual(yunshu.resolve_library(), self.library)
        other = self.home / "other"
        other.mkdir()
        yunshu.atomic_json(other / "library.json", {"schema": 1, "cards": {}})
        with patch.dict(yunshu.os.environ, {"YUNSHU_LIBRARY": str(other)}):
            self.assertEqual(yunshu.resolve_library(), other)
            self.assertEqual(yunshu.resolve_library(str(self.library)), self.library)
        with patch.dict(yunshu.os.environ, {"YUNSHU_LIBRARY": str(self.home / "missing")}):
            with self.assertRaisesRegex(yunshu.YunshuError, "Configured library is missing"):
                yunshu.resolve_library()
        config.unlink()
        self.assertEqual(yunshu.resolve_library(), Path(yunshu.__file__).resolve().parents[1] / "library")

    def test_start_loads_the_selected_workflow(self):
        for mode in ("execute", "skill-authoring", "review", "recover"):
            with self.subTest(mode=mode):
                _, result = self.start("--mode", mode, "--offline")
                self.assertEqual(result["workflow"]["path"], f"workflows/{mode}.md")
                self.assertTrue(result["workflow"]["content"].strip())

    def test_guide_uses_one_reference_without_library_network_or_writes(self):
        from unittest.mock import Mock
        before = sorted(str(p.relative_to(self.home)) for p in self.home.rglob("*"))
        with patch.object(yunshu, "catalog", Mock(side_effect=AssertionError("library read"))), \
             patch.object(yunshu, "memory_config", Mock(side_effect=AssertionError("network config read"))):
            for topic in yunshu.GUIDE_TOPICS:
                _, result = self.call(["guide", topic])
                self.assertEqual(result["content_chars"], len(result["content"]))
                self.assertEqual(result["sections"], list(yunshu.GUIDE_TOPICS[topic]))
        _, task = self.call(["guide", "task"])
        self.assertIn("task checkpoint", task["content"])
        self.assertIn("rejected", task["content"])
        self.assertNotIn("external add", task["content"])
        _, learn = self.call(["guide", "learn"])
        self.assertIn("endorses", learn["content"])
        self.assertIn("supersedes", learn["content"])
        self.assertEqual(before, sorted(str(p.relative_to(self.home)) for p in self.home.rglob("*")))

    def test_invalid_config_fails_as_json(self):
        yunshu.atomic_json(self.home / ".yunshu" / "config.json", {"library": "relative"})
        _, result = self.call(["learn", "recall", "--preferences"], ok=False)
        self.assertIn("absolute", result["error"])

    def test_shared_capture_then_recall_without_library_argument(self):
        yunshu.atomic_json(self.home / ".yunshu" / "config.json", {"library": str(self.library)})
        source = self.home / "input.json"
        yunshu.atomic_json(source, dict(type="workflow", key="retained", scope="global", domains=[],
                                       triggers=["build"], exclude=[], instruction="Keep real evidence.",
                                       exceptions=[], basis="Candidate from a new task", evidence=[]))
        _, result = self.call(["learn", "capture", "--root", str(self.home), "--input", str(source)])
        _, recalled = self.call(["learn", "recall", "--query", "build", "--include-candidates"])
        self.assertEqual(recalled["cards"][0]["id"], result["card"]["id"])
        self.assertTrue((self.library / "library.json").is_file())

    def test_same_result_ignores_catalog_order_and_provenance_noise(self):
        cards = [self.card("b"), self.card("a", type="preference")]
        self.save(cards)
        first, _ = self.start()
        cards[0]["history"] = [{"at": "arbitrary new timestamp"}]
        cards[0]["evidence"] = [{"root": "other", "task": "later"}]
        self.save(list(reversed(cards)))
        second, _ = self.start()
        self.assertEqual(first, second)

    def test_all_applicable_preferences_survive_limit_and_missing_triggers(self):
        cards = [self.card(f"pref-{n:02}", type="preference", triggers=["not-in-query"]) for n in range(15)]
        self.save(cards + [self.card("method")])
        _, result = self.start("--limit", "1", "--max-chars", "16000")
        self.assertEqual(len(result["preferences"]), 15)
        self.assertEqual(len(result["experience"]), 1)

    def test_candidates_expiry_scope_and_exclusion_are_filtered(self):
        self.save([self.card("valid", scope="domain:software"), self.card("candidate", status="candidate"),
                   self.card("deprecated", status="deprecated"), self.card("foreign", scope="project:p2"),
                   self.card("expired", expires_at="2000-01-01T00:00:00Z"), self.card("excluded", exclude=["build"]),
                   self.card("unmatched", triggers=["other"]), self.card("wrong-domain", domains=["data"])])
        _, result = self.start()
        self.assertEqual([c["id"] for c in result["experience"]], ["valid"])

    def test_budget_omits_whole_experience_and_never_cuts_exceptions(self):
        pref = self.card("pref", type="preference", exceptions=["KEEP THIS EXCEPTION"])
        self.save([pref])
        raw, _ = self.start()
        budget = len(raw) + 10
        self.save([pref, self.card("huge", instruction="x" * 2000)])
        raw, result = self.start("--max-chars", str(budget))
        self.assertLessEqual(len(raw), budget)
        self.assertEqual(result["omitted_experience"], 1)
        self.assertEqual(result["experience"], [])
        self.assertEqual(result["preferences"][0]["exceptions"], ["KEEP THIS EXCEPTION"])
        _, failure = self.start("--max-chars", "100", ok=False)
        self.assertIn("No partial rules", failure["error"])
        self.assertNotIn("workflow", failure)

    def test_conflicting_preferences_remain_visible_even_with_limit_one(self):
        self.save([self.card("one", key="shared", type="preference", scope="domain:software"),
                   self.card("two", key="shared", type="preference", scope="domain:data")])
        _, result = self.start("--domain", "data", "--limit", "1")
        self.assertEqual(result["preferences"], [])
        self.assertEqual(set(result["conflicts"][0]["cards"]), {"one", "two"})

    def test_same_workflow_is_first_even_when_query_changes(self):
        first, _ = self.start()
        second, _ = self.start("--query", "unrelated task")
        self.assertEqual(first.split(',"preferences":')[0], second.split(',"preferences":')[0])
        _, review = self.start("--mode", "review")
        self.assertEqual(review["workflow"]["path"], "workflows/review.md")

    def test_real_stdout_obeys_character_budget_without_newline_expansion(self):
        expected, _ = self.start()
        result = subprocess.run([sys.executable, yunshu.__file__, "start", "--library", str(self.library),
                                 "--project", "p1", "--domain", "software", "--query", "build this",
                                 "--max-chars", str(len(expected))], capture_output=True, env=self.child_env)
        self.assertEqual(result.returncode, 0, result.stderr)
        actual = result.stdout.decode("utf-8")
        self.assertEqual(actual, expected)
        self.assertLessEqual(len(actual), len(expected))


if __name__ == "__main__":
    unittest.main()
