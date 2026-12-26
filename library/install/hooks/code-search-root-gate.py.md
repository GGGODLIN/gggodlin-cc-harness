這支 hook 會在 Bash 搜尋範圍過大時提醒你縮小目錄，避免掃進歷史對話或讀到會讓搜尋卡住的具名管道。

遇到 `deny` 時，先指定要找的檔案或子目錄。遞迴搜尋用 `command grep` 或 `/usr/bin/grep`。若要從 `~/.claude` 根目錄找，記得排除 `projects`，並用 `-D skip` 跳過管道和裝置。程式也檢查部分內嵌 Python 目錄走訪。它不能完整解析 shell 或 Python，連討論指令的文字也可能誤攔。

**先測試**：保留 repo 的目錄結構，在根目錄執行 `python3 -IB hooks/code-search-root-gate.test.py`。這份[測試](/library/hooks/code-search-root-gate.test.py)把指令文字交給[主程式](/library/hooks/code-search-root-gate.py)，不實際搜尋。結束碼為 0 且看到 `Ran 9 tests` 和 `OK` 才算通過。測試需要能建立暫存檔、連結和具名管道。

**資料去向**：拒絕時嘗試在本機 `~/.claude/logs/code-search-root-gate-audit.jsonl` 記下時間、session 識別、動作、原因及最多 80 個字元的觸發細節。指令片段可能含路徑或搜尋文字。若不能保留這些內容，請勿啟用。

**安裝**：先備份同名檔案與設定。確認 `python3` 可用，再把主程式放到 `~/.claude/hooks/code-search-root-gate.py`。Python 只需能讀檔。對照[公開設定](/library/settings.json)，在自己的 `~/.claude/settings.json` 只加入這一條；已有相同註冊就不重複加。

- `PreToolUse`（matcher `Bash`）：`python3 ~/.claude/hooks/code-search-root-gate.py`（`timeout: 5`）

**如何確認**：用測試裡的合成事件對照。未限制範圍就搜尋整個設定目錄應收到 `deny`，搜尋單一普通文字檔則不應被這支 hook 攔下。兩者都可能退出 0。不要真的掃描家目錄來試。

**停用與移除**：移除上面這一條註冊。確認其他設定沒有引用同一支程式後，再移走主程式。既有紀錄會留下。若要復原，還原備份並核對註冊只出現一次。
