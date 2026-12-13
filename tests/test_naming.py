"""One naming contract: code, project check, residue round trip and resume tickets."""
import contextlib
import importlib.util
import io
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from test_runtime import yunshu


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


SKILL = Path(yunshu.__file__).resolve().parents[1]
naming = load(SKILL / 'scripts' / 'naming.py', 'naming_under_test')
validator = load(SKILL / 'scripts' / 'validate_skill.py', 'validator_under_test')


class ContractTests(unittest.TestCase):
    def test_commands_and_documents_share_one_contract(self):
        board = load(SKILL / 'scripts' / 'task_board.py', 'board_under_test')
        self.assertEqual(dict(naming.GROUPS), board.GROUPS)
        self.assertEqual(tuple(yunshu.PHASES), tuple(naming.PHASES))
        self.assertEqual(yunshu.NAMING.signature(), naming.signature())
        self.assertEqual(naming.group_of('queued'), 'planned')
        self.assertEqual(naming.group_of('blocked'), 'pending')
        for role in ('handbook', 'feature-index'):
            self.assertTrue(naming.check_role(role), role)
        self.assertFalse(naming.check_role('Handbook'))
        self.assertFalse(naming.check_role(''))

    def test_packaged_documents_pin_the_current_signature(self):
        errors, _ = validator.contract_check(SKILL)
        self.assertEqual(errors, [])

    def test_contract_is_machine_readable_and_stable(self):
        contract = naming.contract()
        self.assertEqual(contract['schema'], naming.SCHEMA)
        self.assertEqual(contract['evidence_kinds'], list(naming.EVIDENCE_KINDS))
        self.assertEqual(contract['resume_fields'], list(naming.RESUME_FIELDS))
        self.assertEqual(contract['homes']['review'], '.yunshu/待核对')
        self.assertEqual(naming.signature(), naming.signature())


class ScanTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        (self.root / '.yunshu' / 'tasks' / 'one').mkdir(parents=True)
        (self.root / '.yunshu' / 'tasks' / 'one' / '1.input').write_text('{}', encoding='utf-8')

    def kinds(self, root=None):
        return {item['kind']: item for item in naming.scan(root or self.root)['violations']}

    def test_loose_files_undeclared_dirs_and_task_residue_are_reported(self):
        home = self.root / '.yunshu'
        (home / 'spec-0.md').write_text('# 旧草稿\n', encoding='utf-8')
        (home / 'round-26-raw').mkdir()
        (home / '待完成').mkdir()
        kinds = self.kinds()
        self.assertIn('state_root_file', kinds)
        self.assertIn('state_dir_undeclared', kinds)
        self.assertIn('task_residue', kinds)
        self.assertIn('task_id_legacy', kinds)
        self.assertEqual(kinds['state_root_file']['severity'], 'advisory')
        self.assertNotIn('.yunshu/待完成', [item['path'] for item in naming.scan(self.root)['violations']])

    def test_scan_reads_names_only_and_writes_nothing(self):
        before = sorted(p.name for p in self.root.rglob('*'))
        naming.scan(self.root)
        self.assertEqual(before, sorted(p.name for p in self.root.rglob('*')))


class ProjectFixture(unittest.TestCase):
    """A real project root with its own library-free state."""

    task = '20261015T120000Z-0123456789abcdef0123456789abcdef'

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.root = self.base / 'project'
        self.root.mkdir()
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

    def task_call(self, action, data=None, ok=True, task=None, *extra):
        return self.call('task', action, '--root', str(self.root), '--task', task or self.task, *extra, data=data, ok=ok)

    def init(self, task=None, queued=False, **overrides):
        data = dict(goal='整理归档测试', acceptance=['三类入口可重建'], project='p1', domains=['software'],
                    authorization='本地实现与验证')
        data.update(overrides)
        return self.task_call('plan' if queued else 'init', data=data, task=task or self.task)

    def board(self):
        return self.call('task', 'board', '--root', str(self.root))

    def inventory(self):
        return {p.relative_to(self.root).as_posix(): p.read_bytes()
                for p in self.root.rglob('*') if p.is_file()}

    def loose(self, name, text='# 说明\n'):
        path = self.root / '.yunshu' / name
        path.write_text(text, encoding='utf-8')
        return path


