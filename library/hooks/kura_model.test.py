#!/usr/bin/env python3
"""只用合成輸入與本機短程式驗證三個公開 hook 的接線。"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
TASKS = ('memory-reminder', 'memory-ripple', 'ask-explainer')
FAKE = '''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
home = Path(__file__).parent
request = json.load(sys.stdin)
with (home/'seen').open('a') as log:
  print(json.dumps(request), file=log)
assert len(sys.argv) == 1 and 'UNRELATED_PRIVATE_CONFIG' not in os.environ
mode = (home/'mode').read_text()
if mode == 'fail':
  print('fixture-internal-error', file=sys.stderr)
  sys.exit(7)
if mode == 'malformed':
  print('not JSON')
  sys.exit(0)
answers = {
  'memory-reminder': {'score': 0.7},
  'memory-ripple': {'should_fire': False, 'kind': 'incremental', 'confidence': 0.88},
  'ask-explainer': {'does': '示範', 'risk': '低', 'touches': '測例', 'reversible': '是', 'mismatch': '無'},
}
print(json.dumps({'model': 'other' if mode == 'mismatch' else request['model'],
                  'result': {} if mode == 'empty' else answers[request['task']]}))
'''


class SingleModelTest(unittest.TestCase):
  def setUp(self):
    self.temp = tempfile.TemporaryDirectory()
    self.addCleanup(self.temp.cleanup)
    self.home = Path(self.temp.name).resolve()
    self.exe = self.home / 'my reader'
    self.exe.write_text(FAKE)
    self.exe.chmod(0o700)
    self.case_number = 0
    self.env = dict(HOME=str(self.home), PATH=os.environ['PATH'], TMPDIR=str(self.home),
                    KURA_MODEL_COMMAND=str(self.exe), KURA_MODEL_ID='fixture', UNRELATED_PRIVATE_CONFIG='fixture',
                    MEMORY_RIPPLE_GEMINI_RETRIES='2', MEMORY_RIPPLE_FALLBACK_MODEL='other')

  def run_case(self, task, mode, **override):
    self.assertTrue((HERE/'kura_model.py').is_file(), 'do not run a private hook in this fixture')
    env = {**self.env, 'KURA_MODEL_TASKS': task, **override}
    (self.home/'mode').write_text(mode)
    seen = self.home/'seen'
    seen.unlink(missing_ok=True)
    success = mode == 'ok'
    if task == 'memory-reminder':
      journal = self.home/'.claude/projects/demo/session.jsonl'
      journal.parent.mkdir(parents=True, exist_ok=True)
      final = 'Understood. I will check the public files.'
      journal.write_text(json.dumps({'type': 'user', 'uuid': 'human-'+mode, 'message': {'content': 'Always check public files.'}})+'\n'+
                         json.dumps({'type': 'assistant', 'uuid': 'answer-'+mode, 'message': {'id': 'answer-'+mode, 'content': [{'type': 'text', 'text': final}], 'stop_reason': 'end_turn'}})+'\n')
      self.case_number += 1
      data = {'session_id': 'fixture-'+str(self.case_number), 'transcript_path': str(journal), 'cwd': str(self.home),
              'last_assistant_message': final, 'hook_event_name': 'Stop'}
      args = [HERE/'auto-memory-jev.py', 'stop']
    elif task == 'memory-ripple':
      data = {'file': 'demo.md', 'relative_path': 'demo.md', 'old': 'old', 'new': 'new', 'mechanical_fired': True}
      args = [HERE/'memory-ripple-runtime.py', 'gemini']
    else:
      gate = self.home/'gate.py'
      gate.write_text('import json;print(json.dumps({"hookSpecificOutput":{"permissionDecision":"ask","permissionDecisionReason":"original"}}))')
      data = {'tool_name': 'Bash', 'tool_input': {'command': 'echo fixture'}, 'cwd': str(self.home)}
      args = [HERE/'ask-explainer.py', sys.executable, gate]
    r = subprocess.run([sys.executable, '-IB', *args], env=env, cwd=self.home, input=json.dumps(data),
                       text=True, capture_output=True, timeout=10)
    self.assertEqual(r.returncode, 0)
    self.assertNotIn('fixture-internal-error', r.stdout+r.stderr)
    calls = [json.loads(l) for l in seen.read_text().splitlines()] if seen.exists() else []
    self.assertEqual(len(calls), 0 if mode == 'off' else 1)
    if calls:
      self.assertEqual((calls[0]['task'], calls[0]['model']), (task, 'fixture'))
      self.assertEqual(set(calls[0]), {'task','model','input'})
    if task == 'memory-reminder':
      self.assertEqual(r.stdout, '')
      if calls:
        self.assertEqual(calls[0]['input']['state']['assistant'], final)
        self.assertIn('direct_nudge', calls[0]['input']['questions'])
      directory = self.home/'.claude/hooks/state/auto-memory-jev'
      self.assertEqual(any('pending' in json.loads(f.read_text()) for f in directory.glob('session-*.json')), success)
    elif task == 'memory-ripple':
      if calls:
        self.assertIn('demo.md', calls[0]['input']['user'])
      result = json.loads(r.stdout)
      self.assertEqual(result['status'], 'judged' if success else 'unavailable')
      if success:
        self.assertIs(result['should_fire'], False)
        self.assertEqual(result['confidence'], 0.88)
    else:
      if calls:
        self.assertIn('echo fixture', calls[0]['input']['user'])
      hso = json.loads(r.stdout)['hookSpecificOutput']
      self.assertEqual(hso['permissionDecision'], 'ask')
      self.assertTrue(hso['permissionDecisionReason'].startswith('original'))
      self.assertEqual('風險：低' in hso['permissionDecisionReason'], success)
      if mode == 'off':
        self.assertEqual(hso['permissionDecisionReason'], 'original')

  def test_timeout_does_not_retry(self):
    sys.path.insert(0, str(HERE))
    import kura_model
    self.exe.write_text('''#!/usr/bin/env python3
from pathlib import Path
import signal
with (Path(__file__).parent/'seen').open('a') as f:
  print('called', file=f)
signal.pause()
''')
    with self.assertRaisesRegex(RuntimeError, '^timeout$'):
      kura_model.request((str(self.exe), 'fixture', 'ask-explainer'), b'{}', 1)
    self.assertEqual((self.home/'seen').read_text().splitlines(), ['called'])

  def test_legacy_test_mode_never_uses_configured_reader(self):
    self.run_case('memory-ripple', 'off', MEMORY_RIPPLE_TEST_MODE='1')
    self.run_case('memory-reminder', 'off', JEV_MEMORY_TEST_MODE='1')

  def test_only_one_request_even_if_reader_fails(self):
    for task in TASKS:
      for mode in ('fail','mismatch','malformed','empty','ok'):
        with self.subTest(task=task, mode=mode):
          self.run_case(task, mode)

  def test_invalid_or_unselected_never_calls(self):
    for task in TASKS:
      for override in ({'KURA_MODEL_COMMAND': ''}, {'KURA_MODEL_COMMAND': 'my reader'}, {'KURA_MODEL_ID': ''},
                       {'KURA_MODEL_TASKS': ''}, {'KURA_MODEL_TASKS': task+'-other'},
                       {'KURA_MODEL_TASKS': next(t for t in TASKS if t != task)}):
        with self.subTest(task=task, option=override):
          self.run_case(task, 'off', **override)


if __name__ == '__main__':
  unittest.main()
