"""Run four offline handoff checks, each CLI call in a fresh process."""

import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


CLI = Path(__file__).resolve().parents[1] / "scripts" / "yunshu.py"


def demo(base):
    root = base / "project"
    root.mkdir()
    env = dict(os.environ, HOME=str(base), USERPROFILE=str(base),
               YUNSHU_LIBRARY=str(base / "library"))

    def task(action, data=None, *, expect_error=None):
        command = [sys.executable, "-B", "-X", "utf8", CLI, "task", action,
                   "--root", root, "--task", "quote"]
        if data is not None:
            request = base / "input.json"
            request.write_text(json.dumps(data), encoding="utf-8")
            command.extend(["--input", request])
        run = subprocess.run(command, cwd=base, env=env, stdout=subprocess.PIPE,
                             encoding="utf-8", check=False)
        result = json.loads(run.stdout)
        if expect_error is None:
            if run.returncode != 0 or not result["ok"]:
                raise RuntimeError(f"{action} failed: {result}")
        elif (run.returncode != 2 or result["ok"]
              or not result["error"].startswith(expect_error)):
            raise RuntimeError(f"Expected {expect_error!r}, got {result}")
        return result

    initial = task("init", {"project": "demo", "goal": "Review a quote",
                            "acceptance": ["Total is CNY 120"]})
    quote = root / "quote.txt"
    quote.write_bytes(b"CNY 120")
    update = {"parent": initial["snapshot"], "phase": "execute",
              "summary": "Recorded CNY 120", "next_action": "Confirm the total",
              "artifacts": [quote.name]}
    saved = task("checkpoint", update)

    def resume():
        result = task("recover")
        if (result["state"]["snapshot"] != saved["snapshot"]
                or result["next_action"] != update["next_action"]):
            raise RuntimeError("Recovered the wrong checkpoint or next action")

    resume()
    print("PASS 1/4  Fresh process resumed the quote and its next action")

    task("checkpoint", {**update, "summary": "Late edit"},
         expect_error="Stale or missing parent:")
    resume()
    print("PASS 2/4  Stale write rejected, latest checkpoint preserved")

    quote.write_bytes(b"CNY 190")
    task("recover", expect_error="Artifact drift: quote.txt.")
    report = task("inspect")
    inspection = report["inspection"]
    if (inspection["artifacts"] != "stale" or inspection["issues"][0]["path"] != quote.name
            or report["state"]["snapshot"] != saved["snapshot"]):
        raise RuntimeError(f"Unexpected inspection: {inspection}")
    print("PASS 3/4  CNY 120 -> 190 blocked recovery, quote.txt flagged")

    quote.write_bytes(b"CNY 120")
    resume()
    print("PASS 4/4  Original bytes restored, same checkpoint resumed")


if __name__ == "__main__":
    with TemporaryDirectory(prefix="yunshu-quote-") as directory:
        demo(Path(directory).resolve())
