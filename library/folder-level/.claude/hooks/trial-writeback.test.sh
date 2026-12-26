#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
python3 -IB - <<'PY'
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

with tempfile.TemporaryDirectory() as tmp:
  root = Path(tmp)
  (root / 'hooks').mkdir()
  (root / 'trials').mkdir()
  writer = root / 'hooks/trial-writeback.py'
  shutil.copyfile('trial-writeback.py', writer)
  active = root / 'trials/active.md'
  snap = root / 'initial'
  name = 'lake [run-2]'
  now = datetime.now(timezone.utc).replace(microsecond=0)

  def marker(owner='me', expires=now + timedelta(hours=23)):
    start = expires - timedelta(hours=24)
    return f'<!-- trial-review-lock:v1 session={owner} claimed_at={start:%Y-%m-%dT%H:%M:%SZ} expires_at={expires:%Y-%m-%dT%H:%M:%SZ} -->'

  def run(action, *args, ok=True, owner='me', snapshot=snap):
    cmd = [sys.executable, '-I', str(writer), action, '--snapshot', str(snapshot), *args]
    result = subprocess.run(cmd, env=dict(os.environ, CLAUDE_CODE_SESSION_ID=owner),
                            capture_output=True, text=True, timeout=5)
    assert (result.returncode == 0) == ok, (cmd, result.stdout, result.stderr)
    assert json.loads(result.stdout)['ok'] is ok

  prefix = '# Active Trials\n\n---\n\n'
  metadata = '- started: 2026-12-01\n- status: active\n- detail: `active/lake-run-2-2026-12-01.md`\n'
  block = (f'## {name} (2026-12-15 backstop｜事件驅動)\n{marker()}\n'
           '- review-handoff: `review-evidence/run.md#trial-lake`\n' + metadata +
           '- review-log: old\n- review-log: older\n')
  extra = '## hill (2026-12-31)\n- status: active\n- review-log: 留下這行\n'
  update = ('--review', '2026-12-23 backstop｜事件驅動', '--log', '2026-12-16 等樣本')
  active.write_text(prefix + block)
  run('snapshot', '--name', name)
  assert active.read_text() == prefix + block and snap.stat().st_mode & 0o777 == 0o600
  run('snapshot', '--name', name, ok=False)
  waiting = prefix + extra + '\n' + block + '\n## newly added (2027-01-01)\n'
  active.write_text(waiting)
  run('validate')
  assert active.read_text() == waiting and snap.read_text() == block
  active.write_text(waiting.replace('old\n', 'amended\n'))
  run('validate', ok=False)
  assert active.read_text() == waiting.replace('old\n', 'amended\n') and snap.read_text() == block
  active.write_text(waiting)
  run('extend', *update)
  expected = (prefix + extra + '\n' + f'## {name} (2026-12-23 backstop｜事件驅動)\n' + metadata +
              '- review-log: 2026-12-16 等樣本\n\n## newly added (2027-01-01)\n')
  assert active.read_text() == expected
  run('close', ok=False)
  assert active.read_text() == expected

  for changed in (block.replace('old\n', 'new\n'), block.replace(marker(), marker('other')),
                  block.replace(marker(), marker(expires=now)), block.replace(marker(), ''),
                  block.replace(marker(), marker() + '\n' + marker()), block + block,
                  block.replace('session=me', 'session='), ''):
    text = prefix + changed + extra
    active.write_text(text)
    for action in (('validate',), ('extend', *update), ('close',)):
      run(*action, ok=False)
      assert active.read_text() == text and snap.read_text() == block

  for invalid in (marker(expires=now), marker('other'), marker().replace('expires_at=', 'broken='),
                  marker() + '\n' + marker()):
    active.write_text(prefix + block.replace(marker(), invalid))
    run('snapshot', '--name', name, snapshot=root / 'bad', ok=False)
    assert not (root / 'bad').exists()

  active.write_text(prefix + block + extra)
  for owner in ('', 'other'):
    run('close', owner=owner, ok=False)
  run('extend', '--review', '2026-02-30', '--log', 'why', ok=False)
  run('extend', '--review', '2026-12-23', '--log', 'why\n## surprise', ok=False)
  assert active.read_text() == prefix + block + extra
  run('close')
  assert active.read_text() == prefix + extra

  side = root / 'side'
  side.write_text(prefix + block)
  for path in (active, snap):
    for kind in ('symlink', 'hardlink', 'fifo'):
      active.write_text(prefix + block)
      path.unlink()
      if kind == 'fifo':
        os.mkfifo(path)
      elif kind == 'symlink':
        path.symlink_to(side)
      else:
        os.link(side, path)
      run('close', ok=False)
      assert side.read_text() == prefix + block
      path.unlink()
      if path == snap:
        assert active.read_text() == prefix + block
        run('snapshot', '--name', name)

  one = block.replace(name, 'lake')
  two = block.replace(name, 'hill')
  active.write_text(prefix + one + two)
  run('snapshot', '--name', 'lake', snapshot=root / 'one')
  run('snapshot', '--name', 'hill', snapshot=root / 'two')
  processes = [subprocess.Popen([sys.executable, '-I', str(writer), 'close', '--snapshot', str(root / key)],
                                stdout=subprocess.PIPE, env=dict(os.environ, CLAUDE_CODE_SESSION_ID='me'))
               for key in ('one', 'two')]
  for proc in processes:
    stdout, _ = proc.communicate(timeout=5)
    assert proc.returncode == 0 and json.loads(stdout)['ok']
  assert active.read_text() == prefix
  print('TRIAL_WRITEBACK_FIXTURES_PASS')
PY
