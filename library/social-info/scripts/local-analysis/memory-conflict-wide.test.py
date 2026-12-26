#!/usr/bin/env python3
"""只用臨時筆記、合成 Git 紀錄及本機回件。不載入讀者的接線。"""
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock, patch

SCRIPT = Path(__file__).with_name('memory-conflict-wide.py').resolve()
spec = importlib.util.spec_from_file_location('wide', SCRIPT)
wide = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wide)


def stream(text, finish='stop'):
    yield b'data: ' + json.dumps({'choices': [{'delta': {'content': text}}]}).encode()
    yield b'data: ' + json.dumps({'choices': [{'finish_reason': finish}],
                                 'usage': {'prompt_tokens': 5, 'completion_tokens': 2}}).encode()
    yield b'data: [DONE]'


class Contract(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.notes = self.root / 'memory'
        self.notes.mkdir()
        self.run_dir = self.root / 'run'
        self.cursor = self.root / 'cursor.json'
        self.a, self.b = self.notes / 'new.md', self.notes / 'old.md'
        self.a.write_text('新的範例約定：交付前先驗收。\n2| 保留原文行號', encoding='utf-8')
        self.b.write_text('舊的範例約定：交付後才驗收。', encoding='utf-8')
        (self.notes / 'unlisted.md').write_text('NOT_IN_READER_SCOPE', encoding='utf-8')
        self.cfg = dict(ready=True, repo=str(self.root), notes=['new.md', 'old.md'], rules='只列相反且仍有效的約定',
                        scan_model='scan-example', judge_model='judge-example', budget_usd=3,
                        scan_cap_usd=1, judge_cap_usd=1, prices_per_million=[0.10, 0.01, 0.50])
        self.adapter = Mock(configure=Mock(return_value=self.cfg), allow=Mock(return_value=True))
        self.good = dict(file_a=str(self.a), file_b=str(self.b), quote_a='交付前先驗收。\n2| 保留原文行號',
                         quote_b='舊的範例約定：交付後才驗收。', line_a=1, line_b=1, why_misleading='順序相反')
        self.calls = []

        def send(stage, model, prompt, cap, effort):
            self.calls.append((stage, model, prompt, cap))
            if stage == 'scan':
                return stream(json.dumps({'findings': [self.good]}))
            return {'verdict': 'real', 'reason': '範例互相矛盾', 'impact': 'high', 'kind': 'contradiction'}
        self.adapter.request.side_effect = send
        self.log = 'memory/new.md\0memory/unlisted.md\0'
        self.output = io.StringIO()

    def cli(self, command, *args):
        argv = [command, '--adapter', str(self.root / 'example.py'), '--run-dir', str(self.run_dir), *args]
        with patch.object(wide, 'load_adapter', return_value=self.adapter), \
             patch.object(wide.subprocess, 'run', return_value=Mock(stdout=self.log)), redirect_stdout(self.output):
            wide.main(argv)

    def test_default_cli_cannot_open_a_store(self):
        extras = {'report': ['--out', str(self.root / 'report.md')], 'commit-cursor': ['--cursor', str(self.cursor)]}
        for command in ('select', 'scan', 'judge', 'report', 'commit-cursor'):
            q = subprocess.run([sys.executable, '-IB', str(SCRIPT), command, '--run-dir', str(self.run_dir),
                                *extras.get(command, [])],
                               env={'HOME': str(self.root), 'PATH': os.environ['PATH']}, capture_output=True, timeout=5)
            self.assertNotEqual(q.returncode, 0)
            self.assertTrue(b'--adapter' in q.stderr)
            self.assertFalse(self.run_dir.exists())

    def test_missing_wiring_stops_before_note_read(self):
        for key in list(self.cfg):
            with self.subTest(key=key), patch.object(wide, 'build_corpus', side_effect=AssertionError('read')):
                self.adapter.configure.return_value = {k: v for k, v in self.cfg.items() if k != key}
                with self.assertRaises(SystemExit):
                    self.cli('select')
        for key, val in [('notes', []), ('ready', 1), ('budget_usd', float('nan')), ('judge_cap_usd', -1),
                         ('prices_per_million', [1, 0, float('inf')]), ('scan_model', ' ')]:
            self.adapter.configure.return_value = {**self.cfg, key: val}
            with self.assertRaises(SystemExit):
                self.cli('select')
        self.adapter.configure.return_value = self.cfg
        self.adapter.allow = None
        with self.assertRaises(SystemExit):
            self.cli('select')
        self.assertFalse(self.run_dir.exists())
        self.assertFalse(self.calls)

    def test_notes_stay_inside_explicit_scope(self):
        (self.notes / 'link.md').symlink_to(self.b)
        (self.notes / 'alias').symlink_to(self.notes, target_is_directory=True)
        for name in ('MEMORY.md', '_INDEX.md', '_index_x.md', 'archive/old.md', '.hidden/a.md'):
            path = self.notes / name
            path.parent.mkdir(exist_ok=True)
            path.write_text('EXCLUDED_EXAMPLE')
        for name in ('../new.md', str(self.a), 'link.md', 'alias/new.md', 'missing.md', 'MEMORY.md',
                     '_INDEX.md', '_index_x.md', 'archive/old.md', '.hidden/a.md'):
            with self.subTest(name=name), self.assertRaises(SystemExit):
                wide.current_notes(self.root, [name])
        self.assertEqual(wide.current_notes(self.root, self.cfg['notes']), [self.a, self.b])

    def test_added_in_window_newest_first_and_only_live_notes(self):
        data = 'memory/new.md\0memory/gone.md\0memory/unlisted.md\0memory/old.md\0memory/new.md\0'
        with patch.object(wide.subprocess, 'run', return_value=Mock(stdout=data)) as git:
            got = wide.new_notes('2026-12-01', '2026-12-04', [self.a, self.b], self.root)
            self.assertEqual(got, [self.a, self.b])
            cmd = git.call_args.args[0]
            for arg in ('log', '--since=2026-12-01', '--until=2026-12-04', '--diff-filter=A', '-z', 'memory'):
                self.assertIn(arg, cmd)

    def test_cost_cached_and_unknown_usage(self):
        usage = {'prompt_tokens': 2600000, 'prompt_tokens_details': {'cached_tokens': 2590000}, 'completion_tokens': 10000}
        prices = self.cfg['prices_per_million']
        self.assertAlmostEqual(wide.call_cost(usage, 9, prices), (10000 * .10 + 2590000 * .01 + 10000 * .50) / 1e6)
        for missing in (None, {}, {'completion_tokens': 1}, {'prompt_tokens': -1, 'completion_tokens': 0}):
            self.assertEqual(wide.call_cost(missing, .36, prices), .36)

    def test_only_valid_findings_object_counts_as_answer(self):
        for bad in ('', '{"findings": [ broken', '{"findings": ["str"]}', '{"findings": null}'):
            self.assertIsNone(wide.parse_findings(bad))
        self.assertEqual(wide.parse_findings('{"findings": []}'), [])
        self.assertEqual(wide.parse_findings('說明 {"findings": [{"kind": "duplicate"}]} 結束'), [{'kind': 'duplicate'}])

    def test_succeeded_requires_stop_and_valid_json(self):
        good = {'error': None, 'finish': 'stop', 'text': '{"findings": []}'}
        self.assertTrue(wide.succeeded(good))
        for bad in (None, {**good, 'finish': 'length'}, {**good, 'text': ''}, {**good, 'error': {'x': 1}}):
            self.assertFalse(wide.succeeded(bad))

    def test_snapshot_round_trip_and_prefix(self):
        expected = {str(p): p.read_text() for p in (self.a, self.b)}
        expected[str(self.a)] += '\n\n===== FILE: example.md =====\n1| 仍是正文'
        for p in (self.a, self.b):
            p.write_text(expected[str(p)] + '\n', encoding='utf-8')
        corpus = wide.build_corpus([self.a, self.b])
        self.assertEqual(wide.read_snapshot(corpus), expected)
        prefix = wide.build_prefix('RULES', corpus, 2)
        self.assertNotIn('FOCUS 檔：', prefix)
        self.assertIn('FOCUS 檔：/m/n.md', wide.focus_suffix('/m/n.md'))
        self.assertTrue(prefix.endswith(corpus + '\n'))

    def test_quote_scope_duplicates_and_malformed(self):
        self.cli('select')
        x = self.good
        second = {**x, 'quote_a': '新的範例約定：交付前'}
        invalid = [{**x, 'file_b': 'other'}, {**x, 'file_a': str(self.b), 'file_b': str(self.a)},
                   {**x, 'quote_b': '沒有這一句的引文內容'}, {**x, 'quote_a': '交付'}, {**x, 'file_b': [], 'quote_a': 1}]
        rec = {'focus': str(self.a), 'finish': 'stop', 'text': json.dumps({'findings': [x, x, second, *invalid]})}
        (self.run_dir / 'focus').mkdir()
        (self.run_dir / 'focus/a.json').write_text(json.dumps(rec))
        (self.run_dir / 'focus/b.json').write_text(json.dumps({**rec, 'error': 'failed'}))
        kept, counts = wide.candidates(self.run_dir, {str(p): p.read_text() for p in (self.a, self.b)})
        self.assertEqual(kept, [x, second])
        self.assertEqual(counts, dict(raw=8, malformed=1, outside_corpus=2, misquote=2, duplicate=1))

    def test_record_paths_do_not_collide(self):
        self.assertEqual(len({wide.record_path(self.root, str(self.notes / name), self.notes)
                              for name in ('a/b.md', 'a__b.md', 'a%2Fb.md')}), 3)

    def test_spent_counts_pending_attempt_at_reserve(self):
        (self.root / 'focus').mkdir()
        (self.root / 'focus/a.json').write_text(json.dumps({'attempts': [{'cost': .03}, {'pending': True, 'cost': .36}]}))
        self.assertEqual(wide.spent_so_far(self.root), Decimal('0.39'))

    def test_clean_close_without_finish_is_failure(self):
        rec = wide.read_stream([b'data: [DONE]'])
        self.assertEqual(rec['error'], {'stream_closed_without_finish': True})
        self.assertFalse(wide.succeeded(rec))

    def test_normal_stream_collects_text_usage_and_finish(self):
        rec = wide.read_stream(stream('{"findings": []}'))
        self.assertTrue(wide.succeeded(rec))
        self.assertEqual(rec['usage']['prompt_tokens'], 5)

    def test_refusal_and_changed_scope_do_not_release_snapshot(self):
        self.cli('select')
        self.adapter.allow.return_value = False
        with self.assertRaises(SystemExit):
            self.cli('scan')
        self.adapter.allow.return_value = True
        with self.assertRaises(SystemExit):
            self.cli('scan', '--adapter', str(self.root / 'different.py'))
        for field, value in [('notes', ['new.md']), ('scan_model', 'other'), ('rules', 'different'), ('budget_usd', 9)]:
            self.adapter.configure.return_value = {**self.cfg, field: value}
            for cmd in ('select', 'scan', 'judge'):
                with self.assertRaises(SystemExit):
                    self.cli(cmd)
        self.assertFalse(self.calls)

    def test_missing_budget_stops_scan_and_judge(self):
        self.cfg['budget_usd'] = .1
        self.cli('select')
        self.cli('scan', '--gap', '0')
        self.assertFalse(self.calls)
        self.assertFalse(json.loads((self.run_dir / 'state.json').read_text())['scan_complete'])
        self.run_dir = self.root / 'second'
        self.cfg['budget_usd'] = 1
        self.cli('select')
        self.cli('scan', '--gap', '0')
        with self.assertRaises(SystemExit):
            self.cli('judge')
        self.assertEqual(len(self.calls), 1)

    def test_invalid_cache_count_keeps_reserve_and_result(self):
        self.cli('select')
        event = {'choices': [{'delta': {'content': '{"findings": []}'}, 'finish_reason': 'stop'}],
                 'usage': {'prompt_tokens': 5, 'completion_tokens': 2, 'prompt_tokens_details': {'cached_tokens': None}}}
        self.adapter.request.side_effect = [[b'data: ' + json.dumps(event).encode()]]
        self.cli('scan', '--gap', '0')
        result = json.loads(self.output.getvalue().splitlines()[-1])
        self.assertTrue(result['ok'])
        self.assertIsNone(result['cache_hit'])
        self.assertEqual(result['spent'], 1)
        self.assertEqual(self.adapter.request.call_count, 1)

    def test_exact_budget_allows_last_judge_but_not_another(self):
        self.cfg.update(budget_usd=.30, scan_cap_usd=.20, judge_cap_usd=.10)
        self.cli('select')
        reply = json.dumps({'findings': [self.good]})
        event = {'choices': [{'delta': {'content': reply}, 'finish_reason': 'stop'}]}
        self.adapter.request.side_effect = [[b'data: ' + json.dumps(event).encode()], {'verdict': 'not'}]
        self.cli('scan', '--gap', '0')
        self.assertEqual(wide.spent_so_far(self.run_dir), Decimal('0.20'))
        self.cli('judge')
        self.assertEqual(wide.spent_so_far(self.run_dir), Decimal('0.30'))
        with self.assertRaises(SystemExit):
            self.cli('judge')
        self.assertEqual(self.adapter.request.call_count, 2)

    def test_end_to_end_snapshot_retry_and_cursor(self):
        self.cli('select')
        self.b.write_text('AFTER_SELECTION')
        self.cli('select')
        self.cli('scan', '--gap', '0', '--limit', '1')
        report = self.run_dir / 'report.md'
        self.cli('report', '--out', str(report))
        self.assertTrue(report.is_file())
        self.cli('commit-cursor', '--cursor', str(self.cursor))
        self.assertFalse(self.cursor.exists())
        report.unlink()
        self.cli('scan', '--gap', '0')
        self.cli('commit-cursor', '--cursor', str(self.cursor))
        self.assertFalse(self.cursor.exists())
        self.adapter.allow.return_value = False
        with self.assertRaises(SystemExit):
            self.cli('judge')
        self.assertEqual(len(self.calls), 1)
        self.adapter.allow.return_value = True
        self.cli('judge')
        self.cli('report', '--out', str(self.run_dir / 'report.md'))
        self.assertEqual([(x[0], x[1]) for x in self.calls], [('scan','scan-example'), ('judge','judge-example')])
        for _, _, text, cap in self.calls:
            self.assertTrue('交付前先驗收' in text and '交付後才驗收' in text)
            self.assertFalse('NOT_IN_READER_SCOPE' in text or 'AFTER_SELECTION' in text)
            self.assertEqual(cap, 1)
        self.assertIn('範例互相矛盾', (self.run_dir / 'report.md').read_text())
        self.cli('commit-cursor', '--cursor', str(self.cursor))
        self.assertEqual(json.loads(self.cursor.read_text())['window_end'], json.loads((self.run_dir / 'state.json').read_text())['window_end'])
        later = {'window_end': '2099-01-01T00:00:00+00:00'}
        self.cursor.write_text(json.dumps(later))
        self.cli('commit-cursor', '--cursor', str(self.cursor))
        self.assertEqual(json.loads(self.cursor.read_text()), later)


if __name__ == '__main__':
    unittest.main()
