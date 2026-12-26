使用者說「我記得」「上次」時，這支 hook 提醒模型先回查，不會代替模型搜尋紀錄。

**訪談也用同一支 hook**：例如輸入「一題一題來」，程式會在 `~/.claude/hooks/state/` 建立以 `interview-mode-` 開頭、按 session 區分的空白標記檔。後續訊息會繼續提醒一次只問一題。輸入「不用訪談」可清除該 session 的標記。若已設定 `RECALL_BEFORE_ANSWER_STATE_DIR`，標記改存指定目錄。

**安裝**：需要 Bash 和 `jq`。把 `hooks/recall-before-answer.sh` 複製到 `~/.claude/hooks/recall-before-answer.sh`，保留執行權限。

**註冊**：先備份設定。在 `~/.claude/settings.json` 的 `hooks` 只合併[公開設定](/library/settings.json)中的這筆命令，保留其他項目：
- `UserPromptSubmit`：`~/.claude/hooks/recall-before-answer.sh`，`type` 為 `command`，`timeout` 為 `10`，`statusMessage` 為 `提醒翻紀錄／訪談模式...`。

**離線測試**：另需 Python 3。在公開副本根目錄執行 `bash hooks/recall-before-answer.test.sh`。測試會讀同目錄的程式和副本根目錄的 `settings.json`，不必把整份設定裝到自己的環境。應看到 `FAIL=0` 且退出碼為 0。這不驗證實際對話已載入設定。

**停用與復原**：如果仍在訪談，先在該對話輸入「不用訪談」。只移除上述命令，重開對話。若要恢復，從備份補回這筆命令，確認程式仍可執行。
