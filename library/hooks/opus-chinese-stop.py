#!/usr/bin/env python3
# 提示型 Stop hook：只認常見的整段英文結案與反引號包住的 Markdown 連結／裸網址，不承諾完整語意；判不出來就放行。
# 字串比對型：會攔到「談論該寫法的非 code block 文字」，不能阻止第一份回覆顯示，也不保證模型接受提醒；不處理中途進度或刻意繞過。
# 背景任務進行中也提醒（2026-10-13 起）：舊版跳過這類回合，導致有背景任務時英文結案 0 次提醒，
# 通知喚醒回合的 nudge 注入了 Opus 也沒照做；每則人類訊息透過 mark_once 仍只提醒一次（第二次必放行、不卡死）。
# decisions.jsonl 是純診斷 log、無消費端：觸發檢查才記一筆（提醒或放行原因＋背景任務種類／狀態），超過 512KB 停寫。
# 本檔在契約測試底下：python3 ~/.claude/hooks/opus-chinese-stop.test.py
import fcntl
import hashlib
import json
import os
import re
import stat
import sys
from datetime import datetime
from pathlib import Path

OPUS_MODELS = ("claude-opus-5-5", "claude-opus-5-6")
HAN = re.compile(r"[㐀-鿿]")
LATIN = re.compile(r"[A-Za-z]")
WORDS = re.compile(r"\b[A-Za-z]{2,}\b")
ENGLISH_REQUEST = re.compile(
  r"(?:請|麻煩|要|用|以|改用|回答|回覆|輸出|翻譯|寫|改寫).{0,15}(?:英文|英語|English)"
  r"|\b(?:answer|respond|reply|write|output|draft|summarize|translate)\b.{0,60}\b(?:in|to|into)\s+English\b"
  r"|\bEnglish\s+please\b",
  re.IGNORECASE,
)
NEGATIVE_ENGLISH = re.compile(
  r"(?:不要|別|避免|不得|禁止|勿)[^，。；;,\n]{0,15}(?:英文|英語|English)"
  r"|\b(?:do not|don't|never|avoid|no)\b[^,;.!?\n]{0,40}\bEnglish\b",
  re.IGNORECASE,
)
REMINDER = (
  "[opus-chinese-stop] 使用者的預設回覆語言是繁體中文；剛才的結案說明主要是英文。"
  "請以繁體中文重述相同的結論與必要資訊，不增減內容，也不要重做已完成的修改或外部操作（若同輪有收尾檢查要求執行唯讀 git 狀態／差異核對，仍照常執行）；"
  "背景任務還在跑就照原計畫等它的通知，不要另開新動作。"
)
LINK_REMINDER = (
  "[opus-chinese-stop] 剛才的回覆把 Markdown 連結或裸網址包進了反引號（如 `[文字](file:///...)` 或 `https://...`），這會讓終端機超連結失效。"
  "請去掉連結外面的反引號（直接寫 [顯示文字](完整URL)）並重述結論，不增減內容，也不要重做已完成的修改或外部操作（若同輪有收尾檢查要求執行唯讀 git 狀態／差異核對，仍照常執行）；"
  "背景任務還在跑就照原計畫等它的通知，不要另開新動作。"
)
BACKTICK_LINK = re.compile(r"(?<!`)`\[[^\]`\n]+\]\((?:https?://|file://)[^)\s`]+\)`(?!`)")
BACKTICK_BARE_URL = re.compile(
  r"(?<!`)`https?://"
  r"(?!(?:[A-Za-z0-9-]+\.)*localhost\b)"
  r"(?:[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?\.)+(?:[A-Za-z]{2,}|xn--[A-Za-z0-9-]+)"
  r"(?::\d+)?"
  r"(?:[/?#][^`\s<>\"'{}$*\\|\[\]]*)?(?<!\.\.\.)`(?!`)",
  re.IGNORECASE,
)
LOG_LIMIT = 512 * 1024


def strip_blocks(text):
  text = re.sub(r"<pasted_content\b[^>]*>.*?</pasted_content>", "", text, flags=re.DOTALL)
  text = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
  text = re.sub(r"(?m)^\s*>.*$", "", text)
  return text