class TidyTests(ProjectFixture):
    def test_report_is_read_only_and_only_unreferenced_files_move(self):
        self.init(rejected=[{'option': '把结论写进附录', 'reason': '依据见 .yunshu/keep.md',
                            'revisit_when': '附录需要单独发布'}])
        kept = self.loose('keep.md', '# 被快照引用\n')
        moved = self.loose('spec-0.md')
        report = self.call('task', 'tidy', '--root', str(self.root))
        self.assertFalse(report['applied'])
        self.assertIsNone(report['manifest'])
        self.assertFalse((self.root / '.yunshu' / '待核对').exists())
        self.assertTrue(kept.exists() and moved.exists())
        self.assertEqual([item['path'] for item in report['kept']], ['.yunshu/keep.md'])
        self.assertEqual([item['path'] for item in report['moves']], ['.yunshu/spec-0.md'])
        self.assertIn('--apply', report['next'])

    def test_apply_moves_with_a_manifest_and_restore_returns_the_file(self):
        self.init()
        path = self.loose('spec-0.md')
        digest = path.read_bytes()
        applied = self.call('task', 'tidy', '--root', str(self.root), '--apply')
        self.assertTrue(applied['applied'])
        self.assertEqual(applied['moved'], ['.yunshu/spec-0.md'])
        self.assertFalse(path.exists())
        manifest = self.root / applied['manifest']
        self.assertTrue(manifest.is_file())
        record = json.loads(manifest.read_text(encoding='utf-8'))
        self.assertEqual(record['schema'], 'yunshu-tidy/1')
        self.assertEqual(record['moved'][0]['from'], '.yunshu/spec-0.md')
        restored = self.call('task', 'tidy', '--root', str(self.root), '--restore', applied['manifest'])
        self.assertEqual(restored['restored'], ['.yunshu/spec-0.md'])
        self.assertEqual(restored['refused'], [])
        self.assertEqual(path.read_bytes(), digest)

    def test_restore_refuses_to_overwrite_and_reports_the_reason(self):
        self.init()
        path = self.loose('spec-0.md')
        applied = self.call('task', 'tidy', '--root', str(self.root), '--apply')
        path.write_text('# 新的同名文件\n', encoding='utf-8')
        restored = self.call('task', 'tidy', '--root', str(self.root), '--restore', applied['manifest'])
        self.assertEqual(restored['restored'], [])
        self.assertEqual(restored['refused'][0]['path'], '.yunshu/spec-0.md')
        self.assertIn('未覆盖', restored['refused'][0]['reason'])

    def test_tidy_rebuilds_the_three_entry_folders(self):
        self.init()
        self.init(task='20261016T120000Z-0123456789abcdef0123456789abcdef', queued=True)
        report = self.call('task', 'tidy', '--root', str(self.root))
        self.assertEqual(report['counts'], {'planned': 1, 'pending': 1, 'completed': 0})
        for folder in naming.GROUPS.values():
            self.assertTrue((self.root / '.yunshu' / folder / '索引.md').is_file(), folder)
        board = self.board()
        self.assertEqual(board['contract']['seen']['loose_files'], 0)
        compact = yunshu.task_board_module().compact(board)
        self.assertIn('residue', compact)
        self.assertEqual(compact['housekeeping'], 'none')
        (self.root / '.yunshu' / 'spec-0.md').write_text('# 残件\n', encoding='utf-8')
        self.assertEqual(yunshu.task_board_module().compact(self.board())['housekeeping'], 'task tidy')

    def test_naming_command_reports_without_writing(self):
        self.init()
        output = io.StringIO()
        before = self.inventory()
        with contextlib.redirect_stdout(output):
            status = yunshu.main(['naming', '--root', str(self.root)])
        self.assertEqual(status, 0)
        result = json.loads(output.getvalue())
        self.assertEqual(result['signature'], naming.signature())
        self.assertIn('check', result)
        self.assertEqual(self.inventory(), before)
        read_only = io.StringIO()
        with contextlib.redirect_stdout(read_only):
            yunshu.main(['naming'])
        self.assertNotIn('check', json.loads(read_only.getvalue()))


