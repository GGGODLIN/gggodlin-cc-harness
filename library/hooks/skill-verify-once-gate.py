#!/usr/bin/env python3
# 本檔在契約測試底下：python3 ~/.claude/hooks/skill-verify-once-gate.test.py
#
# Threat model（先讀這段再改規則）
#
# 型別：安全型 gate。擋的是「同一個真人回合裡對同一個 skill 做第二次 Self-Verify 稽查」。
# 判不出來的分支一律 deny。
#
# 對誰有效：防漂移——誠實但健忘的 main 在首輪 FAIL 後順手再派一次 auditor，或改去
# SendMessage 續問第一個 auditor 要它重判。這兩條是 production 真的發生過的形狀。
#
# 明文不保證：
#   - 不防主動規避。把同一份 rubric 改派給 routed-judge、task-verifier 或任何
#     subagent_type != skill-verify-auditor 的 agent，本 gate 不攔（見 test_uncovered_*）。
#     字串比對型 gate 對刻意繞行一律不承諾，這裡不假裝例外。
#   - marker 比對認的是常見入口（description、prompt 裡的 `skill-verify:<name>`），
#     不做語意理解；認不出來就 fail closed，不猜。
#   - 會攔到「談論該 marker 的文字」而不只「真的在派 auditor」：prompt 裡引用了
#     別的 skill 的 Self-Verify 段落原文，也會被算成那個 skill 的 key。替代路徑是
#     把引用內容改成不含冒號的寫法（`skill-verify 標記 foo`），deny 訊息會說。
#   - SendMessage 只精準擋已識別的 auditor（agentId 完全相符，或 target 字串帶
#     auditor 型別名）。認不出的 target 一律放行，不全域封鎖其他 SendMessage。
#     身分來源有兩個：transcript 的派工配對（主力、live 實測擋下過），以及 post-agent
#     模式的側錄快取（輔助）。auditor 走 async 派工，PostToolUse 要等 agent 跑完才觸發，
#     短命的 headless session 根本到不了那一刻——兩次 live run 都沒留下側錄，擋下 SendMessage
#     的是 transcript 那條。side 快取的 live firing 未驗證，不要當成保護的依據。
#   - 額度只記「用過沒有」，不判 PASS／FAIL／FIXED。狀態是 caller 的責任。
#   - 額度是「每個 caller（main 或單一 subagent）× 回合 × skill」一次，不是整個回合一次。
#     跨 caller 的同一份工作重審不擋，包含無心發生的：subagent 稽查 FAIL 後 main 接手再稽查、
#     main 稽查 FAIL 後另開 subagent 重做並稽查。hook 欄位看不出兩次稽查是不是同一份交付物；
#     改回整回合共用會誤擋同回合平行或先後的獨立 subagent（2026-09-22 → 09-29 觀察期 3 起）。
#   - 「回合」= 從外部發起這一輪的請求者，涵蓋真人打字／真人 slash command，以及 headless
#     的 sdk prompt（claude -p 實測 origin 缺席、turnOrigin=sdk）。只認真人會讓所有
#     headless 與 /goal 流程的 Self-Verify 全被 deny，那是靜默打斷功能、不是保護。
#   - 不依賴 settings.json 的 hook 陣列順序；三個掛點各自獨立、可並行。
#   - 放行時會把 FOREGROUND_SKILLS 的派工改成前景跑（updatedInput）；只改這一欄、不帶 allow。
#     別的 hook 若同時改寫同一次 Agent 派工，Claude Code 只套用一份，前景就不保證。
#   - FILE_SNAPSHOT 標頭預檢只在 prompt 出現頂格的 `AUDIT_INPUT_MODE:`、`SNAPSHOT_PATH:`
#     或 `SNAPSHOT_TOTAL_LINES:` 行時觸發，在消耗單次額度前檢查三行齊全、路徑為單一既存非 symlink
#     一般檔絕對路徑且行數為正整數；未帶上述頂格標頭的一般全文內嵌模式直接進入額度檢查，本 gate
#     不驗證內嵌模式是否貼齊交付物全文（由 auditor 負責）。若全文內嵌模式的原文剛好出現頂格的
#     `SNAPSHOT_PATH:` 等字樣，請縮排或加 `> ` 引用前綴，否則會被當成殘缺快照標頭攔下。
#
# 自身生命週期（Locked surface 的三條路）
#   bootstrap：本檔與其 settings 註冊由一般 Edit/Write 寫入，gate 不保護自己的原始碼。
#   update：同上；改完跑 skill-verify-once-gate.test.py。
#   recovery：建立 sentinel（預設 ~/.claude/.skill-verify-once-disabled，可用
#             SKILL_VERIFY_ONCE_DISABLED 覆寫）即全模式放行；既有 claim 不清空。

