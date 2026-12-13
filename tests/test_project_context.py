"""Project boundaries and support behavior through the real CLI dispatcher."""
import contextlib
import io
import json
import shutil
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from test_runtime import yunshu


class ProjectContextTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.root = self.base / 'project'
        self.root.mkdir()
        self.library = self.base / 'library'
        self.counter = 0

    def call(self, *args, data=None, ok=True):
        args = list(args)
        if data is not None:
            self.counter += 1
            path = self.base / f'input-{self.counter}.json'
            path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
            args += ['--input', str(path)]
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = yunshu.main(args)
        result = json.loads(output.getvalue())
        self.assertEqual(code, 0 if ok else 2, result)
        return result

    def profile(self, **overrides):
        return dict(purpose='Keep this small tool useful', success=['Preserves source data'],
                    constraints=['Offline only'], non_goals=['No hosted platform'],
                    focus='sustain', focus_reason='Existing useful tool',
                    reason='Adopt current project', **overrides)

    def init(self, data=None, project='p1', ok=True):
        return self.call('project', 'init', '--root', str(self.root), '--project', project,
                         data=data or self.profile(), ok=ok)

    def show(self, *extra, ok=True):
        return self.call('project', 'show', '--root', str(self.root), *extra, ok=ok)

    def update(self, parent, ok=True, **changes):
        return self.call('project', 'update', '--root', str(self.root),
                         data=dict(parent=parent, reason='Actual new finding', **changes), ok=ok)

    def start(self, *extra, project='p1', ok=True):
        return self.call('start', '--root', str(self.root), '--library', str(self.library),
                         '--project', project, '--domain', 'software', '--query', 'maintain tool',
                         '--offline', *extra, ok=ok)

    def observation(self, **overrides):
        row = dict(id='data', area='Input preservation', status='verified', finding='Checked source bytes',
                   evidence=['tool.py', 'check.txt'], recheck_when='Implementation or environment changes')
        return {**row, **overrides}

    def files(self):
        (self.root / 'tool.py').write_text('original implementation', encoding='utf-8')
        (self.root / 'check.txt').write_text('observed original output', encoding='utf-8')

    def task(self, name='t1', project='p1', ok=True):
        return self.call('task', 'init', '--root', str(self.root), '--task', name,
                         data=dict(goal='Maintain tool', acceptance=['Preserves source data'], project=project), ok=ok)

    def test_init_show_and_partial_update_keep_immutable_history(self):
        first = self.init()['profile']
        folder = self.root / '.yunshu/project'
        original = {p.name: p.read_bytes() for p in folder.glob('*.json')}
        changed = self.update(first['snapshot'], purpose='Continue the useful tool')['profile']
        self.assertEqual(changed['seq'], 1)
        self.assertEqual(changed['parent'], first['snapshot'])
        self.assertEqual(changed['constraints'], ['Offline only'])
        self.assertEqual(changed, self.show()['profile'])
        self.assertEqual(len(list(folder.glob('*.json'))), 2)
        for name, raw in original.items():
            self.assertEqual((folder / name).read_bytes(), raw)
        self.assertFalse((folder / '.yunshu.lock').exists())

    def test_stale_parent_noop_and_duplicate_init_do_not_add_versions(self):
        first = self.init()['profile']
        self.update(first['snapshot'], focus='deliver')
        self.update(first['snapshot'], purpose='stale attempt', ok=False)
        latest = self.show()['profile']
        self.update(latest['snapshot'], ok=False)
        self.init(ok=False)
        self.assertEqual(len(list((self.root / '.yunshu/project').glob('*.json'))), 2)

    def test_unregistered_start_and_missing_show_are_read_only(self):
        result = self.start()
        self.assertEqual(result['project_context']['state'], 'unregistered')
        self.show(ok=False)
        self.assertEqual(list(self.root.iterdir()), [])
        self.assertFalse(self.library.exists())

    def test_registered_reads_preserve_all_file_bytes(self):
        self.init()
        before = {str(p):p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        self.show()
        result = self.start('--mode', 'review')
        self.assertEqual(result['project_context']['support']['attention'], 'maintain')
        self.assertEqual(before, {str(p):p.read_bytes() for p in self.root.rglob('*') if p.is_file()})

    def test_focus_can_move_both_ways_without_score_or_automatic_promotion(self):
        result = self.init()['profile']
        for focus, attention in [('explore','experiment'), ('deliver','deliver'), ('sustain','maintain'), ('retire','close'), ('deliver','deliver')]:
            result = self.update(result['snapshot'], focus=focus)['profile']
            context = self.start()['project_context']
            self.assertEqual(context['support']['attention'], attention)
            self.assertEqual(context['focus'], focus)
            self.assertNotIn('score', context)

    def test_verified_requires_evidence_and_actual_dependencies_detect_drift(self):
        self.init(self.profile(observations=[self.observation(evidence=[])]), ok=False)
        self.files()
        first = self.init(self.profile(knowledge=['tool.py'], observations=[self.observation()]))['profile']
        (self.root / 'tool.py').write_text('changed implementation', encoding='utf-8')
        result = self.show()
        self.assertEqual(result['observations'][0]['status'], 'verified')
        self.assertEqual(result['observations'][0]['effective_status'], 'stale')
        self.assertEqual(result['stale_files'], ['tool.py'])
        self.assertEqual(self.start()['project_context']['support']['attention'], 'revalidate')
        second = self.update(first['snapshot'], purpose='Changed aim')['profile']
        self.assertEqual(second['knowledge'], first['knowledge'])
        self.assertEqual(second['observations'], first['observations'])
        self.assertEqual(self.show()['observations'][0]['effective_status'], 'stale')

    def test_explicit_revalidation_rebinds_but_missing_file_stays_stale(self):
        self.files()
        first = self.init(self.profile(observations=[self.observation()]))['profile']
        (self.root / 'tool.py').write_text('rechecked new implementation', encoding='utf-8')
        self.update(first['snapshot'], observations=[self.observation(finding='Rechecked after the change')])
        self.assertEqual(self.show()['observations'][0]['effective_status'], 'verified')
        (self.root / 'check.txt').unlink()
        self.assertEqual(self.show()['observations'][0]['effective_status'], 'stale')

    def test_actual_risk_and_unknown_produce_different_support(self):
        # Uncertainty is a candidate to match against the current task, not a forced experiment.
        for status, attention in [('at_risk','stabilize'), ('unknown','maintain'), ('developing','maintain'), ('not_applicable','maintain')]:
            with self.subTest(status=status):
                root = self.base / status
                root.mkdir()
                self.root = root
                self.init(self.profile(observations=[self.observation(status=status, evidence=[])]))
                self.assertEqual(self.start()['project_context']['support']['attention'], attention)

    def test_intervention_is_data_and_can_be_ended_explicitly(self):
        intervention = dict(need='Current defect', action='create should-not-exist.txt',
                            success_signal='Original input retained', stop_when='Minimal repair verified',
                            budget='One local repair', review_when='After verification')
        first = self.init(self.profile(intervention=intervention))['profile']
        self.assertEqual(self.start()['project_context']['intervention'], intervention)
        self.assertFalse((self.root / 'should-not-exist.txt').exists())
        self.update(first['snapshot'], intervention=None)
        self.assertIsNone(self.show()['profile']['intervention'])

    def test_project_id_is_checked_on_start_task_init_and_show(self):
        self.init()
        self.start(project='p2', ok=False)
        self.task(project='p2', ok=False)
        self.show('--project', 'p2', ok=False)
        self.assertFalse((self.root / '.yunshu/tasks').exists())
        self.task()
        recovered = self.call('task', 'recover', '--root', str(self.root), '--task', 't1')
        self.assertEqual(recovered['project_context']['project'], 'p1')
        self.assertEqual(self.show()['profile']['focus'], 'sustain')

    def test_existing_tasks_adopt_only_the_same_project_identity(self):
        self.task()
        self.init(project='p2', ok=False)
        self.init()

    def test_old_task_and_start_remain_compatible_without_profile(self):
        self.task()
        recovered = self.call('task', 'recover', '--root', str(self.root), '--task', 't1')
        self.assertNotIn('project_context', recovered)
        result = self.call('start', '--library', str(self.library), '--project', 'p1', '--query', 'maintain', '--offline')
        self.assertNotIn('project_context', result)
        self.assertFalse((self.root / '.yunshu/project').exists())

    def test_copied_profile_fails_closed_for_another_root(self):
        self.init()
        other = self.base / 'copy'
        shutil.copytree(self.root, other)
        self.call('project', 'show', '--root', str(other), ok=False)

    def test_corrupt_history_and_missing_parent_are_rejected(self):
        first = self.init()['profile']
        self.update(first['snapshot'], focus='deliver')
        path = sorted((self.root / '.yunshu/project').glob('*.json'))[0]
        original = path.read_bytes()
        data = json.loads(original)
        data['purpose'] = 'tampered'
        path.write_text(json.dumps(data), encoding='utf-8')
        self.show(ok=False)
        path.write_bytes(original)
        path.unlink()
        self.show(ok=False)

    def test_failed_write_keeps_previous_head_and_releases_lock(self):
        first = self.init()['profile']
        with patch.object(yunshu.os, 'replace', side_effect=OSError('simulated disk failure')):
            self.update(first['snapshot'], focus='deliver', ok=False)
        self.assertEqual(self.show()['profile']['snapshot'], first['snapshot'])
        self.assertFalse((self.root / '.yunshu/project/.yunshu.lock').exists())
        self.update(first['snapshot'], focus='deliver')

    def test_lock_refuses_concurrent_writer(self):
        first = self.init()['profile']
        lock = self.root / '.yunshu/project/.yunshu.lock'
        lock.write_text('another writer', encoding='utf-8')
        self.update(first['snapshot'], focus='deliver', ok=False)
        self.assertEqual(lock.read_text(encoding='utf-8'), 'another writer')
        self.assertEqual(self.show()['profile']['snapshot'], first['snapshot'])

    def test_invalid_fields_paths_and_overlarge_context_are_rejected(self):
        cases = [dict(extra='unknown'), dict(focus='adult'), dict(success=[]),
                 dict(knowledge=['../secret.txt']), dict(knowledge=['missing.txt']),
                 dict(intervention={'action':'repair'}), dict(purpose='x'*10001),
                 dict(observations=[self.observation(status='great', evidence=[])]),
                 dict(observations=[self.observation(status='unknown', evidence=[])]*2)]
        for changes in cases:
            with self.subTest(changes=str(changes)[:100]):
                self.init({**self.profile(), **changes}, ok=False)
        self.assertEqual(list((self.root / '.yunshu/project').glob('*.json')), [])

    def test_budget_cannot_silently_cut_project_constraints(self):
        self.init()
        context = self.start()['project_context']
        self.assertEqual(context['constraints'], ['Offline only'])
        result = self.start('--max-chars', '100', ok=False)
        self.assertNotIn('project_context', result)
        self.assertIn('No partial rules', result['error'])

    def test_local_capture_stays_in_its_project_in_shared_library(self):
        self.init()
        data = dict(type='workflow', key='local-rule', domains=['software'], triggers=['maintain'],
                    exclude=[], instruction='Keep this project offline', exceptions=[],
                    basis='Local candidate, not validated yet', evidence=[])
        card = self.call('learn','capture','--root',str(self.root),'--library',str(self.library),'--local',data=data)['card']
        self.assertEqual(card['scope'], 'project:p1')
        for project, expected in [('p1',[card['id']]),('p2',[])]:
            result = self.call('learn','recall','--library',str(self.library),'--project',project,
                               '--domain','software','--query','maintain','--include-candidates','--offline')
            self.assertEqual([c['id'] for c in result['cards']], expected)
        before = (self.library / 'library.json').read_bytes()
        for scope in ['global','domain:software','project:p2']:
            self.call('learn','capture','--root',str(self.root),'--library',str(self.library),'--local',
                      data={**data,'scope':scope},ok=False)
        self.assertEqual((self.library / 'library.json').read_bytes(), before)
        self.assertEqual(self.start()['trial'][0]['id'], card['id'])

    def test_local_capture_requires_explicitly_registered_project(self):
        self.call('learn','capture','--root',str(self.root),'--library',str(self.library),'--local',data={},ok=False)
        self.assertFalse(self.library.exists())
        self.assertEqual(list(self.root.iterdir()), [])

    def test_missing_task_recovery_never_creates_state_or_lock(self):
        self.call('task','recover','--root',str(self.root),'--task','missing',ok=False)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_recovery_works_without_any_write_capability(self):
        self.init()
        self.task()
        with patch.object(yunshu, 'locked', side_effect=AssertionError('Read attempted a write lock')):
            result = self.call('task','recover','--root',str(self.root),'--task','t1')
        self.assertEqual(result['state']['project'], 'p1')

    def test_project_init_cannot_race_a_checked_task_identity(self):
        request = self.base / 'task-request.json'
        request.write_text(json.dumps(dict(goal='Work', acceptance=['Works'],project='p1')),encoding='utf-8')
        task_args = yunshu.parser().parse_args(['task','init','--root',str(self.root),'--task','t1','--input',str(request)])
        entered, release = threading.Event(), threading.Event()
        original = yunshu.project_module().current
        errors = []
        def paused(*args, **kwargs):
            result = original(*args, **kwargs)
            if threading.current_thread().name == 'identity-writer':
                entered.set()
                if not release.wait(5):
                    raise RuntimeError('Test synchronization timed out')
            return result
        def writer():
            try: yunshu.task_init(task_args)
            except Exception as exc: errors.append(exc)
        with patch.object(yunshu.project_module(), 'current', side_effect=paused):
            thread = threading.Thread(target=writer,name='identity-writer')
            thread.start()
            try:
                self.assertTrue(entered.wait(5))
                self.init(project='p2',ok=False)
            finally:
                release.set()
                thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertEqual(errors, [])
        self.init(project='p2',ok=False)
        self.init(project='p1')
        self.assertEqual(self.call('task','recover','--root',str(self.root),'--task','t1')['state']['project'],'p1')


if __name__ == '__main__':
    unittest.main()
