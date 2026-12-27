# tool-upgrade-guard

一次升級很多工具時，個別工具的釘版或配套步驟容易被漏掉；這支 gate 在升級指令命中登記過的工具時要求先處理注意事項。

**解決的問題**：執行系統或套件升級指令前檢查版本注意事項與固定 SHA 防誤升

## 快速安裝（Claude Code 2.1.275+）

在 Claude Code 對話中執行一行指令即可安裝（會自動註冊此市集並安裝本外掛）：

```text
/plugin install tool-upgrade-guard --marketplace GGGODLIN/gggodlin-cc-harness
```

或在終端機分兩步安裝（`--scope user` 套用於個人所有專案）：

```sh
claude plugin marketplace add GGGODLIN/gggodlin-cc-harness
claude plugin install tool-upgrade-guard@claude-harness --scope user
```

## 執行環境需求

- **必要條件**：支援 plugin 的 Claude Code、Python 3。啟用前依包內 examples/tool-upgrade-notes/tool-upgrade-notes.json 自備共用清單，存到 `~/.claude/references/tool-upgrade-notes.json` 或用 `TOOL_UPGRADE_NOTES` 指定位置。清單缺失或無效會拒絕已辨識的升級。範例不含你的工具，請合併到原清單並自備釘版來源。
- 安裝完成後請重新啟動 Claude Code 讓 hook 生效。
- 新開或恢復對話時，接線自檢會顯示本包的本機工具狀況。缺件請依提示補齊後重開；「待確認」請按上方條件核對。自檢不會執行待檢工具、連線或代改設定；找到工具不代表功能已實測。停用本包後重開即停止提示。

## 如果以前手動裝過（舊版註冊對照）

以下為舊版 `~/.claude/settings.json` 內的註冊片段，**僅供比對移除，請勿貼回設定**：

```json
{
  "PreToolUse": [
    {
      "matcher": "Bash",
      "hooks": [
        {
          "type": "command",
          "command": "python3 ~/.claude/hooks/tool-upgrade-guard.py",
          "timeout": 10,
          "statusMessage": "檢查工具升級注意事項與釘版 SHA..."
        }
      ]
    }
  ]
}
```

若你先前曾用舊版整包方式手動註冊過這支 hook，先在 repo 根目錄跑唯讀升級檢查（不改你的檔案），把最後的路徑換成你的設定檔：

```sh
python3 -IB library/scripts/check-upgrade.py --plugin plugins/tool-upgrade-guard "$HOME/.claude/settings.json"
```

`conflicts` 列出與舊版相符的註冊；`shared` 與 `unknown` 請先保留。確認後先備份設定再移除精確衝突項目，避免手動設定與 plugin 同時觸發兩次。

## 本機契約測試

進到本外掛目錄即可直接驗證隨附測試：

```sh
python3 hooks/tool-upgrade-guard-npm.test.py
bash hooks/tool-upgrade-guard.test.sh
```

## 停用、重新啟用與移除

```sh
claude plugin disable tool-upgrade-guard@claude-harness --scope user
claude plugin enable tool-upgrade-guard@claude-harness --scope user
claude plugin uninstall tool-upgrade-guard@claude-harness --scope user
```

停用或移除只會解除此 plugin 的 hook 註冊，不會刪除你的既有專案檔案或先前產生的本機紀錄。