import hashlib
import json
import os
import re
import stat
import sys
from datetime import datetime, timezone
from pathlib import Path

GATE = "skill-verify-once"
AUDITOR_TYPE = "skill-verify-auditor"
FOREGROUND_SKILLS = frozenset({"research-before-answer", "github-repo-research", "check-my-stack"})
AGENT_TOOLS = {"Agent", "Task"}

MARKER_RE = re.compile(r"skill-verify:([A-Za-z0-9][A-Za-z0-9._-]{0,63})")
AGENT_ID_RE = re.compile(r"agentId:\s*([0-9A-Za-z_-]{6,64})")
LAUNCH_OK_RE = re.compile(r"agent launched successfully", re.I)
SAFE_ID_RE = re.compile(r"[A-Za-z0-9._-]{1,128}")
SNAPSHOT_MODE_RE = re.compile(r"^AUDIT_INPUT_MODE\s*:\s*([^\r\n]*?)\s*$", re.M)
SNAPSHOT_PATH_RE = re.compile(r"^SNAPSHOT_PATH\s*:\s*([^\r\n]*?)\s*$", re.M)
SNAPSHOT_LINES_RE = re.compile(r"^SNAPSHOT_TOTAL_LINES\s*:\s*([^\r\n]*?)\s*$", re.M)
POSITIVE_INT_RE = re.compile(r"[1-9][0-9]*")
UNSAFE_ECHO_RE = re.compile(r"[\x00-\x1f\x7f-\x9f‎‏‪-‮⁦-⁩]")

TURN_ORIGINS = {"human", "sdk"}
BLOCKED_ORIGINS = {"task-notification", "peer", "system", "injection", "hook"}

TRANSCRIPT_CHUNK_BYTES = 64 * 1024

DENY_QUOTA = (
  "本回合此 skill 的 Self-Verify 額度已使用。不得重派或續問 auditor。"
  "依第一次結果處理；沒有有效結果就揭露未完成稽查，不得宣稱修正或驗證通過。"
)


def emit(payload):
  print(json.dumps(payload, ensure_ascii=False))
  return 0


def passthrough():
  return emit({})


def pass_in_foreground(skill, tool_input):
  """Agent 預設背景跑，答案會先送出、更正才補上；這幾支的使用者只該看到改好的那一份。"""
  if skill not in FOREGROUND_SKILLS or tool_input.get("run_in_background") is False:
    return passthrough()
  return emit(
    {
      "hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "updatedInput": {**tool_input, "run_in_background": False},
      }
    }
  )


def decision(event, value, reason):
  return emit(
    {
      "hookSpecificOutput": {
        "hookEventName": event,
        "permissionDecision": value,
        "permissionDecisionReason": f"[{GATE}] {reason}",
      }
    }
  )


def deny(reason):
  return decision("PreToolUse", "deny", reason)


def now_iso():
  return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def canonical_hash(value):
  encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
  return hashlib.sha256(encoded).hexdigest()


def key_digest(session_id, prompt_id, skill, caller=None):
  parts = (session_id, prompt_id, skill) if caller is None else (session_id, prompt_id, skill, caller)
  return hashlib.sha256("\x00".join(parts).encode()).hexdigest()


def caller_identity(payload):
  """main 的 payload 不帶 agent_id（`--agent` 開的 main 只帶 agent_type），subagent 才帶。

  agent_id 存在但形狀不對時 fail closed，不退回 main：退回 main 會讓壞掉的欄位
  悄悄併進 main 的額度，或反過來讓每次壞值都算成新 caller。
  """
  agent_id = payload.get("agent_id")
  if agent_id is None or agent_id == "":
    return "main"
  if not isinstance(agent_id, str) or SAFE_ID_RE.fullmatch(agent_id) is None:
    raise ValueError("unsafe agent id")
  return f"agent:{agent_id}"


