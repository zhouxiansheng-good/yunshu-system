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


if __name__ == '__main__':
    unittest.main()
