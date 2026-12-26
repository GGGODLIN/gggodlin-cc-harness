#!/usr/bin/env python3
"""Machine-wide memory watch: find a runaway program an AI agent started, tell that agent, tell the user.

  guard.py run              the launchd loop
  guard.py once             a single scan
  guard.py mode [observe|kill|off]
  guard.py status

observe (the default) never kills; it asks the agent to stop its own program. Switching to kill is the user's call.
Threat model: an honest agent whose test ran away, not one that hides. Does not promise: catching a program an
agent hid by dropping its environment, parent, process group and scratch path before the first scan that sees it,
nor many small programs that are only large in total.
Design, evidence and exit criteria: mem_guard/README.md
"""
from __future__ import annotations

import importlib
import importlib.util
import json
import os
import re
import shlex
import sys
import time
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import procs

GB = 1 << 30
STATE = Path(os.environ.get("MEM_GUARD_STATE") or Path.home() / ".local/state/mem-guard")
RAM = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")


def default_limits(ram: int) -> tuple[int, int]:
  """First notice, and the lower one after an ignored notice: 10 GB and 2 GB on a 24 GB machine."""
  return ram * 5 // 12, ram // 12


def limit(name: str, fallback: int) -> int:
  return int(float(os.environ[name]) * GB) if name in os.environ else fallback


LIMIT = limit("MEM_GUARD_LIMIT_GB", default_limits(RAM)[0])
REPEAT_LIMIT = limit("MEM_GUARD_REPEAT_GB", default_limits(RAM)[1])
EVERY = 10
DAY = 86400
MODES = ("observe", "kill", "off")
UUID = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
SCRATCH = re.compile(r"/tmp/claude-\d+/s/(\d+)(?:/|$)")
SESSION_PATH = re.compile(rf"/tmp/claude-\d+/[^/\s]+/({UUID})(?:/|$)")
# Programs that are large on purpose. Matched on the executable and the first arguments only.
LARGE_ON_PURPOSE = re.compile(
  r"ollama|llama[-_.]|mlx[-_.]|\bmlx\b|lm[ -]?studio|vllm|comfyui|whisper|Virtualization|qemu|\bvfkit\b|krunkit|docker|colima|limactl", re.I)


@dataclass(frozen=True)
class Owner:
  session: str = ""
  terminal: str = ""
  kind: str = ""  # claude, codex, pi; "" = an agent's scratch path was seen but not whose


def harness(args: list[str]) -> str:
  names = [os.path.basename(a) for a in args[:2]]
  if args and "/claude/versions/" in args[0]:
    return "claude"
  return next((k for k in ("claude", "codex", "pi") if k in names), "")


def program(args: list[str]) -> str:
  """What was run: the script when an interpreter runs one, else the executable."""
  if not args:
    return "?"
  if re.match(r"(python|node|bun|deno|ruby|perl|bash|zsh|sh)[\d.]*$", os.path.basename(args[0]), re.I):
    for i, arg in enumerate(args[1:], 1):
      if arg == "-m" and i + 1 < len(args):
        return f"-m {args[i + 1]}"
      if arg in ("-c", "-e"):
        return f"{os.path.basename(args[0])} {arg}"
      if not arg.startswith("-"):
        return os.path.basename(arg)
  return os.path.basename(args[0])


class Owners:
  """Who started each process, remembered while it lives, so an orphan keeps its owner."""

  def __init__(self) -> None:
    self.by_proc: dict[tuple[int, float], Owner] = {}
    self.by_group: dict[int, Owner] = {}
    self.by_scratch: dict[str, Counter] = {}

  def update(self, rows: dict[int, procs.Proc]) -> None:
    live = {p.key for p in rows.values()}
    self.by_proc = {k: v for k, v in self.by_proc.items() if k in live}
    groups = {p.pgid for p in rows.values()}
    self.by_group = {g: o for g, o in self.by_group.items() if g in groups}
    for p in sorted(rows.values(), key=lambda p: p.start):
      if p.key in self.by_proc:
        continue
      owner = self.find(p, rows)
      self.by_proc[p.key] = owner
      if owner.session or owner.kind:
        self.by_group.setdefault(p.pgid, owner)

  def find(self, p: procs.Proc, rows: dict[int, procs.Proc]) -> Owner:
    args, env = procs.args_env(p.pid)
    text = " ".join([*args, env.get("HOME", ""), env.get("TMPDIR", ""), env.get("PWD", "")])
    terminal, session = env.get("HC_TERMINAL_ID", ""), env.get("CLAUDE_CODE_SESSION_ID", "")
    scratch = SCRATCH.findall(text)
    parent = rows.get(p.ppid)
    above = self.by_proc.get(parent.key, Owner()) if parent else Owner()
    if harness(args) in ("codex", "pi"):
      return Owner("", terminal, harness(args))
    if above.kind in ("codex", "pi"):
      return above
    if session:
      owner = Owner(session, terminal, "claude")
      for number in scratch:
        self.by_scratch.setdefault(number, Counter())[owner] += 1
      return owner
    if above.session or above.kind:
      return above
    if p.pgid in self.by_group:
      return self.by_group[p.pgid]
    for number in scratch:
      if self.by_scratch.get(number):
        return self.by_scratch[number].most_common(1)[0][0]
    if named := SESSION_PATH.search(text):
      return Owner(named.group(1), terminal, "claude")
    return Owner(kind="unknown-agent") if scratch else Owner()