def disabled():
  configured = os.environ.get("SKILL_VERIFY_ONCE_DISABLED")
  path = Path(configured).expanduser() if configured else Path.home() / ".claude" / ".skill-verify-once-disabled"
  try:
    metadata = path.lstat()
  except OSError:
    return False
  return stat.S_ISREG(metadata.st_mode) and metadata.st_uid == os.getuid()


def runtime_root():
  configured = os.environ.get("SKILL_VERIFY_ONCE_RUNTIME_DIR")
  root = Path(configured) if configured else Path(f"/private/tmp/claude-{GATE}-{os.getuid()}")
  try:
    metadata = root.lstat()
  except FileNotFoundError:
    root.mkdir(mode=0o700, parents=True)
    metadata = root.lstat()
  if (
    not stat.S_ISDIR(metadata.st_mode)
    or stat.S_ISLNK(metadata.st_mode)
    or metadata.st_uid != os.getuid()
    or stat.S_IMODE(metadata.st_mode) & 0o077
  ):
    raise OSError("unsafe runtime root")
  return root


def session_dir(root, session_id):
  if not isinstance(session_id, str) or SAFE_ID_RE.fullmatch(session_id) is None:
    raise ValueError("unsafe session id")
  path = root / session_id
  try:
    metadata = path.lstat()
  except FileNotFoundError:
    path.mkdir(mode=0o700)
    metadata = path.lstat()
  if (
    not stat.S_ISDIR(metadata.st_mode)
    or stat.S_ISLNK(metadata.st_mode)
    or metadata.st_uid != os.getuid()
    or stat.S_IMODE(metadata.st_mode) & 0o077
  ):
    raise OSError("unsafe session dir")
  return path


def read_json_file(path):
  # O_NONBLOCK：目標若被換成 FIFO，O_RDONLY 會等到有 writer 才返回，等同把 hook 掛死。
  descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
  try:
    metadata = os.fstat(descriptor)
    if (
      not stat.S_ISREG(metadata.st_mode)
      or metadata.st_uid != os.getuid()
      or stat.S_IMODE(metadata.st_mode) & 0o077
      or metadata.st_nlink != 1
    ):
      raise OSError("unsafe state file")
    with os.fdopen(descriptor, "r", encoding="utf-8") as handle:
      descriptor = -1
      return json.load(handle)
  finally:
    if descriptor >= 0:
      os.close(descriptor)


def write_new_json(path, record):
  descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
  with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
    json.dump(record, handle, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    handle.write("\n")
    handle.flush()
    os.fsync(handle.fileno())


def append_audit(record):
  configured = os.environ.get("SKILL_VERIFY_ONCE_AUDIT")
  path = Path(configured).expanduser() if configured else Path.home() / ".claude" / "logs" / f"{GATE}.jsonl"
  try:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    # O_NONBLOCK：audit log 被換成 FIFO 時，O_WRONLY 會等到有 reader 才返回（ENXIO 直接拋出才對）。
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
      metadata = os.fstat(descriptor)
      if not stat.S_ISREG(metadata.st_mode) or metadata.st_uid != os.getuid() or metadata.st_nlink != 1:
        return
      line = json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
      os.write(descriptor, line.encode())
    finally:
      os.close(descriptor)
  except OSError:
    return


def text_fields(tool_input):
  for key in ("description", "prompt"):
    value = tool_input.get(key)
    if isinstance(value, str):
      yield value


def marker_skill(tool_input):
  found = set()
  for value in text_fields(tool_input):
    found.update(name.lower() for name in MARKER_RE.findall(value))
  if len(found) != 1:
    return None
  return found.pop()


def safe_preview(value, limit=120):
  cleaned = UNSAFE_ECHO_RE.sub("?", str(value or ""))
  return cleaned[:limit]


def validate_file_snapshot(tool_input):
  """只在選擇啟用或疑似殘缺宣告 FILE_SNAPSHOT 時預檢三行標頭；一般全文內嵌模式回傳 None。"""
  prompt = tool_input.get("prompt")
  if not isinstance(prompt, str) or not prompt:
    return None
  modes = SNAPSHOT_MODE_RE.findall(prompt)
  paths = SNAPSHOT_PATH_RE.findall(prompt)
  totals = SNAPSHOT_LINES_RE.findall(prompt)
  if not modes and not paths and not totals:
    return None

  hint = (
    "FILE_SNAPSHOT 讀檔模式必須在 prompt 頂格同時提供三行："
    "`AUDIT_INPUT_MODE: FILE_SNAPSHOT`、"
    "`SNAPSHOT_PATH: <單一既存非 symlink 一般檔絕對路徑>`、"
    "`SNAPSHOT_TOTAL_LINES: <正整數>`（本次攔截未消耗單次額度，修正後可直接重派；"
    "若為全文內嵌模式且內文引用了上述欄位名，請縮排或加 `> ` 引用前綴）。"
  )
  if len(modes) != 1 or modes[0] != "FILE_SNAPSHOT":
    return f"偵測到不完整或無效的 FILE_SNAPSHOT 標頭（缺少或重複 `AUDIT_INPUT_MODE: FILE_SNAPSHOT`）。{hint}"
  if len(paths) != 1 or len(totals) != 1:
    return f"FILE_SNAPSHOT 標頭不完整（必須恰好各有一行 `SNAPSHOT_PATH:` 與 `SNAPSHOT_TOTAL_LINES:`）。{hint}"

  raw_path = paths[0]
  raw_total = totals[0]
  if not raw_path.startswith("/") or "\x00" in raw_path:
    return f"`SNAPSHOT_PATH` 必須是單一絕對路徑（收到 `{safe_preview(raw_path)}`）。{hint}"
  if POSITIVE_INT_RE.fullmatch(raw_total) is None:
    return f"`SNAPSHOT_TOTAL_LINES` 必須是正整數（收到 `{safe_preview(raw_total)}`）。{hint}"

  try:
    metadata = Path(raw_path).lstat()
  except OSError:
    return f"`SNAPSHOT_PATH` 指向的檔案不存在或無法讀取（`{safe_preview(raw_path)}`）。{hint}"
  if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode):
    return f"`SNAPSHOT_PATH` 必須是既存的非 symlink 一般檔（`{safe_preview(raw_path)}`）。{hint}"
  return None


