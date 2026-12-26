當 Opus 5.5 的主對話收到背景任務通知時，提醒模型用繁體中文回覆。

**安裝**：需要能匯入 `fcntl` 的 Python 3。將 [opus-chinese-nudge.py](/library/hooks/opus-chinese-nudge.py) 和 [opus-chinese-stop.py](/library/hooks/opus-chinese-stop.py) 一起複製到 `~/.claude/hooks/`。前者會匯入後者來判斷模型，不必另掛 `Stop`。只裝前者時，程式會正常退出，但不會提醒。

它會讀取當次輸入、對話紀錄中的模型欄位及本機模型快取。模型不明或紀錄與快取衝突時不提醒。一般提問若引用通知標記，也可能收到提醒。設定 `OPUS_CHINESE_NUDGE_OFF=1` 可暫停，取消設定即可恢復。移除時只撤下這一條註冊，保留其他功能共用的檔案。

**註冊**：在 `~/.claude/settings.json` 的 `hooks` 加入下列項目（與公開版 `settings.json` 相同）：
- `UserPromptSubmit`：`python3 ~/.claude/hooks/opus-chinese-nudge.py`，逾時 3 秒。

**先離線測試，不必改自己的設定。** 從同一版的 repo 根目錄執行 `python3 -IB hooks/opus-chinese-nudge.test.py`。保留兩支程式、[測試](/library/hooks/opus-chinese-nudge.test.py)和根目錄的 [settings.json](/library/settings.json)；測試會讀這份設定核對註冊，不會替你啟用。macOS 上用 Python 3.9.6 和 3.14.8 各跑過 13 項，結尾是 `OK`。

若一般提問安靜、模擬通知也沒有提醒，先查同目錄的 `opus-chinese-stop.py`。少了它，兩套 Python 都有 4 項失敗、1 項錯誤，但單獨呼叫提醒仍可能退出 0。測試只確認注入內容，不代表模型一定用繁中回覆。
