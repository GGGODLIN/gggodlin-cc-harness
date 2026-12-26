這支 hook 在 GPT 主對話開始時提醒模型控制改動範圍，避免重複驗證。

**啟用前先看資料來源**：只處理 `SessionStart` 的 `startup`、`resume`、`clear`、`compact`。如果事件沒有提供模型名稱，程式會依序查 `transcript_path` 指向的對話紀錄、該 session 的本機模型快取和 `CC_VENDOR`。名稱不含 GPT 或事件帶有非空的 `agent_type` 時，不輸出提醒。

這版的非 Astra GPT 還會讀 `~/.codex/AGENTS.md`，可用 `GPT_CONVERGENCE_POLICY` 指定其他檔案。若檔內有唯一且順序正確的 `SHARED-AGENT-CONVERGENCE:START` 和 `SHARED-AGENT-CONVERGENCE:END` 兩行 HTML 註解，兩行之間的文字會隨 `additionalContext` 進入對話。啟用前請確認這段內容適合交給模型。沒有這份檔案也能收到基本提醒。

**安裝**：需要 Bash 和 `jq`。把 `hooks/gpt-convergence-reminder.sh` 複製到 `~/.claude/hooks/gpt-convergence-reminder.sh`，保留執行權限。

**註冊**：先備份設定。在 `~/.claude/settings.json` 的 `hooks` 只合併[公開設定](/library/settings.json)中的這筆命令，保留其他項目：
- `SessionStart`：`~/.claude/hooks/gpt-convergence-reminder.sh`，`type` 為 `command`，`timeout` 為 `5`。

**離線測試**：在公開副本根目錄執行 `bash hooks/gpt-convergence-reminder.test.sh`。測試用同目錄的程式和虛構的規則檔，不需要啟動模型。應看到 `0 failed` 且退出碼為 0。這不驗證實際對話已載入設定。

**停用與復原**：只移除上述命令，重開對話。若要恢復，從備份補回這筆命令，確認程式仍可執行。