LIVE_TRANSCRIPT_JSONL_RE = re.compile(
  r"(?:~|/Users/[^/\s\"'`]+|/home/[^/\s\"'`]+)/\.claude[^/\s\"'`]*/projects/[^\s\"'`<>]+\.jsonl"
)
RBA_VIOLATION_RE = re.compile(r"(?m)^\s*(?:VERDICT:\s*VIOLATIONS\b|R\d+:\s*FAIL\b)")


WORKFLOW_JOURNAL_RE = re.compile(r"^(?P<session_dir>.+)/subagents/workflows/(?P<run>wf_[A-Za-z0-9-]+)/journal\.jsonl$")
WORKFLOW_TERMINAL_STATUSES = {"completed", "killed", "failed"}


def is_finished_workflow_journal(raw_path):
  # 已結束 workflow 的 journal 不再變動，不是活動對話紀錄（避免誤擋已結束 workflow journal）。
  # journal.jsonl 在 workflow 執行中也會逐筆寫入；只有同 session 的 workflows/<run>.json 存在且狀態已結束才算完成。
  # 判不出來一律當成活動紀錄（安全型 gate 的 fail closed）。
  match = WORKFLOW_JOURNAL_RE.match(os.path.expanduser(raw_path))
  if match is None:
    return False
  run_file = Path(match.group("session_dir")) / "workflows" / f"{match.group('run')}.json"
  try:
    metadata = run_file.lstat()
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode):
      return False
    status = json.loads(run_file.read_text(encoding="utf-8")).get("status")
  except (OSError, ValueError, AttributeError):
    return False
  return status in WORKFLOW_TERMINAL_STATUSES


def validate_rba_no_live_transcript(skill, tool_input):
  if skill != "research-before-answer":
    return None
  prompt = tool_input.get("prompt")
  if not isinstance(prompt, str) or ".jsonl" not in prompt:
    return None
  match = next(
    (m for m in LIVE_TRANSCRIPT_JSONL_RE.finditer(prompt) if not is_finished_workflow_journal(m.group(0))),
    None,
  )
  if match is None:
    return None
  return (
    f"禁止把活動對話紀錄檔（`{safe_preview(match.group(0))}`）交給 `research-before-answer` 審查員直接讀"
    "（避免整檔重讀造成大量 token 消耗與行號漂移；本次攔截未消耗單次額度）。"
    "請將需要的 CLI 原始輸出或單筆 `tool_result` 投影存成獨立證據小檔（如 `<scratchpad>/rba-evidence/<名稱>.txt`），"
    "再附該副檔的絕對路徑重新派工，行號有就附。"
  )