class ResumeTests(ProjectFixture):
    def test_fork_seals_its_own_state(self):
        parent = self.init()
        result = self.call('task', 'recover', '--root', str(self.root), '--task', self.task, '--fork-to', 'forked')
        fork = result['state']
        self.assertNotEqual(fork['resume_digest'], parent['resume_digest'])
        self.assertEqual(fork['resume_digest'], result['resume_digest'])
        self.assertEqual(fork['state_gaps'], naming.state_gaps(fork))
        self.assertTrue(self.call('task', 'replay', '--root', str(self.root), '--task', 'forked')['consistent'])

    def test_gaps_are_reported_without_blocking_the_task(self):
        state = self.init(authorization='')
        self.assertFalse(state['state_complete'])
        self.assertEqual([gap['field'] for gap in state['state_gaps']], ['authorization'])
        self.assertTrue(state['resume_digest'])
        complete = self.init(task='20261017T120000Z-0123456789abcdef0123456789abcdef')
        self.assertTrue(complete['state_complete'])
        self.assertEqual(complete['state_gaps'], [])

    def test_ticket_is_stable_and_replay_reports_gaps(self):
        state = self.init(authorization='')
        recovered = self.task_call('recover')
        self.assertEqual(recovered['resume_digest'], state['resume_digest'])
        self.assertFalse(recovered['state_complete'])
        self.assertIn('resumed_from', recovered['ticket_rule'])
        replayed = self.task_call('replay')
        self.assertEqual(replayed['resume_digest'], state['resume_digest'])
        self.assertTrue(replayed['consistent'])
        self.assertEqual([gap['field'] for gap in replayed['state_gaps']], ['authorization'])
        failed = self.call('task', 'replay', '--root', str(self.root), '--task', self.task,
                           '--expect', '0' * 64, ok=False)
        self.assertIn('Resume ticket mismatch', failed['error'])

    def test_checkpoint_accepts_only_the_handed_over_ticket(self):
        state = self.init()
        ticket = self.task_call('recover')['resume_digest']
        self.task_call('checkpoint', data=dict(parent=state['snapshot'], phase='execute', summary='开始',
                                               next_action='实现', resumed_from='f' * 64), ok=False)
        moved = self.task_call('checkpoint', data=dict(parent=state['snapshot'], phase='execute', summary='开始',
                                                      next_action='实现', resumed_from=ticket))
        self.assertEqual(moved['phase'], 'execute')
        self.assertTrue(moved['resume_digest'])
        self.assertNotEqual(moved['resume_digest'], state['resume_digest'])

    def test_ticket_changes_when_a_ruled_out_option_is_added(self):
        state = self.init()
        first = state['resume_digest']
        moved = self.task_call('checkpoint', data=dict(parent=state['snapshot'], phase='execute', summary='开始',
                                                      next_action='实现',
                                                      rejected=[{'option': '先写全量文档', 'reason': '与当前目标无关'}]))
        self.assertNotEqual(moved['resume_digest'], first)
        replayed = self.task_call('replay')
        self.assertTrue(replayed['consistent'])
        self.assertEqual(replayed['snapshot'], moved['snapshot'])


