"""Independent lifecycle review with real temporary files and subprocesses."""
import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from test_runtime import yunshu


class TaskBoardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.root = self.base / 'project'
        self.root.mkdir()
        self.library = self.base / 'library'
        self.library.mkdir()
        (self.library / 'library.json').write_text('{"schema":1,"cards":{}}', encoding='utf-8')
        self.counter = 0

    def call(self, *args, data=None, ok=True):
        args = list(args)
        if data is not None:
            self.counter += 1
            source = self.base / f'input-{self.counter}.json'
            source.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
            args.extend(['--input', str(source)])
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            status = yunshu.main(args)
        result = json.loads(output.getvalue())
        self.assertEqual(status, 0 if ok else 2, result)
        return result

    def task(self, action, task='one', data=None, ok=True):
        return self.call('task', action, '--root', str(self.root), '--task', task, data=data, ok=ok)

    def init(self, task='one', queued=False, **overrides):
        data = dict(goal='交付可以验证的成果', acceptance=['完成验收'], project='p1', domains=['software'])
        data.update(overrides)
        return self.task('plan' if queued else 'init', task, data)

    def checkpoint(self, state, phase, ok=True, **overrides):
        data = dict(parent=state['snapshot'], phase=phase, summary='真实推进', next_action='核对下一步')
        data.update(overrides)
        return self.task('checkpoint', state['task'], data, ok=ok)

    def board(self, *extra, ok=True):
        return self.call('task', 'board', '--root', str(self.root), *extra, ok=ok)

    def prepare(self, ok=True):
        return self.call('task', 'prepare', '--root', str(self.root), ok=ok)

    def inventory(self, root=None):
        root = root or self.root
        return {p.relative_to(root).as_posix(): (p.read_bytes(), p.stat().st_mtime_ns)
                for p in root.rglob('*') if p.is_file()}

    def done(self, state):
        (self.root / 'result.txt').write_text('实际成果', encoding='utf-8')
        (self.root / 'check.txt').write_text('实际检查通过', encoding='utf-8')
        return self.checkpoint(state, 'done', artifacts=['result.txt'],
            verification=[dict(artifact='check.txt', result='pass', method='读取并核对实际成果')],
            acceptance_met=['完成验收'], learning='none: 独立隔离测试，不创建共享经验')

    def test_start_node_and_recovery_run_without_the_page(self):
        state = self.init(queued=True, authorization='只改示例文件')
        before = self.inventory(self.base)
        startup = ('start', '--root', str(self.root), '--project', 'p1', '--query', '继续原任务',
                   '--mode', 'recover', '--library', str(self.library), '--offline')

        def cli(*args, status=0):
            result = subprocess.run([sys.executable, '-X', 'utf8', yunshu.__file__, *args],
                                    capture_output=True, encoding='utf-8', timeout=30)
            self.assertEqual(result.returncode, status, result.stdout + result.stderr)
            return json.loads(result.stdout)

        self.assertEqual(cli(*startup)['task_board']['counts']['planned'], 1)
        node = ('node', '--root', str(self.root), '--task', 'one')
        overview = cli(*node)
        self.assertEqual(overview['parent'], state['snapshot'])
        self.assertEqual(overview['node'], 'queued')
        self.assertEqual(overview['authorization'], '只改示例文件')
        self.assertEqual(set(overview['contract']), {'summary', 'exit'})
        self.assertTrue(overview['contract_available'])
        self.assertEqual(cli(*node, '--node', 'queued')['parent'], state['snapshot'])
        verify = cli(*node, '--node', 'verify', '--level', 'node')
        self.assertEqual((verify['node'], verify['current_phase']), ('verify', 'queued'))
        self.assertEqual(set(verify['contract']), {'summary', 'input', 'action', 'output', 'exit'})
        self.assertIn(verify['contract']['output'], cli(*node, '--node', 'verify', '--level', 'detail')['instructions'])
        recover = cli('task', 'recover', '--root', str(self.root), '--task', 'one')
        self.assertEqual(recover['state']['snapshot'], state['snapshot'])
        self.assertFalse(cli(*startup, '--ui', status=2)['ok'])
        self.assertFalse(cli('ui', status=2)['ok'])
        self.assertFalse(cli('guide', 'ui', status=2)['ok'])
        self.assertEqual(self.inventory(self.base), before)

    def test_node_reports_drift_without_claiming_recovery(self):
        state = self.done(self.checkpoint(self.init(), 'execute'))
        (self.root / 'result.txt').write_text('后续修改', encoding='utf-8')
        before = self.inventory()
        node = self.call('node', '--root', str(self.root), '--task', 'one')
        self.assertEqual(node['parent'], state['snapshot'])
        self.assertEqual(node['inspection']['artifacts'], 'stale')
        self.assertFalse(self.task('recover', ok=False)['ok'])
        self.assertEqual(self.inventory(), before)

    def test_plan_frame_execute_done_and_original_paths(self):
        state = self.init(queued=True)
        self.assertEqual(state['phase'], 'queued')
        self.assertEqual(self.board()['counts'], dict(planned=1, pending=0, completed=0))
        state = self.checkpoint(state, 'frame')
        self.assertEqual(self.board()['counts'], dict(planned=0, pending=1, completed=0))
        state = self.checkpoint(state, 'execute')
        done = self.done(state)
        before = self.inventory()
        board = self.board()
        self.assertEqual(board['counts'], dict(planned=0, pending=0, completed=1))
        self.assertEqual(board['groups']['completed'][0]['snapshot'], done['snapshot'])
        self.assertEqual(self.prepare()['updated'], [])
        self.assertEqual(self.inventory(), before)
        self.assertEqual(len(list((self.root / '.yunshu/tasks/one').glob('*.json'))), 4)
        page = (self.root / '.yunshu/已完成/索引.md').read_text(encoding='utf-8')
        self.assertIn('../../result.txt', page)
        self.assertIn('../tasks/one/', page)
        self.assertEqual((self.root / 'result.txt').read_text(encoding='utf-8'), '实际成果')

    def test_done_without_evidence_does_not_archive_or_write(self):
        state = self.init()
        before = self.inventory()
        self.checkpoint(state, 'done', ok=False, acceptance_met=['完成验收'], learning='none: test')
        self.assertEqual(self.inventory(), before)
        self.assertEqual(self.board()['counts']['pending'], 1)

    def test_queued_cannot_skip_selection_or_requeue_started_work(self):
        state = self.init(queued=True)
        for phase in ('execute', 'done', 'blocked'):
            with self.subTest(phase=phase):
                self.checkpoint(state, phase, ok=False)
        state = self.checkpoint(state, 'frame')
        self.checkpoint(state, 'queued', ok=False)

    def test_blocked_is_pending_and_same_task_recovers(self):
        state = self.checkpoint(self.init(), 'blocked', blockers=['需要确认现场数据'])
        board = self.board()
        self.assertEqual(board['counts'], dict(planned=0, pending=1, completed=0))
        self.assertEqual(board['recommendation'], 'one')
        before = self.inventory()
        result = self.task('recover')
        self.assertEqual(result['state']['snapshot'], state['snapshot'])
        self.assertEqual(result['state']['phase'], 'blocked')
        self.assertEqual(self.inventory(), before)

    def test_prioritized_plan_and_unfinished_work_take_precedence(self):
        self.init('later', queued=True, priority=10)
        self.init('first', queued=True, priority=90)
        self.assertEqual(self.board()['recommendation'], 'first')
        self.init('active')
        self.assertEqual(self.board()['recommendation'], 'active')
        self.init('also-active')
        board = self.board()
        self.assertIsNone(board['recommendation'])
        self.assertEqual(board['selection'], 'choose_pending')
        self.assertEqual(self.board('--task', 'active')['selection'], 'explicit')
        self.board('--task', 'missing', ok=False)

    def test_prepare_is_idempotent_and_does_not_move_unknown_files(self):
        self.init()
        loose = self.root / '.yunshu/旧笔记.md'
        loose.write_text('未完成还是已完成尚不确定', encoding='utf-8')
        nested = self.root / '.yunshu/unknown/old.md'
        nested.parent.mkdir()
        nested.write_text('旧目录中的文件', encoding='utf-8')
        self.prepare()
        before = self.inventory()
        for _ in range(3):
            self.assertEqual(self.prepare()['updated'], [])
        self.assertEqual(self.inventory(), before)
        self.assertIn('.yunshu/旧笔记.md', self.board()['unassigned'])
        self.assertTrue(nested.is_file())

    def test_start_and_board_are_read_only_even_without_yunshu_directory(self):
        for existing in (False, True):
            with self.subTest(existing=existing):
                if existing:
                    self.init()
                before = self.inventory()
                self.board()
                result = self.call('start', '--root', str(self.root), '--library', str(self.library),
                    '--project', 'p1', '--domain', 'software', '--query', '继续当前任务', '--offline')
                self.assertIn('task_board', result)
                self.assertEqual(self.inventory(), before)
                if not existing:
                    self.assertFalse((self.root / '.yunshu').exists())

    def test_modified_index_body_blocks_all_view_writes_but_preserves_commit(self):
        state = self.init()
        index = self.root / '.yunshu/已完成/索引.md'
        index.write_text(index.read_text(encoding='utf-8') + '\n用户手写内容\n', encoding='utf-8')
        before = self.inventory()
        self.prepare(ok=False)
        self.assertEqual(self.inventory(), before)
        next_state = self.checkpoint(state, 'execute')
        self.assertIn('organization_warning', next_state)
        self.assertEqual(yunshu.snapshots(self.root, 'one')[-1]['snapshot'], next_state['snapshot'])
        self.assertTrue(index.read_text(encoding='utf-8').endswith('用户手写内容\n'))

    def test_modified_index_brief_is_also_protected(self):
        self.init()
        index = self.root / '.yunshu/待完成/索引.md'
        old = index.read_text(encoding='utf-8')
        index.write_text(old.replace('待完成任务的入口', '我手工写的重点'), encoding='utf-8')
        before = self.inventory()
        self.prepare(ok=False)
        self.assertEqual(self.inventory(), before)

    def test_unowned_index_is_not_overwritten(self):
        path = self.root / '.yunshu/待完成/索引.md'
        path.parent.mkdir(parents=True)
        path.write_text('我原来的整理方式', encoding='utf-8')
        before = self.inventory()
        self.prepare(ok=False)
        self.assertEqual(self.inventory(), before)

    def test_common_lock_blocks_board_prepare_and_state_write(self):
        state = self.init()
        with yunshu.locked(self.root / '.yunshu'):
            before = self.inventory()
            self.board(ok=False)
            self.prepare(ok=False)
            self.checkpoint(state, 'execute', ok=False)
            self.assertEqual(self.inventory(), before)
        self.prepare()

    def test_invalid_and_corrupt_task_records_are_reported_not_moved(self):
        self.init()
        bad = self.root / '.yunshu/tasks/not-valid!'
        bad.mkdir()
        (bad / 'old.json').write_text('{}', encoding='utf-8')
        (self.root / '.yunshu/tasks/empty').mkdir()
        before = {str(p): p.read_bytes() for p in bad.rglob('*') if p.is_file()}
        result = self.prepare()
        self.assertEqual({v['task'] for v in result['errors']}, {'not-valid!', 'empty'})
        self.assertEqual({str(p): p.read_bytes() for p in bad.rglob('*') if p.is_file()}, before)

    def test_path_traversal_rejected_without_writing_outside_root(self):
        for task in ('../outside', r'..\outside', 'C:outside', '/outside'):
            with self.subTest(task=task):
                before = self.inventory()
                self.task('plan', task, dict(goal='x', acceptance=['x'], project='p1'), ok=False)
                self.assertEqual(self.inventory(), before)
        state = self.init()
        external = self.base / 'outside.txt'
        external.write_text('外部文件', encoding='utf-8')
        self.checkpoint(state, 'execute', artifacts=['../outside.txt'], ok=False)
        self.assertEqual(external.read_text(encoding='utf-8'), '外部文件')

    def test_prepare_rejects_nonexistent_root_without_creating_it(self):
        missing = self.base / 'does-not-exist'
        self.call('task', 'prepare', '--root', str(missing), ok=False)
        self.assertFalse(missing.exists())

    def test_failed_replace_leaves_no_temp_files_and_retry_repairs_views(self):
        module = yunshu.task_board_module()
        api = argparse.Namespace(**vars(yunshu))
        real_replace = os.replace
        calls = []
        def fail_second(source, target):
            calls.append(str(target))
            if len(calls) == 2:
                raise OSError('injected disk failure')
            return real_replace(source, target)
        with patch.object(module.os, 'replace', side_effect=fail_second):
            with self.assertRaisesRegex(OSError, 'injected'):
                module.prepare(self.root, api)
        self.assertEqual(list(self.root.rglob('.yunshu-board-*')), [])
        self.assertFalse((self.root / '.yunshu/.yunshu.lock').exists())
        result = self.prepare()
        self.assertEqual(len(result['updated']), 2)
        self.assertEqual(self.prepare()['updated'], [])

    def test_two_real_checkpoint_processes_do_not_silently_fork(self):
        state = self.init()
        source = self.base / 'concurrent.json'
        source.write_text(json.dumps(dict(parent=state['snapshot'], phase='execute',
            summary='并发推进', next_action='继续验证'), ensure_ascii=False), encoding='utf-8')
        argv = [sys.executable, '-X', 'utf8', yunshu.__file__, 'task', 'checkpoint',
                '--root', str(self.root), '--task', 'one', '--input', str(source)]
        processes = [subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE) for _ in range(2)]
        outputs = [process.communicate(timeout=30) for process in processes]
        self.assertEqual(sorted(process.returncode for process in processes), [0, 2], outputs)
        states = yunshu.snapshots(self.root, 'one')
        self.assertEqual(len(states), 2)
        self.assertEqual(states[-1]['parent'], state['snapshot'])
        self.prepare()
        self.assertEqual(self.board()['groups']['pending'][0]['snapshot'], states[-1]['snapshot'])

    def test_board_rejects_a_concurrent_state_change_during_inspection(self):
        state = self.init()
        original = yunshu.snapshots
        changed = []
        def read_then_commit(root, task):
            result = original(root, task)
            if not changed:
                newer = dict(state, seq=1, parent=state['snapshot'], phase='blocked', summary='并发改动')
                newer.pop('snapshot')
                with yunshu.locked(root / '.yunshu'):
                    yunshu.save_snapshot(yunshu.task_dir(root, task), newer)
                changed.append(True)
            return result
        with patch.object(yunshu, 'snapshots', side_effect=read_then_commit):
            result = self.board()
        self.assertTrue(result['errors'], 'Board returned an obsolete head as current without any read-change warning')

    def test_completed_group_remains_historical_when_artifact_changes(self):
        done = self.done(self.init())
        (self.root / 'result.txt').write_text('后续新版本', encoding='utf-8')
        before = self.inventory()
        result = self.board()
        self.assertEqual(result['counts']['completed'], 1)
        self.assertIn('历史', result['notice'])
        self.task('recover', ok=False)
        self.assertEqual(self.inventory(), before)
        self.assertEqual(yunshu.snapshots(self.root, 'one')[-1]['snapshot'], done['snapshot'])

    def test_duplicate_task_init_keeps_original_state(self):
        state = self.init()
        before = self.inventory()
        self.task('plan', 'one', dict(goal='不能覆盖原目标', acceptance=['完成验收'], project='p1'), ok=False)
        self.assertEqual(self.inventory(), before)
        self.assertEqual(yunshu.snapshots(self.root, 'one')[-1]['snapshot'], state['snapshot'])

    def test_task_lock_is_reported_without_moving_task(self):
        self.init()
        directory = self.root / '.yunshu/tasks/one'
        before = {p.name: p.read_bytes() for p in directory.glob('*.json')}
        with yunshu.locked(directory):
            board = self.board()
            self.assertEqual(board['errors'][0]['task'], 'one')
            self.assertEqual(board['counts']['completed'], 0)
        self.assertEqual({p.name: p.read_bytes() for p in directory.glob('*.json')}, before)

    def test_corrupt_snapshot_is_reported_without_repairing_it(self):
        self.init()
        snapshot = next((self.root / '.yunshu/tasks/one').glob('*.json'))
        snapshot.write_text('{not valid json}', encoding='utf-8')
        before = snapshot.read_bytes()
        self.assertEqual(self.board()['errors'][0]['task'], 'one')
        self.prepare()
        self.assertEqual(snapshot.read_bytes(), before)
        self.assertIn('任务记录异常', (self.root / '.yunshu/待完成/索引.md').read_text(encoding='utf-8'))

    def test_junction_or_symlink_cannot_escape_root(self):
        outside = self.base / 'outside'
        outside.mkdir()
        (outside / 'keep.txt').write_text('不允许碰触', encoding='utf-8')
        try:
            os.symlink(outside, self.root / '.yunshu', target_is_directory=True)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f'Host does not permit symlink creation: {exc}')
        before = self.inventory(outside)
        self.prepare(ok=False)
        self.board(ok=False)
        self.assertEqual(self.inventory(outside), before)

    def test_output_folder_symlink_cannot_escape_root(self):
        outside = self.base / 'outside'
        outside.mkdir()
        (outside / 'keep.txt').write_text('不允许碰触', encoding='utf-8')
        (self.root / '.yunshu').mkdir()
        try:
            os.symlink(outside, self.root / '.yunshu/计划完成', target_is_directory=True)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f'Host does not permit symlink creation: {exc}')
        before = self.inventory(outside)
        self.prepare(ok=False)
        self.assertEqual(self.inventory(outside), before)

    def test_invalid_priority_cannot_create_a_committed_plan(self):
        for i, priority in enumerate((-1, 101, True, '5', None)):
            with self.subTest(priority=priority):
                task = f'invalid-{i}'
                self.task('plan', task, dict(goal='计划', acceptance=['验收'], project='p1', priority=priority), ok=False)
                self.assertFalse(list((self.root / '.yunshu/tasks' / task).glob('*.json')))


if __name__ == '__main__':
    unittest.main()
