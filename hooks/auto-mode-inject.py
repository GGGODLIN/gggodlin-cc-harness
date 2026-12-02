#!/usr/bin/env python3
# 提示型 hook，防一般模式與自動模式的規則漂移。工具權限和程式 gate 仍由各自判定，狀態讀取失敗就不注入。
# 通知喚醒的主 session 也需要規則，因為壓縮後可能沒有前一回合的注入。子代理與 SDK 只靠既有身分訊號辨識。
# Surface：hook、測試與 settings 註冊走正常版本控制。開關由真人控制，hook 只讀狀態，不寫紀錄。
# 接線後跑契約測試，更新 hook 或狀態 helper 時重跑。復原可關閉自動模式或移除 settings 註冊。
import json
import os
import subprocess
import sys
from pathlib import Path
from uuid import UUID

AUTO_MODE_DIR = Path(__file__).resolve().parents[1] / "scripts" / "auto-mode"
MODE = AUTO_MODE_DIR / "mode.py"
sys.path.insert(0, str(AUTO_MODE_DIR))
from decision import CONTEST_PUBLISHING_ACTIONS, DOWNWEIGHTED_ACTIONS, WEB_GPT_PRO  # noqa: E402

CHILD_ENV = ("CLAUDE_AGENT_ID", "CLAUDE_CODE_AGENT_ID", "PI_SUBTASK_JOB_ID")
_DOWNWEIGHT_CSV = ", ".join(sorted(DOWNWEIGHTED_ACTIONS))
_CONTEST_CSV = ", ".join(sorted(CONTEST_PUBLISHING_ACTIONS))
RULE = f"""自動模式已開啟。以下 CLI 在 ~/.claude/scripts/auto-mode/；以 python3 -IB 執行，無終端機鍵時用 --session 帶本回合 session ID。
每個停點先以 mode.py status 的 enabled 呼叫 decision.py decide（action 逐字使用標準 ID。壓低清單 {_DOWNWEIGHT_CSV}；工作區特檢 {WEB_GPT_PRO}；限額送件特檢 {_CONTEST_CSV}；其餘停點填描述性非空 ID）。範例欄位按實況填；比賽特檢另帶 local_acceptance（本機驗收實際通過才填 "passed"）與 remaining_daily_submissions（當天實際剩餘次數），不得照抄或預填。
python3 -IB ~/.claude/scripts/auto-mode/decision.py decide <<< '{{"stop_kind":"choice","has_recommendation":true,"has_default":false,"action":"implement-execution-mode","enabled":true}}'
contest-demo-video-upload 只用於上傳展示影片至指定平台，其他平台的影片上傳用 publish-outward（壓低）。
spend-money（壓低）涵蓋花錢與任何動用真錢包的操作（簽名、轉帳、儲值、主網部署、付費方案），即使不扣款也適用。
壓低清單優先：不做，走保守替代（如不 push、留本機分支；第三方 Fable 改派 Codex Astra）。只在 allow-auto 時依序採用選單標示的推薦 → 該停點既有的『沒回覆就走 X』預設，不等回覆。兩者皆無就照一般模式問；require-human 也照常問。
停點選單能推薦就標「推薦」，只有偏好或取捨無從判斷時才省略。同一則訊息中，先照推薦處理可自決的題並寫紀錄，只問仍需真人回覆的題。
外部審查與顧問選席預設 Codex Astra；網頁高階席位採主帳號優先、無主帳號時允許備援工作區走材料模式，且須經 decision.py 放行、材料範圍按 context_mode。
覆寫只限依推薦或預設處理且未壓低的停點，優先於各檔「照推薦不算授權／沉默不授權／需使用者明選」；其他停點照舊。見 ADR 0012（openspec/decisions/0012-auto-mode-standing-authorization.md）。
保留停點為 批次實驗挑補丁訪談、retro 第 5 步主項。跑 decide 時帶 "stop_kind": "reserved"，照一般模式一題一題問。
使用者放行被壓低的動作後，立即用 records.py review --id <該筆 ID> --reply changed --changed-value '<核准的動作>' 寫回（執行前或同時）。
寄信照舊壓低，同批一次列出所有草稿、寄件帳號與收件人，使用者確認一次後整批寄出。上游 PR 依 ~/.claude/rules/common/git-workflow.md「上游貢獻首次公開前先審再問」。
每筆照推薦或預設及每筆壓低都以 records.py append 記錄；文字停點可同回合批次寫，結案前寫完。呼叫 review-spec Tier 3 finalize 時帶 --task <本任務 task>。結案用 records.py closeout --task 列本任務清單（壓低在前），即使中途關閉也要列，並用 records.py stats 回報維持率、未審數與已審涵蓋率。"""


def is_main_prompt_submit(payload):
  if not isinstance(payload, dict) or payload.get("hook_event_name") != "UserPromptSubmit":
    return False
  if (payload.get("agent_id") or payload.get("isSidechain")
      or any(os.environ.get(name) for name in CHILD_ENV)
      or os.environ.get("CLAUDE_CODE_ENTRYPOINT", "").startswith("sdk")):
    return False
  transcript = payload.get("transcript_path")
  if isinstance(transcript, str) and "subagents" in Path(transcript).parts:
    return False
  origin = payload.get("origin")
  return not (payload.get("turnOrigin") == "sdk" or payload.get("promptSource") == "sdk"
              or (isinstance(origin, dict) and origin.get("kind") == "sdk"))


def main():
  try:
    payload = json.load(sys.stdin)
    if not is_main_prompt_submit(payload):
      return
    session = payload.get("session_id")
    if not isinstance(session, str):
      return
    session = UUID(session)
    # A slow or unreadable state must not hold up the prompt or imply standing authorization.
    result = subprocess.run(
      [sys.executable, "-IB", str(MODE), "--session", str(session), "status"],
      stdin=subprocess.DEVNULL, capture_output=True, timeout=2, check=True,
    )
    status = json.loads(result.stdout)
  except (OSError, ValueError, RecursionError, subprocess.SubprocessError):
    return
  if isinstance(status, dict) and status.get("enabled") is True:
    print(json.dumps({"hookSpecificOutput": {
      "hookEventName": "UserPromptSubmit", "additionalContext": RULE,
    }}, ensure_ascii=False))


if __name__ == "__main__":
  main()
