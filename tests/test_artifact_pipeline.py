import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


CLI = Path(__file__).resolve().parents[1] / "scripts" / "yunshu.py"
TRANSFORM = """\
from pathlib import Path
import sys

source, output, *extras = sys.argv[1:]
data = Path(source).read_bytes() + b'[' + '|'.join(extras).encode() + b']'
Path(output).write_bytes(data)
if Path(source).read_bytes().startswith(b'FAIL'):
    sys.exit(7)
"""


class ArtifactPipelineTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.write("tool.py", TRANSFORM)
        self.write("style.txt", "blue")
        self.write("copy.txt", "independent")
        self.write("settings.json", '{"layout": 1}')
        self.steps = [
            self.step("style", "style.txt", "tokens.txt", extra_inputs=["settings.json"]),
            self.step("page", "tokens.txt", "page.txt", after=["style"]),
            self.step("copy", "copy.txt", "copy-out.txt"),
        ]
        self.write_manifest()

    def write(self, name, content):
        (self.root / name).write_text(content, encoding="utf-8")

    def step(self, step_id, source, output, *, after=None, extra_inputs=None):
        return {
            "id": step_id,
            "after": after or [],
            "inputs": ["tool.py", source, *(extra_inputs or [])],
            "outputs": [output],
            "argv": [str(Path(sys.executable).resolve()), "-B", "-X", "utf8", "tool.py", source, output],
        }

    def write_manifest(self):
        self.write("pipeline.json", json.dumps({"steps": self.steps}))

    def command(self, mode="run", *flags, success=True):
        completed = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(CLI), "artifact", mode,
             "--root", str(self.root), "--manifest", "pipeline.json", *flags],
            capture_output=True,
            encoding="utf-8",
            timeout=20,
        )
        detail = completed.stderr or completed.stdout
        if success:
            self.assertEqual(completed.returncode, 0, detail)
        else:
            self.assertNotEqual(completed.returncode, 0, detail)
        try:
            report = json.loads(completed.stdout)
        except json.JSONDecodeError:
            self.fail(f"CLI did not emit a JSON report: {detail}")
        self.assertIs(report["ok"], success, report)
        return report

    def assert_steps(self, report, *, style, page, copy):
        self.assertEqual(
            {step["id"]: step["status"] for step in report["steps"]},
            {"style": style, "page": page, "copy": copy},
            report,
        )

    def tree(self):
        return {
            path.relative_to(self.root).as_posix(): self.identity(path) if path.is_file() else None
            for path in self.root.rglob("*")
        }

    def identity(self, path):
        return hashlib.sha256(path.read_bytes()).hexdigest(), path.stat().st_mtime_ns

    def output_hashes(self):
        return {
            name: self.identity(self.root / name)[0]
            for name in ("tokens.txt", "page.txt", "copy-out.txt")
        }

    def test_read_only_plan_reuse_and_selective_rerun(self):
        before = self.tree()
        self.assert_steps(self.command("plan"), style="would_run", page="would_run", copy="would_run")
        self.assertEqual(self.tree(), before)
        self.assert_steps(self.command(), style="ran", page="ran", copy="ran")
        before = self.tree()
        self.assert_steps(self.command("plan"), style="reused", page="reused", copy="reused")
        self.assertEqual(self.tree(), before)
        self.assert_steps(self.command(), style="reused", page="reused", copy="reused")
        independent = self.identity(self.root / "copy-out.txt")
        self.write("style.txt", "green")
        before = self.tree()
        self.assert_steps(self.command("plan"), style="would_run", page="would_run", copy="reused")
        self.assertEqual(self.tree(), before)
        self.assert_steps(self.command(), style="ran", page="ran", copy="reused")
        self.assertEqual((self.root / "page.txt").read_bytes(), b"green[][]")
        self.assertEqual(self.identity(self.root / "copy-out.txt"), independent)

    def test_config_tool_and_argv_invalidate_then_full_run_agrees(self):
        self.command()
        self.write("settings.json", '{"layout": 2}')
        # The config changes the producer fingerprint while the fixture's output stays byte-identical.
        self.assert_steps(self.command(), style="ran", page="ran", copy="reused")
        self.steps[1]["argv"].append("new-argument")
        self.write_manifest()
        self.assert_steps(self.command(), style="reused", page="ran", copy="reused")
        self.assertEqual((self.root / "page.txt").read_bytes(), b"blue[][new-argument]")
        self.write("tool.py", TRANSFORM + "\n# Changed tool revision.\n")
        self.assert_steps(self.command(), style="ran", page="ran", copy="ran")
        incremental = self.output_hashes()
        self.assert_steps(self.command("run", "--full"), style="ran", page="ran", copy="ran")
        self.assertEqual(self.output_hashes(), incremental)

    def test_changed_or_missing_output_is_rebuilt(self):
        self.command()
        self.write("tokens.txt", "external modification")
        (self.root / "copy-out.txt").unlink()
        self.assert_steps(self.command(), style="ran", page="reused", copy="ran")
        self.assertEqual((self.root / "page.txt").read_bytes(), b"blue[][]")
        self.assertEqual((self.root / "copy-out.txt").read_bytes(), b"independent[]")

    def test_failed_attempt_invalidates_receipt_even_after_inputs_restored(self):
        self.command()
        self.write("style.txt", "FAIL partial output")
        failed = self.command(success=False)
        by_id = {step["id"]: step for step in failed["steps"]}
        self.assertEqual(by_id["style"]["status"], "failed", failed)
        self.assertEqual(by_id["style"]["returncode"], 7, failed)
        self.assertEqual(by_id["page"]["status"], "blocked", failed)
        self.assertEqual((self.root / "page.txt").read_bytes(), b"blue[][]")
        # Restore both input and output to their former bytes; the failed attempt must still force execution.
        self.write("style.txt", "blue")
        self.write("tokens.txt", "blue[]")
        self.assert_steps(self.command(), style="ran", page="reused", copy="reused")
        self.assert_steps(self.command(), style="reused", page="reused", copy="reused")

    def test_cycle_is_rejected_before_execution(self):
        self.steps[0]["after"] = ["page"]
        self.write_manifest()
        before = self.tree()
        self.assertRegex(self.command(success=False)["error"], r"(?i)cycl")
        self.assertEqual(self.tree(), before)

    def test_missing_producer_dependency_is_rejected_before_execution(self):
        self.steps[1]["after"] = []
        self.write_manifest()
        before = self.tree()
        self.assertRegex(self.command(success=False)["error"], r"(?i)depend|producer|ancestor")
        self.assertEqual(self.tree(), before)

    def test_command_succeeds_but_missing_output_blocks_downstream(self):
        # The process writes to the wrong name and exits zero.
        self.steps[0]["argv"][-1] = "unexpected.txt"
        self.write_manifest()
        report = self.command(success=False)
        by_id = {step["id"]: step for step in report["steps"]}
        self.assertEqual(by_id["style"]["status"], "failed", report)
        self.assertEqual(by_id["page"]["status"], "blocked", report)
        self.assertFalse((self.root / "tokens.txt").exists())
        self.assertFalse((self.root / "page.txt").exists())

    def test_success_without_regenerating_output_restores_old_bytes_and_invalidates_receipt(self):
        self.command()
        original = self.output_hashes()
        self.write("style.txt", "green")
        good_argv = self.steps[0]["argv"][:]
        self.steps[0]["argv"][-1] = "unexpected.txt"
        self.write_manifest()

        failed = self.command(success=False)
        self.assert_steps(failed, style="failed", page="blocked", copy="reused")
        style = next(step for step in failed["steps"] if step["id"] == "style")
        self.assertEqual(style["returncode"], 0, failed)
        self.assertEqual((self.root / "unexpected.txt").read_bytes(), b"green[]")
        self.assertEqual(self.output_hashes(), original)

        # Restore the exact old inputs and command to expose any wrongly retained receipt.
        self.write("style.txt", "blue")
        self.steps[0]["argv"] = good_argv
        self.write_manifest()
        self.assert_steps(self.command(), style="ran", page="reused", copy="reused")
        self.assertEqual(self.output_hashes(), original)


if __name__ == "__main__":
    unittest.main()
