"""Check the Yunshu runtime through a real stdio MCP client."""
import json
import os
from pathlib import Path
from queue import Queue
import subprocess
import sys
import tempfile
from threading import Thread
import unittest


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
PROJECT = "mcp-fixture"
TASK = "one"
ACCEPTANCE = "The result and its verification are readable."


class Client:
    def __init__(self, allowed_root, library, image=None):
        command = [sys.executable, "-B", "-X", "utf8", str(SCRIPTS / "yunshu_mcp.py"),
                   "--allow-root", str(allowed_root)]
        if image:
            command.extend(["--isolation-image", image])
        self.process = subprocess.Popen(
            command, env={**os.environ, "YUNSHU_LIBRARY": str(library)},
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            encoding="utf-8",
        )
        self.messages = Queue()
        self.reader = Thread(target=self.receive, daemon=True)
        self.reader.start()
        self.identifier = 0

    def receive(self):
        for line in self.process.stdout:
            self.messages.put(line)
        self.messages.put(None)

    def shutdown(self):
        self.process.stdin.close()
        try:
            self.process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=10)
        self.reader.join(timeout=2)
        self.process.stdout.close()
        self.process.stderr.close()

    def notify(self, method):
        self.process.stdin.write(json.dumps({"jsonrpc": "2.0", "method": method}) + "\n")
        self.process.stdin.flush()

    def request(self, method, params=None):
        self.identifier += 1
        request = {"jsonrpc": "2.0", "id": self.identifier, "method": method}
        if params is not None:
            request["params"] = params
        self.process.stdin.write(json.dumps(request, ensure_ascii=False) + "\n")
        self.process.stdin.flush()
        line = self.messages.get(timeout=90)
        if line is None:
            raise AssertionError(self.process.stderr.read())
        reply = json.loads(line)
        if reply.get("id") != self.identifier:
            raise AssertionError(f"Unexpected stdio reply: {reply}")
        return reply


class StdioTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name).resolve()
        self.allowed = self.tmp / "allowed"
        self.root = self.allowed / "项目"
        self.root.mkdir(parents=True)
        self.outside = self.tmp / "outside"
        self.outside.mkdir()
        self.library = self.tmp / "library"
        self.library.mkdir()
        self.write(self.library / "library.json", '{"schema":1,"cards":{}}')

    def write(self, path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value, encoding="utf-8")

    def start_client(self, image=None):
        client = Client(self.allowed, self.library, image=image)
        self.addCleanup(client.shutdown)
        return client

    def initialize(self, client):
        reply = client.request("initialize", {
            "protocolVersion": "2025-11-25", "capabilities": {},
            "clientInfo": {"name": "yunshu-test", "version": "1"},
        })
        self.assertIn("tools", reply["result"]["capabilities"])
        self.assertEqual(reply["result"]["protocolVersion"], "2025-11-25")
        client.notify("notifications/initialized")

    def cli(self, *args, data=None):
        command = [sys.executable, "-B", "-X", "utf8", str(SCRIPTS / "yunshu.py"),
                   *args, "--root", str(self.root)]
        if data is not None:
            path = self.tmp / "request.json"
            self.write(path, json.dumps(data, ensure_ascii=False))
            command.extend(("--input", str(path)))
        reply = subprocess.run(command, capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(reply.returncode, 0, reply.stdout + reply.stderr)
        return json.loads(reply.stdout)

    def task_init(self):
        return self.cli("task", "init", "--task", TASK, data={
            "project": PROJECT, "goal": "验证可重复提交。",
            "acceptance": [ACCEPTANCE], "domains": ["software"],
            "next_action": "核对原任务。",
        })

    def scope(self, **fields):
        return {"root": str(self.root), "project": PROJECT, "task": TASK, **fields}

    def boot(self, **fields):
        return {"root": str(self.root), "project": PROJECT, "query": "接续及核查",
                "domain": ["software"], **fields}

    def call(self, client, name, args, *, error=None):
        reply = client.request("tools/call", {"name": name, "arguments": args})
        self.assertIn("result", reply)
        result = reply["result"]
        self.assertEqual(len(result["content"]), 1)
        content = result["content"][0]["text"]
        if error:
            self.assertTrue(result.get("isError"), result)
            self.assertIn(error, content)
            return None
        self.assertFalse(result.get("isError"), result)
        return json.loads(content)

    def inventory(self):
        return {path.relative_to(self.root).as_posix(): (path.stat().st_mtime_ns, path.read_bytes())
                for path in self.root.rglob("*") if path.is_file()}

    def step(self, parent, **changes):
        return self.scope(parent=parent, phase="execute", summary="已确认目标。", next_action="验收后提交。", **changes)

    def close(self, parent, **changes):
        return self.scope(parent=parent, summary="已交付。", next_action="可以查看交付文件。",
                          artifacts=["result.txt"], acceptance_met=[ACCEPTANCE],
                          verification=[{"artifact": "check.txt", "method": "实际读取结果",
                                         "result": "pass"}],
                          learning="保存了可复核的验收。", **changes)

    def test_discovery_and_boot_read_without_changes(self):
        client = self.start_client()
        preinit = client.request("tools/list")
        self.assertEqual(preinit["error"]["code"], -32000)
        self.initialize(client)
        tools = {item["name"]: item for item in client.request("tools/list")["result"]["tools"]}
        self.assertEqual(set(tools), {"boot", "step", "gate", "close", "delivery", "growth"})
        self.assertTrue(tools["boot"]["annotations"]["readOnlyHint"])
        self.assertIn("parent", tools["close"]["inputSchema"]["required"])
        boot = self.call(client, "boot", self.boot())
        self.assertIsNone(boot["task"])
        self.assertFalse((self.root / ".yunshu").exists())

        created = self.task_init()
        before = self.inventory()
        boot = self.call(client, "boot", self.boot(task=TASK))
        self.assertEqual(boot["task"]["snapshot"], created["snapshot"])
        detail = self.call(client, "boot", self.boot(task=TASK, detail=True))
        self.assertEqual(detail["task"]["snapshot"], created["snapshot"])
        self.assertEqual(detail["node"]["acceptance"], [ACCEPTANCE])
        self.assertEqual(self.inventory(), before)
        self.call(client, "boot", self.boot(root=str(self.outside)), error="configured workspaces")
        self.call(client, "boot", self.boot(unsupported=True), error="unsupported fields")
        self.assertEqual(self.inventory(), before)

    def test_pending_proof_survives_progress_and_prevents_implicit_close(self):
        created = self.task_init()
        client = self.start_client()
        self.initialize(client)
        pending = ["待核对旧调用", "待本人验收"]
        first = self.call(client, "step", self.step(created["snapshot"], blockers=pending))
        second = self.call(client, "step", self.step(first["snapshot"]))
        head = self.call(client, "boot", self.boot(task=TASK))
        self.assertEqual(head["task"]["blockers"], pending)
        self.write(self.root / "result.txt", "checked")
        self.write(self.root / "check.txt", "checked")
        self.call(client, "close", self.close(second["snapshot"]), error="Resolve blockers")
        self.call(client, "close", self.close(second["snapshot"], blockers=pending), error="Resolve blockers")
        result = self.call(client, "close", self.close(second["snapshot"], blockers=[]))
        self.assertEqual(result["phase"], "done")

    def test_task_writes_replay_and_check_parent_and_scope(self):
        created = self.task_init()
        client = self.start_client()
        self.initialize(client)
        baseline = self.inventory()
        invalid = self.scope(project="other-project", parent=created["snapshot"], phase="execute",
                             summary="写错项目", next_action="外部请求")
        self.call(client, "step", invalid, error="another Yunshu project")
        self.call(client, "gate", self.scope(parent=created["snapshot"], artifacts=["result.txt"]),
                  error="pinned Docker image")
        self.assertEqual(self.inventory(), baseline)

        step_args = self.step(created["snapshot"])
        revision = self.call(client, "step", step_args)
        self.assertEqual(revision["phase"], "execute")
        self.assertEqual(revision["parent"], created["snapshot"])
        self.assertFalse(revision["replayed"])
        before = self.inventory()
        duplicate = self.call(client, "step", step_args)
        self.assertEqual(duplicate["snapshot"], revision["snapshot"])
        self.assertTrue(duplicate["replayed"])
        self.call(client, "step", {**step_args, "summary": "旧版本上的另一项修改。"}, error="Stale")
        self.assertEqual(self.inventory(), before)

        self.write(self.root / "result.txt", "verified result")
        self.assertEqual((self.root / "result.txt").read_text(encoding="utf-8"), "verified result")
        self.write(self.root / "check.txt", "verified result matched")
        close_args = self.close(revision["snapshot"])
        self.call(client, "close", {**close_args, "verification": []}, error="passing verification")
        finished = self.call(client, "close", close_args)
        self.assertEqual(finished["phase"], "done")
        self.assertEqual(finished["parent"], revision["snapshot"])
        self.assertFalse(finished["replayed"])
        before = self.inventory()
        duplicate = self.call(client, "close", close_args)
        self.assertEqual(duplicate["snapshot"], finished["snapshot"])
        self.assertTrue(duplicate["replayed"])
        self.assertEqual(self.inventory(), before)
        self.assertEqual(len(list((self.root / ".yunshu" / "tasks" / TASK).glob("*.json"))), 3)
        snapshot = self.cli("task", "recover", "--task", TASK)["state"]
        self.assertEqual(snapshot["snapshot"], finished["snapshot"])
        self.assertEqual(snapshot["artifacts"][0]["path"], "result.txt")

    @unittest.skipUnless(os.environ.get("YUNSHU_MCP_TEST_IMAGE"), "requires an approved local Docker image")
    def test_gate_receipt_and_close_through_isolated_runner(self):
        image = os.environ["YUNSHU_MCP_TEST_IMAGE"]
        self.write(self.root / "result.txt", "verified result")
        self.write(self.root / "check.txt", "verified result matched")
        self.write(self.root / "test_result.py",
                   "from pathlib import Path\nimport unittest\n\nclass Receipt(unittest.TestCase):\n"
                   "    def test_payload(self):\n"
                   "        self.assertEqual(Path('result.txt').read_text(), 'verified result')\n")
        self.cli("project", "init", "--project", PROJECT, data={
            "purpose": "验证 MCP 的容器验收", "success": [ACCEPTANCE], "focus": "deliver",
            "focus_reason": "验证实际门禁", "reason": "绑定可复现测试",
            "completion_gate": {"test": "test_result.py", "inputs": []},
        })
        task = self.task_init()
        client = self.start_client(image=image)
        self.initialize(client)
        close_args = self.close(task["snapshot"])
        self.call(client, "close", close_args, error="passing task gate receipt")
        gate_args = self.scope(parent=task["snapshot"], artifacts=["result.txt"])
        gate = self.call(client, "gate", gate_args)
        self.assertTrue(gate["passed"], gate)
        self.assertEqual(gate["passed_tests"], 1)
        replay = self.call(client, "gate", gate_args)
        self.assertTrue(replay["replayed"])
        self.assertEqual(replay["receipt"], gate["receipt"])
        done = self.call(client, "close", {**close_args, "gate_receipt": gate["receipt"]})
        self.assertEqual(done["phase"], "done")


if __name__ == "__main__":
    unittest.main()
