# repeat-verify-reminder

程式沒改就把同一個驗證指令再跑一次，不會產生新證據；這支 hook 在偵測到一字不差的重跑時提醒換驗證角度。

**解決的問題**：指令失敗或連續重跑同一驗證時提醒先查根因、換角度驗證，不原地盲重跑

## 快速安裝（Claude Code 2.1.275+）

在 Claude Code 對話中執行一行指令即可安裝（會自動註冊此市集並安裝本外掛）：

```text
/plugin install repeat-verify-reminder --marketplace GGGODLIN/gggodlin-cc-harness
```

或在終端機分兩步安裝（`--scope user` 套用於個人所有專案）：

```sh
claude plugin marketplace add GGGODLIN/gggodlin-cc-harness
claude plugin install repeat-verify-reminder@claude-harness --scope user
```

## 執行環境需求

- **必要條件**：支援 plugin 的 Claude Code、Bash、Python 3。
- 安裝完成後請重新啟動 Claude Code 讓 hook 生效。

## 如果以前手動裝過（舊版註冊對照）

以下為舊版 `~/.claude/settings.json` 內的註冊片段，**僅供比對移除，請勿貼回設定**：

```json
{
  "PostToolUseFailure": [
    {
      "matcher": "Bash",
      "hooks": [
        {
          "type": "command",
          "command": "~/.claude/hooks/repeat-verify-reminder.sh",
          "timeout": 10,
          "statusMessage": "repeat-verify 失敗重跑檢查..."
        }
      ]
    }
  ],
  "PostToolUse": [
    {
      "matcher": "Bash|Edit|Write|NotebookEdit|Agent",
      "hooks": [
        {
          "type": "command",
          "command": "~/.claude/hooks/repeat-verify-reminder.sh",
          "timeout": 10,
          "statusMessage": "repeat-verify 重跑檢查..."
        }
      ]
    }
  ]
}
```

若你先前曾用舊版整包方式手動註冊過這支 hook，先在 repo 根目錄跑唯讀升級檢查（不改你的檔案），把最後的路徑換成你的設定檔：

```sh
python3 -IB library/scripts/check-upgrade.py --plugin plugins/repeat-verify-reminder "$HOME/.claude/settings.json"
```

`conflicts` 列出與舊版相符的註冊；`shared` 與 `unknown` 請先保留。確認後先備份設定再移除精確衝突項目，避免手動設定與 plugin 同時觸發兩次。

## 本機契約測試

進到本外掛目錄即可直接驗證隨附測試：

```sh
bash hooks/repeat-verify-reminder.test.sh
```

## 停用、重新啟用與移除

```sh
claude plugin disable repeat-verify-reminder@claude-harness --scope user
claude plugin enable repeat-verify-reminder@claude-harness --scope user
claude plugin uninstall repeat-verify-reminder@claude-harness --scope user
```

停用或移除只會解除此 plugin 的 hook 註冊，不會刪除你的既有專案檔案或先前產生的本機紀錄。
