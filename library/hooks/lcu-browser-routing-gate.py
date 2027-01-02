#!/usr/bin/env python3
# 防漂移型 PreToolUse gate（lcu-browser-routing-gate）：
# Threat model：
# - 對誰有效：防誠實但手滑的模型在呼叫 `mcp__lcu__js` 時：(1) 呼叫本機政策禁用的 `.playwright.evaluate(`／`evaluate(` 與 `cua.getState(`（防傾印全機無關分頁），
#   或寫出 LCU 不提供的方法（`tab.getState(`、`tab.waitForEvent(`、`tab.waitForLoadState(`、`.page(`、`.setInputFiles(`、`.allInnerTexts(`；保留官方支援的
#   `cua.createBrowserTab(browserName, url, ...)`、`cua.getTab({ url })`、`tab.playwright.waitForEvent(...)`／`.waitForLoadState(...)`（含同段 `const pw = tab.playwright` 別名）與 `tab.playwright.locator(...).click()` 上傳入口）；
#   `cua.listTabs(` 官方有提供，但會列出使用者的無關分頁，只放行帶 `emit: false` 且後面有 filter／find／some 的寫法，不保證篩選條件真的只留任務分頁；(2) 在同一次 `mcp__lcu__js` 呼叫內對數字索引連續執行
#   2 次以上點擊（`.click(56)` 緊接 `.click(65)`），未先結束本次呼叫讀回新鮮 AX 狀態再選下一個索引；或 (3) 同一 session 首次呼叫 `requestUserTakeover(` 時先軟提醒一次（核對 `cua.listBrowsers()`、換試另一個 Chrome profile id、寫明確切登入帳號），重送即放行。
# - 明文不保證：
#   1. 字串比對型 gate 不承諾完整 JS AST 語意解析，只認常見方法呼叫形狀；認不出來或單純連續 `.setValue(`／`.paste(` 填表則放行。
#   2. 字串比對型 gate 也會攔到 `code` 字串常數中出現上述呼叫字樣的情況（替代路徑：移除無效 API 字樣，
#      或將多次數字索引點擊拆成每次「點擊＋await tab.getAXState()」的獨立 `mcp__lcu__js` 呼叫）。
#   3. `requestUserTakeover(` 軟提醒不檢視頁面內容，無法區分登入頁與 CAPTCHA／2FA／單一 profile，亦不攔截僅呼叫 `markHandoff()` 的情境；每 session 僅首發提醒一次、重送即放行，且狀態目錄異常或 `session_id` 缺失時 fail-open 放行，避免卡死正當交接。
# Surface 四分表：
# - Locked: ~/.claude/hooks/lcu-browser-routing-gate.py 與 ~/.claude/hooks/lcu-browser-routing-gate.test.py
# - Editable: 待檢 `mcp__lcu__js` 呼叫之 `tool_input.code`
# - Append-only: ~/.claude/logs/lcu-browser-routing-gate-audit.jsonl（另於 ~/.claude/hooks/state/lcu-takeover-nudge-<sid>.seen 記錄每 session 首發提醒已觸發標記）
# - Human-controlled: ~/.claude/settings.json hooks 註冊
# 自身生命週期三路徑：
# - bootstrap: 掛上 settings.json 前先建立本檔與測試檔並跑通契約測試
# - update: 本 gate 僅掛載於 `mcp__lcu__js`，不攔截 Edit/Write/Bash，可直接修改本檔與跑測試
# - recovery: 設環境變數 LCU_ROUTING_GATE_DISABLE=1 或從 ~/.claude/settings.json 移除本 hook
# 本檔在契約測試底下：python3 ~/.claude/hooks/lcu-browser-routing-gate.test.py
import json
import os
from pathlib import Path
import re
import stat
import sys
import time

LOG_LIMIT = 512 * 1024
LINE_COMMENT_RE = re.compile(r'(?m)^\s*//.*$')
BLOCK_COMMENT_RE = re.compile(r'/\*.*?\*/', re.DOTALL)

