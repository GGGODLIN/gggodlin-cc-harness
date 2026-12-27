# skill-verify-once-gate

Self-Verify 稽查第一次沒過時，main 容易再派一次 auditor 或叫它改判，讓稽查失去意義；這支 gate 擋下同一回合對同一 skill 的第二次稽查。

**解決的問題**：強制每個 skill 的 Self-Verify 稽查每回合只派一次、禁反覆重派洗到過關

## 快速安裝（Claude Code 2.1.275+）

在 Claude Code 對話中執行一行指令即可安裝（會自動註冊此市集並安裝本外掛）：

```text
/plugin install skill-verify-once-gate --marketplace GGGODLIN/gggodlin-cc-harness
```

或在終端機分兩步安裝（`--scope user` 套用於個人所有專案）：

```sh
claude plugin marketplace add GGGODLIN/gggodlin-cc-harness
claude plugin install skill-verify-once-gate@claude-harness --scope user
```

## 執行環境需求

- **必要條件**：支援 plugin 的 Claude Code、Python 3。須另行設定 `skill-verify-auditor` 角色（可參考 `library/agents/skill-verify-auditor.md`），派工時在 `description` 放一個 `skill-verify:<skill>` 標記，將 `<skill>` 換成實際名稱。只裝此包不會啟動稽核，其他角色不受這項次數限制。
- 安裝完成後請重新啟動 Claude Code 讓 hook 生效。
- 新開或恢復對話時，接線自檢會顯示本包的本機工具狀況。缺件請依提示補齊後重開；「待確認」請按上方條件核對。自檢不會執行待檢工具、連線或代改設定；找到工具不代表功能已實測。停用本包後重開即停止提示。

## 如果以前手動裝過（舊版註冊對照）

以下為舊版 `~/.claude/settings.json` 內的註冊片段，**僅供比對移除，請勿貼回設定**：

```json
{
  "PostToolUse": [
    {
      "matcher": "Agent",
      "hooks": [
        {
          "type": "command",
          "command": "python3 ~/.claude/hooks/skill-verify-once-gate.py post-agent",
          "timeout": 660,
          "statusMessage": "登記 Self-Verify auditor 身分...",
          "async": true,
          "asyncRewake": true
        }
      ]
    }
  ],
  "PreToolUse": [
    {
      "matcher": "Agent",
      "hooks": [
        {
          "type": "command",
          "command": "python3 ~/.claude/hooks/skill-verify-once-gate.py pre-agent || exit 2",
          "timeout": 10,
          "statusMessage": "檢查 Self-Verify 稽查額度..."
        }
      ]
    },
    {
      "matcher": "SendMessage",
      "hooks": [
        {
          "type": "command",
          "command": "python3 ~/.claude/hooks/skill-verify-once-gate.py pre-sendmessage || exit 2",
          "timeout": 10,
          "statusMessage": "檢查是否續問 Self-Verify auditor..."
        }
      ]
    }
  ]
}
```

若你先前曾用舊版整包方式手動註冊過這支 hook，先在 repo 根目錄跑唯讀升級檢查（不改你的檔案），把最後的路徑換成你的設定檔：

```sh
python3 -IB library/scripts/check-upgrade.py --plugin plugins/skill-verify-once-gate "$HOME/.claude/settings.json"
```

`conflicts` 列出與舊版相符的註冊；`shared` 與 `unknown` 請先保留。確認後先備份設定再移除精確衝突項目，避免手動設定與 plugin 同時觸發兩次。

## 本機契約測試

進到本外掛目錄即可直接驗證隨附測試：

```sh
python3 hooks/skill-verify-once-gate.test.py
```

## 停用、重新啟用與移除

```sh
claude plugin disable skill-verify-once-gate@claude-harness --scope user
claude plugin enable skill-verify-once-gate@claude-harness --scope user
claude plugin uninstall skill-verify-once-gate@claude-harness --scope user
```

停用或移除只會解除此 plugin 的 hook 註冊，不會刪除你的既有專案檔案或先前產生的本機紀錄。