class TidySafetyTests(ProjectFixture):
    def apply(self, ok=True):
        return self.call('task', 'tidy', '--root', str(self.root), '--apply', ok=ok)

    def restore(self, manifest, ok=True):
        return self.call('task', 'tidy', '--root', str(self.root), '--restore', manifest, ok=ok)

    def manifest(self):
        files = list((self.root / naming.REVIEW_HOME).glob('*/manifest.json'))
        self.assertEqual(len(files), 1)
        return files[0].relative_to(self.root).as_posix()

    def test_manifest_named_residue_round_trips(self):
        self.init()
        p = self.loose('manifest.json', '{"note":"original"}')
        before = p.read_bytes()
        result = self.apply()
        self.assertIn('.yunshu/manifest.json', result['moved'])
        self.assertIn('/files/manifest.json', json.loads((self.root / result['manifest']).read_text(encoding='utf-8'))['moved'][0]['to'])
        self.restore(result['manifest'])
        self.assertEqual(p.read_bytes(), before)

    def test_batches_are_unique_and_fixed_collision_never_moves_again(self):
        self.init()
        self.assertNotEqual(yunshu._tidy_batch(), yunshu._tidy_batch())
        batch = yunshu._tidy_batch()
        with patch.object(yunshu, '_tidy_batch', return_value=batch):
            self.loose('first.md')
            first = self.apply()
            second = self.loose('second.md')
            self.apply(ok=False)
            self.assertTrue(second.is_file())
        self.restore(first['manifest'])
        self.assertTrue((self.root / '.yunshu/first.md').is_file())

    def test_journal_failure_leaves_original(self):
        self.init()
        source = self.loose('first.md')
        real = yunshu.atomic_json
        def fail_journal(path, *args, **kwargs):
            if path.name == 'manifest.json':
                raise OSError('simulated disk failure')
            return real(path, *args, **kwargs)
        with patch.object(yunshu, 'atomic_json', side_effect=fail_journal):
            self.apply(ok=False)
        self.assertTrue(source.is_file())

    def test_partial_failure_keeps_journal_and_restores(self):
        self.init()
        a, b = self.loose('a.md'), self.loose('b.md')
        real = yunshu._tidy_move
        def fail_second(root, source, target, expected):
            if source.endswith('/b.md'):
                raise OSError('simulated move failure')
            return real(root, source, target, expected)
        with patch.object(yunshu, '_tidy_move', side_effect=fail_second):
            failed = self.apply(ok=False)
        self.assertIn('Restore journal:', failed['error'])
        self.assertFalse(a.exists())
        self.assertTrue(b.exists())
        report = self.restore(self.manifest())
        self.assertEqual(report['refused'], [])
        self.assertTrue(a.is_file() and b.is_file())
        self.assertEqual(self.restore(self.manifest())['refused'], [])

    def test_crash_between_link_and_unlink_is_recoverable(self):
        self.init()
        source = self.loose('a.md')
        original_unlink = Path.unlink
        def fail_unlink(path, *args, **kwargs):
            if path == source:
                raise OSError('simulated unlink failure')
            return original_unlink(path, *args, **kwargs)
        with patch.object(Path, 'unlink', new=fail_unlink):
            self.apply(ok=False)
        self.assertTrue(source.is_file())
        result = self.restore(self.manifest())
        self.assertEqual(result['refused'], [])
        self.assertTrue(source.is_file())

    def test_valid_unicode_escaped_snapshot_protects_reference(self):
        name = '计划.md'
        state = self.init(rejected=[{'option': 'remove', 'reason': 'See .yunshu/' + name}])
        p = self.loose(name)
        snapshot = next((self.root / '.yunshu/tasks' / self.task).glob('*.json'))
        snapshot.write_text(json.dumps(json.loads(snapshot.read_text(encoding='utf-8')), ensure_ascii=True), encoding='utf-8')
        self.assertEqual(self.task_call('recover')['state']['snapshot'], state['snapshot'])
        result = self.apply()
        self.assertEqual(result['moved'], [])
        self.assertEqual(result['kept'][0]['path'], '.yunshu/' + name)
        self.assertTrue(p.is_file())

    def test_unreadable_or_oversized_reference_blocks_moves(self):
        self.init()
        p = self.loose('a.md')
        reference = self.root / '.yunshu/project/reference.json'
        reference.parent.mkdir()
        for content in ('{invalid', json.dumps({'note': 'x' * 2_000_001})):
            with self.subTest(content_size=len(content)):
                reference.write_text(content, encoding='utf-8')
                result = self.apply()
                self.assertTrue(result['reference_issues'])
                self.assertEqual(result['moved'], [])
                self.assertTrue(p.is_file())

    def test_percent_encoded_and_literal_percent_names_both_protected(self):
        self.init(rejected=[{'option': 'remove', 'reason': 'See .yunshu/plan%20draft.md'}])
        literal = self.loose('plan%20draft.md')
        decoded = self.loose('plan draft.md')
        result = self.apply()
        self.assertEqual(result['moved'], [])
        self.assertTrue(literal.is_file() and decoded.is_file())

    def test_restore_validates_all_records_before_moving(self):
        self.init()
        self.loose('a.md'); self.loose('b.md')
        result = self.apply()
        manifest = self.root / result['manifest']
        data = json.loads(manifest.read_text(encoding='utf-8'))
        original = manifest.read_text(encoding='utf-8')
        for field, value in [('from', '../outside.txt'), ('to', '../outside.txt'),
                             ('from', '.yunshu/tasks/stolen.json'), ('to', '.yunshu/other.md')]:
            changed = json.loads(original)
            changed['moved'][1][field] = value
            manifest.write_text(json.dumps(changed), encoding='utf-8')
            self.restore(result['manifest'], ok=False)
            self.assertFalse((self.root / '.yunshu/a.md').exists())
        data['root'] = str(self.base)
        manifest.write_text(json.dumps(data), encoding='utf-8')
        self.restore(result['manifest'], ok=False)
        manifest.write_text(original, encoding='utf-8')
        self.restore(result['manifest'])

    def test_restore_obeys_project_lock_and_refuses_changed_archive(self):
        self.init(); self.loose('a.md')
        result = self.apply()
        with yunshu.locked(self.root / '.yunshu'):
            self.restore(result['manifest'], ok=False)
        data = json.loads((self.root / result['manifest']).read_text(encoding='utf-8'))
        (self.root / data['moved'][0]['to']).write_text('changed', encoding='utf-8')
        self.assertTrue(self.restore(result['manifest'])['refused'])
        self.assertFalse((self.root / '.yunshu/a.md').exists())

    def test_destination_created_concurrently_is_not_overwritten(self):
        self.init(); source = self.loose('a.md')
        real = os.link
        occupied = []
        def compete(src, dst, **kwargs):
            Path(dst).write_text('another writer', encoding='utf-8')
            occupied.append(Path(dst))
            return real(src, dst, **kwargs)
        with patch.object(yunshu.os, 'link', side_effect=compete):
            self.apply(ok=False)
        self.assertTrue(source.is_file())
        self.assertEqual(occupied[0].read_text(encoding='utf-8'), 'another writer')

    def test_linked_loose_file_is_kept(self):
        self.init()
        outside = self.base / 'outside.txt'; outside.write_text('outside', encoding='utf-8')
        link = self.root / '.yunshu/linked.txt'
        try:
            link.symlink_to(outside)
        except OSError as exc:
            self.skipTest(str(exc))
        result = self.apply()
        self.assertEqual(result['moved'], [])
        self.assertTrue(outside.is_file())

    def test_legacy_batch_can_be_restored(self):
        self.init()
        batch = '20261015T120000Z'
        review = self.root / naming.REVIEW_HOME / batch
        review.mkdir(parents=True)
        content = b'old residue'; (review/'a.md').write_bytes(content)
        manifest = review/'manifest.json'
        manifest.write_text(json.dumps({'schema':'yunshu-tidy/1','root':str(self.root),'batch':batch,
            'moved':[{'from':'.yunshu/a.md','to':(review/'a.md').relative_to(self.root).as_posix(),
                      'sha256':hashlib.sha256(content).hexdigest()}]}), encoding='utf-8')
        self.restore(manifest.relative_to(self.root).as_posix())
        self.assertEqual((self.root/'.yunshu/a.md').read_bytes(), content)


