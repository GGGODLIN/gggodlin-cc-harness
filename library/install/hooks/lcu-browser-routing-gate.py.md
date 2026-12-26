這支 hook 會在呼叫 LCU 前攔截部分不支援的方法和連續使用數字索引的點擊，減少畫面更新後點錯元素的機會。

它只檢查程式碼文字，不會驗證使用者身分或讀取畫面。若是要把操作交回給使用者，每個有識別碼的 session 首次呼叫 `requestUserTakeover` 時，程式會嘗試建立標記。建立成功就先回 `deny`，提醒確認瀏覽器和帳號。同一標記存在時不再為此提醒，其他檢查仍適用。

**先測試**：保留 repo 的目錄結構，在根目錄執行 `python3 -IB hooks/lcu-browser-routing-gate.test.py`。這份[測試](/library/hooks/lcu-browser-routing-gate.test.py)只送合成文字，不開瀏覽器。結束碼為 0 且看到 `Ran 6 tests` 和 `OK` 才算通過。測試需要能建立暫存檔、連結和具名管道。

**資料去向**：預設把交接提醒的標記留在本機 `~/.claude/hooks/state/`，檔名含處理過的 session 識別。拒絕時嘗試在 `~/.claude/logs/lcu-browser-routing-gate-audit.jsonl` 記下時間、session 識別、動作、原因及最多 80 個字元的觸發細節。若不能留下這些資料，請勿啟用。

**安裝**：實際使用要自備 LCU 和 `python3`。先備份同名檔案與設定，把[主程式](/library/hooks/lcu-browser-routing-gate.py)放到 `~/.claude/hooks/lcu-browser-routing-gate.py`。Python 只需能讀檔。對照[公開設定](/library/settings.json)，在自己的 `~/.claude/settings.json` 只加入這一條；已有相同註冊就不重複加。

- `PreToolUse`（matcher `mcp__lcu__js|mcp__lcu__js_reset`）：`python3 ~/.claude/hooks/lcu-browser-routing-gate.py`（`timeout: 5`）

兩個工具名稱都在設定裡，但程式只檢查 `mcp__lcu__js` 的程式碼。收到 `mcp__lcu__js_reset` 時直接返回，不做相同檢查。

**停用與移除**：移除上面這一條註冊。確認其他設定沒有引用同一支程式後，再移走主程式。既有紀錄和標記會留下，不要刪除其他 hook 共用的目錄。若要復原，還原備份並核對註冊只出現一次。