def backtick_wrapped_link(text):
  cleaned = strip_blocks(text)
  return bool(BACKTICK_LINK.search(cleaned) or BACKTICK_BARE_URL.search(cleaned))


def natural_text(text):
  text = strip_blocks(text)
  text = re.sub(r"`[^`\n]*`", "", text)
  text = re.sub(r"(?:https?://|file://)\S+", "", text)
  return text


def english_dominant(text):
  prose = natural_text(text)
  latin = len(LATIN.findall(prose))
  han = len(HAN.findall(prose))
  return latin >= 45 and len(WORDS.findall(prose)) >= 7 and latin / (latin + han) >= 0.9


def user_wants_chinese(text):
  text = natural_text(text)
  return not ENGLISH_REQUEST.search(NEGATIVE_ENGLISH.sub("", text))


# 背景通知喚醒的回合常是長任務真正的結案；語言意圖沿用前一則人類訊息，
# 提醒次數也記在那則人類訊息上，避免每個通知回合各提醒一次。
def transcript_turn(path, prompt_id):
  human_text = None
  human_id = None
  user_text = None
  anchor_id = None
  user_time = None
  model = None
  latest = None
  with open(path, encoding="utf-8") as source:
    for raw in source:
      try:
        entry = json.loads(raw)
      except json.JSONDecodeError:
        continue
      if entry.get("isSidechain") or entry.get("isMeta"):
        continue
      message = entry.get("message")
      if not isinstance(message, dict):
        continue
      origin = entry.get("origin")
      kind = origin.get("kind") if isinstance(origin, dict) else None
      if entry.get("type") == "user" and kind in ("human", "task-notification"):
        if kind == "human":
          content = message.get("content")
          human_text = content if isinstance(content, str) else None
          human_id = entry.get("promptId")
        current_turn = entry.get("promptId") == prompt_id
        user_text = human_text if current_turn else None
        anchor_id = human_id if current_turn else None
        user_time = entry.get("timestamp") if current_turn else None
        model = None
      elif entry.get("type") == "assistant":
        current = message.get("model")
        if isinstance(current, str) and current:
          latest = current
          if user_text is not None:
            model = current
  # 只有文字、沒呼叫工具的回合，Stop 時這輪回覆常還沒寫進 transcript（2026-10-13 decisions.jsonl 2/2 的
  # model:unknown 都是這種回合），所以退回上一輪的模型；代價是 /model 切換後第一個純文字回合按舊模型判。
  return user_text, anchor_id, user_time, model or latest


def normalized_model(value):
  return value.removesuffix("[1m]") if isinstance(value, str) else ""


def active_model(payload, transcript_model, user_time):
  session_id = payload["session_id"]
  cache_root = Path(os.environ.get("OPUS_CHINESE_STOP_MODEL_CACHE_DIR", "/tmp/cc-widget-cache"))
  cache = cache_root / f"model-{session_id}.txt"
  cached = ""
  cached_time = 0
  try:
    if cache.is_file() and not cache.is_symlink():
      cached = normalized_model(cache.read_text().strip())
      cached_time = cache.stat().st_mtime
  except OSError:
    pass
  recorded = normalized_model(transcript_model)
  if recorded and cached and recorded != cached:
    return ""
  if recorded:
    return recorded
  try:
    submitted = datetime.fromisoformat(user_time.replace("Z", "+00:00")).timestamp()
  except (AttributeError, ValueError):
    return ""
  return cached if cached_time >= submitted else ""


def safe_root(root):
  root.mkdir(mode=0o700, exist_ok=True)
  info = root.lstat()
  return stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o077


def task_summary(tasks):
  if not isinstance(tasks, list):
    return repr(type(tasks).__name__)
  return [{"type": t.get("type"), "status": t.get("status")} if isinstance(t, dict) else repr(type(t).__name__) for t in tasks]