class BriefSyncSafetyTests(unittest.TestCase):
    def test_sync_leaves_stale_summary_unapproved_and_returns_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'scripts').mkdir(); (root/'references').mkdir()
            for name in ('naming.py', 'yunshu.py'):
                shutil.copyfile(SKILL/'scripts'/name, root/'scripts'/name)
            shutil.copyfile(SKILL/'references/naming.md', root/'references/naming.md')
            body = '# Task\nNever moves files.'
            old_hash = hashlib.sha256(body.encode()).hexdigest()
            sample = root/'sample.md'
            text = '<!-- yunshu-summary:'+old_hash+' -->\nOnly reports; never moves files.\n<!-- /yunshu-summary -->\n# Task\nMoves files.'
            sample.write_text(text, encoding='utf-8')
            validator.sync_generated(root)
            self.assertEqual(sample.read_text(encoding='utf-8'), text)
            self.assertEqual(validator.brief_coverage(root)[0]['stale'], 1)
            proc = subprocess.run([sys.executable, '-X', 'utf8', '-B', str(SKILL/'scripts/validate_skill.py'), '--root', str(root), '--sync'], capture_output=True, text=True, encoding='utf-8')
            self.assertNotEqual(proc.returncode, 0)
            self.assertFalse(json.loads(proc.stdout)['ok'])
            self.assertEqual(sample.read_text(encoding='utf-8'), text)

    def test_generated_group_entries_use_help_not_shell_pipes(self):
        for name, entry in validator.command_surface(SKILL).items():
            if entry['children']:
                line = validator.usage_line(name, entry)
                self.assertTrue(line.endswith(' --help'))
                self.assertNotIn('|', line)


if __name__ == '__main__':
    unittest.main()