def read_json(path: Path, default):
  try:
    return json.loads(path.read_text())
  except (OSError, ValueError):
    return default


def write_json(path: Path, value) -> None:
  path.parent.mkdir(parents=True, exist_ok=True)
  temp = path.with_suffix(".tmp")
  temp.write_text(json.dumps(value, ensure_ascii=False))
  temp.replace(path)


def mode() -> str:
  value = read_json(STATE / "config.json", {}).get("mode")
  return value if value in MODES else "observe"


def log(row: dict) -> None:
  STATE.mkdir(parents=True, exist_ok=True)
  with (STATE / "incidents.jsonl").open("a") as handle:
    handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def notice(name: str, found: list[dict], killed: bool, nth: int, known: bool) -> str:
  peak = max(f["gb"] for f in found)
  pids = "、".join(str(f["pid"]) for f in found)
  lines = [f"[mem-guard] 你這個 session 開的程式失控，{'已被終止' if killed else '還在跑'}。"
           if known else f"[mem-guard] 有一支 AI 開的程式失控{'，已終止' if killed else '，還在跑'}，查不到是哪個 session。不是你或你的 subagent 開的就忽略。",
           f"程式：{name}（PID {pids}），{len(found)} 個程序，最大一個佔 {peak:.0f} GB 記憶體。",
           f"完整指令：{found[0]['command']}"]
  if killed:
    lines.append("它是被 mem-guard 用 SIGKILL 終止的，不是測試自己失敗，也不是環境偶發。")
  else:
    lines.append(f"現在就做：確認這幾個 PID 是你開的，然後 kill -9 {' '.join(str(f['pid']) for f in found)}。這台有 {RAM / GB:.0f} GB 記憶體，放著會讓整台電腦卡死。")
  lines.append("不要原樣重跑：同一份程式會再次失控。先找出為什麼停不下來（多半是迴圈不再前進）。變異測試就把那個變異記成「逾時／超標」並跳過。")
  lines.append("要再跑同類測試，每次執行都包 `memcap --gb 2 --sec 60 -- <指令>`：超標會連子程序一起收掉，只設 timeout 收不到孫程序。")
  if nth > 1:
    lines.append(f"這支程式在你收到通知後又失控，已是第 {nth} 次。停止再試，把狀況回報給使用者或派你工作的 agent。")
  lines.append("如果是你派出去的 subagent 或 worker 開的，把這段轉告它。")
  return "\n".join(lines)


def deliver(owner: Owner, text: str, ident: str) -> str:
  """Leave the notice for the hook; an agent without that hook, or one sitting idle, is told in its terminal."""
  claude = bool(owner.session)
  folder = STATE / "notices" / (owner.session or "any")
  if claude or owner.kind == "unknown-agent":
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{ident}.txt").write_text(text)
  if not owner.terminal:
    return "hook" if claude else "broadcast" if owner.kind == "unknown-agent" else "nobody"
  send = channel("tell_terminal")
  if send and send(owner.terminal, text, claude):
    if claude:
      seen = folder / f"{ident}.seen"
      seen.mkdir(exist_ok=True)
      (seen / "main").touch()
    return "terminal"
  return "hook" if claude else "nobody"


def channel(name: str):
  """A function from an optional channels.py next to this file, or None.

  tell_user(text) -> str says how the send went; tell_terminal(terminal, text, only_idle) -> bool says whether it arrived.
  Without that file the hook still tells the agent, and incidents.jsonl still records everything.
  """
  if os.environ.get("MEM_GUARD_CHANNELS") == "off" or not importlib.util.find_spec("channels"):
    return None
  return getattr(importlib.import_module("channels"), name, None)


def tell_user(text: str) -> str:
  send = channel("tell_user")
  return send(text) if send else "off"


