#!/usr/bin/env python3
"""Offline contracts; temporary HOME, mocked provider, no production memory/log writes."""
import contextlib
from datetime import datetime, timedelta, timezone
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import tempfile
import unittest
from unittest.mock import patch
import urllib.error

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import memory_reminder_common as common

spec = importlib.util.spec_from_file_location('auto_memory_jev', HERE / 'auto-memory-jev.py')
hook = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hook)
_SYNTHETIC_RULE = (
  '# Memory maintenance fixture\n\n'
  '## Tier 1: write checklist\n- check existing memory before writing\n\n'
  '## Tier 3: details\n- archive details\n'
)
REAL_RULE = common.rule_file().read_text() if common.rule_file().is_file() else _SYNTHETIC_RULE


def user(text, uid='human-1', **extra):
  return {'type': 'user', 'uuid': uid, 'message': {'content': text}, **extra}


def assistant(text, uid='assistant-1', blocks=None):
  return {'type': 'assistant', 'uuid': uid, 'message': {'id': uid,
          'content': blocks if blocks is not None else [{'type': 'text', 'text': text}], 'stop_reason': 'end_turn'}}


class ReminderTests(unittest.TestCase):
  def setUp(self):
    self.tmp = tempfile.TemporaryDirectory(prefix='jev-memory-test-')
    self.home = Path(self.tmp.name).resolve()
    self.environment = patch.dict(os.environ, {'HOME': str(self.home), 'JEV_MEMORY_DISABLE': '',
      'CLAUDE_CODE_CHILD_SESSION': '', 'CC_VENDOR': '', 'GIT_CLOSEOUT_DISABLE': '1'})
    self.environment.start()
    self.addCleanup(self.environment.stop)
    self.addCleanup(self.tmp.cleanup)
    self.cwd = self.home / 'Desktop/projects/demo'
    self.cwd.mkdir(parents=True)
    self.transcript = self.home / '.claude/projects/personal/session.jsonl'
    self.transcript.parent.mkdir(parents=True)
    common.rule_file().parent.mkdir(parents=True)
    common.rule_file().write_text(REAL_RULE)
    self.final = 'Understood. I will use concise Traditional Chinese in future sessions.'
    self.entries = [user('For future sessions, I prefer concise Traditional Chinese.'), assistant(self.final)]
    self.flush()
    self.payload = {'session_id': 'session-1', 'cwd': str(self.cwd), 'transcript_path': str(self.transcript),
                    'hook_event_name': 'Stop', 'last_assistant_message': self.final, 'stop_hook_active': False}
    self.response = {'model': 'jev-latest', 'answers': {'direct_nudge': {'noul': 0.7}},
                     'usage': {'input_tokens': 600, 'output_tokens': 23, 'cost': 0.0}}
    self.calls = []
    self.metadata_calls = 0
    self.price = '0'
    # Drex 第五腿：nace 回件沒有 cost 欄（計費靠 input_tokens），fixture 照真實形狀
    self.drex_calls = []
    self.drex_response = {'model': 'drex-v2.0', 'answers': {'direct_nudge': {'noul': 0.7}},
                          'usage': {'input_tokens': 600, 'output_tokens': 20}}
    self.pplx_calls = []
    self.pplx_response = {'model': 'perplexity/pplx-decider-v1.3-20261112', 'answers': {'direct_nudge': {'noul': 0.7}},
                          'usage': {'input_tokens': 600, 'output_tokens': 1, 'cost': 0}}
    self.vercel_calls = []
    self.vercel_credits_calls = 0
    self.vercel_credits_response = {'balance': '4.50', 'total_used': '0.50', 'token_pass': None}
    self.vercel_response = {'model': 'perplexity/pplx-decider-v1.3', 'answers': {'direct_nudge': {'noul': 0.7}},
                            'usage': {'input_tokens': 600, 'output_tokens': 1},
                            'provider_metadata': {'gateway': {'cost': '0.000012'}}}
    self.amd_calls = []
    self.amd_response = {'model': 'd3', 'answers': {'direct_nudge': {'type': 'noul', 'noul': 0.7}},
                         'usage': {'input_tokens': 1000, 'output_tokens': 0}}
    self.http_patch = patch.object(hook, 'http', side_effect=self.fake_http)
    self.pplx_endpoint_patch = patch.object(hook, 'pplx_endpoint', side_effect=ValueError('missing_pplx_key'))
    self.vercel_credits_endpoint_patch = patch.object(hook, 'vercel_credits_endpoint', side_effect=ValueError('missing_vercel_key'))
    self.amd_endpoint_patch = patch.object(hook, 'amd_endpoint', side_effect=ValueError('missing_amd_key'))
    self.endpoint_patch = patch.object(hook, 'endpoint', return_value=(hook.BASE, 'test-only'))
    self.drex_endpoint_patch = patch.object(hook, 'drex_endpoint', return_value=(hook.DREX_BASE, 'test-only-drex'))
    self.http_patch.start()
    self.pplx_endpoint_patch.start()
    self.vercel_credits_endpoint_patch.start()
    self.amd_endpoint_patch.start()
    self.endpoint_patch.start()
    self.drex_endpoint_patch.start()
    self.addCleanup(self.http_patch.stop)
    self.addCleanup(self.pplx_endpoint_patch.stop)
    self.addCleanup(self.vercel_credits_endpoint_patch.stop)
    self.addCleanup(self.amd_endpoint_patch.stop)
    self.addCleanup(self.endpoint_patch.stop)
    self.addCleanup(self.drex_endpoint_patch.stop)

  def flush(self):
    self.transcript.write_text(''.join(json.dumps(e, ensure_ascii=False) + '\n' for e in self.entries))

  def fake_http(self, _base, path, _key, body=None, **_kwargs):
    if _base == hook.VERCEL_CREDITS_BASE:
      self.assertEqual(path, '/v1/credits')
      self.assertEqual(_key, 'test-only-vercel-credits')
      self.vercel_credits_calls += 1
      return self.vercel_credits_response
    if _base == hook.PPLX_BASE:
      self.assertEqual(path, '/v1/systemone')
      if body['model'] == hook.AMD_MODEL:
        self.assertEqual(_key, 'test-only-amd')
        self.amd_calls.append(body)
        return self.amd_response
      self.assertEqual(_key, 'test-only-pplx')
      if body['model'] == hook.VERCEL_MODEL:
        self.vercel_calls.append(body)
        return self.vercel_response
      self.assertEqual(body['model'], hook.PPLX_MODEL)
      self.pplx_calls.append(body)
      return self.pplx_response
    if _base == hook.DREX_BASE:
      self.assertEqual(path, '/v1/systemone')
      self.assertEqual(body['model'], hook.DREX_MODEL)
      self.assertEqual(_key, 'test-only-drex')
      self.drex_calls.append(body)
      return self.drex_response
    if path == '/api/v1/models':
      self.metadata_calls += 1
      return {'data': [{'id': hook.MODEL, 'pricing': {'prompt': self.price, 'completion': '0'}}]}
    self.assertEqual(path, '/v1/systemone')
    self.assertEqual(body['model'], 'type-safe/jev-latest:free')
    self.calls.append(body)
    return self.response

  def invoke(self, mode='stop', **overrides):
    payload = {**self.payload, 'hook_event_name': 'Stop' if mode == 'stop' else 'UserPromptSubmit', **overrides}
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
      hook.main(payload, mode)
    return output.getvalue()

  def deliver(self, prompt='Continue the original task.'):
    return self.invoke('deliver', prompt=prompt)

  def journal(self):
    return hook.automatic_dir() / ('session-' + hook.sha('session-1')[:24] + '.json')

  def next_turn(self, text='A new standing preference.', final=None):
    n = sum(e['type'] == 'user' for e in self.entries) + 1
    self.entries += [user(text, 'human-' + str(n)), assistant(final or self.final, 'assistant-' + str(n))]
    self.flush()
    self.payload['last_assistant_message'] = final or self.final

  def test_positive_pending_then_full_delivery_no_manual_sentinels(self):
    original = common.rule_file().read_bytes()
    self.assertEqual(self.invoke(), '')
    self.assertEqual(len(self.calls), 1)
    self.assertFalse((common.state_directory() / 'long_injected_session-1').exists())
    result = json.loads(self.deliver())
    self.assertEqual(set(result), {'hookSpecificOutput'})
    self.assertEqual(result['hookSpecificOutput']['hookEventName'], 'UserPromptSubmit')
    text = result['hookSpecificOutput']['additionalContext']
    self.assertIn('[auto-memory:jev:short]', text)
    self.assertIn('feedback_memory_cluster_maintenance.md 的 Tier 1', text)
    self.assertNotIn('## Tier 1:', text)
    self.assertIn('先查既有 memory／index', text)
    self.assertNotIn('Git closeout', text)
    self.assertIn('本輪使用者要求優先', text)
    self.assertNotIn('只回 "skip"', text)
    self.assertFalse((common.state_directory() / 'long_injected_session-1').exists())
    for prefix in ('checkpoint_', 'trigger_'):
      self.assertFalse((common.state_directory() / (prefix + 'session-1')).exists())
    self.assertEqual(common.rule_file().read_bytes(), original)
    self.assertEqual(self.deliver(), '')

  def test_negative_is_quiet(self):
    self.response['answers']['direct_nudge']['noul'] = 0.49
    self.invoke()
    self.assertEqual(self.deliver(), '')
    self.assertNotIn('pending', json.loads(self.journal().read_text()))

  def test_threshold_boundary(self):
    self.response['answers']['direct_nudge']['noul'] = 0.5
    self.invoke()
    self.assertIn('[auto-memory:jev:short]', self.deliver())

  def test_turn_dedup_and_stop_reentry(self):
    self.invoke()
    self.invoke()
    self.invoke(stop_hook_active=True)
    self.assertEqual(len(self.calls), 1)

  def test_current_manual_request_drops_pending_not_manual_trigger(self):
    self.invoke()
    self.assertEqual(self.deliver('好，那就結案'), '')
    self.assertNotIn('pending', json.loads(self.journal().read_text()))
    self.assertFalse((common.state_directory() / 'trigger_session-1').exists())
    self.assertEqual(len(self.calls), 1)

  def test_manual_then_auto_share_short_record(self):
    self.entries = [user('好，那就結案')]
    self.flush()
    out = subprocess.run(['bash', str(HERE / 'checkpoint-judge.sh')], input=json.dumps(self.payload),
                         capture_output=True, text=True, timeout=5, check=True)
    self.assertIn('[checkpoint:trigger:long]', out.stdout)
    self.next_turn()
    self.invoke()
    text = self.deliver()
    self.assertIn('[auto-memory:jev:short]', text)
    self.assertNotIn('## Tier 1:', text)

  def test_auto_then_manual_still_blocks_and_is_short(self):
    self.invoke()
    self.deliver()
    self.next_turn('好，那就結案')
    out = subprocess.run(['bash', str(HERE / 'checkpoint-judge.sh')], input=json.dumps(self.payload),
                         capture_output=True, text=True, timeout=5, check=True)
    result = json.loads(out.stdout)
    self.assertNotIn('decision', result)
    text = result['hookSpecificOutput']['additionalContext']
    self.assertEqual(result['hookSpecificOutput']['hookEventName'], 'Stop')
    self.assertIn('[checkpoint:trigger:long]', text)
    self.assertNotIn('Git 狀態（read-only）', text)
    self.assertNotIn('Git closeout unavailable', text)
    self.assertNotIn('## Tier 1:', text)

  def test_refresh_boundary_and_compaction(self):
    common.mark_long('session-1', 1)
    self.entries = [user('temporary task', 'human-' + str(i)) for i in range(1, 52)]
    self.entries += [assistant(self.final)]
    self.flush()
    self.invoke()
    first_short = self.deliver()
    self.assertIn('[auto-memory:jev:short]', first_short)
    self.assertIn('完整規範上次送出 @ turn 1', first_short)
    self.next_turn()
    self.invoke()
    self.assertIn('[auto-memory:jev:short]', self.deliver())
    newer = (datetime.now(timezone.utc) + timedelta(seconds=1)).isoformat()
    self.entries += [{'type': 'system', 'subtype': 'compact_boundary', 'uuid': 'compact-1', 'timestamp': newer}]
    self.next_turn('Another new reusable preference.')
    self.invoke()
    post_compact = self.deliver()
    self.assertIn('[auto-memory:jev:short]', post_compact)
    self.assertIn('尚無有效完整版注入紀錄；寫前先讀 feedback_memory_cluster_maintenance.md 的 Tier 1', post_compact)

  def test_rule_change_invalidates_shared_marker(self):
    common.mark_long('session-1', 1)
    marker = common.state_directory() / 'long_injected_session-1'
    os.utime(marker, (common.rule_file().stat().st_mtime-1,) * 2)
    self.assertEqual(common.last_long('session-1', 1, str(self.transcript)), 0)

  def test_missing_rule_does_not_claim_full_injection(self):
    common.rule_file().unlink()
    self.invoke()
    self.assertIn('尚無有效完整版', self.deliver())
    self.assertFalse((common.state_directory() / 'long_injected_session-1').exists())
    self.assertFalse(common.mark_long('session-1', 1))
    self.assertIn('Tier 1 段抽不到', common.reminder('long', '[test]'))
    self.assertIn('尚無有效完整版', common.reminder('short', '[test]'))

  def test_packet_repeat_dedup(self):
    self.invoke()
    self.deliver()
    self.next_turn('For future sessions, I prefer concise Traditional Chinese.')
    with self.assertRaisesRegex(ValueError, 'packet_repeat'):
      self.invoke()
    self.assertEqual(len(self.calls), 1)

  def test_late_final_payload_is_authoritative(self):
    self.entries = [user('A reusable preference.')]
    self.flush()
    self.invoke()
    self.assertEqual(self.calls[0]['state']['assistant'], self.final)

  def test_new_human_during_judge_is_stale(self):
    def response(*args, **kwargs):
      data = self.fake_http(*args, **kwargs)
      if args[1] == '/v1/systemone':
        self.next_turn('Next task started.')
      return data
    self.http_patch.stop()
    with patch.object(hook, 'http', side_effect=response), self.assertRaisesRegex(ValueError, 'stale_turn'):
      self.invoke()
    self.assertNotIn('pending', json.loads(self.journal().read_text()))

  def test_changed_reply_during_judge_is_stale(self):
    def response(*args, **kwargs):
      data = self.fake_http(*args, **kwargs)
      if args[1] == '/v1/systemone':
        self.entries[-1] = assistant('That proposal remains unaccepted.')
        self.flush()
      return data
    self.http_patch.stop()
    with patch.object(hook, 'http', side_effect=response), self.assertRaisesRegex(ValueError, 'stale_reply'):
      self.invoke()

  def test_memory_write_after_judge_skips_delivery(self):
    self.invoke()
    self.entries += [assistant('', 'write-memory', [{'type': 'tool_use', 'name': 'Write',
                    'input': {'file_path': str(common.rule_file())}}])]
    self.flush()
    self.assertEqual(self.deliver(), '')

  def test_compaction_after_judge_skips_delivery(self):
    self.invoke()
    self.entries += [{'type': 'system', 'subtype': 'compact_boundary', 'uuid': 'compact-1',
                      'timestamp': datetime.now(timezone.utc).isoformat()}]
    self.flush()
    self.assertEqual(self.deliver(), '')

  def test_current_prompt_already_in_transcript(self):
    self.invoke()
    self.entries += [user('Continue the original task.', 'human-2')]
    self.flush()
    self.assertIn('[auto-memory:jev:short]', self.deliver())

  def test_notifications_do_not_consume_pending(self):
    self.invoke()
    for extra in ({'prompt': '<task-notification>done</task-notification>'},
                  {'prompt': 'peer report', 'origin': {'kind': 'peer'}},
                  {'prompt': 'meta', 'isMeta': True}, {'prompt': 'unknown', 'promptSource': 'unknown'}):
      self.assertEqual(self.invoke('deliver', **extra), '')
      self.assertIn('pending', json.loads(self.journal().read_text()))
    self.assertIn('[auto-memory:jev:short]', self.deliver())

  def test_human_sdk_source_pairs(self):
    for extra in ({}, {'origin': {'kind': 'human'}, 'turnOrigin': 'human', 'promptSource': 'typed'},
                  {'origin': {'kind': 'sdk'}, 'turnOrigin': 'sdk', 'promptSource': 'sdk'}):
      self.assertTrue(hook.human(user('real input', **extra)))
    for extra in ({'origin': {'kind': 'task-notification'}}, {'origin': {'kind': 'peer'}},
                  {'turnOrigin': 'task_notification'}, {'promptSource': 'unknown'}, {'isMeta': True}):
      self.assertFalse(hook.human(user('not a human prompt', **extra)))
    self.assertFalse(hook.human(user([{'type': 'tool_result', 'content': 'done'}])))

  def test_nonhuman_stop_and_subagent_skipped(self):
    self.entries += [user('peer report', 'notice', origin={'kind': 'peer'})]
    self.flush()
    self.invoke()
    self.assertEqual(len(self.calls), 0)
    self.invoke(agent_type='routed-impl')
    self.assertEqual(len(self.calls), 0)

  def test_main_sdk_child_environment_is_not_a_subagent(self):
    # Native 2.1.289 sets this flag on a root streaming-SDK session with no agent_id.
    with patch.dict(os.environ, {'CLAUDE_CODE_CHILD_SESSION': '1'}):
      self.invoke()
      self.assertIn('[auto-memory:jev:short]', self.deliver())
    self.assertEqual(len(self.calls), 1)

  def test_secret_and_private_rejected_before_clipping(self):
    for message in ('do not save this preference',
                    'sk-' + 'a' * 32, 'vck_' + 'c' * 32,
                    'safe beginning' + 'x'*10000 + ' gsk_' + 'b'*32 + 'x'*10000,
                    '{"password":"abcdefghijklmnopqrstuvwx"}'):
      context = hook.snapshot(str(self.transcript))
      context['records'][-1]['user'] = message
      with self.assertRaises(ValueError):
        hook.packet(context, self.final)
    # 上一輪說「不要記」時，下一輪的 packet 不得把上一輪的 user/assistant 帶進 previous_* 外送
    self.entries = [user('別記這件事：內部臨時測試數字 9527', 'human-1'),
                    assistant('好的，這筆不會記。', 'assistant-1'),
                    user('For future sessions, always run lint before commit.', 'human-2'),
                    assistant(self.final, 'assistant-2')]
    self.flush()
    state = hook.packet(hook.snapshot(str(self.transcript)), self.final)
    self.assertEqual((state['previous_user'], state['previous_assistant']), ('', ''))
    self.assertEqual(len(self.calls), 0)

  def test_manual_and_memory_write_exclusion(self):
    for text in ('記一下這個', '好，那就結案'):
      context = hook.snapshot(str(self.transcript))
      context['records'][-1]['user'] = text
      with self.assertRaisesRegex(ValueError, 'already_handled'):
        hook.packet(context, self.final)
    context = hook.snapshot(str(self.transcript))
    context['records'][-1]['saved'] = True
    with self.assertRaisesRegex(ValueError, 'already_handled'):
      hook.packet(context, self.final)

  def test_whole_machine_cwd_allowed_and_subagent_or_invalid_session_skipped(self):
    # 2026-10-19 KEEP 結案後放寬整機：工作目錄與公司字樣不再擋，僅攔非法 session_id 與 subagents 路徑
    work_cwd = self.home / 'Desktop/work/company'
    work_cwd.mkdir(parents=True)
    self.entries = [user('For company acme repos, always run schema checks before migration.'), assistant(self.final)]
    self.flush()
    self.assertEqual(self.invoke(cwd=str(work_cwd)), '')
    self.assertEqual(len(self.calls), 1)
    self.assertIn('[auto-memory:jev:short]', self.invoke('deliver', cwd=str(work_cwd), prompt='Next work task in acme.'))
    subagent_tx = self.home / '.claude/projects/personal/subagents/agent-1.jsonl'
    subagent_tx.parent.mkdir(parents=True)
    subagent_tx.write_text(self.transcript.read_text())
    self.assertEqual(self.invoke(transcript_path=str(subagent_tx)), '')
    self.assertEqual(self.invoke(session_id='../escape'), '')
    self.assertEqual(len(self.calls), 1)

  def test_kill_switch_bootstrap_update_recovery(self):
    with patch.dict(os.environ, {'JEV_MEMORY_DISABLE': '1'}):
      self.assertEqual(self.invoke(), '')
    common.state_directory().mkdir(parents=True, exist_ok=True)
    marker = common.state_directory() / 'auto-memory-jev.disabled'
    marker.touch()
    self.assertEqual(self.invoke(), '')
    marker.unlink()
    self.invoke()
    self.assertEqual(len(self.calls), 1)
    self.deliver()
    self.next_turn()
    self.invoke()
    self.assertEqual(len(self.calls), 2)

  def test_price_cache_and_single_free_route(self):
    self.invoke()
    self.deliver()
    self.next_turn()
    self.invoke()
    self.assertEqual(self.metadata_calls, 1)
    self.assertEqual(len(self.calls), 2)
    self.assertEqual({r['model'] for r in self.calls}, {hook.MODEL})

  def test_paid_response_disables_automatic_only(self):
    self.response['usage']['cost'] = 0.01
    with self.assertRaisesRegex(ValueError, 'nonzero_cost'):
      self.invoke()
    self.assertTrue(hook.disabled())
    self.assertEqual(self.deliver(), '')
    self.next_turn('好，那就結案')
    result = subprocess.run(['bash', str(HERE / 'checkpoint-judge.sh')], input=json.dumps(self.payload),
                            capture_output=True, text=True, timeout=5, check=True)
    self.assertIn('additionalContext', json.loads(result.stdout)['hookSpecificOutput'])

  def test_missing_cost_starts_cooldown(self):
    del self.response['usage']['cost']
    with self.assertRaisesRegex(ValueError, 'missing_zero_cost_evidence'):
      self.invoke()
    self.assertGreater(json.loads((hook.automatic_dir() / 'budget.json').read_text())['cooldown_until'], 0)

  def test_bad_probabilities_rejected(self):
    for score in (True, '0.7', -0.1, 1.1, float('nan')):
      self.response['answers']['direct_nudge']['noul'] = score
      self.next_turn('Another preference ' + str(score))
      with self.assertRaisesRegex(ValueError, 'invalid_probability'):
        self.invoke()

  def jev_fails_with(self, error):
    # Jev 腿失敗、Drex 腿照 fixture 回答；回傳可直接餵 patch.object 的 side_effect
    def failed(_base, path, _key, body=None, **_kwargs):
      if _base == hook.DREX_BASE or path == '/api/v1/models':
        return self.fake_http(_base, path, _key, body)
      self.calls.append(body)
      raise error
    return failed

  def test_jev_answers_drex_untouched(self):
    self.invoke()
    self.assertEqual(len(self.calls), 1)
    self.assertEqual(self.drex_calls, [])
    self.assertEqual(self.audit_rows()[-1]['model'], hook.MODEL)
    self.assertNotIn('cost_usd_est', self.audit_rows()[-1]['usage'])

  def test_http_429_cools_jev_and_drex_answers(self):
    self.http_patch.stop()
    with patch.object(hook, 'http', side_effect=self.jev_fails_with(urllib.error.HTTPError(hook.BASE, 429, 'quota', {}, None))):
      self.invoke()
      budget = json.loads((hook.automatic_dir() / 'budget.json').read_text())
      self.assertGreater(budget['cooldown_until'], time.time())
      self.assertEqual(len(self.drex_calls), 1)
      self.assertIn('pending', json.loads(self.journal().read_text()))
      row = self.audit_rows()[-1]
      self.assertEqual((row['status'], row['model']), ('pending', hook.DREX_MODEL))
      self.assertEqual(row['usage']['cost_usd_est'], round(600 * hook.DREX_USD_PER_INPUT_TOKEN, 8))
      # 冷卻中：Jev 腿不再被打（calls 仍 1），直接問 Drex；預算兩腿共用、每回合只算一次
      self.deliver()
      self.next_turn()
      self.invoke()
      self.assertEqual(len(self.calls), 1)
      self.assertEqual(len(self.drex_calls), 2)
      self.assertEqual(json.loads((hook.automatic_dir() / 'budget.json').read_text())['daily_calls'], 2)

  def test_jev_timeout_and_missing_key_fall_to_drex(self):
    self.http_patch.stop()
    with patch.object(hook, 'http', side_effect=self.jev_fails_with(TimeoutError('timed out'))):
      self.invoke()
    self.assertEqual(len(self.drex_calls), 1)
    self.endpoint_patch.stop()
    self.next_turn()
    with patch.object(hook, 'http', side_effect=self.fake_http), \
         patch.object(hook, 'endpoint', side_effect=subprocess.CalledProcessError(44, 'security')):
      self.invoke()
    self.assertEqual(len(self.drex_calls), 2)
    self.next_turn('Another preference after keychain timeout.')
    with patch.object(hook, 'http', side_effect=self.fake_http), \
         patch.object(hook, 'endpoint', side_effect=subprocess.TimeoutExpired('security', 1)):
      self.invoke()
    self.assertEqual(len(self.drex_calls), 3)
    self.assertNotIn('cooldown_until', json.loads((hook.automatic_dir() / 'budget.json').read_text()))

  def test_free_lane_not_confirmed_falls_to_drex_not_paid_jev(self):
    self.price = '0.000000042'
    self.invoke()
    self.assertEqual(len(self.calls), 0)
    self.assertEqual(len(self.drex_calls), 1)

  def test_paid_jev_response_still_disables_and_never_asks_drex(self):
    self.response['usage']['cost'] = 0.01
    with self.assertRaisesRegex(ValueError, 'nonzero_cost'):
      self.invoke()
    self.assertTrue(hook.disabled())
    self.assertEqual(self.drex_calls, [])

  def test_drex_paid_usage_never_writes_disabled_or_cooldown(self):
    self.drex_response['usage']['cost'] = 0.0000123
    self.http_patch.stop()
    with patch.object(hook, 'http', side_effect=self.jev_fails_with(urllib.error.HTTPError(hook.BASE, 503, 'down', {}, None))):
      self.invoke()
    self.assertFalse(hook.disabled())
    self.assertNotIn('cooldown_until', json.loads((hook.automatic_dir() / 'budget.json').read_text()))
    self.assertEqual(self.audit_rows()[-1]['model'], hook.DREX_MODEL)

  def test_both_legs_down_is_unavailable_without_pending(self):
    def both_fail(_base, path, _key, body=None, **_kwargs):
      if path == '/api/v1/models':
        return self.fake_http(_base, path, _key, body)
      raise urllib.error.HTTPError(_base, 429 if _base == hook.BASE else 502, 'x', {}, None)
    self.http_patch.stop()
    with patch.object(hook, 'http', side_effect=both_fail), self.assertRaises(urllib.error.HTTPError):
      self.invoke()
    self.assertNotIn('pending', json.loads(self.journal().read_text()))
    self.drex_endpoint_patch.stop()
    self.next_turn()
    with patch.object(hook, 'http', side_effect=both_fail), patch.object(hook, 'drex_endpoint', side_effect=ValueError('missing_drex_key')), \
         self.assertRaisesRegex(ValueError, 'missing_drex_key'):
      self.invoke()

  def test_drex_unexpected_model_rejected(self):
    self.drex_response['model'] = 'drex-v1.5'
    self.http_patch.stop()
    with patch.object(hook, 'http', side_effect=self.jev_fails_with(urllib.error.HTTPError(hook.BASE, 429, 'quota', {}, None))), \
         self.assertRaisesRegex(ValueError, 'unexpected_model'):
      self.invoke()
    self.assertNotIn('pending', json.loads(self.journal().read_text()))

  def test_kill_switch_blocks_drex_leg_too(self):
    (hook.automatic_dir().parent / 'auto-memory-jev.disabled').parent.mkdir(parents=True, exist_ok=True)
    (hook.automatic_dir().parent / 'auto-memory-jev.disabled').write_text('off\n')
    self.http_patch.stop()
    with patch.object(hook, 'http', side_effect=self.jev_fails_with(urllib.error.HTTPError(hook.BASE, 429, 'quota', {}, None))):
      self.invoke()
    self.assertEqual((self.calls, self.drex_calls), ([], []))

  def test_daily_and_hourly_budget_reserve(self):
    with common.SafeDirectory(hook.automatic_dir()) as directory:
      hook.reserve(directory, 1000)
      budget = json.loads(directory.read('budget.json'))
      self.assertEqual(budget['daily_calls'], 1)
      budget['hourly_calls'] = 250
      directory.write('budget.json', hook.dump(budget))
      with self.assertRaisesRegex(ValueError, 'hourly_budget'):
        hook.reserve(directory, 1)
      budget['hourly_calls'] = 1
      budget['daily_bytes'] = 4000000
      directory.write('budget.json', hook.dump(budget))
      with self.assertRaisesRegex(ValueError, 'daily_budget'):
        hook.reserve(directory, 1)

  def audit_rows(self):
    return [json.loads(line) for line in (self.home / '.claude/logs/auto-memory-jev.jsonl').read_text().splitlines()]

  def test_pending_state_and_audit_carry_no_question_digest(self):
    self.assertEqual(self.invoke(), '')
    pending = json.loads(self.journal().read_text())['pending']
    self.assertNotIn('question_sha', pending)
    self.assertEqual(self.audit_rows()[-1]['status'], 'pending')
    self.assertNotIn('question_sha', self.audit_rows()[-1])

  def test_no_credentials_or_content_in_audit(self):
    self.invoke()
    self.deliver()
    text = (self.home / '.claude/logs/auto-memory-jev.jsonl').read_text()
    self.assertNotIn('test-only', text)
    self.assertNotIn(self.final, text)
    self.assertNotIn('concise Traditional Chinese', text)
    self.assertIn('"cost":0.0', text)

  def test_control_and_bidi_sanitization_nonempty(self):
    original = common.tier1()
    common.rule_file().write_text(REAL_RULE.replace('## Tier 1:', '## Tier 1:\x1b\u202e'))
    clean = common.tier1()
    self.assertGreater(len(clean), len(original)*0.9)
    self.assertNotIn('\x1b', clean)
    self.assertNotIn('\u202e', clean)

  def test_log_pathologies_do_not_write_elsewhere(self):
    parent = self.home / '.claude/logs'
    parent.mkdir(parents=True)
    target = self.home / 'innocent'
    target.write_text('unchanged')
    path = parent / 'auto-memory-jev.jsonl'
    for kind in ('symlink', 'hardlink', 'fifo'):
      if kind == 'symlink':
        path.symlink_to(target)
      elif kind == 'hardlink':
        os.link(target, path)
      else:
        os.mkfifo(path)
      with self.assertRaises((OSError, ValueError)):
        self.invoke()
      self.assertEqual(target.read_text(), 'unchanged')
      self.assertEqual(len(self.calls), 0)
      path.unlink()

  def test_state_and_marker_pathologies(self):
    self.invoke()
    journal = self.journal()
    original = journal.read_bytes()
    target = self.home / 'innocent'
    target.write_text('unchanged')
    for kind in ('symlink', 'hardlink', 'fifo'):
      journal.unlink()
      if kind == 'symlink':
        journal.symlink_to(target)
      elif kind == 'hardlink':
        os.link(target, journal)
      else:
        os.mkfifo(journal)
      with self.assertRaises((OSError, ValueError)):
        self.deliver()
      self.assertEqual(target.read_text(), 'unchanged')
      journal.unlink()
      journal.write_bytes(original)
    marker = common.state_directory() / 'long_injected_session-1'
    for kind in ('symlink', 'hardlink', 'fifo'):
      self.journal().write_bytes(original)
      if kind == 'symlink':
        marker.symlink_to(target)
      elif kind == 'hardlink':
        os.link(target, marker)
      else:
        os.mkfifo(marker)
      with self.assertRaises((OSError, ValueError)):
        common.mark_long('session-1', 1)
      self.assertIn('[auto-memory:jev:short]', self.deliver())
      self.assertEqual(target.read_text(), 'unchanged')
      marker.unlink()

  def test_bad_cli_input_and_disabled_exit_zero(self):
    for raw in ('bad-json', '{"session_id":"../escape"}'):
      result = subprocess.run([sys.executable, str(HERE / 'auto-memory-jev.py'), 'stop'], input=raw,
                              capture_output=True, text=True, timeout=3)
      self.assertEqual((result.returncode, result.stdout, result.stderr), (0, '', ''))

  def test_helper_missing_cli_fails_open(self):
    script = self.home / 'isolated/auto-memory-jev.py'
    script.parent.mkdir()
    shutil.copyfile(HERE / 'auto-memory-jev.py', script)
    result = subprocess.run([sys.executable, str(script), 'stop'], input=json.dumps(self.payload),
                            capture_output=True, text=True, timeout=3)
    self.assertEqual((result.returncode, result.stdout, result.stderr), (0, '', ''))

  def test_large_transcript_reads_tail_and_matches_full_scan(self):
    # 10-26 前超過 64MB 一律 unsafe_transcript；截圖多的 session 因此整份沒有提醒
    shot = {'type': 'user', 'uuid': 'shot', 'message': {'content': [
      {'type': 'tool_result', 'tool_use_id': 't', 'content': [{'type': 'image', 'source': {'data': 'x' * 400}}]}]}}
    self.entries = [user('First standing preference.', 'human-1'), assistant('Noted one.', 'assistant-1'),
                    {'type': 'system', 'subtype': 'compact_boundary', 'uuid': 'compact-1'},
                    user('<unii-view>old copy</unii-view>', 'meta-view')]
    self.entries += [dict(shot, uuid='shot-a' + str(i)) for i in range(20)]
    self.entries += [user('Second preference.', 'human-2'),
                     assistant('', 'assistant-2', [{'type': 'tool_use', 'id': 't', 'name': 'Write',
                                                    'input': {'file_path': '~/.claude/memory/x.md'}}])]
    self.entries += [dict(shot, uuid='shot-b' + str(i)) for i in range(20)]
    self.entries += [user('For future sessions, I prefer concise Traditional Chinese.', 'human-3'),
                     assistant(self.final, 'assistant-3')]
    self.flush()
    size = self.transcript.stat().st_size
    with open(self.transcript, 'rb') as source:
      full = hook.scan(source)
    shape = lambda c: (c['turns'], c['compact'], c['owner'],
                       [(r['turn'], r['assistant'], r['saved'], sorted(r['tools'])) for r in c['records']])
    with patch.object(hook, 'TAIL_FROM_BYTES', size - 1), patch.object(hook, 'TAIL_START_BYTES', 300):
      self.assertEqual(shape(hook.snapshot(str(self.transcript))), shape(full))
      self.invoke()
    self.assertEqual(len(self.calls), 1)
    self.assertEqual((full['turns'], full['compact'], len(full['records'])), (4, 'compact-1', 2))
    with patch.object(hook, 'TAIL_FROM_BYTES', size), patch.object(hook, 'scan', side_effect=hook.scan) as whole:
      hook.snapshot(str(self.transcript))
    self.assertEqual(whole.call_count, 1)
    fifo = self.home / 'fifo.jsonl'
    os.mkfifo(fifo)
    with self.assertRaisesRegex(ValueError, 'unsafe_transcript'):
      hook.snapshot(str(fifo))

  def test_pplx_primary_leg_answers_without_touching_jev_or_drex(self):
    self.pplx_endpoint_patch.stop()
    with patch.object(hook, 'pplx_endpoint', return_value=(hook.PPLX_BASE, 'test-only-pplx')):
      self.assertEqual(self.invoke(), '')
      self.assertEqual(len(self.pplx_calls), 1)
      self.assertEqual(self.calls, [])
      self.assertEqual(self.drex_calls, [])
      self.assertEqual(self.audit_rows()[-1]['model'], hook.PPLX_MODEL)
      self.assertIn('[auto-memory:jev:short]', self.deliver())

  def test_pplx_404_or_429_cools_pplx_only_and_falls_to_jev(self):
    def pplx_404(_base, path, _key, body=None, **kwargs):
      if _base == hook.PPLX_BASE:
        self.pplx_calls.append(body)
        raise urllib.error.HTTPError(hook.PPLX_BASE, 404, 'promo ended', {}, None)
      return self.fake_http(_base, path, _key, body, **kwargs)
    self.pplx_endpoint_patch.stop()
    self.http_patch.stop()
    with patch.object(hook, 'pplx_endpoint', return_value=(hook.PPLX_BASE, 'test-only-pplx')), \
         patch.object(hook, 'http', side_effect=pplx_404):
      self.invoke()
      budget = json.loads((hook.automatic_dir() / 'budget.json').read_text())
      self.assertGreater(budget['pplx_cooldown_until'], time.time())
      self.assertNotIn('cooldown_until', budget)
      self.assertEqual((len(self.pplx_calls), len(self.calls), len(self.drex_calls)), (1, 1, 0))
      self.assertEqual(self.audit_rows()[-1]['model'], hook.MODEL)
      # Next turn skips cooled pplx leg directly to Jev
      self.deliver()
      self.next_turn()
      self.invoke()
      self.assertEqual((len(self.pplx_calls), len(self.calls), len(self.drex_calls)), (1, 2, 0))

  def test_pplx_and_jev_both_fail_fall_to_drex(self):
    def cascade(_base, path, _key, body=None, **kwargs):
      if _base == hook.PPLX_BASE:
        self.pplx_calls.append(body)
        raise TimeoutError('magpie timeout')
      if _base == hook.BASE and path == '/v1/systemone':
        self.calls.append(body)
        raise urllib.error.HTTPError(hook.BASE, 429, 'quota', {}, None)
      return self.fake_http(_base, path, _key, body, **kwargs)
    self.pplx_endpoint_patch.stop()
    self.http_patch.stop()
    with patch.object(hook, 'pplx_endpoint', return_value=(hook.PPLX_BASE, 'test-only-pplx')), \
         patch.object(hook, 'http', side_effect=cascade):
      self.invoke()
      self.assertEqual((len(self.pplx_calls), len(self.calls), len(self.drex_calls)), (1, 1, 1))
      self.assertEqual(self.audit_rows()[-1]['model'], hook.DREX_MODEL)

  def test_pplx_nonzero_cost_disables_all_legs(self):
    self.pplx_response['usage']['cost'] = 0.02
    self.pplx_endpoint_patch.stop()
    with patch.object(hook, 'pplx_endpoint', return_value=(hook.PPLX_BASE, 'test-only-pplx')), \
         self.assertRaisesRegex(ValueError, 'nonzero_cost'):
      self.invoke()
    self.assertTrue(hook.disabled())
    self.assertEqual((self.calls, self.drex_calls), ([], []))

  def test_pplx_unexpected_model_falls_to_jev(self):
    self.pplx_response['model'] = 'some-other-model'
    self.pplx_endpoint_patch.stop()
    with patch.object(hook, 'pplx_endpoint', return_value=(hook.PPLX_BASE, 'test-only-pplx')):
      self.invoke()
      self.assertEqual((len(self.pplx_calls), len(self.calls), len(self.drex_calls)), (1, 1, 0))
      self.assertEqual(self.audit_rows()[-1]['model'], hook.MODEL)

  def test_pplx_fail_falls_to_vercel_and_caches_credits_check(self):
    def pplx_404_vercel_ok(_base, path, _key, body=None, **kwargs):
      if _base == hook.PPLX_BASE and body['model'] == hook.PPLX_MODEL:
        self.pplx_calls.append(body)
        raise urllib.error.HTTPError(hook.PPLX_BASE, 404, 'promo ended', {}, None)
      return self.fake_http(_base, path, _key, body, **kwargs)
    self.pplx_endpoint_patch.stop()
    self.vercel_credits_endpoint_patch.stop()
    self.http_patch.stop()
    with patch.object(hook, 'pplx_endpoint', return_value=(hook.PPLX_BASE, 'test-only-pplx')), \
         patch.object(hook, 'vercel_credits_endpoint', return_value=(hook.VERCEL_CREDITS_BASE, 'test-only-vercel-credits')), \
         patch.object(hook, 'http', side_effect=pplx_404_vercel_ok):
      self.assertEqual(self.invoke(), '')
      self.assertFalse(hook.disabled())
      self.assertEqual((len(self.pplx_calls), len(self.vercel_calls), len(self.calls), len(self.drex_calls)), (1, 1, 0, 0))
      self.assertEqual(self.vercel_credits_calls, 1)
      row = self.audit_rows()[-1]
      self.assertEqual(row['model'], hook.VERCEL_MODEL)
      self.assertEqual(row['usage']['vercel_credit_cost'], 0.000012)
      self.assertIn('[auto-memory:jev:short]', self.deliver())
      # Next turn skips cooled pplx AND reuses hourly cached /v1/credits without re-querying
      self.next_turn()
      self.invoke()
      self.assertEqual((len(self.pplx_calls), len(self.vercel_calls), self.vercel_credits_calls), (1, 2, 1))
      log_text = (self.home / '.claude/logs/auto-memory-jev.jsonl').read_text()
      self.assertFalse('test-only-vercel-credits' in log_text, 'vercel credits token leaked to audit log')
      self.assertFalse('test-only-pplx' in log_text, 'magpie key leaked to audit log')

  def test_vercel_credits_guard_rejects_paid_or_depleted_and_falls_to_jev(self):
    def pplx_down(_base, path, _key, body=None, **kwargs):
      if _base == hook.PPLX_BASE and body['model'] == hook.PPLX_MODEL:
        raise TimeoutError('openrouter down')
      return self.fake_http(_base, path, _key, body, **kwargs)
    self.pplx_endpoint_patch.stop()
    self.vercel_credits_endpoint_patch.stop()
    self.http_patch.stop()
    bad_states = (
      {'balance': '0', 'token_pass': None},
      {'balance': '-0.01', 'token_pass': None},
      {'balance': '10.00', 'token_pass': None},
      {'balance': '4.50', 'token_pass': {'active': True}},
      {'balance': '4.50'},  # missing token_pass key fails closed
      {'balance': 'invalid', 'token_pass': None},
      {'balance': True, 'token_pass': None},
    )
    with patch.object(hook, 'pplx_endpoint', return_value=(hook.PPLX_BASE, 'test-only-pplx')), \
         patch.object(hook, 'vercel_credits_endpoint', return_value=(hook.VERCEL_CREDITS_BASE, 'test-only-vercel-credits')), \
         patch.object(hook, 'http', side_effect=pplx_down):
      for idx, state in enumerate(bad_states):
        self.vercel_credits_response = state
        cache_file = hook.automatic_dir() / 'vercel-free-credits.json'
        if cache_file.exists():
          cache_file.unlink()
        if idx > 0:
          self.deliver()
          self.next_turn(f'Standing rule case {idx}')
        self.invoke()
        self.assertFalse(hook.disabled())
        self.assertEqual(self.vercel_calls, [])
        self.assertEqual(len(self.calls), idx + 1)
        self.assertEqual(self.audit_rows()[-1]['model'], hook.MODEL)
      # Negative /v1/credits result stays cached for 1h so next turn does not re-hit /v1/credits
      calls_before = self.vercel_credits_calls
      self.deliver()
      self.next_turn('Cached negative check turn')
      self.invoke()
      self.assertEqual(self.vercel_credits_calls, calls_before)

  def test_vercel_402_or_429_cools_vercel_only_and_falls_to_jev(self):
    status_to_raise = [429]
    def pplx_404_vercel_err(_base, path, _key, body=None, **kwargs):
      if _base == hook.PPLX_BASE and body['model'] == hook.PPLX_MODEL:
        self.pplx_calls.append(body)
        raise urllib.error.HTTPError(hook.PPLX_BASE, 404, 'promo ended', {}, None)
      if _base == hook.PPLX_BASE and body['model'] == hook.VERCEL_MODEL:
        self.vercel_calls.append(body)
        raise urllib.error.HTTPError(hook.PPLX_BASE, status_to_raise[0], 'limit', {}, None)
      return self.fake_http(_base, path, _key, body, **kwargs)
    self.pplx_endpoint_patch.stop()
    self.vercel_credits_endpoint_patch.stop()
    self.http_patch.stop()
    with patch.object(hook, 'pplx_endpoint', return_value=(hook.PPLX_BASE, 'test-only-pplx')), \
         patch.object(hook, 'vercel_credits_endpoint', return_value=(hook.VERCEL_CREDITS_BASE, 'test-only-vercel-credits')), \
         patch.object(hook, 'http', side_effect=pplx_404_vercel_err):
      self.invoke()
      budget = json.loads((hook.automatic_dir() / 'budget.json').read_text())
      self.assertGreater(budget['vercel_cooldown_until'], time.time())
      self.assertNotIn('cooldown_until', budget)
      self.assertEqual((len(self.vercel_calls), len(self.calls)), (1, 1))
      # Next turn skips cooled vercel leg directly to Jev
      self.deliver()
      self.next_turn()
      self.invoke()
      self.assertEqual((len(self.vercel_calls), len(self.calls)), (1, 2))
      # Expire vercel cooldown and verify 402 writes free_ok=False cache + sets cooldown
      budget['vercel_cooldown_until'] = 0
      (hook.automatic_dir() / 'budget.json').write_text(hook.dump(budget))
      status_to_raise[0] = 402
      self.deliver()
      self.next_turn('After cooldown expiry.')
      self.invoke()
      cached = json.loads((hook.automatic_dir() / 'vercel-free-credits.json').read_text())
      self.assertIs(cached['free_ok'], False)
      self.assertEqual((len(self.vercel_calls), len(self.calls)), (2, 3))

  def test_vercel_malformed_cache_or_payload_falls_through_cleanly(self):
    hook.automatic_dir().mkdir(parents=True, exist_ok=True)
    (hook.automatic_dir() / 'vercel-free-credits.json').write_text('{corrupt-json')
    self.vercel_response = {'model': 'perplexity/pplx-decider-v1.3', 'answers': {'direct_nudge': {'noul': 0.7}},
                            'usage': ['not-a-dict'], 'provider_metadata': ['not-a-dict']}
    def pplx_down_then_bad_vercel(_base, path, _key, body=None, **kwargs):
      if _base == hook.PPLX_BASE and body['model'] == hook.PPLX_MODEL:
        raise TimeoutError('openrouter down')
      return self.fake_http(_base, path, _key, body, **kwargs)
    self.pplx_endpoint_patch.stop()
    self.vercel_credits_endpoint_patch.stop()
    self.http_patch.stop()
    with patch.object(hook, 'pplx_endpoint', return_value=(hook.PPLX_BASE, 'test-only-pplx')), \
         patch.object(hook, 'vercel_credits_endpoint', return_value=(hook.VERCEL_CREDITS_BASE, 'test-only-vercel-credits')), \
         patch.object(hook, 'http', side_effect=pplx_down_then_bad_vercel):
      # Corrupt cache self-heals, and non-dict usage / provider_metadata still logs pending safely
      self.invoke()
      self.assertEqual(self.audit_rows()[-1]['model'], hook.VERCEL_MODEL)
      self.assertEqual(self.audit_rows()[-1]['status'], 'pending')
      # Non-JSON / malformed / unexpected model on Vercel falls through to Leg 4 Jev (with AMD Leg 3 bypassed/down in this test)
      self.deliver()
      self.next_turn('Malformed systemone response')
      self.vercel_response = {'model': 'unexpected-other-model', 'answers': {'direct_nudge': {'noul': 0.7}}}
      self.invoke()
      self.assertEqual(self.audit_rows()[-1]['model'], hook.MODEL)
      self.deliver()
      self.next_turn('Truncated JSON on credits')
      (hook.automatic_dir() / 'vercel-free-credits.json').unlink()
      def bad_credits_json(_base, path, _key, body=None, **kwargs):
        if _base == hook.PPLX_BASE and body['model'] == hook.PPLX_MODEL:
          raise TimeoutError('openrouter down')
        if _base == hook.VERCEL_CREDITS_BASE:
          raise json.JSONDecodeError('Expecting value', '<html>', 0)
        return self.fake_http(_base, path, _key, body, **kwargs)
      with patch.object(hook, 'http', side_effect=bad_credits_json):
        self.invoke()
      self.assertEqual(self.audit_rows()[-1]['model'], hook.MODEL)

  def test_all_four_legs_cascade_to_drex(self):
    def cascade_four(_base, path, _key, body=None, **kwargs):
      if _base == hook.PPLX_BASE and body['model'] == hook.PPLX_MODEL:
        self.pplx_calls.append(body)
        raise urllib.error.HTTPError(hook.PPLX_BASE, 404, 'promo ended', {}, None)
      if _base == hook.PPLX_BASE and body['model'] == hook.VERCEL_MODEL:
        self.vercel_calls.append(body)
        raise urllib.error.HTTPError(hook.PPLX_BASE, 429, 'vercel 5 rpm', {}, None)
      if _base == hook.BASE and path == '/v1/systemone':
        self.calls.append(body)
        raise urllib.error.HTTPError(hook.BASE, 429, 'jev quota', {}, None)
      return self.fake_http(_base, path, _key, body, **kwargs)
    self.pplx_endpoint_patch.stop()
    self.vercel_credits_endpoint_patch.stop()
    self.http_patch.stop()
    with patch.object(hook, 'pplx_endpoint', return_value=(hook.PPLX_BASE, 'test-only-pplx')), \
         patch.object(hook, 'vercel_credits_endpoint', return_value=(hook.VERCEL_CREDITS_BASE, 'test-only-vercel-credits')), \
         patch.object(hook, 'http', side_effect=cascade_four):
      self.invoke()
      self.assertEqual((len(self.pplx_calls), len(self.vercel_calls), len(self.calls), len(self.drex_calls)), (1, 1, 1, 1))
      self.assertEqual(self.audit_rows()[-1]['model'], hook.DREX_MODEL)
      self.assertEqual(json.loads((hook.automatic_dir() / 'budget.json').read_text())['daily_calls'], 1)

  def test_pplx_400_cools_pplx_and_amd_leg_answers_without_cost_field(self):
    seen_timeouts = []
    def pplx_400_vercel_429_amd_ok(_base, path, _key, body=None, **kwargs):
      if _base == hook.PPLX_BASE and body['model'] == hook.PPLX_MODEL:
        self.pplx_calls.append(body)
        raise urllib.error.HTTPError(hook.PPLX_BASE, 400, 'No endpoints found', {}, None)
      if _base == hook.PPLX_BASE and body['model'] == hook.VERCEL_MODEL:
        self.vercel_calls.append(body)
        raise urllib.error.HTTPError(hook.PPLX_BASE, 429, 'vercel 5 rpm', {}, None)
      if _base == hook.PPLX_BASE and body['model'] == hook.AMD_MODEL:
        seen_timeouts.append(kwargs.get('timeout'))
      return self.fake_http(_base, path, _key, body, **kwargs)
    self.pplx_endpoint_patch.stop()
    self.vercel_credits_endpoint_patch.stop()
    self.amd_endpoint_patch.stop()
    self.http_patch.stop()
    with patch.object(hook, 'pplx_endpoint', return_value=(hook.PPLX_BASE, 'test-only-pplx')), \
         patch.object(hook, 'vercel_credits_endpoint', return_value=(hook.VERCEL_CREDITS_BASE, 'test-only-vercel-credits')), \
         patch.object(hook, 'amd_endpoint', return_value=(hook.PPLX_BASE, 'test-only-amd')), \
         patch.object(hook, 'http', side_effect=pplx_400_vercel_429_amd_ok):
      self.assertEqual(self.invoke(), '')
      self.assertFalse(hook.disabled())
      budget = json.loads((hook.automatic_dir() / 'budget.json').read_text())
      self.assertGreater(budget['pplx_cooldown_until'], time.time())
      self.assertGreater(budget['vercel_cooldown_until'], time.time())
      self.assertNotIn('amd_cooldown_until', budget)
      self.assertEqual((len(self.pplx_calls), len(self.vercel_calls), len(self.amd_calls), len(self.calls), len(self.drex_calls)),
                       (1, 1, 1, 0, 0))
      self.assertEqual(seen_timeouts, [hook.AMD_TIMEOUT])
      row = self.audit_rows()[-1]
      self.assertEqual(row['model'], hook.AMD_MODEL)
      self.assertEqual(row['usage']['amd_points_est'], 0.000035)
      self.assertIn('[auto-memory:jev:short]', self.deliver())
      # Next turn skips cooled pplx (from HTTP 400!) and cooled vercel directly to AMD leg
      self.next_turn()
      self.invoke()
      self.assertEqual((len(self.pplx_calls), len(self.vercel_calls), len(self.amd_calls)), (1, 1, 2))
      log_text = (self.home / '.claude/logs/auto-memory-jev.jsonl').read_text()
      self.assertFalse('test-only-amd' in log_text, 'amd relay token leaked to audit log')

  def test_amd_cooldown_bad_payload_budget_clamp_and_five_leg_cascade(self):
    seen_amd_timeouts = []
    mode = {'kind': 'err_429'}
    def amd_error_cascade(_base, path, _key, body=None, **kwargs):
      if _base == hook.PPLX_BASE and body['model'] == hook.PPLX_MODEL:
        self.pplx_calls.append(body)
        raise urllib.error.HTTPError(hook.PPLX_BASE, 400, 'No endpoints found', {}, None)
      if _base == hook.PPLX_BASE and body['model'] == hook.VERCEL_MODEL:
        self.vercel_calls.append(body)
        raise urllib.error.HTTPError(hook.PPLX_BASE, 429, 'vercel 5 rpm', {}, None)
      if _base == hook.PPLX_BASE and body['model'] == hook.AMD_MODEL:
        self.amd_calls.append(body)
        seen_amd_timeouts.append(kwargs.get('timeout'))
        if mode['kind'] == 'err_429':
          raise urllib.error.HTTPError(hook.PPLX_BASE, 429, 'amd 20 rpm', {}, None)
        if mode['kind'] == 'bad_noul':
          return {'model': 'd3', 'answers': {'direct_nudge': {'noul': None}}}
        if mode['kind'] == 'bad_model':
          return {'model': 'unexpected-other', 'answers': {'direct_nudge': {'noul': 0.8}}}
        return {'model': 'vllm-sr/d3', 'answers': {'direct_nudge': {'type': 'noul', 'noul': 0.75}},
                'usage': {'input_tokens': 500, 'output_tokens': 0}}
      if _base == hook.BASE and path == '/v1/systemone' and mode['kind'] == 'err_429':
        self.calls.append(body)
        raise urllib.error.HTTPError(hook.BASE, 429, 'jev quota', {}, None)
      return self.fake_http(_base, path, _key, body, **kwargs)
    self.pplx_endpoint_patch.stop()
    self.vercel_credits_endpoint_patch.stop()
    self.amd_endpoint_patch.stop()
    self.http_patch.stop()
    # Direct unit check of amd_endpoint() test-mode validation and non-test delegation
    with patch.dict(os.environ, {'JEV_MEMORY_TEST_MODE': '1', 'JEV_MEMORY_AMD_TEST_URL': ''}):
      with self.assertRaisesRegex(ValueError, 'missing_amd_key'):
        hook.amd_endpoint()
    with patch.dict(os.environ, {'JEV_MEMORY_TEST_MODE': '1', 'JEV_MEMORY_AMD_TEST_URL': 'https://evil.example'}):
      with self.assertRaisesRegex(ValueError, 'invalid_test_endpoint'):
        hook.amd_endpoint()
    with patch.dict(os.environ, {'JEV_MEMORY_TEST_MODE': '1', 'JEV_MEMORY_AMD_TEST_URL': 'http://127.0.0.1:18317'}):
      self.assertEqual(hook.amd_endpoint(), ('http://127.0.0.1:18317', 'test-only-amd'))
    with patch.dict(os.environ, {'JEV_MEMORY_TEST_MODE': ''}), \
         patch.object(hook, 'pplx_endpoint', return_value=(hook.PPLX_BASE, 'test-only-pplx')):
      self.assertEqual(hook.amd_endpoint(), (hook.PPLX_BASE, 'test-only-pplx'))

    session_file = 'session-' + hook.sha('session-1')[:24] + '.json'
    with patch.object(hook, 'pplx_endpoint', return_value=(hook.PPLX_BASE, 'test-only-pplx')), \
         patch.object(hook, 'vercel_credits_endpoint', return_value=(hook.VERCEL_CREDITS_BASE, 'test-only-vercel-credits')), \
         patch.object(hook, 'amd_endpoint', return_value=(hook.PPLX_BASE, 'test-only-amd')), \
         patch.object(hook, 'http', side_effect=amd_error_cascade):
      self.invoke()
      budget = json.loads((hook.automatic_dir() / 'budget.json').read_text())
      self.assertGreater(budget['amd_cooldown_until'], time.time())
      self.assertEqual((len(self.pplx_calls), len(self.vercel_calls), len(self.amd_calls), len(self.calls), len(self.drex_calls)),
                       (1, 1, 1, 1, 1))
      self.assertEqual(self.audit_rows()[-1]['model'], hook.DREX_MODEL)
      # Active amd_cooldown_until skips AMD leg on the very next turn
      self.deliver()
      self.next_turn('While AMD is cooling down.')
      self.invoke()
      self.assertEqual(len(self.amd_calls), 1)
      self.assertEqual(len(self.drex_calls), 2)
      # Malformed noul (None) and unexpected model fall through to Leg 4 Jev without disabling
      budget = json.loads((hook.automatic_dir() / 'budget.json').read_text())
      budget['amd_cooldown_until'] = 0
      budget['cooldown_until'] = 0
      (hook.automatic_dir() / 'budget.json').write_text(hook.dump(budget))
      for kind in ('bad_noul', 'bad_model'):
        mode['kind'] = kind
        self.deliver()
        self.next_turn(f'Payload check {kind}.')
        self.invoke()
        self.assertFalse(hook.disabled())
        self.assertEqual(self.audit_rows()[-1]['model'], hook.MODEL)
      self.assertEqual(len(self.amd_calls), 3)
      # Mid-range remaining budget (0.8 <= avail < 4.5) clamps timeout and accepts vllm-sr/d3
      mode['kind'] = 'ok_vllm'
      self.deliver()
      self.next_turn('Mid budget clamp turn.')
      with hook.SafeDirectory(hook.automatic_dir()) as d, d.lock(session_file + '.lock'):
        st = json.loads(d.read(session_file) or '{}')
        hook.run_stop(self.payload, d, st, session_file, hook_started=time.monotonic() - 4.7)
      self.assertEqual(len(self.amd_calls), 4)
      self.assertGreaterEqual(seen_amd_timeouts[-1], hook.AMD_MIN_BUDGET_S)
      self.assertLess(seen_amd_timeouts[-1], hook.AMD_TIMEOUT)
      self.assertEqual(self.audit_rows()[-1]['model'], hook.AMD_MODEL)
      # Tight budget (< 0.8s) skips slow AMD leg cleanly without calling it
      self.deliver()
      self.next_turn('Budget tight turn.')
      with hook.SafeDirectory(hook.automatic_dir()) as d, d.lock(session_file + '.lock'):
        st = json.loads(d.read(session_file) or '{}')
        hook.run_stop(self.payload, d, st, session_file, hook_started=time.monotonic() - 6.5)
      self.assertEqual(len(self.amd_calls), 4)
      self.assertEqual(self.audit_rows()[-1]['model'], hook.MODEL)


if __name__ == '__main__':
  suite = unittest.defaultTestLoader.loadTestsFromTestCase(ReminderTests)
  result = unittest.TextTestRunner(verbosity=2).run(suite)
  if result.wasSuccessful():
    print('AUTO_MEMORY_JEV_CONTRACTS_OK')
  sys.exit(0 if result.wasSuccessful() else 1)
