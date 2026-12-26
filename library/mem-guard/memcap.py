#!/usr/bin/env -S python3 -I
"""Run one command under a memory and time cap; on a breach, kill everything it started and say why.

  memcap [--gb 4] [--sec 300] -- <command...>

Exit code: the command's own; 137 = memory cap, 124 = time cap, 2 = bad usage.
Wrap each test run, not the driver that loops over them: a breach ends all that is under the cap.
Does not promise: catching a child that clears its environment, leaves the process group and loses its
parent all within one 0.1 s poll. The kernel limits set below still bound such a child.
"""
from __future__ import annotations

import argparse
import json
import os
import resource
import shlex
import signal
import subprocess
import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import procs

GB = 1 << 30
MARK = "MEMCAP_RUN"
LOG = Path(os.environ.get("MEM_GUARD_STATE") or Path.home() / ".local/state/mem-guard") / "memcap.jsonl"


def own_vsize() -> int:
  out = subprocess.run(["/bin/ps", "-o", "vsz=", "-p", str(os.getpid())], capture_output=True, text=True).stdout
  return int(out) * 1024


class Tree:
  """Everything the command started, orphans included."""

  def __init__(self, root: int, token: str):
    self.root, self.token = root, token
    self.known: dict[int, procs.Proc] = {}
    self.checked: set[tuple[int, float]] = set()

  def alive(self) -> list[procs.Proc]:
    rows = procs.table()
    mine = {pid for pid, p in self.known.items() if pid in rows and rows[pid].key == p.key}
    mine |= {p.pid for p in rows.values() if p.pgid == self.root}
    for p in rows.values():
      if p.key not in self.checked:
        self.checked.add(p.key)
        if procs.args_env(p.pid)[1].get(MARK) == self.token:
          mine.add(p.pid)
    mine = procs.descendants(mine, rows) - {os.getpid()}
    self.known = {pid: rows[pid] for pid in mine}
    return list(self.known.values())

  def wipe(self) -> int:
    for _ in range(50):
      left = self.alive()
      if not left:
        return 0
      for p in left:
        procs.kill(p)
      time.sleep(0.05)
    return len(self.alive())


def earlier_breaches(command: str, cwd: str) -> int:
  try:
    rows = [json.loads(line) for line in LOG.read_text().splitlines()[-500:]]
  except (OSError, ValueError):
    return 0
  return sum(r.get("command") == command and r.get("cwd") == cwd and time.time() - r.get("at", 0) < 86400 for r in rows)


def main() -> int:
  argv = sys.argv[1:]
  if "--" not in argv or not argv[argv.index("--") + 1:]:
    print(__doc__, file=sys.stderr)
    return 2
  cut = argv.index("--")
  parser = argparse.ArgumentParser(prog="memcap")
  parser.add_argument("--gb", type=float, default=4)
  parser.add_argument("--sec", type=float, default=300)
  opts, command = parser.parse_args(argv[:cut]), argv[cut + 1:]
  cap = int(opts.gb * GB)
  # The poll below is the real cap. These two only matter if memcap itself is killed. The address-space one
  # stays loose because Node and others reserve far more than they use.
  space = own_vsize() + max(4 * cap, 32 * GB)
  cpu = int(opts.sec * (os.cpu_count() or 1)) + 5

  def limits() -> None:
    # Under another memcap the hard limit is already set and can only go down.
    for kind, soft in ((resource.RLIMIT_AS, space), (resource.RLIMIT_CPU, cpu)):
      hard = resource.getrlimit(kind)[1]
      soft = soft if hard == resource.RLIM_INFINITY else min(soft, hard)
      resource.setrlimit(kind, (soft, soft))

  token = uuid.uuid4().hex
  started = time.monotonic()
  try:
    child = subprocess.Popen(command, env={**os.environ, MARK: token}, start_new_session=True, preexec_fn=limits)
  except (OSError, subprocess.SubprocessError) as error:
    print(f"[memcap] 無法啟動：{error}", file=sys.stderr)
    return 2
  tree = Tree(child.pid, token)

  def stop(signum, _frame):
    tree.wipe()
    os._exit(128 + signum)

  for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
    signal.signal(sig, stop)

  why, worst, peak = "", "", 0
  while child.poll() is None:
    sizes = [(procs.footprint(p.pid), p.pid) for p in tree.alive()]
    total = sum(size for size, _ in sizes)
    peak = max(peak, total)
    late = time.monotonic() - started > opts.sec
    if total > cap or late:
      why = "memory" if total > cap else "time"
      if sizes:
        worst = shlex.join(procs.args_env(max(sizes)[1])[0])[:300]
      break
    time.sleep(0.1)
  left_running = len(tree.alive()) if not why else 0
  remaining = tree.wipe()
  code = child.wait()
  if left_running:
    print(f"[memcap] 指令已結束，但留下 {left_running} 個子程序沒收掉，已一併終止。", file=sys.stderr)
  if remaining:
    print(f"[memcap] 警告：仍有 {remaining} 個程序終止不了，請用 ps 檢查。", file=sys.stderr)
  if not why:
    return code if code >= 0 else 128 - code

  text, cwd = shlex.join(command), os.getcwd()
  nth = earlier_breaches(text, cwd) + 1
  LOG.parent.mkdir(parents=True, exist_ok=True)
  with LOG.open("a") as handle:
    handle.write(json.dumps({"at": time.time(), "why": why, "command": text, "cwd": cwd, "worst": worst,
                             "peak_mb": peak >> 20, "session": os.environ.get("CLAUDE_CODE_SESSION_ID")}, ensure_ascii=False) + "\n")
  if why == "memory":
    what = f"記憶體用到 {peak / GB:.1f} GB，超過上限 {opts.gb:g} GB"
    cause = "可能是迴圈停不下來、一直累加，也可能這支程式本來就要這麼多（型別檢查、打包常見）。先分清楚是哪一種；原樣重跑會再超標。"
  else:
    what = f"跑超過 {opts.sec:g} 秒仍未結束"
    cause = "可能是迴圈停不下來，也可能只是本來就慢。先分清楚是哪一種。"
  again = f"\n[memcap] 同一個指令 24 小時內已第 {nth} 次被終止。如果被測程式的內容跟上次一樣，停下來回報，不要再跑。" if nth > 1 else ""
  print(f"""
[memcap] 已終止這次執行，連同它開的所有子程序：{what}。
[memcap] 用最多記憶體的程序：{worst or '（已結束）'}
[memcap] {cause}
[memcap] 變異測試：把這個變異記成「逾時／超標」並跳過，不要重跑它。其他情況：是失控就先改好程式再跑；確定本來就要這麼多，才用 --gb 調高，並說明理由。
[memcap] 不要拿掉 memcap，也不要沒查原因就調高上限。{again}""", file=sys.stderr)
  return 137 if why == "memory" else 124


if __name__ == "__main__":
  sys.exit(main())