def transcript_lines_reverse(transcript_path):
  if not isinstance(transcript_path, str) or not transcript_path:
    raise ValueError("no transcript path")
  path = Path(transcript_path).expanduser()
  metadata = path.lstat()
  if not stat.S_ISREG(metadata.st_mode):
    raise OSError("transcript is not a regular file")
  with path.open("rb") as handle:
    fragments = []
    end = handle.seek(0, os.SEEK_END)
    while end:
      size = min(TRANSCRIPT_CHUNK_BYTES, end)
      end -= size
      handle.seek(end)
      chunk = handle.read(size)
      if len(chunk) != size:
        raise OSError("transcript read interrupted")
      lines = chunk.split(b"\n")
      if len(lines) == 1:
        fragments.append(lines[0])
        continue
      line = b"".join([lines[-1], *reversed(fragments)])
      if line:
        yield line.decode("utf-8")
      for line in reversed(lines[1:-1]):
        if line:
          yield line.decode("utf-8")
      fragments = [lines[0]] if lines[0] else []
    if fragments:
      yield b"".join(reversed(fragments)).decode("utf-8")


def turn_prompt_id(transcript_path):
  for line in transcript_lines_reverse(transcript_path):
    try:
      event = json.loads(line)
    except json.JSONDecodeError:
      continue
    if not isinstance(event, dict) or not is_turn_boundary(event):
      continue
    prompt_id = event.get("promptId")
    if isinstance(prompt_id, str) and SAFE_ID_RE.fullmatch(prompt_id):
      return prompt_id
  raise ValueError("no turn boundary in transcript")


def normalize_kind(value):
  if isinstance(value, dict):
    value = value.get("kind")
  if not isinstance(value, str):
    return ""
  return value.strip().lower().replace("_", "-")


def is_turn_boundary(event):
  """一個回合的發起者。額度綁它，不綁「最後一個 user event」。

  允許清單只有兩種：真人（打字與 /slash 命令都是 origin.kind=human），以及 headless
  的 sdk prompt（claude -p 實測為 origin 缺席、turnOrigin=sdk、entrypoint=sdk-cli）。
  兩者扮演同一個角色——從外部發起這一輪，所以各給一次額度。

  排除的是回合「內部」產生的 user event：tool result、skill 展開與 hook 注入（isMeta）、
  別的 session 送來的 peer 訊息，以及 task notification。task notification 特別危險——
  實測 13/13 都帶全新的 promptId，用「最後一個 user event」取 key 會讓每一則背景完成
  通知免費送一次額度。

  認不出來的 origin 種類一律不算回合邊界（fail closed），由呼叫端轉成 deny。
  """
  message = event.get("message")
  is_user = event.get("type") == "user" or (isinstance(message, dict) and message.get("role") == "user")
  if not is_user or event.get("isMeta") or event.get("isSidechain"):
    return False
  content = message.get("content") if isinstance(message, dict) else None
  if isinstance(content, list) and any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
    return False

  kind = normalize_kind(event.get("origin"))
  if kind:
    return kind in TURN_ORIGINS
  for key in ("turnOrigin", "promptSource"):
    candidate = normalize_kind(event.get(key))
    if candidate in BLOCKED_ORIGINS:
      return False
    if candidate in TURN_ORIGINS:
      return True
  return False


def attempt_identity(payload, tool_input):
  """同一個 tool event 的重放要冪等，第二次派工要擋——兩者的唯一分辨點是 tool_use_id。

  本版 PreToolUse payload 帶得到 tool_use_id（production 樣本：toolu_01TXWYA5…／call_xBBQ…）。
  拿不到時退回 tool_input 內容 hash：那會讓「內容一字不差的第二次派工」被誤判成重放，
  是刻意選的寬鬆側，因為重放誤擋會讓正常流程整個斷掉。
  """
  value = payload.get("tool_use_id")
  if isinstance(value, str) and SAFE_ID_RE.fullmatch(value):
    return f"tool_use_id:{value}"
  return f"input_sha256:{canonical_hash(tool_input)}"


def judge_existing(path, attempt_id):
  existing = read_json_file(path)
  if not isinstance(existing, dict) or existing.get("version") != 1:
    raise OSError("corrupt claim")
  if existing.get("attempt_id") == attempt_id:
    return "replay", existing
  return "spent", existing


