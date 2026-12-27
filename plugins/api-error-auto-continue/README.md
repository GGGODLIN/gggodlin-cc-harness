# api-error-auto-continue

互動 session 因可重試的 API 錯誤中斷時，要人回來手動打「繼續」；這支 hook 透過終端後端在原 pane 代打接續句。

**解決的問題**：遇暫時性 API 錯誤中斷回合時自動觸發有限次數的安全續接

## 快速安裝（Claude Code 2.1.275+）

在 Claude Code 對話中執行一行指令即可安裝（會自動註冊此市集並安裝本外掛）：

```text
/plugin install api-error-auto-continue --marketplace GGGODLIN/gggodlin-cc-harness
```

或在終端機分兩步安裝（`--scope user` 套用於個人所有專案）：

```sh
claude plugin marketplace add GGGODLIN/gggodlin-cc-harness
claude plugin install api-error-auto-continue@claude-harness --scope user
```

## 執行環境需求

- **必要條件**：支援 plugin 的 Claude Code、Python 3。只支援互動 session；須從 Herdr 終端啟動，並備妥新版 `hc` 或舊版 `herdr`。新版另需兩項接線：① `hc get "$HC_TERMINAL_ID"` 的 `status.app` 須為 `claude-code`；若無狀態，先取消 `CLAUDE_CODE_DISABLE_TERMINAL_TITLE=1` 並重啟。② 自備終端與 session 的對照。在 `HERDR_APP_DATA_DIR`（預設 `~/.config/herdr-app/data`）下，讓 Claude Code 的 `statusLine` 將當前 `session_id` 以同名 JSON 欄位更新到 `cc-status/<終端識別>.json`，或沿用 `cc-controls/<終端識別>.json` 的 `sessionId`。終端識別取 `HC_TERMINAL_ID`，將 `/` 換成 `_`，不要寫死 session。一般終端、無頭呼叫、缺接線或身分衝突時不會自動續接，請自行確認中斷位置後決定是否繼續。
- 安裝完成後請重新啟動 Claude Code 讓 hook 生效。
- 新開或恢復對話時，接線自檢會顯示本包的本機工具狀況。缺件請依提示補齊後重開；「待確認」請按上方條件核對。自檢不會執行待檢工具、連線或代改設定；找到工具不代表功能已實測。停用本包後重開即停止提示。

## 如果以前手動裝過（舊版註冊對照）

以下為舊版 `~/.claude/settings.json` 內的註冊片段，**僅供比對移除，請勿貼回設定**：

```json
{
  "Stop": [
    {
      "hooks": [
        {
          "type": "command",
          "command": "python3 ~/.claude/hooks/api-error-auto-continue.py stop",
          "timeout": 5
        }
      ]
    }
  ],
  "StopFailure": [
    {
      "hooks": [
        {
          "type": "command",
          "command": "python3 ~/.claude/hooks/api-error-auto-continue.py",
          "timeout": 10
        }
      ]
    }
  ]
}
```

若你先前曾用舊版整包方式手動註冊過這支 hook，先在 repo 根目錄跑唯讀升級檢查（不改你的檔案），把最後的路徑換成你的設定檔：

```sh
python3 -IB library/scripts/check-upgrade.py --plugin plugins/api-error-auto-continue "$HOME/.claude/settings.json"
```

`conflicts` 列出與舊版相符的註冊；`shared` 與 `unknown` 請先保留。確認後先備份設定再移除精確衝突項目，避免手動設定與 plugin 同時觸發兩次。

## 本機契約測試

進到本外掛目錄即可直接驗證隨附測試：

```sh
python3 hooks/api-error-auto-continue.test.py
```

## 停用、重新啟用與移除

```sh
claude plugin disable api-error-auto-continue@claude-harness --scope user
claude plugin enable api-error-auto-continue@claude-harness --scope user
claude plugin uninstall api-error-auto-continue@claude-harness --scope user
```

停用或移除只會解除此 plugin 的 hook 註冊，不會刪除你的既有專案檔案或先前產生的本機紀錄。
