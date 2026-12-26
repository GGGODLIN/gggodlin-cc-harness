"""只更新 active.md；明細搬存和封存仍由 trial-review 負責。"""

import argparse
import fcntl
import json
import os
import re
import stat
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path

ACTIVE = Path(__file__).resolve().parents[1] / 'trials' / 'active.md'
REVIEW = r'[0-9]{4}-[0-9]{2}-[0-9]{2}[^)\r\n]*'
HEADING = re.compile(rf'## +(.+?) *\(({REVIEW})\) *')
LOCK = re.compile(r'<!-- trial-review-lock:v1 session=(\S+) claimed_at=(\S+) expires_at=(\S+) -->')


def read_regular(path):
  # 不跟隨意外的連結，也不在 FIFO 上等另一端。
  with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as f:
    info = os.fstat(f.fileno())
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.getuid():
      raise ValueError('unsafe-file')
    return f.read().decode('utf-8'), stat.S_IMODE(info.st_mode)


def title(line):
  match = HEADING.fullmatch(line.rstrip('\r\n'))
  return match[1] if match else None


def locate(lines, name):
  starts = [i for i, line in enumerate(lines) if title(line) == name]
  if len(starts) != 1:
    raise ValueError('missing-or-duplicate-trial')
  start = starts[0]
  end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith('## ')), len(lines))
  # 在檔尾新增下一項時，分隔空行不屬於原項目。
  while end > start and not lines[end - 1].strip():
    end -= 1
  return start, end


def require_owner(block):
  marker = LOCK.fullmatch(block[1].rstrip('\r\n')) if len(block) > 1 else None
  if not marker or len(re.findall(r'<!--\s*trial-review-lock', ''.join(block))) != 1:
    raise ValueError('invalid-trial-lock')
  if marker[1] != os.environ.get('CLAUDE_CODE_SESSION_ID'):
    raise ValueError('not-owner')
  claimed, expires = (datetime.strptime(s, '%Y-%m-%dT%H:%M:%S%z') for s in marker.groups()[1:])
  if claimed.utcoffset() != timedelta(0) or expires.utcoffset() != timedelta(0) or expires - claimed != timedelta(days=1):
    raise ValueError('invalid-lock-period')
  if not claimed <= datetime.now(expires.tzinfo) < expires:
    raise ValueError('inactive-trial-lock')


def extend(block, review, log):
  if not re.fullmatch(REVIEW, review) or not log.strip() or log.splitlines() != [log]:
    raise ValueError('invalid-review-or-log')
  date.fromisoformat(review[:10])
  newline = '\r\n' if block[0].endswith('\r\n') else '\n'
  heading = HEADING.fullmatch(block[0].rstrip('\r\n'))
  body = ''.join(line for line in block[2:] if not line.startswith(('- review-log:', '- review-handoff:')))
  if body and not body.endswith('\n'):
    body += newline
  return block[0][:heading.start(2)] + review + ')' + newline + body + '- review-log: ' + log + newline


def writeback(args):
  if args.action == 'snapshot':
    name = args.name
  else:
    original, _ = read_regular(args.snapshot)
    name = title(original.partition('\n')[0])
  if not name:
    raise ValueError('invalid-trial-name')

  # replace 會換掉檔案本身；鎖住固定目錄，讓各寫回者依序讀取最新版。
  directory = os.open(ACTIVE.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
  try:
    fcntl.flock(directory, fcntl.LOCK_EX)
    current, mode = read_regular(ACTIVE)
    lines = current.splitlines(keepends=True)
    start, end = locate(lines, name)
    block = lines[start:end]
    require_owner(block)
    if args.action == 'snapshot':
      with os.fdopen(os.open(args.snapshot, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as f:
        f.write(''.join(block).encode('utf-8'))
      return name
    if ''.join(block) != original:
      raise ValueError('trial-changed')
    if args.action == 'validate':
      return name
    replacement = extend(block, args.review, args.log) if args.action == 'extend' else ''
    updated = ''.join(lines[:start]) + replacement + ''.join(lines[end:])
    with tempfile.NamedTemporaryFile(dir=ACTIVE.parent, delete=False) as staged:
      try:
        staged.write(updated.encode('utf-8'))
        staged.flush()
        os.fchmod(staged.fileno(), mode)
        # 手動編輯不遵守目錄鎖；遇到可見的晚到更新就停，不拿舊副本覆蓋。
        if read_regular(ACTIVE)[0] != current:
          raise ValueError('ledger-changed')
        require_owner(block)
        os.replace(staged.name, ACTIVE)
      finally:
        Path(staged.name).unlink(missing_ok=True)
    return name
  finally:
    os.close(directory)


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  commands = parser.add_subparsers(dest='action', required=True)
  snapshot = commands.add_parser('snapshot', help='認領後保存供本次研究和拍板的 H2 原文')
  snapshot.add_argument('--name', required=True, help='完整名稱，含 [run-N]，不含日期括號')
  validate = commands.add_parser('validate', help='改明細或封存前，只讀核對拍板原文、認領者與期限')
  update = commands.add_parser('extend', help='明細已保存後更新本項並釋放認領')
  update.add_argument('--review', required=True, help='日期括號內全文，含需要的尾綴')
  update.add_argument('--log', required=True, help='單行日期及原因，不含欄位名稱')
  close = commands.add_parser('close', help='封存主檔已寫入後移除本項')
  for cmd in (snapshot, validate, update, close):
    cmd.add_argument('--snapshot', required=True, type=Path)
  args = parser.parse_args()
  try:
    name = writeback(args)
  except (OSError, ValueError) as error:
    print(json.dumps({'ok': False, 'error': str(error)}, ensure_ascii=False))
    return 1
  print(json.dumps({'ok': True, 'action': args.action, 'name': name}, ensure_ascii=False))
  return 0


if __name__ == '__main__':
  raise SystemExit(main())
