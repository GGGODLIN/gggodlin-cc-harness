在 `Bash` 執行 git commit 或修改受控設定檔（agents／skills／hooks／workflows）時強制驗證契約與結構完整性，防繞過或寫壞受控檔。

**不能單裝這支腳本。** 先在隔離環境核對 Bash、Git、Node.js、Python 3、`jq`、Go 和以下相依。不要先掛到日常的 Bash：指令解析失敗時，即使操作與契約無關也可能被拒絕。

- 保留 `hooks/`、`scripts/` 的相對位置。[驗證程式](/library/scripts/agent-contract-validator.mjs)與[指令解析程式](/library/scripts/agent-contract-command/)都要在。後者需要 `main.go`、`go.mod`、`go.sum`，執行時不連網抓依賴，先依 [go.mod](/library/scripts/agent-contract-command/go.mod) 備妥對應版本與模組。
- 更新受保護的檔案另有[核准工具](/library/hooks/agent-contract-gate-permit.sh)。這支 hook 核對結構契約，不會補齊[編輯後執行測試](/library/install/hooks/contract-test-receipt-gate.sh.md)缺少的工具。

**原註冊供對照**（見 [settings.json](/library/settings.json)，先核對相依）：
- `PreToolUse`（matcher `Bash`）：`~/.claude/hooks/agent-contract-validator-gate.sh`（`timeout: 15`）

**測試**　請在有 Git 歷史的隔離副本執行 `bash hooks/agent-contract-validator-gate.test.sh`。自身更新的兩項測試會從 `HEAD` 讀回原來的 hook。只有解壓縮的檔案時，這兩項會因為找不到原版而失敗。
