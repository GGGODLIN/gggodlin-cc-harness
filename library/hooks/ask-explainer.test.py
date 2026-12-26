#!/usr/bin/env python3
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOKS = Path(__file__).parent
WRAPPER = HOOKS / 'ask-explainer.py'
READING = {'does': '印出一段文字', 'touches': '只有標準輸出', 'reversible': '不需復原', 'mismatch': '只是提到主機名、不會連線', 'risk': '低'}

FAKE_READER = r'''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
base = Path(__file__).parent
req = json.load(sys.stdin)
with (base/'seen.json').open('a') as f:
  print(json.dumps({'argv':sys.argv[1:], 'stdin':req['input']['user'], 'model':req['model'],
                    'slot':'ANTHROPIC_BASE_URL' in os.environ}), file=f)
mode = (base/'mode').read_text()
if mode == 'fail': sys.exit(3)
if mode == 'garbage': print('not JSON'); sys.exit(0)
print(json.dumps({'model':'other' if mode == 'mismatch' else req['model'],
                  'result':json.loads((base/'answer').read_text())}))
'''


def gate_script(body):
  return f'#!/usr/bin/env python3\nimport sys\nsys.stdin.read()\n{body}\n'


class WrapperTest(unittest.TestCase):
  def setUp(self):
    self.tmp = Path(tempfile.mkdtemp())
    self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
    self.fake = self.tmp / 'fixture'
    self.fake.write_text(FAKE_READER)
    self.fake.chmod(0o755)
    self.seen = self.tmp / 'seen.json'
    self.state = self.tmp / 'state'
    self.mode = self.tmp / 'mode'
    self.mode.write_text('ok')
    (self.tmp / 'answer').write_text(json.dumps(READING))
    self.env = {**os.environ, 'ASK_EXPLAINER_STATE_DIR': str(self.state), 'KURA_MODEL_COMMAND': str(self.fake),
                'KURA_MODEL_ID': 'fixture', 'KURA_MODEL_TASKS': 'ask-explainer', 'ANTHROPIC_BASE_URL': 'unused'}
    self.env.pop('ASK_EXPLAINER_INNER', None)

  def wrapped(self, body):
    p = self.tmp / f'gate{len(list(self.tmp.glob("gate*")))}.py'
    p.write_text(gate_script(body))
    return [sys.executable, str(p)]

  def run_wrapper(self, wrapped, command='echo hi', env=None, cwd=None):
    payload = json.dumps({'tool_name': 'Bash', 'tool_input': {'command': command}, 'cwd': str(cwd or self.tmp)})
    return subprocess.run([sys.executable, str(WRAPPER), *wrapped], input=payload, capture_output=True, text=True,
                          env=env or self.env, timeout=30)

  def ask_body(self, reason='[gate] 這個指令會連正式庫'):
    out = {'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'ask',
                                  'permissionDecisionReason': reason}}
    return f'print({json.dumps(json.dumps(out, ensure_ascii=False))})'

  # known-good: an allow (no output) passes through and the model is never called
  def test_allow_passes_through_without_model_call(self):
    r = self.run_wrapper(self.wrapped('pass'))
    self.assertEqual((r.returncode, r.stdout), (0, ''))
    self.assertFalse(self.seen.exists())

  # known-good: a deny is handed back byte for byte
  def test_deny_is_untouched(self):
    deny = json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                              'permissionDecisionReason': 'no'}})
    r = self.run_wrapper(self.wrapped(f'print({json.dumps(deny)})'))
    self.assertEqual(r.stdout.strip(), deny)
    self.assertFalse(self.seen.exists())

  # known-bad: an ask gets the reading appended, and stays an ask
  def test_ask_gets_reading_and_stays_ask(self):
    r = self.run_wrapper(self.wrapped(self.ask_body()))
    hso = json.loads(r.stdout)['hookSpecificOutput']
    self.assertEqual(hso['permissionDecision'], 'ask')
    self.assertTrue(hso['permissionDecisionReason'].startswith('[gate] 這個指令會連正式庫\n\n【第三方判讀・fixture】風險：低'))
    self.assertIn('字面與實際不符：只是提到主機名、不會連線', hso['permissionDecisionReason'])
    seen = json.loads(self.seen.read_text())
    self.assertEqual((seen['argv'], seen['model'], seen['slot']), ([], 'fixture', False))
    log = json.loads((self.state / 'ask-explainer.log').read_text().splitlines()[-1])
    self.assertEqual((log['outcome'], log['model'], log['risk']), ('read', 'fixture', '低'))
    self.assertNotIn('misses', log)

  # boundary: model failure keeps the ask and says the reading failed
  def test_model_failure_keeps_ask_with_note(self):
    self.mode.write_text('fail')
    r = self.run_wrapper(self.wrapped(self.ask_body()))
    hso = json.loads(r.stdout)['hookSpecificOutput']
    self.assertEqual(hso['permissionDecision'], 'ask')
    self.assertIn('【第三方判讀失敗】', hso['permissionDecisionReason'])
    self.assertEqual(len(self.seen.read_text().splitlines()), 1)

  def test_unparsable_reply_keeps_ask_with_note(self):
    self.mode.write_text('garbage')
    r = self.run_wrapper(self.wrapped(self.ask_body()))
    hso = json.loads(r.stdout)['hookSpecificOutput']
    self.assertEqual(hso['permissionDecision'], 'ask')
    self.assertIn('回覆格式無法解析', hso['permissionDecisionReason'])

  # boundary: the wrapped hook's exit code and output survive, so `|| exit 2` still fails closed
  def test_wrapped_exit_code_and_output_pass_through(self):
    r = self.run_wrapper(self.wrapped('print("partial"); sys.exit(1)'))
    self.assertEqual((r.returncode, r.stdout.strip()), (1, 'partial'))
    self.assertFalse(self.seen.exists())

  def test_missing_wrapped_hook_does_not_exit_zero(self):
    r = self.run_wrapper([str(self.tmp / 'nope.py')])
    self.assertNotEqual(r.returncode, 0)

  # lifecycle: the reader process carries a marker; a wrapper that sees it never reads again
  def test_inner_marker_passes_through(self):
    r = self.run_wrapper(self.wrapped(self.ask_body()), env={**self.env, 'ASK_EXPLAINER_INNER': '1'})
    self.assertEqual(json.loads(r.stdout)['hookSpecificOutput']['permissionDecisionReason'], '[gate] 這個指令會連正式庫')
    self.assertFalse(self.seen.exists())

  def test_script_is_sent_masked_and_imports_are_named(self):
    (self.tmp / 'w.js').write_text("import { db } from './db.js'\nconst uri = 'mongodb://owner:S3cr3t@h/x'\n")
    r = self.run_wrapper(self.wrapped(self.ask_body()), command='node w.js')
    sent = json.loads(self.seen.read_text())['stdin']
    self.assertIn('腳本 w.js 全文', sent)
    self.assertIn('mongodb://***:***@h/x', sent)
    self.assertNotIn('S3cr3t', sent)
    self.assertIn('腳本 w.js 另引用了 ./db.js，這些沒有送審', json.loads(r.stdout)['hookSpecificOutput']['permissionDecisionReason'])

  def test_unreadable_script_is_named(self):
    r = self.run_wrapper(self.wrapped(self.ask_body()), command='node gone.js')
    self.assertIn('未讀到腳本 gone.js', json.loads(r.stdout)['hookSpecificOutput']['permissionDecisionReason'])

  def test_log_symlink_is_not_written_through(self):
    self.state.mkdir()
    target = self.tmp / 'elsewhere.txt'
    target.write_text('keep\n')
    (self.state / 'ask-explainer.log').symlink_to(target)
    self.run_wrapper(self.wrapped(self.ask_body()))
    self.assertEqual(target.read_text(), 'keep\n')

  def test_synthetic_gate_wrapped(self):
    gate = self.tmp / 'sample-gate.py'
    gate.write_text("import json, sys\nif json.load(sys.stdin)['tool_input']['command'] == 'publish sample':\n  "
                    + self.ask_body('[sample-gate] 請確認發布'))
    wrapped = [sys.executable, str(gate)]
    self.assertEqual(self.run_wrapper(wrapped, command='preview sample').stdout, '')
    r = self.run_wrapper(wrapped, command='publish sample')
    self.assertEqual(r.returncode, 0)
    hso = json.loads(r.stdout)['hookSpecificOutput']
    self.assertEqual(hso['permissionDecision'], 'ask')
    self.assertTrue(hso['permissionDecisionReason'].startswith('[sample-gate] 請確認發布\n\n【第三方判讀・fixture】'))

  def test_unconfigured_keeps_original_ask(self):
    gate = self.wrapped(self.ask_body())
    expected = subprocess.run(gate, input='', text=True, capture_output=True)
    for choice in (None, '', 'typo', 'ask-explainer,unknown'):
      env = dict(self.env)
      env.pop('KURA_MODEL_TASKS')
      if choice is not None:
        env['KURA_MODEL_TASKS'] = choice
      result = self.run_wrapper(gate, env=env)
      self.assertEqual((result.returncode, result.stdout), (expected.returncode, expected.stdout))
    self.assertFalse(self.seen.exists())
    self.assertFalse((self.state / 'ask-explainer.log').exists())

  def test_bad_model_is_not_retried(self):
    self.mode.write_text('mismatch')
    result = self.run_wrapper(self.wrapped(self.ask_body()))
    hso = json.loads(result.stdout)['hookSpecificOutput']
    self.assertEqual(hso['permissionDecision'], 'ask')
    self.assertIn('【第三方判讀失敗】', hso['permissionDecisionReason'])
    self.assertEqual(len(self.seen.read_text().splitlines()), 1)

  def test_long_prompt_stays_on_reader_program(self):
    r = self.run_wrapper(self.wrapped(self.ask_body()), command='echo ' + 'z'*13000)
    self.assertIn('fixture', json.loads(r.stdout)['hookSpecificOutput']['permissionDecisionReason'])
    self.assertEqual(len(self.seen.read_text().splitlines()), 1)

  def test_non_local_reader_is_refused(self):
    r = self.run_wrapper(self.wrapped(self.ask_body()), env={**self.env, 'KURA_MODEL_COMMAND': 'https://example.invalid'})
    self.assertFalse(self.seen.exists())
    self.assertEqual(json.loads(r.stdout)['hookSpecificOutput']['permissionDecisionReason'], '[gate] 這個指令會連正式庫')

  def test_timeout_fits_hook(self):
    self.assertIn('kura_model.request(route, body, 15)', WRAPPER.read_text())


if __name__ == '__main__':
  unittest.main()