class Guard:
  def __init__(self) -> None:
    self.owners = Owners()
    self.told: dict[tuple[int, float], int] = {}
    self.history: list[dict] = [r for r in read_json(STATE / "recent.json", []) if time.time() - r["at"] < DAY]

  def before(self, owner: Owner, name: str, started: float) -> int:
    """Earlier incidents of this program whose notice an agent had already read when this process started."""
    who = owner.session or owner.terminal
    return sum(r["name"] == name and r["who"] == who and self.read_at(r) < started for r in self.history) if who else 0

  @staticmethod
  def read_at(row: dict) -> float:
    if row["told"] == "terminal":
      return row["at"]
    seen = STATE / "notices" / row["who"] / f"{row['ident']}.seen"
    return min((mark.stat().st_mtime for mark in seen.glob("*")), default=float("inf"))

  def scan(self) -> list[dict]:
    rows = procs.table()
    self.owners.update(rows)
    self.told = {k: v for k, v in self.told.items() if k in {p.key for p in rows.values()}}
    current = mode()
    if current == "off":
      return []
    groups: dict[tuple[Owner, str], list[dict]] = {}
    for p in rows.values():
      size = procs.footprint(p.pid)
      if size < min(LIMIT, REPEAT_LIMIT):
        continue
      args, _ = procs.args_env(p.pid)
      if harness(args) or LARGE_ON_PURPOSE.search(" ".join(args[:3])):
        continue
      owner, name = self.owners.by_proc.get(p.key, Owner()), program(args)
      cap = REPEAT_LIMIT if self.before(owner, name, p.start) else LIMIT
      # After the first word, speak again only each time it doubles.
      if size < max(cap, 2 * self.told.get(p.key, 0)):
        continue
      groups.setdefault((owner, name), []).append(
        {"proc": p, "pid": p.pid, "gb": size / GB, "size": size, "command": shlex.join(args)[:300]})
    return [self.report(owner, name, found, current) for (owner, name), found in groups.items()]

  def report(self, owner: Owner, name: str, found: list[dict], current: str) -> dict:
    ours = bool(owner.session or owner.kind)
    nth = max(self.before(owner, name, f["proc"].start) for f in found) + 1
    dead = 0
    if current == "kill" and ours:
      rows = procs.table()
      for f in found:
        family = procs.descendants({f["pid"]}, rows)
        dead += procs.kill(f["proc"])
        for pid in family - {f["pid"]}:
          procs.kill(rows[pid])
    killed = dead == len(found)
    for f in found:
      self.told[f["proc"].key] = f["size"]
    ident = f"{int(time.time() * 1000)}-{found[0]['pid']}"
    text = notice(name, found, killed, nth, bool(owner.session or owner.terminal))
    told = deliver(owner, text, ident) if ours else "nobody"
    now = time.time()
    if owner.session or owner.terminal:
      self.history.append({"at": now, "name": name, "who": owner.session or owner.terminal, "told": told, "ident": ident})
      write_json(STATE / "recent.json", self.history)
    where = owner.terminal or owner.session[:8] or "查不到"
    head = f"{'⚪ 僅通知' if killed else '🔴 要你處理'} **記憶體失控：{name}**"
    do = ("已自動終止，你不用做事。" if killed else
          f"你要做：確認它有沒有停；沒停就在終端跑 `kill -9 {' '.join(str(f['pid']) for f in found)}`。")
    known = {"terminal": "已直接告訴開它的 agent。", "hook": "開它的 agent 下次用工具時會收到通知。",
             "broadcast": "查不到是哪個 agent，已通知所有 session。", "nobody": "沒有 agent 可通知。"}[told]
    pushed = tell_user(f"{head}\n{do}\n{len(found)} 個程序，最大 {max(f['gb'] for f in found):.0f} GB；來源 session：{where}。{known}"
                     + (f"\n收到通知後又發生，第 {nth} 次。" if nth > 1 else ""))
    row = {"at": now, "mode": current, "name": name, "killed": killed, "nth": nth, "owner": asdict(owner), "told": told,
           "user": pushed, "found": [{k: f[k] for k in ("pid", "gb", "command")} for f in found], "ident": ident}
    log(row)
    return row

  def tidy(self) -> None:
    for path in (STATE / "notices").glob("*/*.txt"):
      keep = 1800 if path.parent.name == "any" else DAY
      if time.time() - path.stat().st_mtime > keep:
        path.unlink(missing_ok=True)
        for mark in path.with_suffix(".seen").glob("*"):
          mark.unlink(missing_ok=True)
        if path.with_suffix(".seen").is_dir():
          path.with_suffix(".seen").rmdir()
    for folder in (STATE / "notices").glob("*"):
      if folder.is_dir() and not any(folder.iterdir()):
        folder.rmdir()


def main(argv: list[str]) -> int:
  verb = argv[0] if argv else "status"
  if verb == "mode":
    if len(argv) > 1:
      if argv[1] not in MODES:
        print(f"mode must be one of {', '.join(MODES)}", file=sys.stderr)
        return 2
      write_json(STATE / "config.json", {"mode": argv[1]})
    print(mode())
  elif verb == "once":
    print(json.dumps(Guard().scan(), ensure_ascii=False))
  elif verb == "run":
    guard = Guard()
    while True:
      try:
        guard.scan()
        guard.tidy()
        (STATE / "alive").touch()
      except Exception as error:  # one bad scan must not end the watch
        print(f"{time.strftime('%F %T')} {type(error).__name__}: {error}", file=sys.stderr, flush=True)
      time.sleep(EVERY)
  elif verb == "status":
    alive = STATE / "alive"
    age = f"{time.time() - alive.stat().st_mtime:.0f} 秒前" if alive.exists() else "從未"
    path = STATE / "incidents.jsonl"
    print(f"模式 {mode()}｜上限 {LIMIT / GB:g} GB｜上次掃描 {age}｜事件 {len(path.read_text().splitlines()) if path.exists() else 0} 筆")
  else:
    print(__doc__, file=sys.stderr)
    return 2
  return 0


if __name__ == "__main__":
  sys.exit(main(sys.argv[1:]))
