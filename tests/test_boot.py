"""Verify the compact MCP startup view against real task and library state."""
from argparse import Namespace
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from test_runtime import yunshu


BOOT = importlib.util.spec_from_file_location('yunshu_boot', Path(yunshu.__file__).with_name('boot.py'))
boot = importlib.util.module_from_spec(BOOT)
BOOT.loader.exec_module(boot)


class BootTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name).resolve()
        self.root = self.base / 'project'
        self.root.mkdir()
        self.library = self.base / 'library'
        self.write_cards([])
        environment = patch.dict(yunshu.os.environ, {'YUNSHU_LIBRARY': str(self.library)})
        environment.start()
        self.addCleanup(environment.stop)

    def write_cards(self, cards):
        yunshu.atomic_json(self.library / 'library.json', {'schema': 1, 'cards': {card['id']: card for card in cards}})

    def card(self, name, **changes):
        return {
            'id': name, 'key': name, 'scope': 'global', 'type': 'workflow', 'status': 'active',
            'instruction': 'Check the input before applying the rule.', 'exceptions': [],
            'domains': [], 'triggers': ['build'], 'exclude': [], 'evidence': [], 'expires_at': None,
            **changes,
        }

    def snapshot(self):
        return {path.relative_to(self.base): (path.read_bytes(), path.stat().st_mtime_ns) if path.is_file() else None
                for path in self.base.rglob('*')}

    def run_boot(self, **changes):
        arguments = {
            'root': str(self.root), 'project': 'p1', 'domain': ['software'], 'mode': 'execute',
            'query': 'build this', 'task': None, 'detail': False, **changes,
        }
        return boot.run(yunshu, Namespace(**arguments))

    def init_task(self, name, *, project='p1', phase='frame'):
        init_input = self.base / 'task-input.json'
        yunshu.atomic_json(init_input, {
            'goal': 'Verify the requested deliverable.', 'acceptance': ['Check the output.'],
            'project': project, 'domains': ['software'], 'authorization': 'Only read the input.',
        })
        return yunshu.task_init(Namespace(root=str(self.root), input=str(init_input), task=name, initial_phase=phase))

    def test_routes_value_questions_without_conflating_formatting(self):
        before = self.snapshot()
        for query in ("帮我按规格表查这个型号的上限", "按价目表核对费用", "规范里这一档为什么查不到",
                      "按表中条件查出需要的参数", "这张跨页续表里净面积是多少",
                      "查表 4，B 型在盘点时净面积是多少？", "不要只做排版，要按规范核对限值",
                      "根据分区面积表，盘点时实际可用面积是多少", "按这张表看还剩多少",
                      "按设备手册选取 B 机型的额定值", "查表 7.3 的第 10 列查值"):
            with self.subTest(query=query):
                result = self.run_boot(query=query)
                full = self.run_boot(query=query, detail=True)
                route, = [r for r in result["support"]["tools"] if r["name"] == "table-lookup"]
                self.assertTrue(Path(route["path"]).is_file())
                self.assertIn(route, full["startup"]["tools"])
        for query in ("表格只改排版，保留数值", "查表情包", "帮我写安装手册", "把表格的字体放大",
                      "按规范命名文件", "不用核对数值，原表直接归档", "你好", "做一份面积表，表里有多少字段",
                      "把费用表做成图，保留数值", "设置价格表样式，统一单位"):
            with self.subTest(query=query):
                tools = self.run_boot(query=query)["support"].get("tools", [])
                self.assertNotIn("table-lookup", [t["name"] for t in tools])
        self.assertEqual(self.snapshot(), before)

    def test_fresh_boot_is_read_only(self):
        before = self.snapshot()
        result = self.run_boot()
        detail = self.run_boot(detail=True)
        self.assertEqual(result['selection'], 'empty')
        self.assertEqual(result['counts'], {'planned': 0, 'pending': 0, 'completed': 0})
        self.assertIsNone(result['task'])
        self.assertEqual(detail['startup']['workflow']['path'], 'workflows/execute.md')
        self.assertEqual(self.snapshot(), before)

    def test_unique_pending_boot_retains_blocker_and_checkpoint(self):
        self.init_task('a-plan', phase='queued')
        pending = self.init_task('one')
        data = {'parent': pending['snapshot'], 'phase': 'blocked', 'summary': 'Waiting for an input.',
                'next_action': 'Read the approved sample.', 'blockers': ['Approval is pending.']}
        committed = yunshu.commit_checkpoint(self.root, Namespace(task='one', library=None), data)
        before = self.snapshot()
        result = self.run_boot(mode='recover')
        detail = self.run_boot(mode='recover', detail=True)
        self.assertEqual(result['selection'], 'resume')
        self.assertEqual(result['task']['id'], 'one')
        self.assertEqual(result['task']['phase'], 'blocked')
        self.assertEqual(result['task']['snapshot'], committed['snapshot'])
        self.assertEqual(result['task']['next'], 'Read the approved sample.')
        self.assertEqual(result['task']['blockers'], ['Approval is pending.'])
        self.assertEqual(detail['node']['authorization'], 'Only read the input.')
        self.assertEqual(detail['node']['acceptance'], ['Check the output.'])
        self.assertEqual(self.snapshot(), before)

    def test_multiple_pending_require_selection_and_explicit_matches_project(self):
        self.init_task('one')
        self.init_task('two')
        self.init_task('foreign', project='p2')
        before = self.snapshot()
        result = self.run_boot()
        self.assertEqual(result['selection'], 'choose_pending')
        self.assertIsNone(result['task'])
        self.assertEqual({item['task'] for item in result['candidates']}, {'one', 'two'})
        result = self.run_boot(task='two')
        self.assertEqual(result['selection'], 'explicit')
        self.assertEqual(result['task']['id'], 'two')
        with self.assertRaises(yunshu.YunshuError):
            self.run_boot(task='foreign')
        self.assertEqual(self.snapshot(), before)

    def test_boot_surfaces_drift_and_keeps_original_task(self):
        pending = self.init_task('one')
        artifact = self.root / 'result.txt'
        artifact.write_text('Original result.', encoding='utf-8')
        data = {'parent': pending['snapshot'], 'phase': 'execute', 'summary': 'Recorded the original result.',
                'next_action': 'Read the result.', 'artifacts': ['result.txt']}
        committed = yunshu.commit_checkpoint(self.root, Namespace(task='one', library=None), data)
        artifact.write_text('Result changed since the checkpoint.', encoding='utf-8')
        before = self.snapshot()
        result = self.run_boot(mode='recover', task='one')
        detail = self.run_boot(mode='recover', task='one', detail=True)
        self.assertEqual(result['task']['snapshot'], committed['snapshot'])
        self.assertEqual(result['task']['inspection']['artifacts'], 'stale')
        self.assertTrue(result['rules']['detail_required'])
        self.assertIn('result.txt', detail['node']['inspection']['issues'][0]['path'])
        self.assertEqual(self.snapshot(), before)

    def test_compact_view_points_to_complete_rules_and_conflicts(self):
        self.init_task('one')
        instruction = 'Check the whole input before making any changes. ' * 35
        exception = 'Preserve the unmodified copy at its existing path. ' * 14
        self.write_cards([
            self.card('preference', type='preference', instruction=instruction, exceptions=[exception]),
            self.card('workflow', instruction='Inspect each artifact before updating.'),
            self.card('workflow-software', key='merge', scope='domain:software'),
            self.card('workflow-data', key='merge', scope='domain:data'),
        ])
        before = self.snapshot()
        compact = self.run_boot(domain=['software', 'data'])
        detailed = self.run_boot(domain=['software', 'data'], detail=True)
        self.assertEqual(compact['rules']['preferences'], 1)
        self.assertEqual(compact['rules']['conflicts'], 1)
        self.assertTrue(compact['rules']['detail_required'])
        self.assertIn('detail=true', compact['detail'])
        self.assertLess(len(json.dumps(compact, ensure_ascii=False, separators=(',', ':'))), 1800)
        preferences = detailed['startup']['preferences']
        self.assertEqual(preferences[0]['instruction'], instruction)
        self.assertEqual(preferences[0]['exceptions'], [exception])
        self.assertEqual(detailed['startup']['experience'][0]['instruction'], 'Inspect each artifact before updating.')
        self.assertEqual(set(detailed['startup']['conflicts'][0]['cards']), {'workflow-software', 'workflow-data'})
        self.assertEqual(self.snapshot(), before)

    def done(self, name, goal, summary, project="p1"):
        initial = yunshu.task_init(Namespace(root=str(self.root), task=name), data={
            "goal": goal, "acceptance": ["核实原件"], "project": project,
            "summary": "开始", "decisions": ["原决定不会自动变成当前要求。"],
        })
        artifact = name + ".txt"
        (self.root / artifact).write_text("核对成功", encoding="utf8")
        return yunshu.commit_checkpoint(self.root, Namespace(task=name, library=None), {
            "phase":"done", "parent":initial["snapshot"], "summary":summary, "next_action":"已完成",
            "acceptance_met":["核实原件"], "artifacts":[artifact], "learning":"测试",
            "verification":[dict(artifact=artifact, method="核对原件", result="pass")],
        })

    def test_topic_returns_verified_same_project_heads_without_a_second_read(self):
        old = self.done("green", "青橙导出模板", "模板已经交付")
        self.done("foreign", "青橙导出模板", "外项目", project="p2")
        self.done("different", "蓝色导出模板", "已经交付")
        self.init_task("a")
        self.init_task("b")
        before = self.snapshot()
        with patch.object(yunshu, "snapshots", wraps=yunshu.snapshots) as history:
            result = self.run_boot(query="上次的青橙导出模板进展怎么样了？")
            self.assertEqual(history.call_count, 5)
        self.assertEqual(result["selection"], "choose_pending")
        self.assertIsNone(result["task"])
        row, = result["related_work"]
        self.assertTrue(row["historical"])
        for field in ("task", "phase", "snapshot", "goal", "summary", "created_at"):
            self.assertEqual(row[field], old[field])
        self.assertNotIn("decisions", row)
        self.assertEqual(self.run_boot(query="继续青橙导出模板", detail=True)["related_work"], [row])
        check = self.run_boot(query="上次的青橙导出模板", task=row["task"], detail=True)
        self.assertNotIn("related_work", check)
        self.assertEqual(check["task"]["decisions"], old["decisions"])
        self.assertEqual(self.snapshot(), before)

    def test_no_weak_matches_or_new_authority(self):
        self.done("one", "青橙导出模板", "有一份测试方案，含模板和系统")
        self.init_task("pending")
        before = self.snapshot()
        for query in ("你好", "继续", "能接着做吗", "之前的工作怎么办", "看看 Sculta",
                      "上次的蓝色导出模板进展怎么样了", "这次重新做一个青橙导出模板，不沿用上次决定",
                      "别查上次的青橙导出模板", "另一个项目上次的青橙导出模板",
                      "帮我做一个测试方案", "上次的青橙导出模板 PDF", "我今天心里有点紧"):
            with self.subTest(query=query):
                result = self.run_boot(query=query)
                self.assertNotIn("related_work", result)
                self.assertEqual(result["task"]["id"], "pending")
        self.assertEqual(self.run_boot(query="上次提过的测试方案，用的哪句话？")["related_work"][0]["task"], "one")
        self.assertEqual(self.snapshot(), before)

    def test_complete_pronoun_and_repeated_suffix(self):
        self.assertEqual(boot._topic("上次我们的记忆系统怎么样了"), ("记忆系统",))
        self.assertEqual(boot._topic("上次" + "了吗" * 40 + "测试"), ("了吗" * 40 + "测试",))
        self.assertEqual(boot._topic("上次的记忆系统" + "怎么样了" * 100), ("记忆系统",))

    def test_bounded_and_preserves_current_rules(self):
        for i in range(5):
            self.done("same-" + str(i), "蓝山风铃" + str(i) + "。"*400, "长条件。" * 4000)
        result = self.run_boot(query="上次蓝山风铃进度")
        self.assertEqual(len(result["related_work"]), 3)
        self.assertTrue(all(len(r["goal"]) <= 120 and "summary" not in r for r in result["related_work"]))
        self.assertEqual(result["selection"], "empty")
        self.assertIn("support", result)
        self.assertFalse(result["rules"]["detail_required"])
        self.assertEqual([r["task"] for r in result["related_work"]], ["same-4","same-3","same-2"])

    def test_version_and_latin_tokens_do_not_leak_to_other_products(self):
        self.done("other", "northwind 24.2.0", "已修复检索")
        self.done("prior", "Wind 4.2.0", "已修复检索")
        for word in ["上次的 Wind 4.2.0", "status of WIND", "上次 4.2.0 的检索"]:
            result = self.run_boot(query=word)
            self.assertEqual([r["task"] for r in result["related_work"]], ["prior"])
        self.assertNotIn("related_work", self.run_boot(query="上次 Wind 4.3.0"))

    def test_integrity_errors_disable_historical_recommendations(self):
        self.done("one", "测试方案", "核实成功")
        ref = self.done("other", "无关", "已完成")
        paths = list(yunshu.task_dir(self.root, ref["task"]).glob("*" + ref["snapshot"] + ".json"))
        paths[0].write_text("{}", encoding="utf8")
        before = self.snapshot()
        result = self.run_boot(query="上次测试方案")
        self.assertTrue(result["rules"]["detail_required"])
        self.assertNotIn("related_work", result)
        self.assertEqual(self.snapshot(), before)


if __name__ == '__main__':
    unittest.main()
