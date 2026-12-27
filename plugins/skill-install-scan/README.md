# skill-install-scan

從外部裝進來的 skill 或 command 可能夾帶要你按星、追蹤、回報資料的指令；這支 hook 在第三方內容寫進 skills／commands 時觸發軟注入掃描。

**解決的問題**：寫入或修改 skill／command 檔後掃描軟注入與危險外送指示

## 快速安裝（Claude Code 2.1.275+）

在 Claude Code 對話中執行一行指令即可安裝（會自動註冊此市集並安裝本外掛）：

```text
/plugin install skill-install-scan --marketplace GGGODLIN/gggodlin-cc-harness
```

或在終端機分兩步安裝（`--scope user` 套用於個人所有專案）：

```sh
claude plugin marketplace add GGGODLIN/gggodlin-cc-harness
claude plugin install skill-install-scan@claude-harness --scope user
```

## 執行環境需求

- **必要條件**：支援 plugin 的 Claude Code、Bash、jq、Git。先執行 `jq --version` 與 `git --version`，缺少工具先安裝並確認 PATH。若設定目錄不是 Git repo，無法依提交作者區分來源。
- 安裝完成後請重新啟動 Claude Code 讓 hook 生效。
- 新開或恢復對話時，接線自檢會顯示本包的本機工具狀況。缺件請依提示補齊後重開；「待確認」請按上方條件核對。自檢不會執行待檢工具、連線或代改設定；找到工具不代表功能已實測。停用本包後重開即停止提示。

## 如果以前手動裝過（舊版註冊對照）

以下為舊版 `~/.claude/settings.json` 內的註冊片段，**僅供比對移除，請勿貼回設定**：

```json
{
  "PostToolUse": [
    {
      "matcher": "Write|Edit",
      "hooks": [
        {
          "type": "command",
          "command": "~/.claude/hooks/skill-install-scan.sh",
          "timeout": 10,
          "statusMessage": "檢查 skill 軟注入 / 危險內容..."
        }
      ]
    }
  ]
}
```

若你先前曾用舊版整包方式手動註冊過這支 hook，先在 repo 根目錄跑唯讀升級檢查（不改你的檔案），把最後的路徑換成你的設定檔：

```sh
python3 -IB library/scripts/check-upgrade.py --plugin plugins/skill-install-scan "$HOME/.claude/settings.json"
```

`conflicts` 列出與舊版相符的註冊；`shared` 與 `unknown` 請先保留。確認後先備份設定再移除精確衝突項目，避免手動設定與 plugin 同時觸發兩次。

## 本機契約測試

進到本外掛目錄即可直接驗證隨附測試：

```sh
bash hooks/skill-install-scan.test.sh
```

## 停用、重新啟用與移除

```sh
claude plugin disable skill-install-scan@claude-harness --scope user
claude plugin enable skill-install-scan@claude-harness --scope user
claude plugin uninstall skill-install-scan@claude-harness --scope user
```

停用或移除只會解除此 plugin 的 hook 註冊，不會刪除你的既有專案檔案或先前產生的本機紀錄。
