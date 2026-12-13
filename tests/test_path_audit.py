"""Check task path tracking through the CLI and stdio MCP server."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from test_yunshu_mcp import ACCEPTANCE, Client, PROJECT, SCRIPTS, TASK


class PathAuditTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.root = self.base / "道路 设计"
        self.root.mkdir()
        self.library = self.base / "library"
        self.library.mkdir()
        (self.library / "library.json").write_text('{"schema":1,"cards":{}}', encoding="utf-8")
        self.task_scope = {"root": str(self.root), "project": PROJECT, "task": TASK}

    def write_project_file(self, name, text="样例"):
        file = self.root / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")

    def cli(self, *arguments, data=None):
        command = [sys.executable, "-B", "-X", "utf8", str(SCRIPTS / "yunshu.py"),
                   *arguments, "--root", str(self.root)]
        if data is not None:
            payload = self.base / "request.json"
            payload.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            command.extend(("--input", str(payload)))
        result = subprocess.run(
            command, env={**os.environ, "YUNSHU_LIBRARY": str(self.library)},
            encoding="utf-8", capture_output=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def create_task(self, task=TASK):
        return self.cli("task", "init", "--task", task, data={
            "project": PROJECT, "goal": "完成路径可核对的交付。",
            "acceptance": [ACCEPTANCE], "domains": ["software"],
            "next_action": "核对原件，登记交付落点。",
        })

    def connect(self):
        client = Client(self.base, self.library)
        self.addCleanup(client.shutdown)
        initialized = client.request("initialize", {
            "protocolVersion": "2025-11-25", "capabilities": {},
            "clientInfo": {"name": "path-audit-test", "version": "1"},
        })
        self.assertIn("tools", initialized["result"]["capabilities"])
        client.notify("notifications/initialized")
        return client

    def invoke(self, client, name, arguments):
        reply = client.request("tools/call", {"name": name, "arguments": arguments})
        self.assertIn("result", reply)
        result = reply["result"]
        self.assertFalse(result.get("isError"), result)
        return json.loads(result["content"][0]["text"])

    def change(self, head, **fields):
        return {"parent": head["snapshot"], "summary": "核对本轮落点。",
                "next_action": "打开实际交付件。", **fields}

    def completion(self, head, deliverable):
        return self.change(
            head, artifacts=[deliverable], acceptance_met=[ACCEPTANCE],
            verification=[{"artifact": deliverable, "method": "实际读回", "result": "pass"}],
            learning="本次验收文件落点。",
        )

    def test_mcp_keeps_registered_baseline_and_replays_original_report(self):
        client = self.connect()
        boot_arguments = {**self.task_scope, "query": "读回当前任务"}
        empty_boot = self.invoke(client, "boot", {
            "root": str(self.root), "project": PROJECT, "query": "只读查状态", "mode": "review",
        })
        self.assertIsNone(empty_boot["task"])
        self.assertEqual(list(self.root.iterdir()), [])

        self.write_project_file(".gitignore", "/临时草图/\n")
        self.write_project_file("既有%20说明.md")
        task = self.create_task()
        original = self.invoke(client, "step", {
            **self.task_scope, **self.change(task, phase="execute", planned_new_paths=["成果/结论-01.md"]),
        })
        self.assertEqual(self.invoke(client, "boot", boot_arguments)["task"]["path_tracking"], 1)

        deliverable = "成果/结论-01.md"
        self.write_project_file(deliverable)
        self.write_project_file("成果/未登记.md")
        self.write_project_file("临时草图/预览.md")
        (self.root / "空目录").mkdir()
        updated = self.invoke(client, "step", {
            **self.task_scope, **self.change(
                original, phase="execute", planned_new_paths=[deliverable, "接续规则.md"],
            ),
        })
        self.assertEqual(original["path_tracking"]["baseline"], updated["path_tracking"]["baseline"])
        self.write_project_file("接续规则.md")
        self.assertEqual(self.invoke(client, "boot", boot_arguments)["task"]["path_tracking"], 2)

        verify = self.invoke(client, "step", {
            **self.task_scope, **self.change(updated, phase="verify"),
        })
        report = verify["path_audit"]
        self.assertEqual(report["state"], "review")
        self.assertEqual(set(report["planned_added"]), {"成果", deliverable, "接续规则.md"})
        self.assertEqual(set(report["unplanned_added"]), {
            "成果/未登记.md", "临时草图", "临时草图/预览.md", "空目录",
        })
        self.assertEqual(report["removed"], [])
        close_request = {**self.task_scope, **self.completion(verify, deliverable)}
        closed = self.invoke(client, "close", close_request)
        self.assertEqual(closed["phase"], "done")
        self.assertEqual(closed["path_audit"], report)

        self.write_project_file("后续其他任务新增.md")
        replay = self.invoke(client, "close", close_request)
        self.assertTrue(replay["replayed"])
        self.assertEqual(replay["snapshot"], closed["snapshot"])
        self.assertEqual(replay["path_audit"], report)
        recovered = self.cli("task", "recover", "--task", TASK)
        self.assertEqual(recovered["state"]["path_audit"], report)

    def test_close_refuses_an_unregistered_new_deliverable_only(self):
        self.write_project_file("既有说明.md")
        task = self.create_task()
        client = self.connect()
        tracked = self.invoke(client, "step", {
            **self.task_scope, **self.change(task, phase="execute", planned_new_paths=[]),
        })
        deliverable = "项目 交付/结论-01.md"
        self.write_project_file(deliverable)
        self.write_project_file("其他任务/并行说明.md")
        closing = {**self.task_scope, **self.completion(tracked, deliverable)}
        reply = client.request("tools/call", {"name": "close", "arguments": closing})
        failure = reply["result"]
        self.assertTrue(failure["isError"])
        self.assertIn(deliverable, failure["content"][0]["text"])
        head = self.invoke(client, "boot", {**self.task_scope, "query": "读回任务"})
        self.assertEqual(head["task"]["snapshot"], tracked["snapshot"])

        registered = self.invoke(client, "step", {
            **self.task_scope, **self.change(tracked, phase="verify", planned_new_paths=[deliverable]),
        })
        closed = self.invoke(client, "close", {
            **self.task_scope, **self.completion(registered, deliverable),
        })
        self.assertEqual(closed["phase"], "done")
        self.assertIn("其他任务/并行说明.md", closed["path_audit"]["unplanned_added"])

    def test_cli_audits_removal_and_keeps_legacy_completion_compatible(self):
        empty = self.cli("start", "--project", PROJECT, "--query", "只读查状态", "--offline")
        self.assertIn("workflow", empty)
        self.assertEqual(list(self.root.iterdir()), [])
        self.write_project_file("旧证据.md")
        task = self.create_task()
        tracked = self.cli("task", "checkpoint", "--task", TASK, data=self.change(
            task, phase="plan", planned_new_paths=["新证据.md"],
        ))
        self.write_project_file("新证据.md")
        (self.root / "旧证据.md").unlink()
        close_data = self.completion(tracked, "新证据.md")
        closed = self.cli("task", "checkpoint", "--task", TASK, data={**close_data, "phase": "done"})
        self.assertEqual(closed["path_audit"]["planned_added"], ["新证据.md"])
        self.assertEqual(closed["path_audit"]["removed"], ["旧证据.md"])
        self.assertEqual(closed["path_audit"]["state"], "review")

        legacy_task = self.create_task("legacy")
        legacy_data = self.completion(legacy_task, "新证据.md")
        legacy = self.cli("task", "checkpoint", "--task", "legacy",
                          data={**legacy_data, "phase": "done"})
        self.assertEqual(legacy["phase"], "done")
        self.assertNotIn("path_audit", legacy)

    def test_cli_reports_missing_baseline_as_incomplete(self):
        task = self.create_task()
        tracked = self.cli("task", "checkpoint", "--task", TASK, data=self.change(
            task, phase="plan", planned_new_paths=["成果.md"],
        ))
        baseline = tracked["path_tracking"]["baseline"]
        (self.root / ".yunshu" / "tasks" / TASK / "path-audit" / f"{baseline}.json").unlink()
        self.write_project_file("成果.md")
        closing = self.completion(tracked, "成果.md")
        result = self.cli("task", "checkpoint", "--task", TASK, data={**closing, "phase": "done"})
        self.assertEqual(result["phase"], "done")
        self.assertEqual(result["path_audit"]["state"], "incomplete")
        self.assertEqual(result["path_audit"]["removed"], [])
        self.assertEqual(result["path_audit"]["planned_added"], [])
        self.assertEqual(result["path_audit"]["issues"][0]["scan"], "before")


if __name__ == "__main__":
    unittest.main()
