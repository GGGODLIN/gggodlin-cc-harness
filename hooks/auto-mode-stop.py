#!/usr/bin/env python3
# 本檔在契約測試底下：python3 ~/.claude/hooks/auto-mode-stop.test.py
# Threat model：提示型 Stop hook，防主 session 在自動模式下漏跑每個停點的 decide。
# 只認常見提問寫法，字串比對會有誤判與漏判，無法判斷完整語意。讀不到狀態或回合就放行。
# 文字引用也可能命中提問規則。Bash 指令內的引文、註解及 heredoc 也可能命中呼叫比對。
# 只確認有呼叫，無法證明指令成功、模型採納結果或每個停點都跑過。不防刻意規避。
#
# Surface：hook、測試及既有 SafeDirectory／mode helper 走正常版本控制（Locked）。
# 對話與工具輸出照常產生（Editable），本 hook 唯讀。logs/auto-mode-stop.jsonl 是純診斷 log（Append-only）。
# 自動模式開關、settings 註冊與停用檔由真人控制（Human-controlled）。
# 生命週期：先以 fixture 驗證，交由 controller 上線。Stop 註冊不攔自身、helper 或測試的 Edit／Write。
# 誤擋時建立 ~/.claude/hooks/state/auto-mode-stop.disabled 即可放行，並保留既有稽核。
#
# 繞行場景：只在助理文字提到 decide，仍會擋。Bash 指令含指令字樣就算呼叫，無法驗證實際執行。
# 工具回傳或背景通知不會重置真人回合。其它工具或間接呼叫若沒有 Bash 命中，可能仍被提醒。
# 防卡死：以 session 及真人提示的 UUID 原子建立一次性標記。同一真人回合保留一次上限，標記失敗即放行。

import json
import os
import re
import stat
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from uuid import UUID

HOOK_DIR = Path(__file__).resolve().parent
MODE = HOOK_DIR.parent / "scripts" / "auto-mode" / "mode.py"
STATE = Path.home() / ".claude" / "hooks" / "state"
LOG_DIR = Path.home() / ".claude" / "logs"
DISABLED = STATE / "auto-mode-stop.disabled"
CHILD_ENV = ("CLAUDE_AGENT_ID", "CLAUDE_CODE_AGENT_ID", "PI_SUBTASK_JOB_ID")
BLOCK_REASON = "自動模式開著，先對每個停點跑 decide；require-human 才留下來問"

QUOTED = re.compile(r"```.*?```|~~~.*?~~~|<pasted_content\b[^>]*>.*?</pasted_content>|^\s*>[^\n]*", re.M | re.S)
QUESTION_MARK = re.compile(r"[?？][\"'」』）)\]】*_\s]*$")
PENDING_HEADING = re.compile(r"^[ \t]*(?:(?:#{1,6}|[-*])[ \t]+)?(?:\*\*)?待(?:你)?拍板(?:\*\*)?[ \t]*(?:$|[：:（(])", re.M)
REPLY_MENU = re.compile(r"回(?:覆)?\s*[*`]*[a-z][*`]*\s*(?:[/／]|或)\s*[*`]*[a-z](?![a-z0-9_])", re.I)
TOOL_CALLS = (
  (re.compile(r"(?<![\w.-])decision\.py['\"]?\s+['\"]?decide(?![\w.-])"), "decision_called"),
  (re.compile(r"(?<![\w.-])records\.py['\"]?\s+['\"]?append(?![\w.-])"), "record_appended"),
  (re.compile(r"(?:^|[\s/'\";&|<>()])review-spec-dual-permit\.py['\"]?\s+"
              r"(?:finalize|'finalize'|\"finalize\")(?=$|[\s;&|<>()])"), "decision_called"),
)
SYNTHETIC_PROMPT = re.compile(r"^\s*(?:<task-notification\b|<teammate-message\b|<local-command\b|<local-command-)")
HUMAN_PROMPT_SOURCES = ("typed", "queued", "suggestion_accepted")


def source_fields(row):
  origin = row.get("origin")
  if isinstance(origin, dict):
    origin = origin.get("kind")
  return origin, row.get("turnOrigin"), row.get("promptSource")


def exempt(row):
  return bool(row.get("agent_id") or row.get("isSidechain") or "sdk" in source_fields(row))


def asking_human(text):
  prose = QUOTED.sub("", text)
  return bool(QUESTION_MARK.search(prose) or PENDING_HEADING.search(prose)
              or REPLY_MENU.search(prose) or "等你回覆" in prose)


def transcript_rows(path):
  fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
  with os.fdopen(fd, "rb") as source:
    if not stat.S_ISREG(os.fstat(fd).st_mode):
      raise ValueError("unreadable transcript")
    end = source.seek(0, os.SEEK_END)
    fragments = []
    while end:
      size = min(64 * 1024, end)
      end -= size
      source.seek(end)
      chunk = source.read(size)
      if len(chunk) != size:
        raise OSError("transcript changed while reading")
      lines = chunk.split(b"\n")
      if len(lines) == 1:
        fragments.append(chunk)
        continue
      last = b"".join([lines[-1], *reversed(fragments)])
      for line in (last, *reversed(lines[1:-1])):
        if line.strip():
          yield json.loads(line)
      fragments = [lines[0]]
    first = b"".join(reversed(fragments))
    if first.strip():
      yield json.loads(first)


