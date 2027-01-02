#!/usr/bin/env python3
"""Machine-wide memory watch: find a runaway program an AI agent started, tell that agent, tell the user.

  guard.py run              the launchd loop
  guard.py once             a single scan
  guard.py mode [observe|kill|off]
  guard.py status

observe (the default) records what would be stopped, but never kills. Switching to kill is the user's call.
Threat model: an honest agent whose test ran away, not one that hides. Does not promise: catching a program an
agent hid by dropping its environment, parent, process group and scratch path before the first scan that sees it,
nor many small programs that are only large in total.
Design, evidence and exit criteria: mem_guard/README.md
"""
from __future__ import annotations

import importlib
import importlib.util
import json
import logging
import os
import re
import shlex
import stat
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
MAX_SAMPLE_GAP = 3 * EVERY
DAY = 86400
MODES = ("observe", "kill", "off")
UUID = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
SCRATCH = re.compile(r"/tmp/claude-\d+/s/(\d+)(?:/|$)")
SESSION_PATH = re.compile(rf"/tmp/claude-\d+/[^/\s]+/({UUID})(?:/|$)")
# Programs that are large on purpose. Matched on the executable and the first arguments only.
LARGE_ON_PURPOSE = re.compile(
  r"ollama|llama[-_.]|mlx[-_.]|\bmlx\b|lm[ -]?studio|vllm|comfyui|whisper|Virtualization|qemu|\bvfkit\b|krunkit|docker|colima|limactl", re.IGNORECASE)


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
  if re.match(r"(python|node|bun|deno|ruby|perl|bash|zsh|sh)[\d.]*$", os.path.basename(args[0]), re.IGNORECASE):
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
  config = read_json(STATE / "config.json", {})
  value = config.get("mode") if isinstance(config, dict) else None
  return value if value in MODES else "observe"


def log(row: dict) -> None:
  STATE.mkdir(parents=True, exist_ok=True)
  # A redirected or blocking log must not write elsewhere or stall a scan.
  flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW | os.O_NONBLOCK
  with os.fdopen(os.open(STATE / "incidents.jsonl", flags, 0o600), "a", encoding="utf-8") as handle:
    info = os.fstat(handle.fileno())
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
      raise OSError("unsafe mem-guard incident log")
    handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def notice(name: str, found: list[dict], killed: bool, nth: int, known: bool, action: str) -> str:
  peak = max(f["gb"] for f in found)
  pids = "、".join(str(f["pid"]) for f in found)
  lines = [f"[mem-guard] {action}",
           f"程式：{name}（PID {pids}），最大 {peak:.2f} GiB。這台有 {RAM / GB:.0f} GiB 記憶體。"]
  if not known:
    lines.append("查不到是哪個 session。不是你或你的 subagent 開的就忽略。")
  # 同名程序可能只有部分通過複查，也可能只有部分成功送出訊號。
  outcome = "killed" if killed else "would_kill"
  target = next((f for f in found if f[outcome]), found[0])
  lines.append(f"指令：{target['command']}")
  if killed:
    lines.append("這是 mem-guard 送出的 SIGKILL，不是測試自己失敗。不要原樣重跑，先查原因並回報。")
    lines.append("需要重試時，依工作量設定 memcap 的記憶體與時間上限。")
  if nth > 1:
    lines.append(f"收到通知後同名程式再次達到提醒門檻，第 {nth} 次。請核對工作內容。")
  lines.append("如果是你派出去的 subagent 或 worker 開的，把這段轉告它。")
  return "\n".join(lines)


def deliver(owner: Owner, text: str, ident: str) -> str:
  """Leave the notice for the hook; an agent without that hook, or one sitting idle, is told in its terminal."""
  claude = bool(owner.session)
  folder = STATE / "notices" / (owner.session or "any")
  if claude or owner.kind == "unknown-agent":
    folder.mkdir(parents=True, exist_ok=True)
    # hook 一看到 .txt 就會標成已讀，不能讓它取走尚未寫完的通知。
    temp = folder / f"{ident}.tmp"
    temp.touch(exist_ok=False)
    try:
      temp.write_text(text)
      temp.replace(folder / f"{ident}.txt")
    except (OSError, UnicodeError):
      temp.unlink(missing_ok=True)
      raise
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


