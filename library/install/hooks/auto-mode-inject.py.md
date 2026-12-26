在每次使用者送出提示前檢查自動模式是否啟用；啟用時將 `scripts/auto-mode/` 的決策紀錄 CLI 與停手條件注入當輪上下文。

**安裝**：把 `hooks/auto-mode-inject.py` 複製到 `~/.claude/hooks/auto-mode-inject.py`，並一併複製 `scripts/auto-mode/` 下的模組到 `~/.claude/scripts/auto-mode/`。

**註冊**：比對[公開設定](/library/settings.json)的 `UserPromptSubmit`，只登記一次 `python3 -IB ~/.claude/hooks/auto-mode-inject.py`，逾時 3 秒。這支 hook 只讀開關，讀者需自備控制開關的入口。停用時只移除這一條，保留其他 hook。

**顧問接線**：舊網頁顧問與備援帳號已退役。需要 GPT 顧問時，讀者自行接上 [Codex 顧問席](/library/commands/advisor.md#codex-顧問席)。提示不會啟動顧問，沒接好也不會改走網頁。

**從舊版升級**：同時更新提示和[決策程式](/library/scripts/auto-mode/decision.py)。呼叫 `decide` 時移除 `preflight`，改讀 `decision`，不再讀 `context_mode`。帶舊預檢欄位會回 `require-human` 並以狀態碼 2 結束。不要把舊網頁動作改名當作一般自動決策。

**離線測試**：[規則提示](/library/hooks/auto-mode-inject.test.py)、[決策判斷](/library/scripts/auto-mode/test_decision.py)及 `scripts/auto-mode/` 下其他 `test_*.py`。
