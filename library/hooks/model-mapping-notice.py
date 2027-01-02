#!/usr/bin/env python3
# PreToolUse:Agent|Workflow：模型別名被 cc-pick、/pick 或其他啟動器改接時，告訴 main 實際會跑哪個模型。
# 防的是誠實但健忘：派出 opus 就在報告寫成 Claude，讀報告的人會把同一家模型的意見當成不同家。
# 提示型：只附一段文字，不擋派工；判不出來、狀態寫不進去或內部錯誤一律不出聲。
# 同一組對應每個 session 只說一次；中途用 /pick 換了對應會再說一次。文字隨派工結果送達，不是在派出之前。
# 明文不保證：報告真的寫對；Gemini 桌面版這類只看得到選單的席位；Herdr 另開的終端機；subagent 內再派的席位；壓縮後仍記得。
# 停用：touch ~/.claude/hooks/state/model-mapping-notice.off
# 本檔在契約測試底下：python3 ~/.claude/hooks/model-mapping-notice.test.py
import json
import os
import re
import stat
import sys
from pathlib import Path

SLOTS = (
  ("opus", "ANTHROPIC_DEFAULT_OPUS_MODEL"),
  ("sonnet", "ANTHROPIC_DEFAULT_SONNET_MODEL"),
  ("haiku", "ANTHROPIC_DEFAULT_HAIKU_MODEL"),
  ("fable", "ANTHROPIC_DEFAULT_FABLE_MODEL"),
  ("未指定模型的 subagent", "CLAUDE_CODE_SUBAGENT_MODEL"),
)
FAMILIES = ("opus", "sonnet", "haiku", "fable")
MODEL_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/:()\[\]-]{0,119}")
STATE = Path.home() / ".claude/hooks/state"


def is_native(slot, value):
  families = (slot,) if slot in FAMILIES else FAMILIES
  return any(re.match(r"(?:claude-)?%s(?![a-z])" % family, value) for family in families)


def remapped(env):
  """{actual model: [slots]} for every slot that no longer reaches its own native Claude family."""
  actual = {}
  for slot, name in SLOTS:
    value = env.get(name, "").strip()
    if MODEL_ID.fullmatch(value) and not is_native(slot, value):
      actual.setdefault(value, []).append(slot)
  return actual


def notice(actual):
  pairs = "；".join("%s → %s" % ("、".join(slots), model) for model, slots in actual.items())
  return (
    "[model-mapping] 本 session 的模型名稱已被改接，派出的 subagent 與 Workflow 席位實際會跑：%s。"
    "寫完整的 claude-* 型號也可能被改接。回報時寫實際模型（以該席 jsonl 的 message.model 為準），"
    "不要因為派的是 opus／sonnet 就寫成 Claude；算「幾家同意」時按實際家族算，沒核對到就寫未知。"
    "如果使用者指定要真正的 Claude，照 ~/.claude/references/subagent-routing.md「派工前核對實際模型」處理。"
  ) % pairs


def first_time(root, session_id, text):
  if not re.fullmatch(r"[A-Za-z0-9-]{1,80}", session_id):
    return False
  root.mkdir(mode=0o700, parents=True, exist_ok=True)
  info = root.lstat()
  if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
    return False
  fd = os.open(root / ("%s.txt" % session_id), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
  with os.fdopen(fd, "r+", encoding="utf-8") as marker:
    info = os.fstat(marker.fileno())
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1 or info.st_size > 8192:
      return False
    if marker.read() == text:
      return False
    marker.seek(0)
    marker.write(text)
    marker.truncate()
  return True


def main():
  try:
    if (STATE / "model-mapping-notice.off").exists():
      return
    payload = json.load(sys.stdin)
    if payload.get("hook_event_name") != "PreToolUse" or payload.get("agent_id") or payload.get("tool_name") not in ("Agent", "Workflow"):
      return
    actual, session_id = remapped(os.environ), payload.get("session_id")
    if not actual or not isinstance(session_id, str):
      return
    text = notice(actual)
    if first_time(STATE / "model-mapping-notice", session_id, text):
      print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": text}}, ensure_ascii=False))
  except (OSError, ValueError, TypeError, AttributeError):
    return


if __name__ == "__main__":
  main()
