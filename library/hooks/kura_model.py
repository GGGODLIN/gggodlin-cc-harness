"""One opt-in reader process per judgment. The reader owns routing, cost and retries."""
import json
import os
from pathlib import Path
import re
import subprocess


def select(task):
  # 舊測例會繼承使用者環境；沒有替身時不能把測資交給已設定的接線。
  if task == 'memory-reminder' and os.environ.get('JEV_MEMORY_TEST_MODE') == '1':
    return None
  if task in ('memory-ripple', 'c068') and os.environ.get('MEMORY_RIPPLE_TEST_MODE') == '1':
    return None
  command = os.environ.get('KURA_MODEL_COMMAND', '')
  model = os.environ.get('KURA_MODEL_ID', '')
  enabled = os.environ.get('KURA_MODEL_TASKS', '').split(',')
  if task not in enabled or not set(enabled) <= {'memory-reminder', 'memory-ripple', 'ask-explainer', 'c068'}:
    return None
  if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_./:+-]{0,127}', model):
    return None
  if not os.path.isabs(command) or not Path(command).is_file() or not os.access(command, os.X_OK):
    return None
  return command, model, task


def encode(route, data):
  _, model, task = route
  return json.dumps({'task': task, 'model': model, 'input': data}, ensure_ascii=False,
                    allow_nan=False, separators=(',', ':')).encode('utf-8')


def request(route, body, timeout):
  command, model, _ = route
  if timeout <= 0:
    raise RuntimeError('timeout')
  # The reader program is trusted, but should not inherit session keys or launch another wrapper.
  env = {k: os.environ[k] for k in ('HOME', 'PATH', 'LANG', 'LC_CTYPE', 'TMPDIR', 'TZ') if k in os.environ}
  env['ASK_EXPLAINER_INNER'] = '1'
  try:
    done = subprocess.run([command], input=body, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          timeout=timeout, env=env, cwd=Path(command).parent)
  except subprocess.TimeoutExpired:
    raise RuntimeError('timeout') from None
  if done.returncode:
    raise RuntimeError('reader_failed')
  try:
    reply = json.loads(done.stdout.decode('utf-8'))
  except (ValueError, RecursionError):
    raise RuntimeError('malformed_json') from None
  if not isinstance(reply, dict) or not isinstance(reply.get('result'), dict):
    raise RuntimeError('response_shape')
  if reply.get('model') != model:
    raise RuntimeError('model_mismatch')
  return reply