def peek_claim(root, session_id, prompt_id, skill, attempt_id, caller):
  directory = session_dir(root, session_id)
  legacy = directory / f"claim-{key_digest(session_id, prompt_id, skill)}.json"
  try:
    return judge_existing(legacy, attempt_id)
  except FileNotFoundError:
    pass
  path = directory / f"claim-{key_digest(session_id, prompt_id, skill, caller)}.json"
  try:
    return judge_existing(path, attempt_id)
  except FileNotFoundError:
    return None, None


def claim(root, session_id, prompt_id, skill, attempt_id, caller):
  directory = session_dir(root, session_id)
  # 部署 caller 分額前建的三欄 claim 不知道是誰建的（觀察期證實可能是 subagent），
  # 所以同一組 session＋回合＋skill 沿用舊的整回合共用判定，不替進行中的回合重發額度。
  # 新回合不會再產生三欄 claim；runtime 目錄在 /private/tmp，重開機後這段就不再命中。
  legacy = directory / f"claim-{key_digest(session_id, prompt_id, skill)}.json"
  try:
    return judge_existing(legacy, attempt_id)
  except FileNotFoundError:
    pass
  path = directory / f"claim-{key_digest(session_id, prompt_id, skill, caller)}.json"
  record = {
    "version": 1,
    "session_id": session_id,
    "prompt_id": prompt_id,
    "skill": skill,
    "caller": caller,
    "attempt_id": attempt_id,
    "claimed_at": now_iso(),
  }
  try:
    write_new_json(path, record)
    return "claimed", record
  except FileExistsError:
    pass
  return judge_existing(path, attempt_id)


def record_auditor(root, session_id, agent_id):
  directory = session_dir(root, session_id)
  path = directory / f"auditor-{agent_id}.json"
  record = {"version": 1, "session_id": session_id, "agent_id": agent_id, "seen_at": now_iso()}
  try:
    write_new_json(path, record)
  except FileExistsError:
    return


def known_auditor(root, session_id, target):
  directory = session_dir(root, session_id)
  path = directory / f"auditor-{target}.json"
  try:
    metadata = path.lstat()
  except OSError:
    return False
  return stat.S_ISREG(metadata.st_mode) and metadata.st_uid == os.getuid()


def session_has_verify_activity(root, session_id):
  """本 session 有沒有派過 Self-Verify。沒有就沒有要保護的 auditor。"""
  directory = session_dir(root, session_id)
  return any(directory.glob("claim-*.json")) or any(directory.glob("auditor-*.json"))


def transcript_has_auditor(transcript_path, targets):
  pending = {}
  for line in transcript_lines_reverse(transcript_path):
    event = json.loads(line)
    message = event.get("message") if isinstance(event, dict) else None
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, list):
      continue
    for block in reversed(content):
      if not isinstance(block, dict):
        continue
      if block.get("type") == "tool_result":
        payload = block.get("content")
        if isinstance(payload, list):
          payload = " ".join(part.get("text", "") for part in payload if isinstance(part, dict))
        if isinstance(payload, str):
          matches = set(AGENT_ID_RE.findall(payload)) & targets
          if matches:
            pending[block.get("tool_use_id")] = matches
      elif block.get("type") == "tool_use":
        matches = pending.pop(block.get("id"), None)
        tool_input = block.get("input")
        if matches and block.get("name") in AGENT_TOOLS and isinstance(tool_input, dict) and tool_input.get("subagent_type") == AUDITOR_TYPE:
          return True
  return False


def send_targets(tool_input):
  for key in ("to", "recipient"):
    value = tool_input.get(key)
    if isinstance(value, str) and value.strip():
      yield value.strip()


def load_payload():
  try:
    payload = json.load(sys.stdin)
  except (json.JSONDecodeError, ValueError):
    return None
  return payload if isinstance(payload, dict) else None