def user_prompt(row, content):
  if isinstance(content, list):
    if any(block.get("type") == "tool_result" for block in content if isinstance(block, dict)):
      return None
    content = "".join(block["text"] for block in content if isinstance(block, dict)
                      and block.get("type") == "text" and isinstance(block.get("text"), str))
  if not isinstance(content, str) or not content.strip() or SYNTHETIC_PROMPT.match(content):
    return None
  origin, turn, source = source_fields(row)
  if "sdk" in (origin, turn, source):
    return "sdk"
  if (origin in (None, "human") and turn in (None, "human")
      and (source is None or source in HUMAN_PROMPT_SOURCES)
      and (origin == "human" or turn == "human" or source in HUMAN_PROMPT_SOURCES)):
    return "human"
  return None


def decision_call(block):
  if block.get("type") != "tool_use" or block.get("name") != "Bash":
    return None
  tool_input = block.get("input")
  command = tool_input.get("command") if isinstance(tool_input, dict) else None
  if isinstance(command, str):
    return next((reason for pattern, reason in TOOL_CALLS if pattern.search(command)), None)
  return None


def read_turn(rows, session):
  final_text = None
  decision = None
  for row in rows:
    if not isinstance(row, dict):
      raise ValueError("invalid transcript row")
    kind = row.get("type")
    if kind not in ("assistant", "user") or any(row.get(flag) for flag in (
        "isMeta", "isSidechain", "isCompactSummary", "agent_id")) or row.get("compactMetadata") is not None:
      continue
    if row.get("sessionId") is not None and UUID(row["sessionId"]) != session:
      raise ValueError("transcript session mismatch")
    message = row.get("message")
    if not isinstance(message, dict) or message.get("role") not in (None, kind):
      raise ValueError("invalid transcript message")
    content = message.get("content")
    if kind == "user":
      prompt = user_prompt(row, content)
      if prompt == "sdk":
        return None
      if prompt == "human":
        turn = UUID(row.get("promptId") or row["uuid"])
        return str(turn), final_text or "", decision
    elif not exempt(row):
      blocks = [block for block in content if isinstance(block, dict)] if isinstance(content, list) else []
      if final_text is None:
        texts = [block["text"] for block in blocks if block.get("type") == "text"
                 and isinstance(block.get("text"), str)]
        text = content if isinstance(content, str) else "\n".join(texts)
        if text.strip():
          final_text = text
      if decision is None:
        decision = next((reason for block in blocks if (reason := decision_call(block))), None)
  return None


def auto_mode_enabled(session):
  result = subprocess.run(
    [sys.executable, "-IB", str(MODE), "--session", str(session), "status"],
    stdin=subprocess.DEVNULL, capture_output=True, timeout=2, check=True,
  )
  status = json.loads(result.stdout)
  return isinstance(status, dict) and status.get("enabled") is True


def claim_turn(directory_type, session, turn):
  try:
    with directory_type(STATE / "auto-mode-stop") as directory:
      fd = directory.open(f"{session}.{turn}", os.O_WRONLY | os.O_CREAT | os.O_EXCL)
      os.close(fd)
  except FileExistsError:
    return "already_blocked"
  except (OSError, ValueError):
    return "guard_unavailable"
  return "question_without_decision"


def audit(directory_type, session, turn, outcome, reason):
  row = {"session_id": str(session), "turn_id": turn, "outcome": outcome, "reason": reason}
  try:
    with directory_type(LOG_DIR) as directory:
      directory.write("auto-mode-stop.jsonl", json.dumps(row) + "\n", append=True)
  except (OSError, ValueError):
    pass


def main():
  try:
    if DISABLED.exists() or DISABLED.is_symlink():
      return
    payload = json.load(sys.stdin)
    if not isinstance(payload, dict) or payload.get("hook_event_name") != "Stop" or exempt(payload):
      return
    if (any(os.environ.get(name) for name in CHILD_ENV)
        or os.environ.get("CLAUDE_CODE_ENTRYPOINT", "").startswith("sdk")):
      return
    path = payload.get("transcript_path")
    if not isinstance(path, str) or not path or "subagents" in Path(path).parts:
      return
    session = UUID(payload["session_id"])
    if not auto_mode_enabled(session):
      return
    # Stop can fire before the final assistant text reaches JSONL.
    final_text = payload.get("last_assistant_message")
    if "last_assistant_message" in payload and not isinstance(final_text, str):
      return
    with closing(transcript_rows(path)) as rows:
      turn = read_turn(rows, session)
    if turn is None:
      return
    turn_id, transcript_text, decision = turn
    sys.path.insert(0, str(HOOK_DIR))
    from memory_reminder_common import SafeDirectory

    if not asking_human(transcript_text if final_text is None else final_text):
      reason = "no_question"
    elif decision:
      reason = decision
    else:
      reason = claim_turn(SafeDirectory, session, turn_id)
    outcome = "block" if reason == "question_without_decision" else "allow"
    audit(SafeDirectory, session, turn_id, outcome, reason)
    if outcome == "block":
      print(json.dumps({"decision": "block", "reason": BLOCK_REASON}, ensure_ascii=False))
  except (ImportError, KeyError, AttributeError, OSError, ValueError, TypeError, RecursionError, subprocess.SubprocessError):
    return


if __name__ == "__main__":
  main()