def notify(send, *args) -> str:
  try:
    return send(*args)
  except Exception as error:
    # Optional channels can raise arbitrary exceptions containing private endpoints.
    logging.getLogger(__name__).exception("Notification failed: %s", type(error).__name__, exc_info=False)
    return f"error:{type(error).__name__}"


def continuous(previous: tuple[float, float], now: tuple[float, float]) -> bool:
  # Darwin uptime excludes sleep. Allow one second of clock skew, not a suspend or a long blocked scan.
  elapsed = now[0] - previous[0]
  awake = now[1] - previous[1]
  return 0 <= elapsed <= MAX_SAMPLE_GAP and abs(elapsed - awake) <= 1


def clocks() -> tuple[float, float]:
  return time.time(), time.clock_gettime(time.CLOCK_UPTIME_RAW)


class Guard:
  def __init__(self) -> None:
    self.owners = Owners()
    self.told: dict[tuple[int, float], int] = {}
    self.samples: dict[tuple[int, float], tuple[int, ...]] = {}
    self.candidates: set[tuple[int, float]] = set()
    self.window: list[tuple[tuple[float, float], str]] = []
    # 觀測峰值和已記錄峰值可能不同：寫入失敗後即使用量回落也要留下新高。
    self.following: dict[tuple[int, float], tuple[str, int, int]] = {}
    self.last_miss: dict[str, int] = {}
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

  def recheck(self, p: procs.Proc, size: int, current: str, item: dict) -> str:
    rows = procs.table()
    root = rows.get(p.pid)
    if not root or root.key != p.key:
      self.samples.pop(p.key, None)
      return "identity_changed"
    checked = procs.footprint(p.pid)
    item["checked_gib"] = checked / GB if checked else None
    if checked < size:
      # A subsequent rise must not bridge a drop seen between regular scans.
      self.samples.pop(p.key, None)
      return "footprint_dropped" if checked else "footprint_unknown"
    if mode() != current:
      return "mode_changed"
    item["checked_pressure"] = procs.pressure()
    if item["checked_pressure"] != "critical":
      return "pressure_unknown" if item["checked_pressure"] == "unknown" else "pressure_recovered"
    if not continuous(self.window[-1][0], clocks()):
      self.samples.pop(p.key, None)
      return "stale_sample"
    if current == "kill":
      item["killed"] = procs.kill(root)
      if item["killed"]:
        for pid in procs.descendants({root.pid}, rows) - {root.pid}:
          procs.kill(rows[pid])
    return "eligible"

  def scan(self) -> list[dict]:
    current = mode()
    previous, self.samples = self.samples, {}
    flagged, self.candidates = self.candidates, set()
    if current == "off":
      self.told.clear()
      self.window.clear()
      self.following.clear()
      self.last_miss.clear()
      return []
    rows = procs.table()
    self.owners.update(rows)
    stamp, pressure = clocks(), procs.pressure()
    at = stamp[0]
    gap = bool(self.window) and not continuous(self.window[-1][0], stamp)
    if gap:
      previous.clear()
      flagged.clear()
      self.window.clear()
      self.last_miss.clear()
    self.window = self.window[-2:] + [(stamp, pressure)]
    sizes = {p.key: procs.footprint(p.pid) for p in rows.values()}
    self.told = {k: v for k, v in self.told.items() if k in sizes}
    groups: dict[tuple[Owner, str, bool], list[dict]] = {}
    checked_peaks = {}
    misses = Counter()
    for p in rows.values():
      size = sizes[p.key]
      if size < min(LIMIT, REPEAT_LIMIT):
        continue
      args, _ = procs.args_env(p.pid)
      if not args or harness(args) or LARGE_ON_PURPOSE.search(" ".join(args[:3])):
        if size >= LIMIT:
          misses["excluded" if args else "args_unknown"] += 1
        continue
      owner, name = self.owners.by_proc.get(p.key, Owner()), program(args)
      cap = REPEAT_LIMIT if self.before(owner, name, p.start) else LIMIT
      samples = previous.get(p.key, ())[-2:] + (size,)
      candidate = False
      if size >= LIMIT:
        self.samples[p.key] = samples
        if owner.kind not in ("claude", "codex", "pi"):
          misses["owner_unconfirmed"] += 1
        elif len(samples) < 3:
          misses["sample_gap" if gap else "too_few_samples"] += 1
        elif not samples[0] < samples[1] < samples[2]:
          misses["not_increasing"] += 1
        else:
          candidate = pressure == "critical"
      if not candidate and size < max(cap, 2 * self.told.get(p.key, 0)):
        continue
      window = self.window[-len(samples):]
      item = {"pid": p.pid, "started": p.start, "gb": size / GB, "command": shlex.join(args)[:300],
              "samples_gib": [n / GB for n in samples], "sample_times": [t[0] for t, _ in window],
              "sample_pressures": [level for _, level in window], "would_kill": False, "killed": False}
      if candidate:
        item["recheck"] = self.recheck(p, size, current, item)
        checked_peaks[p.key] = max(size, int((item.get("checked_gib") or 0) * GB))
        item["would_kill"] = item["recheck"] == "eligible"
        if item["would_kill"]:
          self.candidates.add(p.key)
        else:
          misses[item["recheck"]] += 1
      groups.setdefault((owner, name, candidate), []).append(item)

    # 先保留每一組量到的峰值，以免前一組的紀錄失敗讓後一組漏掉新高。
    for key, (first, peak, saved) in self.following.items():
      observed = checked_peaks.get(key, sizes.get(key, 0))
      if observed > peak:
        self.following[key] = first, observed, saved

    # Complete every check and save local evidence before calling a potentially blocking channel.
    pending = []
    for (owner, name, candidate), found in groups.items():
      ident = f"{time.time_ns()}-{found[0]['pid']}"
      notify = not candidate
      tracks = {}
      for item in found:
        key = (item["pid"], item["started"])
        if candidate:
          first, peak, _ = self.following.get(key, (ident, checked_peaks[key], 0))
          tracks[key] = first, peak, peak
          item.update(candidate_id=first, peak_gib=peak / GB, alive=True)
          if item["would_kill"] and (current == "kill" or key not in flagged or sizes[key] >= 2 * self.told.get(key, 0)):
            notify = True
      sent = [f["pid"] for f in found if f["killed"]]
      row = {"kind": "decision", "at": at, "mode": current, "name": name, "owner": asdict(owner), "ident": ident,
             "nth": max(self.before(owner, name, f["started"]) for f in found) + 1, "pressure": pressure,
             "candidate": candidate, "would_kill": any(f["would_kill"] for f in found), "found": found,
             "killed": bool(sent), "killed_pids": sent}
      log(row)
      # 只有成功記錄的決策才能成為後續追蹤的起點。
      self.following.update(tracks)
      if notify:
        pending.append((owner, row))
    if pressure == "critical" and not self.candidates:
      reasons = dict(misses) or {"none_at_limit": 1}
      if reasons != self.last_miss:
        log({"kind": "critical_no_candidate", "at": at, "mode": current, "pressure": pressure,
             "would_kill": False, "reasons": reasons})
      self.last_miss = reasons
    else:
      self.last_miss.clear()
    self.follow_up(sizes, at, pressure, flagged)

    # 排隊不算通知；一旦嘗試投遞，就不能因為收據寫入失敗而重送。
    reports, errors = [], []
    for owner, row in pending:
      for item in row["found"]:
        key = (item["pid"], item["started"])
        self.told[key] = sizes[key]
      reports.append(self.report(owner, row, errors))
    # 次要紀錄失敗仍須中斷連續取樣，但不能擋住已記錄決策的其他通知。
    if errors:
      for error in errors[1:]:
        logging.getLogger(__name__).error("Additional notification record failure: %s", type(error).__name__)
      raise errors[0]
    return reports

  def follow_up(self, sizes: dict, at: float, pressure: str, flagged: set) -> None:
    for key, (ident, peak, saved) in list(self.following.items()):
      if key in self.candidates:
        continue  # The decision already records this sample and its peak.
      alive = key in sizes
      size = sizes.get(key, 0)
      if alive and key not in flagged and peak == saved and len(self.window) > 1 and self.window[-2][1] == pressure:
        continue
      log({"kind": "followup", "at": at, "candidate_id": ident, "pid": key[0], "started": key[1],
           "alive": alive, "gb": size / GB if size else None, "peak_gib": peak / GB, "pressure": pressure})
      if alive:
        self.following[key] = ident, peak, peak
      else:
        del self.following[key]

  def report(self, owner: Owner, row: dict, errors: list[OSError]) -> dict:
    found, name, ident, nth = row["found"], row["name"], row["ident"], row["nth"]
    if not row["candidate"]:
      action = "🟡 記憶體高用量。請查看工作進度，不要只因用量高就終止。"
    elif row["mode"] == "observe":
      targets = "、".join(str(f["pid"]) for f in found if f["would_kill"])
      action = f"🔴 記憶體壓力危急。觀察模式未終止，複查後的候選 PID：{targets}。請核對現況。"
    else:
      targets = "、".join(map(str, row["killed_pids"])) or "無"
      action = f"🔴 記憶體壓力危急，已送出 {len(row['killed_pids'])}/{len(found)} 個 SIGKILL：{targets}。"
    text = notice(name, found, row["killed"], nth, bool(owner.session or owner.terminal), action)
    told = notify(deliver, owner, text, ident) if owner.session or owner.kind else "nobody"
    if (owner.session or owner.terminal) and not row["candidate"]:
      self.history.append({"at": time.time(), "name": name, "who": owner.session or owner.terminal, "told": told, "ident": ident})
      try:
        write_json(STATE / "recent.json", self.history)
      except OSError as error:
        errors.append(error)
    where = owner.terminal or owner.session[:8] or "查不到"
    pids = "、".join(str(f["pid"]) for f in found)
    known = {"terminal": "已直接告訴開它的 agent。", "hook": "開它的 agent 下次用工具時會收到通知。",
             "broadcast": "查不到是哪個 agent，已通知所有 session。", "nobody": "沒有 agent 可通知。"}.get(told, "通知 agent 失敗。")
    message = f"{action}\n**{name}**（PID {pids}），最大 {max(f['gb'] for f in found):.2f} GiB；來源 session：{where}。{known}"
    if nth > 1:
      message += f"\n同名程式第 {nth} 次達到提醒門檻。"
    pushed = notify(tell_user, message)
    try:
      log({"kind": "delivery", "ident": ident, "at": time.time(), "told": told, "user": pushed})
    except OSError as error:
      errors.append(error)
    return {**row, "told": told, "user": pushed}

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
      except Exception:  # A failed scan breaks the evidence for consecutive growth.
        guard.samples.clear()
        guard.candidates.clear()
        logging.getLogger(__name__).exception("%s mem-guard scan failed", time.strftime("%F %T"))
      time.sleep(EVERY)
  elif verb == "status":
    alive = STATE / "alive"
    age = f"{time.time() - alive.stat().st_mtime:.0f} 秒前" if alive.exists() else "從未"
    path = STATE / "incidents.jsonl"
    count = 0
    if path.exists():
      with path.open() as handle:
        count = sum(1 for _ in handle)
    print(f"模式 {mode()}｜首次提醒 {LIMIT / GB:g} GiB｜記憶體壓力 {procs.pressure()}｜上次掃描 {age}｜紀錄 {count} 列")
  else:
    print(__doc__, file=sys.stderr)
    return 2
  return 0


if __name__ == "__main__":
  sys.exit(main(sys.argv[1:]))
