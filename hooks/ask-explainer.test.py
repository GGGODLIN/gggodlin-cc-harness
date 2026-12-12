#!/usr/bin/env python3
import json
import os
import shutil
import subprocess
import sys
import importlib.util
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

HOOKS = Path(__file__).parent
WRAPPER = HOOKS / 'ask-explainer.py'
GATE = HOOKS / 'acme-db-write-gate.py'
READING = {'does': '印出一段文字', 'touches': '只有標準輸出', 'reversible': '不需復原', 'mismatch': '只是提到主機名、不會連線', 'risk': '低'}

FAKE_CLAUDE = r'''#!/usr/bin/env python3
import json, os, sys
env = {k: os.environ[k] for k in ('ANTHROPIC_BASE_URL', 'ANTHROPIC_DEFAULT_HAIKU_MODEL', 'CLAUDE_CONFIG_DIR') if k in os.environ}
open(os.environ['FAKE_SEEN'], 'w').write(json.dumps({'argv': sys.argv[1:], 'stdin': sys.stdin.read(), 'env': env}))
mode = os.environ.get('FAKE_MODE', 'ok')
if mode == 'fail':
  sys.exit(3)
text = os.environ['FAKE_TEXT'] if mode == 'ok' else 'not json'
print(json.dumps({'is_error': False, 'result': text}))
'''


GROQ_READING = {**READING, 'risk': '中', 'mismatch': '只是提到 X，不會連線／寫入'}


class FakeRelay:
  def __init__(self, reply):
    seen = self.seen = []

    class Handler(BaseHTTPRequestHandler):
      def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        seen.append({'path': self.path, 'auth': self.headers.get('Authorization'), 'body': body})
        out = json.dumps({'choices': [{'message': {'content': reply}}]}).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(out)))
        self.end_headers()
        self.wfile.write(out)

      def log_message(self, *a):
        pass

    self.server = HTTPServer(('127.0.0.1', 0), Handler)
    self.url = f'http://127.0.0.1:{self.server.server_port}'
    threading.Thread(target=self.server.serve_forever, daemon=True).start()

  def close(self):
    self.server.shutdown()
    self.server.server_close()


def closed_port():
  s = HTTPServer(('127.0.0.1', 0), BaseHTTPRequestHandler)
  port = s.server_port
  s.server_close()
  return f'http://127.0.0.1:{port}'


def gate_script(body):
  return f'#!/usr/bin/env python3\nimport sys\nsys.stdin.read()\n{body}\n'