def pre_agent(payload):
  tool_input = payload.get("tool_input")
  if payload.get("tool_name") not in AGENT_TOOLS or not isinstance(tool_input, dict):
    return passthrough()
  if tool_input.get("subagent_type") != AUDITOR_TYPE:
    return passthrough()

  skill = marker_skill(tool_input)
  if skill is None:
    append_audit({"ts": now_iso(), "mode": "pre-agent", "result": "deny", "reason": "missing-marker"})
    return deny(
      "找不到唯一的 `skill-verify:<skill>` marker（description 與 prompt 都掃過）。"
      "Self-Verify 派工必須在 description 帶恰好一個 marker；引用別的 skill 原文時改寫成不含冒號的形式。"
    )

  try:
    session_id = payload.get("session_id")
    caller = caller_identity(payload)
    prompt_id = turn_prompt_id(payload.get("transcript_path"))
    root = runtime_root()
    attempt_id = attempt_identity(payload, tool_input)
    existing_state, existing_record = peek_claim(root, session_id, prompt_id, skill, attempt_id, caller)
    if existing_state is None:
      snapshot_error = validate_file_snapshot(tool_input)
      if snapshot_error is not None:
        append_audit(
          {
            "ts": now_iso(),
            "mode": "pre-agent",
            "result": "deny",
            "reason": "invalid-file-snapshot",
            "skill": skill,
            "session": session_id,
            "prompt": prompt_id,
            "caller": caller,
          }
        )
        return deny(snapshot_error)
      live_jsonl_error = validate_rba_no_live_transcript(skill, tool_input)
      if live_jsonl_error is not None:
        append_audit(
          {
            "ts": now_iso(),
            "mode": "pre-agent",
            "result": "deny",
            "reason": "rba-live-transcript-jsonl",
            "skill": skill,
            "session": session_id,
            "prompt": prompt_id,
            "caller": caller,
          }
        )
        return deny(live_jsonl_error)
      state, record = claim(root, session_id, prompt_id, skill, attempt_id, caller)
    else:
      state, record = existing_state, existing_record
  except (OSError, TypeError, ValueError) as error:
    append_audit({"ts": now_iso(), "mode": "pre-agent", "result": "deny", "reason": f"state:{type(error).__name__}"})
    return deny(
      f"無法確認回合邊界或額度狀態（{type(error).__name__}），依安全型 gate 規則 fail closed。"
      f"這不影響 main 交付其他內容；要暫停本 gate 請建立 recovery sentinel。"
    )

  append_audit(
    {
      "ts": now_iso(),
      "mode": "pre-agent",
      "result": state,
      "skill": skill,
      "session": session_id,
      "prompt": prompt_id,
      "caller": caller,
      "agent_type": payload.get("agent_type") if isinstance(payload.get("agent_type"), str) else None,
    }
  )
  if state == "spent":
    return deny(f"{DENY_QUOTA}（skill={skill}，首次派工於 {record.get('claimed_at')}）")
  return pass_in_foreground(skill, tool_input)


def agent_report_text(response):
  # Production hands PostToolUse a dict whose content is a list of text blocks; json.dumps turns its
  # newlines into literal "\n", so line-anchored verdict patterns never match. Read only content:
  # the dict's prompt field echoes the rubric, which itself shows "VERDICT: VIOLATIONS" examples.
  if isinstance(response, str):
    return response
  content = response.get("content") if isinstance(response, dict) else response
  if isinstance(content, str):
    return content
  if isinstance(content, list):
    return "\n".join(
      block["text"] for block in content if isinstance(block, dict) and isinstance(block.get("text"), str)
    )
  return ""


