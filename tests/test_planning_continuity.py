"""Road planning continuity through the existing CLI in separate processes."""

import json
import subprocess
import sys
import unittest
import uuid
from datetime import datetime, timezone

import test_runtime as runtime


class PlanningContinuityTests(unittest.TestCase):
    setUp = runtime.RuntimeTests.setUp
    tearDown = runtime.RuntimeTests.tearDown
    task = runtime.RuntimeTests.task

    master_plan = "docs/road-plan.md"
    stage_plan = "docs/design-basis.md"
    component = "docs/SYS-002.md"
    axis_source = "survey/coordinate-transfer.txt"
    unit_source = "survey/elevation-basis.txt"

    def call(self, *args, data=None, ok=True):
        arguments = list(args)
        if data is not None:
            self.counter += 1
            request = self.base / f"input-{self.counter}.json"
            request.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            arguments += ["--input", str(request)]
        result = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(runtime.SCRIPT), *arguments],
            cwd=self.base, text=True, encoding="utf-8", capture_output=True, timeout=15,
        )
        payload = json.loads(result.stdout)
        self.assertEqual(result.returncode, 0 if ok else 2, (payload, result.stderr))
        return payload

    def write(self, relative, content):
        target = self.root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

    def read(self, relative):
        return (self.root / relative).read_text(encoding="utf-8")

    def capture(self, revision, source_id, artifact, statement, location):
        return self.call(
            "evidence", "capture", "--root", str(self.root),
            "--output", f"evidence/{source_id}-{revision}.json",
            data={
                "kind": "claims",
                "sources": [{
                    "id": source_id, "artifact": artifact, "origin": f"合成测绘交接单 {revision}",
                    "date": "2026-12-05", "type": "primary", "independence": source_id,
                }],
                "claims": [{
                    "id": source_id, "statement": statement, "required": True, "status": "supported",
                    "evidence": [{
                        "source": source_id, "relation": "supports", "quote": self.read(artifact).splitlines()[0],
                        "line_start": 1, "line_end": 1, "locator": location,
                    }],
                }],
            },
        )["receipt"]

    def verification(self, receipt):
        return {
            "artifact": receipt, "evidence_kind": "claims", "result": "pass",
            "method": "核对交接单原文所在行及其内容版本",
        }

    def check(self, receipt, *, ok=True):
        return self.call("evidence", "check", "--root", str(self.root), "--receipt", receipt, ok=ok)

    def locate(self, role):
        return self.call("project", "locate", "--root", str(self.root), "--role", role)

    def point(self):
        fields = dict(line.split("=", 1) for line in self.read(self.axis_source).splitlines())
        east, north = (float(fields[axis]) for axis in fields["axis_order"].split(","))
        return {"E": east, "N": north}

    def test_coordinate_plan_resumes_then_revalidates_only_changed_source(self):
        task_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + str(uuid.uuid4())
        order_r1 = "axis_order=X,Y"
        order_r2 = "axis_order=Y,X"
        values = "X=250000.000\nY=450000.000\n"
        self.write(self.axis_source, f"{order_r1}\n{values}")
        self.write(self.unit_source, "height_unit=m\n")
        self.write(self.master_plan, "# 道路总规划\n\n采用基准：[ROAD-01](design-basis.md)，待核。\n")
        self.write(self.stage_plan, "# ROAD-01 设计基准\n\n[SYS-002](SYS-002.md) r1 待核。\n")
        self.write(self.component, "# SYS-002 坐标与高程基准\n\nr1｜控制点轴序待核。\n")
        knowledge = [
            {"role": "master-plan", "path": self.master_plan},
            {"role": "stage-index", "path": self.stage_plan},
            {"role": "handbook", "path": self.component},
        ]
        project = self.call(
            "project", "init", "--root", str(self.root), "--project", "road-fixture",
            data={
                "purpose": "复核道路控制点后向分步及总规划回写",
                "success": ["设计基准引用经复核的 SYS-002 版本"],
                "constraints": ["仅使用合成测绘交接单"],
                "non_goals": ["签发施工图"],
                "focus": "deliver", "focus_reason": "完成设计基准验收",
                "reason": "建立隔离回归样本", "knowledge": knowledge,
            },
        )["profile"]
        self.assertEqual(self.locate("stage-index")["entry"]["path"], self.stage_plan)

        acceptance = ["按交接单轴序复核平面坐标", "保留米制高程证据", "分步与总规划指向已验收版本"]
        start = self.task("init", task_id, {
            "goal": "ROAD-01 / SYS-002 复核控制点 P01", "acceptance": acceptance,
            "project": "road-fixture", "domains": ["software"], "evidence_required": ["claims"],
        })
        axis_r1 = self.capture("r1", "axis-order", self.axis_source, "P01 轴序为 X 后 Y", "平面基准，轴序")
        unit_receipt = self.capture("r1", "height-unit", self.unit_source, "高程单位为米", "高程基准，单位")
        self.assertEqual(self.point(), {"E": 250000.0, "N": 450000.0})
        self.write(self.component, "# SYS-002 坐标与高程基准\n\nr1｜E 250000.000 m，N 450000.000 m。\n")
        next_action = "采用前查交接单是否更新，随后回写 ROAD-01 和道路总规划。"
        checkpoint = self.task("checkpoint", task_id, {
            "parent": start["snapshot"], "phase": "verify",
            "summary": "SYS-002 r1 完成轴序和高程单位复核，待采用。",
            "next_action": next_action, "artifacts": [self.component],
            "verification": [self.verification(axis_r1), self.verification(unit_receipt)],
            "acceptance_met": acceptance[:2],
        })

        # Every call starts a new Python interpreter. Recovery receives only the project root and task ID.
        resumed = self.task("recover", task_id)
        self.assertEqual(resumed["state"]["snapshot"], checkpoint["snapshot"])
        self.assertEqual(resumed["next_action"], next_action)
        self.assertEqual([row["path"] for row in resumed["state"]["verification"]], [axis_r1, unit_receipt])
        self.assertTrue(self.check(axis_r1)["ok"])
        self.assertTrue(self.check(unit_receipt)["ok"])

        pending = self.task("checkpoint", task_id, {
            "parent": checkpoint["snapshot"], "resumed_from": resumed["resume_digest"],
            "phase": "verify", "summary": "续做时以原证据校验通过，待采用。",
            "next_action": next_action, "acceptance_met": acceptance[:2],
            "verification": [self.verification(axis_r1), self.verification(unit_receipt)],
        })
        before_review = {path: self.read(path) for path in (self.master_plan, self.stage_plan)}
        self.write(self.axis_source, f"{order_r2}\n{values}")
        self.assertIn("drift", self.task("recover", task_id, ok=False)["error"].lower())
        inspected = self.task("inspect", task_id)
        self.assertEqual(inspected["inspection"]["artifacts"], "stale")
        self.assertEqual(inspected["inspection"]["issues"][0]["path"], axis_r1)
        self.assertIn(self.axis_source, inspected["inspection"]["issues"][0]["reason"])
        stale = self.check(axis_r1, ok=False)
        self.assertIn(self.axis_source, stale["error"])
        self.assertTrue(self.check(unit_receipt)["ok"])
        history = self.task("replay", task_id)
        self.assertEqual(history["snapshot"], pending["snapshot"])
        self.assertEqual({path: self.read(path) for path in before_review}, before_review)

        # Simulate the reviewer accepting the corrected source and updating the same three documents.
        self.assertEqual(self.point(), {"E": 450000.0, "N": 250000.0})
        axis_r2 = self.capture("r2", "axis-order", self.axis_source, "P01 轴序为 Y 后 X", "平面基准，轴序")
        self.write(self.component, "# SYS-002 坐标与高程基准\n\nr2｜E 450000.000 m，N 250000.000 m｜已验收。\n")
        self.write(self.stage_plan, "# ROAD-01 设计基准\n\n[SYS-002](SYS-002.md) r2 已验收。\n")
        self.write(self.master_plan, "# 道路总规划\n\n采用基准：[ROAD-01](design-basis.md)，SYS-002 r2。\n")

        self.assertEqual(self.locate("master-plan")["status"], "stale")
        self.assertEqual(self.locate("handbook")["status"], "stale")
        self.call("project", "update", "--root", str(self.root), data={
            "parent": project["snapshot"], "reason": "采用复核通过的 SYS-002 r2", "knowledge": knowledge,
        })
        completed = self.task("checkpoint", task_id, {
            "parent": pending["snapshot"], "phase": "done", "summary": "采用 SYS-002 r2 并回写。",
            "next_action": "下一个设计阶段读取 ROAD-01 的 SYS-002 r2。",
            "artifacts": [self.component, self.stage_plan, self.master_plan], "acceptance_met": acceptance,
            "verification": [self.verification(axis_r2), self.verification(unit_receipt)],
            "decisions": ["轴序按 r2 修正，保留未变化的高程单位证据。"],
            "learning": "none: 隔离回归使用合成资料",
        })
        adopted = self.task("recover", task_id)["state"]
        self.assertEqual(adopted["snapshot"], completed["snapshot"])
        self.assertEqual(adopted["parent"], pending["snapshot"])
        self.assertEqual([row["path"] for row in adopted["verification"]], [axis_r2, unit_receipt])
        self.assertEqual([row["path"] for row in adopted["artifacts"]], [self.component, self.stage_plan, self.master_plan])
        for entry in knowledge:
            with self.subTest(role=entry["role"]):
                path = self.locate(entry["role"])
                self.assertEqual(path["entry"]["path"], entry["path"])
                self.assertEqual(path["status"], "unchanged")
                self.assertIn("r2", self.read(entry["path"]))