# 寫不進去就算了：診斷 log 不能讓提醒失效，也不能卡住 Stop（FIFO／symlink／hard link 一律拒寫）。
def log_decision(root, payload, outcome):
  try:
    if not safe_root(root):
      return
    crons = payload.get("session_crons")
    record = {
      "ts": datetime.now().astimezone().isoformat(timespec="seconds"),
      "session_id": payload.get("session_id"),
      "prompt_id": payload.get("prompt_id"),
      "outcome": outcome,
      "background_tasks": task_summary(payload.get("background_tasks")),
      "session_crons": len(crons) if isinstance(crons, list) else repr(type(crons).__name__),
    }
    fd = os.open(root / "decisions.jsonl", os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as log:
      info = os.fstat(log.fileno())
      if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1 or info.st_size > LOG_LIMIT:
        return
      log.write(json.dumps(record, ensure_ascii=False) + "\n")
  except (OSError, ValueError, TypeError, UnicodeError):
    return


def mark_once(root, session_id, prompt_id):
  try:
    if not safe_root(root):
      return False
    name = hashlib.sha256(session_id.encode()).hexdigest() + ".json"
    fd = os.open(root / name, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    with os.fdopen(fd, "r+", encoding="utf-8") as marker:
      fcntl.flock(marker, fcntl.LOCK_EX)
      info = os.fstat(marker.fileno())
      if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1 or info.st_mode & 0o077:
        return False
      previous = marker.read(4097)
      if len(previous) > 4096:
        return False
      saved = json.loads(previous) if previous else {}
      if not isinstance(saved, dict) or saved.get("prompt_id") == prompt_id:
        return False
      marker.seek(0)
      marker.write(json.dumps({"prompt_id": prompt_id}))
      marker.truncate()
      return True
  except (OSError, ValueError, UnicodeError):
    return False


def main():
  try:
    payload = json.load(sys.stdin)
    if not isinstance(payload, dict) or payload.get("hook_event_name") != "Stop" or payload.get("agent_id"):
      return
    text = payload.get("last_assistant_message")
    if not isinstance(text, str):
      return
    has_english = english_dominant(text)
    has_backtick_link = backtick_wrapped_link(text)
    if not has_english and not has_backtick_link:
      return
    root = Path(os.environ.get("OPUS_CHINESE_STOP_STATE_DIR", str(Path.home() / ".claude/hooks/state/opus-chinese-stop")))
    fields = {name: payload.get(name) for name in ("session_id", "prompt_id", "transcript_path")}
    missing = [name for name, value in fields.items() if not isinstance(value, str) or not value]
    if missing:
      log_decision(root, payload, "missing:" + ",".join(missing))
      return
    session_id, prompt_id, transcript = fields.values()
    user_text, anchor_id, user_time, transcript_model = transcript_turn(transcript, prompt_id)
    if user_text is None or not isinstance(anchor_id, str):
      log_decision(root, payload, "no_human_turn")
      return
    english_fire = False
    if has_english:
      if not user_wants_chinese(user_text):
        if not has_backtick_link:
          log_decision(root, payload, "english_requested")
          return
      else:
        model = active_model(payload, transcript_model, user_time)
        if model not in OPUS_MODELS:
          if not has_backtick_link:
            log_decision(root, payload, "model:" + (model or "unknown"))
            return
        else:
          english_fire = True
    if not english_fire and not has_backtick_link:
      return
    if not mark_once(root, session_id, anchor_id):
      log_decision(root, payload, "already_reminded")
      return
    if english_fire and has_backtick_link:
      log_decision(root, payload, "reminded")
      msg = REMINDER + "另外請去掉 Markdown 連結或裸網址外面的反引號（直接寫 [顯示文字](完整URL)），避免終端機超連結失效。"
    elif english_fire:
      log_decision(root, payload, "reminded")
      msg = REMINDER
    else:
      log_decision(root, payload, "reminded_link")
      msg = LINK_REMINDER
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "Stop", "additionalContext": msg}}, ensure_ascii=False))
  except (OSError, ValueError, TypeError, AttributeError, UnicodeError):
    return


if __name__ == "__main__":
  main()