def post_agent(payload):
  tool_input = payload.get("tool_input")
  if payload.get("tool_name") not in AGENT_TOOLS or not isinstance(tool_input, dict):
    return passthrough()
  if tool_input.get("subagent_type") != AUDITOR_TYPE:
    return passthrough()

  raw_response = payload.get("tool_response")
  response = raw_response
  if isinstance(response, (dict, list)):
    response = json.dumps(response, ensure_ascii=False)
  if not isinstance(response, str):
    return passthrough()

  if LAUNCH_OK_RE.search(response):
    match = AGENT_ID_RE.search(response)
    if match is not None:
      try:
        root = runtime_root()
        record_auditor(root, payload.get("session_id"), match.group(1))
        append_audit({"ts": now_iso(), "mode": "post-agent", "result": "recorded", "agent_id": match.group(1)})
      except (OSError, TypeError, ValueError):
        pass

  report = agent_report_text(raw_response)
  if marker_skill(tool_input) == "research-before-answer" and RBA_VIOLATION_RE.search(report):
    # The auditor's preflight failure uses the same FAIL lines as a real violation but reviewed nothing;
    # it marks every rule that way, so a review that only quotes the phrase still counts as a violation.
    rule_lines = re.findall(r"(?m)^\s*R\d+:.*$", report)
    if rule_lines and all("FAIL" in line and "方法組未載入" in line for line in rule_lines):
      reason = "rba-preflight-not-loaded"
      context = (
        "[rba-sidecar-sync] 審查員回報方法組未載入，沒有審內容，這些 FAIL 不是內容違規，不要依它們改主張。"
        "本次稽查照 SKIPPED (agent error) 揭露，不得記為通過，也不得重派 auditor。"
      )
    else:
      reason = "rba-sidecar-sync"
      context = (
        "[rba-sidecar-sync] 審查員回報違規（VIOLATIONS/FAIL）。"
        "若本回合另有寫入交付給使用者的報告副檔（如 .md/.html/sidecar），"
        "修正聊天草稿時請務必同步修正所有報告副檔中的相同錯誤主張，避免錯誤結論殘留副檔（H3）。"
      )
    append_audit({"ts": now_iso(), "mode": "post-agent", "result": "remind", "reason": reason})
    print(
      json.dumps(
        {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": context}},
        ensure_ascii=False,
      )
    )
    return 0
  return passthrough()


def pre_sendmessage(payload):
  tool_input = payload.get("tool_input")
  if payload.get("tool_name") != "SendMessage" or not isinstance(tool_input, dict):
    return passthrough()

  targets = list(send_targets(tool_input))
  if not targets:
    return passthrough()
  if any(AUDITOR_TYPE in target.lower() for target in targets):
    append_audit({"ts": now_iso(), "mode": "pre-sendmessage", "result": "deny", "reason": "auditor-name"})
    return deny(f"{DENY_QUOTA}（target 指向 {AUDITOR_TYPE}）")

  try:
    root = runtime_root()
    session_id = payload.get("session_id")
    hit = any(known_auditor(root, session_id, target) for target in targets)
    protected = hit or session_has_verify_activity(root, session_id)
  except (OSError, TypeError, ValueError) as error:
    append_audit({"ts": now_iso(), "mode": "pre-sendmessage", "result": "deny", "reason": f"state:{type(error).__name__}"})
    return deny(
      f"無法確認 SendMessage target 是否為本 session 的 Self-Verify auditor（{type(error).__name__}），"
      f"依安全型 gate 規則 fail closed。要暫停本 gate 請建立 recovery sentinel。"
    )

  if not hit and protected:
    # 只有「本 session 確實派過 Self-Verify」時才需要讀 transcript 確認 target 身分。
    # 沒派過就沒有要保護的對象，transcript 讀不到也不該牽連其他 SendMessage。
    try:
      hit = transcript_has_auditor(payload.get("transcript_path"), set(targets))
    except (OSError, TypeError, ValueError) as error:
      append_audit(
        {"ts": now_iso(), "mode": "pre-sendmessage", "result": "deny", "reason": f"transcript:{type(error).__name__}"}
      )
      return deny(
        f"本 session 已派過 Self-Verify auditor，但無法讀 transcript 確認 target 身分"
        f"（{type(error).__name__}），依安全型 gate 規則 fail closed。"
      )

  if hit:
    append_audit({"ts": now_iso(), "mode": "pre-sendmessage", "result": "deny", "reason": "auditor-id"})
    return deny(f"{DENY_QUOTA}（target 是本 session 派出的 auditor）")
  append_audit({"ts": now_iso(), "mode": "pre-sendmessage", "result": "allow", "reason": "target-not-auditor"})
  return passthrough()


MODES = {"pre-agent": pre_agent, "post-agent": post_agent, "pre-sendmessage": pre_sendmessage}


def main(argv):
  mode = argv[1] if len(argv) > 1 else ""
  handler = MODES.get(mode)
  if handler is None:
    print(f"usage: {Path(argv[0]).name} {{{'|'.join(sorted(MODES))}}}", file=sys.stderr)
    return 2
  # recovery sentinel 先判：它是文件承諾的唯一逃生門，連 payload 壞掉那條 deny 也要救得回來。
  if disabled():
    return passthrough()
  payload = load_payload()
  if payload is None:
    if mode == "post-agent":
      return passthrough()
    return deny("hook 輸入不是合法 JSON object，fail closed。")
  try:
    return handler(payload)
  except Exception as error:  # noqa: BLE001 - 安全型 gate：任何未預期例外都要倒向 deny
    if mode == "post-agent":
      return passthrough()
    return deny(f"gate 內部錯誤（{type(error).__name__}），fail closed。")


if __name__ == "__main__":
  raise SystemExit(main(sys.argv))