UNSUPPORTED_PLAYWRIGHT_RE = re.compile(
  r'(?:\.\s*playwright\s*\.\s*evaluate\s*\('
  r'|\b(?<!playwright\.)evaluate\s*\('
  r'|\.\s*page\s*\(\s*\)'
  r'|\.\s*setInputFiles\s*\('
  r'|\.\s*scrollIntoViewIfNeeded\s*\('
  r'|(?<!playwright)\.\s*waitForEvent\s*\('
  r'|(?<!\.playwright)\.\s*waitForLoadState\s*\('
  r'|\.\s*inputValue\s*\('
  r'|\.\s*allInnerTexts\s*\('
  r'|(?:[A-Za-z_$][A-Za-z0-9_$]*\s*)?\.\s*getState\s*\('
  r'|(?:[A-Za-z_$][A-Za-z0-9_$]*\s*)?\.\s*listTabs\s*\('
  r'|\b(?!cua\b)[A-Za-z_$][A-Za-z0-9_$]*\s*\.\s*snapshot\s*\('
  r'|\b(?!cua\b|Promise\b)[A-Za-z_$][A-Za-z0-9_$]*\s*\.\s*wait\s*\()'
)
PLAYWRIGHT_ALIAS_RE = re.compile(r'\b([A-Za-z_$][\w$]*)\s*=\s*[\w$.]+\.playwright\s*(?=[;,\n]|$)')
QUIET_LIST_TABS_RE = re.compile(r'cua\s*\.\s*listTabs\s*\(\s*\{[^{}]*\bemit\s*:\s*false\b[^{}]*\}\s*\)')
NARROWING_RE = re.compile(r'\.\s*(?:filter|find|some)\s*\(')
NUMERIC_CLICK_RE = re.compile(r'\.\s*(?:click|doubleClick|rightClick)\s*\(\s*(\d+)\b')
BARE_NUMERIC_GET_TAB_RE = re.compile(r'\bcua\s*\.\s*getTab\s*\(\s*\d+\s*[),]')
REQUEST_TAKEOVER_RE = re.compile(r'\.\s*requestUserTakeover\s*\(')
SAFE_SID_RE = re.compile(r'[^A-Za-z0-9._-]')

TAKEOVER_NUDGE_MESSAGE = (
  '軟提醒（本 session 首次呼叫 `requestUserTakeover`，確認後重送同指令即自動放行）：'
  '請先核對三件事（依 `browser-routing.md`）：'
  '(1) 是否已執行 `cua.listBrowsers()` 列出全部 Chrome profile？'
  '(2) 若遇到登入頁而非 CAPTCHA／2FA，是否已換試另一個 Chrome profile id（確認登入者為預期帳號）？'
  '(3) 若確需使用者登入，待會的回覆是否已寫明確切帳號（email／handle／profile），不讓使用者猜？'
  '若已確認上述三項（或為 CAPTCHA／2FA／單一 profile），直接重送 `requestUserTakeover` 即可通過。'
)


def strip_comments(code):
  return LINE_COMMENT_RE.sub('', BLOCK_COMMENT_RE.sub('', code))


def claim_first_takeover_nudge(session_id):
  """回傳 True 表示本 session 首次觸發軟提醒並成功落記；已提醒過或狀態目錄異常則 fail-open 回傳 False。"""
  if not isinstance(session_id, str) or not session_id.strip():
    return False
  safe_sid = SAFE_SID_RE.sub('_', session_id.strip())[:80].strip('.')
  if not safe_sid:
    return False
  state_dir = Path(
    os.environ.get(
      'LCU_ROUTING_GATE_STATE_DIR',
      str(Path.home() / '.claude/hooks/state'),
    )
  )
  try:
    if state_dir.is_symlink():
      return False
    state_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    dir_info = state_dir.lstat()
    if not stat.S_ISDIR(dir_info.st_mode) or dir_info.st_uid != os.getuid():
      return False
    marker = state_dir / f'lcu-takeover-nudge-{safe_sid}.seen'
    fd = os.open(
      marker,
      os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_NONBLOCK,
      0o600,
    )
    try:
      info = os.fstat(fd)
      if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1:
        return False
      os.write(fd, (time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()) + '\n').encode('utf-8'))
    finally:
      os.close(fd)
    return True
  except FileExistsError:
    return False
  except OSError:
    return False


def append_audit(session_id, reason, detail):
  audit_path = Path(
    os.environ.get(
      'LCU_ROUTING_GATE_AUDIT',
      str(Path.home() / '.claude/logs/lcu-browser-routing-gate-audit.jsonl'),
    )
  )
  row = {
    'ts': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
    'session': session_id,
    'action': 'deny',
    'reason': reason,
    'detail': detail[:80],
  }
  try:
    audit_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    parent_info = audit_path.parent.lstat()
    if not stat.S_ISDIR(parent_info.st_mode) or parent_info.st_uid != os.getuid():
      return
    fd = os.open(
      audit_path,
      os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK,
      0o600,
    )
    with os.fdopen(fd, 'a', encoding='utf-8') as handle:
      info = os.fstat(handle.fileno())
      if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_nlink != 1
        or info.st_size > LOG_LIMIT
      ):
        return
      handle.write(json.dumps(row, ensure_ascii=False) + '\n')
  except OSError:
    return


def is_supported_call(cleaned, match):
  token = match.group(0)
  if 'waitFor' in token:
    receiver = re.search(r'([A-Za-z_$][\w$]*)\s*$', cleaned[:match.start()])
    return receiver is not None and receiver.group(1) in PLAYWRIGHT_ALIAS_RE.findall(cleaned)
  if 'listTabs' in token:
    quiet = QUIET_LIST_TABS_RE.match(cleaned, match.start())
    return quiet is not None and NARROWING_RE.search(cleaned, quiet.end()) is not None
  return False


