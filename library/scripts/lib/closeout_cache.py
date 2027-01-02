"""Bounded on-disk format for closeout events. Never execute cached data."""

import json
import os
from pathlib import Path
import stat
import tempfile

LIMIT = 2 * 1024 * 1024
MAX_EVENTS = 4096
TAIL = 4096


def _validate_events(events, pending):
  def check_ops(cmd, ops, rm):
    if not isinstance(cmd, str) or type(ops) is not list:
      raise ValueError
    for op in ops:
      paths = op["operands" if rm else "sources"]
      if type(paths) is not list or not all(isinstance(p, str) for p in paths):
        raise ValueError
      if rm:
        if type(op["quiet"]) is not bool or type(op["recursive"]) is not bool:
          raise ValueError
      elif not isinstance(op["dest"], str):
        raise ValueError
      for key in ("base", "git_dir"):
        if op[key] is not None:
          op[key] = Path(op[key])

  for _, (kind, value) in events:
    if kind == "git_rm":
      cmd, ops, removed = value
      if type(removed) is not list or not all(isinstance(p, str) for p in removed):
        raise ValueError
      check_ops(cmd, ops, True)
    elif kind == "git_mv":
      cmd, ops = value
      check_ops(cmd, ops, False)
    elif kind == "bash":
      cmd, targets, copies, outputs = value
      if not isinstance(cmd, str) or not all(type(items) is list for items in (targets, copies, outputs)):
        raise ValueError
      for target, cwd in (*targets, *outputs):
        if not isinstance(target, str) or not isinstance(cwd, str):
          raise ValueError
      for sources, dest, cwd, recursive, force_dir in copies:
        if (type(sources) is not list or not all(isinstance(p, str) for p in (*sources, dest, cwd))
            or type(recursive) is not bool or type(force_dir) is not bool):
          raise ValueError
    elif kind != "tool" or not isinstance(value, str):
      raise ValueError
  for _, cmd, rm, mv in pending.values():
    check_ops(cmd, rm, True)
    check_ops(cmd, mv, False)


def event_size(event):
  # 一道 Python 指令可展開許多目標，依序計入上限，避免累積整份對話才檢查。
  try:
    ts, (kind, value) = event
    text = value if kind == "tool" else value[0]
    if len(text) <= LIMIT and (ts is None or type(ts) is str and len(ts) <= LIMIT):
      return len(json.dumps(event, default=os.fspath))
  except (ValueError, TypeError, RecursionError):
    pass
  return LIMIT + 1


def read(f):
  """Validate the entire event batch before any writer is attributed."""
  meta = os.fstat(f.fileno())
  if (meta.st_mode != (stat.S_IFREG | 0o600) or meta.st_uid != os.getuid()
      or meta.st_size > LIMIT + TAIL):
    raise ValueError
  header = f.readline(LIMIT)
  key, size, mtime, ctime, offset, events, pending, tail_size = json.loads(header)
  if (meta.st_mtime_ns != mtime or not all(type(n) is int for n in (offset, size, mtime, ctime, tail_size))
      or not 0 <= offset <= size or type(events) is not list or type(pending) is not dict
      or len(events) > MAX_EVENTS or tail_size != meta.st_size - len(header)
      or tail_size != min(offset, TAIL)):
    raise ValueError
  _validate_events(events, pending)
  return key, (size, mtime, ctime), offset, events, pending, f.read(TAIL)


def save(path, key, stamp, offset, events, pending, tail):
  tmp = None
  try:
    data = [key, *stamp, offset, events, pending, len(tail)]
    # 孤立的 surrogate 經 JSON 往返會併成別的字，讓編碼失敗、不存這份。
    header = json.dumps(data, default=os.fspath, separators=(",", ":"), ensure_ascii=False).encode() + b"\n"
    if len(header) > LIMIT:
      return
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".writing-", delete=False) as f:
      tmp = f.name
      f.write(header)
      f.write(tail)
    # 改寫過的快取即使仍是合法 JSON，也先用保留的來源 mtime 過濾。
    os.utime(tmp, ns=(stamp[1], stamp[1]))
    os.replace(tmp, path)
    tmp = None
  except (OSError, ValueError, TypeError, RecursionError):
    pass
  finally:
    if tmp:
      try:
        os.unlink(tmp)
      except OSError:
        pass
