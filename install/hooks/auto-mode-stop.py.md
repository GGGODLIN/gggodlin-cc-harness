在自動模式啟用時於 Stop 階段提醒主 session 對每個停點呼叫 `scripts/auto-mode/decision.py decide`，確認 `require-human` 才留給使用者決定。

**安裝**：把 `hooks/auto-mode-stop.py` 複製到 `~/.claude/hooks/auto-mode-stop.py`，並一併複製 `scripts/auto-mode/` 下的模組到 `~/.claude/scripts/auto-mode/`。

在 `~/.claude/settings.json` 註冊：
- `Stop`：`python3 -IB ~/.claude/hooks/auto-mode-stop.py`

**測試**：`hooks/auto-mode-stop.test.py`、`scripts/auto-mode/test_*.py`。