class WrapperTest(unittest.TestCase):
  def setUp(self):
    self.tmp = Path(tempfile.mkdtemp())
    self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
    self.fake = self.tmp / 'claude'
    self.fake.write_text(FAKE_CLAUDE)
    self.fake.chmod(0o755)
    self.seen = self.tmp / 'seen.json'
    self.state = self.tmp / 'state'
    keys = self.tmp / 'keys.env'
    keys.write_text('CLIPROXY_KEY_CC="test-relay-key"\n')
    # Default: Groq is unreachable, so every existing case exercises the Haiku fallback leg.
    self.env = {**os.environ, 'ASK_EXPLAINER_CLAUDE': str(self.fake), 'ASK_EXPLAINER_STATE_DIR': str(self.state),
                'ASK_EXPLAINER_RELAY': closed_port(), 'ASK_EXPLAINER_KEYS_FILE': str(keys),
                'FAKE_SEEN': str(self.seen), 'FAKE_TEXT': json.dumps(READING, ensure_ascii=False)}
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
    self.assertTrue(hso['permissionDecisionReason'].startswith('[gate] 這個指令會連正式庫\n\n【第三方判讀・haiku】風險：低'))
    self.assertIn('字面與實際不符：只是提到主機名、不會連線', hso['permissionDecisionReason'])
    argv = json.loads(self.seen.read_text())['argv']
    for flag in ('--safe-mode', '--no-session-persistence', '--strict-mcp-config'):
      self.assertIn(flag, argv)
    self.assertEqual(argv[argv.index('--tools') + 1], '')
    log = json.loads((self.state / 'ask-explainer.log').read_text().splitlines()[-1])
    self.assertEqual((log['outcome'], log['model'], log['risk']), ('read', 'haiku', '低'))
    self.assertTrue(log['misses'][0].startswith('groq-qwen：'))

  # boundary: model failure keeps the ask and says the reading failed
  def test_model_failure_keeps_ask_with_note(self):
    r = self.run_wrapper(self.wrapped(self.ask_body()), env={**self.env, 'FAKE_MODE': 'fail'})
    hso = json.loads(r.stdout)['hookSpecificOutput']
    self.assertEqual(hso['permissionDecision'], 'ask')
    self.assertIn('【第三方判讀失敗】groq-qwen：', hso['permissionDecisionReason'])
    self.assertIn('haiku：呼叫失敗（claude -p 結束碼 3）', hso['permissionDecisionReason'])

  def test_unparsable_reply_keeps_ask_with_note(self):
    r = self.run_wrapper(self.wrapped(self.ask_body()), env={**self.env, 'FAKE_MODE': 'garbage'})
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

  # lifecycle: the inner claude -p carries a marker; a wrapper that sees it never reads again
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

  # the real acme gate, wrapped: a script handed the prod host asks, and the reading is appended
  def test_real_acme_gate_wrapped(self):
    if not GATE.is_file():
      self.skipTest(f'{GATE.name} is not present in this checkout')
    env = {**self.env, 'acme_DB_GATE_STATE_DIR': str(self.tmp / 'gate-state')}
    r = self.run_wrapper([sys.executable, str(GATE)], command='bash run.sh ' + 'acme-db-pl-' + '0' + ' write.js', env=env)
    hso = json.loads(r.stdout)['hookSpecificOutput']
    self.assertEqual(hso['permissionDecision'], 'ask')
    self.assertIn('[acme-db-write-gate]', hso['permissionDecisionReason'])
    self.assertIn('【第三方判讀・haiku】', hso['permissionDecisionReason'])

  # Groq leg answers: its reading is used, the request is pinned, and Haiku is never started
  def test_groq_reading_used_without_haiku(self):
    relay = FakeRelay(json.dumps(GROQ_READING, ensure_ascii=False))
    self.addCleanup(relay.close)
    r = self.run_wrapper(self.wrapped(self.ask_body()), env={**self.env, 'ASK_EXPLAINER_RELAY': relay.url})
    reason = json.loads(r.stdout)['hookSpecificOutput']['permissionDecisionReason']
    self.assertIn('【第三方判讀・groq-qwen】風險：中', reason)
    self.assertFalse(self.seen.exists())
    req = relay.seen[0]
    self.assertEqual((req['path'], req['auth']), ('/v1/chat/completions', 'Bearer test-relay-key'))
    self.assertEqual((req['body']['model'], req['body']['temperature']), ('groq/qwen3.8-27b', 0))
    self.assertNotIn('misses', json.loads((self.state / 'ask-explainer.log').read_text().splitlines()[-1]))

  def test_groq_garbage_falls_back_to_haiku(self):
    relay = FakeRelay('not json')
    self.addCleanup(relay.close)
    r = self.run_wrapper(self.wrapped(self.ask_body()), env={**self.env, 'ASK_EXPLAINER_RELAY': relay.url})
    self.assertIn('【第三方判讀・haiku】', json.loads(r.stdout)['hookSpecificOutput']['permissionDecisionReason'])
    self.assertEqual(len(relay.seen), 1)

  # boundary: a prompt past Groq's size cap skips Groq entirely instead of eating a 413
  def test_long_prompt_skips_groq(self):
    relay = FakeRelay(json.dumps(GROQ_READING, ensure_ascii=False))
    self.addCleanup(relay.close)
    (self.tmp / 'big.js').write_text('// pad\n' * 3000)
    r = self.run_wrapper(self.wrapped(self.ask_body()), command='node big.js',
                         env={**self.env, 'ASK_EXPLAINER_RELAY': relay.url})
    self.assertIn('【第三方判讀・haiku】', json.loads(r.stdout)['hookSpecificOutput']['permissionDecisionReason'])
    self.assertEqual(relay.seen, [])
    log = json.loads((self.state / 'ask-explainer.log').read_text().splitlines()[-1])
    self.assertEqual(log['misses'], ['groq-qwen：內容過長，略過'])

  # regression: an inherited slot map may route `--model haiku` to a slow model and cause reading timeouts
  def test_haiku_leg_drops_slot_mapping_and_pins_model(self):
    env = {**self.env, 'ANTHROPIC_BASE_URL': 'http://127.0.0.1:8318', 'ANTHROPIC_DEFAULT_HAIKU_MODEL': 'gpt-6.2-sol[1m]',
           'CLAUDE_CONFIG_DIR': str(self.tmp / 'cfg')}
    self.run_wrapper(self.wrapped(self.ask_body()), env=env)
    seen = json.loads(self.seen.read_text())
    self.assertEqual(seen['env'], {'CLAUDE_CONFIG_DIR': str(self.tmp / 'cfg')})
    self.assertEqual(seen['argv'][seen['argv'].index('--model') + 1], 'claude-haiku-5-5')

  def test_non_local_relay_is_refused(self):
    r = self.run_wrapper(self.wrapped(self.ask_body()), env={**self.env, 'ASK_EXPLAINER_RELAY': 'http://example.com:80'})
    self.assertIn('【第三方判讀・haiku】', json.loads(r.stdout)['hookSpecificOutput']['permissionDecisionReason'])
    log = json.loads((self.state / 'ask-explainer.log').read_text().splitlines()[-1])
    self.assertIn('中繼位址不是本機', log['misses'][0])

  # both legs together must stay well inside the 30 s hook timeout, or the timeout can drop the gate's ask
  def test_leg_limits_fit_hook_timeout(self):
    spec = importlib.util.spec_from_file_location('aex', WRAPPER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    self.assertLessEqual(mod.GROQ_TIMEOUT_S + mod.HAIKU_TIMEOUT_S, 20)


if __name__ == '__main__':
  unittest.main()
