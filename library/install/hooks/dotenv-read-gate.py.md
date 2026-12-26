這支 hook 會攔截它辨識出的 `.env` 直接讀取及整檔輸出，避免把密碼或金鑰印進對話。

只列變數名、查指定非敏感欄位或查看部分 Git 變更摘要時，程式可能不攔截。它不是輸出過濾器，不保證辨識所有秘密檔或確認欄位內容安全。

**先測試**：確認 `/usr/bin/python3` 可用，沒有就先別啟用。保留[測試](/library/hooks/dotenv-read-gate.test.py)與[主程式](/library/hooks/dotenv-read-gate.py)在同一目錄，從公開 repo 根目錄執行 `/usr/bin/python3 -IB hooks/dotenv-read-gate.test.py`。結束碼為 0 且看到 `DOTENV_READ_GATE_ALL_TESTS_PASSED` 才算通過。測試使用合成事件、暫存檔、連結與具名管道，不需真實秘密檔。

**資料去向**：拒絕時程式會嘗試在本機 `~/.claude/logs/dotenv-read-audit.jsonl` 記下時間、session 識別、工具、結果和目標。目標可能包含檔案路徑。若不能保留這些資料，請勿啟用。

**安裝**：先備份同名檔案與設定。把主程式放到 `~/.claude/hooks/dotenv-read-gate.py`。Python 只需能讀檔。對照[公開設定](/library/settings.json)，在自己的 `~/.claude/settings.json` 只加入這一條；已有相同註冊就不重複加。

- `PreToolUse`（matcher `Read|Bash`）：`/usr/bin/python3 -I ~/.claude/hooks/dotenv-read-gate.py`（`timeout: 5`）

**如何確認**：向程式傳入只含虛構檔名的 Read 事件。直接讀 `.env` 應收到 `deny`，讀 `notes.txt` 不應被這支 hook 攔下。兩者都可能退出 0。不要拿真實秘密檔試跑。

**停用與移除**：移除上面這一條註冊。確認其他設定沒有引用同一支程式後，再移走主程式。既有紀錄會留下。若要復原，還原備份並核對註冊只出現一次。