def inspect_lcu_code(code):
  cleaned = strip_comments(code)
  bad_api = next((m for m in UNSUPPORTED_PLAYWRIGHT_RE.finditer(cleaned) if not is_supported_call(cleaned, m)), None)
  if bad_api:
    token = bad_api.group(0).strip()
    if 'listTabs' in token:
      return (
        'unfiltered-list-tabs',
        token,
        (
          '`listTabs` 會列出使用者的無關分頁。查單一已知分頁請用 `cua.getTab({ url })`；'
          '真的要比對多個分頁時，寫 `(await cua.listTabs({ browser: "<id>", emit: false })).filter(t => /<任務網域>/.test(t.url ?? ""))`，只輸出篩過的結果。'
        ),
      )
    return (
      'unsupported-playwright-api',
      token,
      (
        '偵測到 `mcp__lcu__js` 呼叫了本機禁用或不支援的方法（`'
        + token
        + '`）。依 `browser-routing.md`，本機政策禁止呼叫 `.playwright.evaluate`／`evaluate` 與 `cua.getState()`'
        '（查單一已知分頁請用 `cua.getTab({ url })`，開新分頁請用 `cua.createBrowserTab("chrome", url, { sessionName })`），'
        '且 LCU 不提供 `.page()`、`setInputFiles` 或 `.allInnerTexts()`，`waitForLoadState`／`waitForEvent` 只在 `tab.playwright` 上（例如 `await tab.playwright.waitForLoadState({ state: "load" })`）；'
        '請改用 LCU 原生方法（如 `await tab.getAXState()`、`await tab.click(uid)`、`await tab.setValue(uid, text)`；'
        '僅無 AX input 的檔案上傳例外可用 `tab.playwright.locator(...).click()`）。'
      ),
    )
  bare_tab = BARE_NUMERIC_GET_TAB_RE.search(cleaned)
  if bare_tab:
    token = bare_tab.group(0).strip()
    return (
      'bare-numeric-get-tab',
      token,
      (
        '偵測到 `cua.getTab(...)` 傳入了裸數字 ID（`'
        + token
        + '`）。純數字會觸發 runtime TypeError（Cannot use \'in\' operator）；'
        '請改傳 `{ url }` 查詢物件（例如 `await cua.getTab({ url: "https://..." })`），或把 ID 寫成字串並帶上 browser（`await cua.getTab("227…", { browser: "<id>" })`）。'
      ),
    )
  clicks = [m.group(0).strip() for m in NUMERIC_CLICK_RE.finditer(cleaned)]
  if len(clicks) >= 2:
    joined = ' -> '.join(clicks[:3])
    return (
      'chained-numeric-clicks-in-single-call',
      joined,
      (
        '偵測到單次 `mcp__lcu__js` 呼叫中連續預寫了多個數字索引點擊（`'
        + joined
        + '`）。點擊會改變頁面與無障礙樹（AX）狀態，即使在同段 code 中間插入 `getAXState()`，'
        '第二個數字索引仍是看到新畫面之前盲猜的舊編號；請在第一次點擊並呼叫 `await tab.getAXState()` 後結束本次呼叫，'
        '等讀回最新元素索引後，再於下一次呼叫執行下一個點擊。'
      ),
    )
  return None


def main():
  if os.environ.get('LCU_ROUTING_GATE_DISABLE') == '1':
    return
  try:
    payload = json.load(sys.stdin)
  except (json.JSONDecodeError, OSError):
    return
  if not isinstance(payload, dict):
    return
  if payload.get('tool_name') != 'mcp__lcu__js':
    return
  tool_input = payload.get('tool_input')
  if not isinstance(tool_input, dict):
    return
  code = tool_input.get('code')
  if not isinstance(code, str) or not code.strip():
    return
  finding = inspect_lcu_code(code)
  session_id = str(payload.get('session_id', ''))
  if finding is None:
    cleaned = strip_comments(code)
    takeover = REQUEST_TAKEOVER_RE.search(cleaned)
    if takeover and claim_first_takeover_nudge(session_id):
      finding = (
        'request-takeover-first-nudge',
        takeover.group(0).strip(),
        TAKEOVER_NUDGE_MESSAGE,
      )
    else:
      return
  reason_code, detail, message = finding
  append_audit(session_id, reason_code, detail)
  print(
    json.dumps(
      {
        'hookSpecificOutput': {
          'hookEventName': 'PreToolUse',
          'permissionDecision': 'deny',
          'permissionDecisionReason': message,
        }
      },
      ensure_ascii=False,
    )
  )


if __name__ == '__main__':
  main()
