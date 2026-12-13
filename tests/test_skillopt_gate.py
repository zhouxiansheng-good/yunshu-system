"""Local fixture tests for adoption accounting, separate from model evaluations."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import task_eval as ev


class SkillOptGateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.before = self.make_skill('before', 'Old workflow.')
        self.after = self.make_skill('after', 'Small candidate change.')

    def make_skill(self, name, content):
        root = self.root / name
        nested = root / 'skills' / 'fixture'
        nested.mkdir(parents=True)
        (root / 'SKILL.md').write_text('---\nmetadata:\n  version: "fixture"\n---\n', encoding='utf8')
        (nested / 'SKILL.md').write_text(content, encoding='utf8')
        return root

    def report(self, name, skill, cases, failures=(), traced=(), reasoning='medium', kinds=None):
        run = self.root / name
        ev.prepare(run, skill, cases, 'fixture-host', 'fixture-model', reasoning)
        for cid in cases:
            case = run / 'cases' / cid
            work = case / 'work'
            ev.cases.reference(cid, work, skill)
            if cid in failures:
                ev.cases.break_reference(cid, work)
            (case / 'execution.md').write_text('Fixture execution note.', encoding='utf8')
            trace = None
            if cid in traced:
                trace = Path('tool-events.jsonl')
                (case / trace).write_text('{"tool":"fixture","exit_code":1}\n', encoding='utf8')
            kind = (kinds or {}).get(cid, 'independent-agent')
            ev.record(run, cid, kind, 'Local accounting fixture.', trace)
        return Path(ev.grade(run)['report'])

    def run_cli(self, *args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = ev.main([str(arg) for arg in args])
        return code, json.loads(output.getvalue())

    def holdout_pair(self, reasoning='medium', after_failures=(), identical=False):
        cases = ['tool-status', 'readonly-audit']
        baseline = self.report('holdout-old', self.before, cases, failures=['tool-status'], reasoning=reasoning)
        candidate = self.report('holdout-new', self.before if identical else self.after, cases,
                                failures=after_failures, reasoning=reasoning)
        return baseline, candidate

    def test_gate_keeps_trace_supported_change_with_strict_holdout_gain(self):
        observed = self.report('observed', self.before, ['title-edit'], failures=['title-edit'], traced=['title-edit'])
        baseline, candidate = self.holdout_pair()
        original_skill_files = ev.skill_inventory(self.before)
        code, value = self.run_cli('gate', '--observed', observed, '--before', baseline, '--after', candidate)
        self.assertEqual(code, 0, value)
        self.assertEqual(value['decision'], 'keep')
        self.assertEqual(value['improvements'], ['tool-status'])
        self.assertEqual(value['regressions'], [])
        self.assertEqual(value['failed_development_cases'], ['title-edit'])
        self.assertEqual(value['candidate_changes'], ['skills/fixture/SKILL.md'])
        self.assertEqual(ev.skill_inventory(self.before), original_skill_files)
        report = ev.read(observed)['results']['title-edit']
        self.assertEqual(report['trace']['sha256'], report['files']['tool-events.jsonl'])

    def test_gate_rejects_no_gain_and_regression(self):
        observed = self.report('observed', self.before, ['title-edit'], failures=['title-edit'], traced=['title-edit'])
        baseline, unchanged_results = self.holdout_pair(after_failures=['tool-status'])
        worse = self.report('regression', self.after, ['tool-status', 'readonly-audit'], failures=['readonly-audit'])
        for candidate, improved, regressed in (
            (unchanged_results, [], []), (worse, ['tool-status'], ['readonly-audit']),
        ):
            with self.subTest(candidate=candidate):
                code, value = self.run_cli('gate', '--observed', observed, '--before', baseline, '--after', candidate)
                self.assertEqual(code, 1, value)
                self.assertEqual(value['decision'], 'reject')
                self.assertEqual(value['improvements'], improved)
                self.assertEqual(value['regressions'], regressed)

    def test_gate_rejects_unanchored_success_calibration_or_exposed_holdout(self):
        baseline, candidate = self.holdout_pair()
        arguments = (
            ('unanchored', ['title-edit'], ['title-edit'], [], None),
            ('passed', ['title-edit'], [], ['title-edit'], None),
            ('calibration', ['title-edit'], ['title-edit'], ['title-edit'], {'title-edit': 'reference-calibration'}),
            ('mixed', ['title-edit', 'tool-status'], ['title-edit'], ['title-edit'], None),
        )
        for name, cases, failures, traces, kinds in arguments:
            with self.subTest(name=name):
                observed = self.report(name, self.before, cases, failures, traces, kinds=kinds)
                code, value = self.run_cli('gate', '--observed', observed, '--before', baseline, '--after', candidate)
                self.assertEqual(code, 2, value)
                self.assertFalse(value['ok'])

    def test_gate_rejects_unknown_conditions_or_identical_files(self):
        observed = self.report('observed', self.before, ['title-edit'], failures=['title-edit'],
                               traced=['title-edit'], reasoning='unavailable')
        baseline, candidate = self.holdout_pair(reasoning='unavailable')
        with self.assertRaisesRegex(ValueError, 'known host'):
            ev.gate(observed, baseline, candidate)
        observed = self.report('known-observed', self.before, ['title-edit'], failures=['title-edit'],
                               traced=['title-edit'])
        baseline = self.report('known-baseline', self.before, ['tool-status'], failures=['tool-status'])
        candidate = self.report('identical', self.before, ['tool-status'])
        with self.assertRaisesRegex(ValueError, 'identical'):
            ev.gate(observed, baseline, candidate)

    def test_gate_rejects_observed_skill_mismatch_invalid_holdout_and_different_case_set(self):
        observed = self.report('observed', self.before, ['title-edit'], failures=['title-edit'], traced=['title-edit'])
        alternate = self.make_skill('alternate', 'Different old workflow.')
        other_baseline = self.report('other-baseline', alternate, ['tool-status'], failures=['tool-status'])
        candidate = self.report('candidate', self.after, ['tool-status'])
        with self.assertRaisesRegex(ValueError, 'same frozen skill'):
            ev.gate(observed, other_baseline, candidate)
        baseline = self.report('baseline', self.before, ['tool-status'], failures=['tool-status'])
        other = self.report('other-case', self.after, ['readonly-audit'])
        with self.assertRaisesRegex(ValueError, 'case set'):
            ev.gate(observed, baseline, other)
        unrun = self.root / 'holdout-unrun'
        ev.prepare(unrun, self.after, ['tool-status'], 'fixture-host', 'fixture-model', 'medium')
        with self.assertRaisesRegex(ValueError, 'invalid or calibration'):
            ev.gate(observed, baseline, Path(ev.grade(unrun)['report']))

    def test_trace_cli_rejects_wrong_scope_and_malformed_file_then_accepts_markdown(self):
        run = self.root / 'trace-run'
        cid = 'title-edit'
        ev.prepare(run, self.before, [cid], 'fixture-host', 'fixture-model', 'medium')
        case = run / 'cases' / cid
        for path in (case / 'execution.md', case / 'work' / 'trace.md', self.root / 'outside.md'):
            path.write_text('Trace text.', encoding='utf8')
        (case / 'bad.jsonl').write_text('{"tool":1}\n[]\n', encoding='utf8')
        args = ('record', '--run', run, '--case', cid, '--execution', 'independent-agent', '--note', 'Local fixture.')
        for invalid in (self.root / 'outside.md', '../trace.md', 'execution.md', 'work/trace.md', 'bad.jsonl'):
            with self.subTest(path=invalid):
                code, value = self.run_cli(*args, '--trace', invalid)
                self.assertEqual(code, 2, value)
                self.assertFalse((case / 'execution.json').exists())
        (case / 'trace.md').write_text('Command and observed exit code.', encoding='utf8')
        code, value = self.run_cli(*args, '--trace', case / 'trace.md')
        self.assertEqual(code, 0, value)
        self.assertEqual(ev.read(case / 'execution.json')['trace']['path'], 'trace.md')

    def test_changed_trace_invalidates_current_and_prior_report(self):
        observed = self.report('observed', self.before, ['title-edit'], failures=['title-edit'], traced=['title-edit'])
        run = self.root / 'observed'
        trace = run / 'cases' / 'title-edit' / 'tool-events.jsonl'
        trace.write_text('{"tool":"fixture","exit_code":0}\n', encoding='utf8')
        with self.assertRaisesRegex(ValueError, 'evidence drift'):
            ev.verify_report(observed)
        result = ev.read(Path(ev.grade(run)['report']))['results']['title-edit']
        self.assertEqual(result['status'], 'invalid')
        self.assertIn('Trace evidence drift', result['error'])

    def test_nested_skill_drift_and_legacy_manifest_upgrade_path(self):
        legacy_run = self.root / 'legacy'
        legacy_suite = {'version': 'old-fixture'}
        with patch.object(ev, 'suite', return_value=legacy_suite):
            ev.prepare(legacy_run, self.before, ['title-edit'], 'fixture-host', 'fixture-model', 'medium')
            path = legacy_run / 'run.json'
            legacy = ev.read(path)
            del legacy['skill_inventory_version']
            legacy['skill_files'] = ev.skill_inventory(self.before, version=1)
            path.write_text(json.dumps(legacy), encoding='utf8')
            work = legacy_run / 'cases' / 'title-edit' / 'work'
            ev.cases.reference('title-edit', work, self.before)
            (work.parent / 'execution.md').write_text('Legacy fixture.', encoding='utf8')
            ev.record(legacy_run, 'title-edit', 'independent-agent', 'Legacy receipt.')
            old_report = Path(ev.grade(legacy_run)['report'])
        old_digest = ev.digest(old_report)
        report = ev.grade(legacy_run, old_report, 'Legacy report recheck.')
        self.assertTrue(report['all_agent_passed'])
        self.assertEqual(ev.digest(old_report), old_digest)
        observed = self.report('observed', self.before, ['title-edit'], failures=['title-edit'], traced=['title-edit'])
        (self.before / 'skills' / 'fixture' / 'SKILL.md').write_text('Drift.', encoding='utf8')
        with self.assertRaisesRegex(ValueError, 'Skill changed'):
            ev.verify_report(observed)
        ev.verify_report(old_report, allow_suite_change=True)


if __name__ == '__main__':
    unittest.main()
