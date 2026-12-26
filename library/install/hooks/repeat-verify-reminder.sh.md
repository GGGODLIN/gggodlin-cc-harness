程式沒改就把同一個驗證指令再跑一次，不會產生新證據；這支 hook 在偵測到一字不差的重跑時提醒換驗證角度。

**安裝**：把 [提醒程式](/library/hooks/repeat-verify-reminder.sh) 複製到 `~/.claude/hooks/repeat-verify-reminder.sh`，保留執行權限。雖然副檔名是 `.sh`，程式用 Python 3，請勿用 Bash 解讀。

**註冊**：先比對 [公開設定](/library/settings.json)。如果已有這一條，就更新原 matcher，不要重複新增。
- `PostToolUse`（matcher `Bash|Edit|Write|NotebookEdit|Agent`）：`~/.claude/hooks/repeat-verify-reminder.sh`（`timeout: 10`）

例如同一條測試指令已經成功，沒改檔又原樣再跑一次，就會提醒。若中間有 `Agent` 完成，計數會分開；這不表示 agent 一定改了檔案。停用時移除這條註冊，保留同組其他命令。

**從舊版升級**：v2026-12-26 以前另外註冊了 `PostToolUseFailure`，用來提醒失敗後原樣重跑。試用時 3 次提醒有 2 次其實是在等外部狀態，所以不再建議接上。手動安裝的人請移除那一條；用 plugin 安裝的人更新後即不再觸發。

讀者版不辨認作者專案的部署腳本、背景通知或健康檢查。若只部署、沒編輯檔案，重跑相同驗證仍可能收到提醒。一般編輯與符合條件的推送完成仍會重置計數。

**測試**：`hooks/repeat-verify-reminder.test.sh`，用模擬工具回件檢查，不實際部署或推送。
