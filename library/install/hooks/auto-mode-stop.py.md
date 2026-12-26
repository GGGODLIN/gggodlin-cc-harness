開啟自動模式後，如果主 session 準備向你提問，卻沒留下呼叫決策工具的紀錄，這支 Stop hook 會提醒它先檢查。每個真人回合最多提醒一次。

**先測試**：在公開 repo 根目錄執行 `python3 -IB hooks/auto-mode-stop.test.py`。測試使用臨時家目錄，成功時顯示 `AUTO_MODE_STOP_CONTRACT_OK`。測試會自行複製共用檔，通過不代表你的安裝目錄已經有這個檔。自動模式本身的測試另見 `scripts/auto-mode/test_*.py`。

**安裝**：需要 Python 3 和已啟用的自動模式。這支 hook 不會替你開啟自動模式。先備份原設定和同名檔案，再核對下列三項：

- `hooks/auto-mode-stop.py` 放在 `~/.claude/hooks/auto-mode-stop.py`。
- `hooks/memory_reminder_common.py` 放在 `~/.claude/hooks/memory_reminder_common.py`。這是共用檔，不需要另裝記憶提醒。少了它，程式仍可能正常結束，卻不提醒也不寫診斷紀錄。
- `scripts/auto-mode/` 下的模組放在 `~/.claude/scripts/auto-mode/`。其中 `mode.py` 負責查詢開關。

在 `~/.claude/settings.json` 的 `hooks.Stop` 陣列加入下列群組。保留其他群組，已有相同註冊就不要重複加入。

```json
{
  "hooks": [
    {"type":"command","command":"python3 -IB ~/.claude/hooks/auto-mode-stop.py","timeout":5}
  ]
}
```

提醒的用意是讓主 session 先跑 `scripts/auto-mode/decision.py decide`，確認需要本人決定（`require-human`）才提問。

**如何確認**：在開啟自動模式的主 session 中，如果這回合直接提問且沒有決策呼叫，第一次提醒會在 `~/.claude/logs/auto-mode-stop.jsonl` 記下 `question_without_decision`。同一回合再次觸發會記下 `already_blocked`。程式在本機讀取對話和模式狀態，紀錄只含 session 與回合識別、結果和原因。它比對的是常見問句和指令文字，不能證明決策成功或已被採用。狀態或對話讀不到時會放行。

**停用與移除**：建立 `~/.claude/hooks/state/auto-mode-stop.disabled` 可暫停提醒。若要移除，先移走這一條 Stop 註冊，再移除主程式。共用檔、模式模組和診斷紀錄保留。若要復原，還原備份並移除自己建立的停用檔。
