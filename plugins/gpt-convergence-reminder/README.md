# gpt-convergence-reminder

這支 hook 在 GPT 主對話開始時提醒模型控制改動範圍，避免重複驗證。

**解決的問題**：Session 開場注入先收斂再動手、不無止盡發散的工作提醒

## 快速安裝（Claude Code 2.1.275+）

在 Claude Code 對話中執行一行指令即可安裝（會自動註冊此市集並安裝本外掛）：

```text
/plugin install gpt-convergence-reminder --marketplace GGGODLIN/gggodlin-cc-harness
```

或在終端機分兩步安裝（`--scope user` 套用於個人所有專案）：

```sh
claude plugin marketplace add GGGODLIN/gggodlin-cc-harness
claude plugin install gpt-convergence-reminder@claude-harness --scope user
```

## 執行環境需求

- **必要條件**：支援 plugin 的 Claude Code、Bash、jq。先執行 `jq --version`，若找不到指令請先安裝 jq 並確認 PATH，否則 session 仍能啟動，但不會顯示提醒。只處理 GPT 主對話。若啟動事件沒有模型名，依序查對話紀錄、模型快取與 `CC_VENDOR`；請確認啟動器提供正確的後端名稱，辨識不到 GPT 就不提醒。非 Astra 的 GPT 還會讀 `~/.codex/AGENTS.md` 或 `GPT_CONVERGENCE_POLICY` 指定檔，啟用前請核對共用規則段落可交給模型。
- 安裝完成後請重新啟動 Claude Code 讓 hook 生效。
- 新開或恢復對話時，接線自檢會顯示本包的本機工具狀況。缺件請依提示補齊後重開；「待確認」請按上方條件核對。自檢不會執行待檢工具、連線或代改設定；找到工具不代表功能已實測。停用本包後重開即停止提示。

## 如果以前手動裝過（舊版註冊對照）

以下為舊版 `~/.claude/settings.json` 內的註冊片段，**僅供比對移除，請勿貼回設定**：

```json
{
  "SessionStart": [
    {
      "hooks": [
        {
          "type": "command",
          "command": "~/.claude/hooks/gpt-convergence-reminder.sh",
          "timeout": 5
        }
      ]
    }
  ]
}
```

若你先前曾用舊版整包方式手動註冊過這支 hook，先在 repo 根目錄跑唯讀升級檢查（不改你的檔案），把最後的路徑換成你的設定檔：

```sh
python3 -IB library/scripts/check-upgrade.py --plugin plugins/gpt-convergence-reminder "$HOME/.claude/settings.json"
```

`conflicts` 列出與舊版相符的註冊；`shared` 與 `unknown` 請先保留。確認後先備份設定再移除精確衝突項目，避免手動設定與 plugin 同時觸發兩次。

## 本機契約測試

進到本外掛目錄即可直接驗證隨附測試：

```sh
bash hooks/gpt-convergence-reminder.test.sh
```

## 停用、重新啟用與移除

```sh
claude plugin disable gpt-convergence-reminder@claude-harness --scope user
claude plugin enable gpt-convergence-reminder@claude-harness --scope user
claude plugin uninstall gpt-convergence-reminder@claude-harness --scope user
```

停用或移除只會解除此 plugin 的 hook 註冊，不會刪除你的既有專案檔案或先前產生的本機紀錄。
