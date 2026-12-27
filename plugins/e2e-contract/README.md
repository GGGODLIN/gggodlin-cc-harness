# e2e-contract

以行為契約形式管理與重跑既有 E2E 測試回歸，不綁死單一框架

**解決的問題**：以行為契約形式管理與重跑既有 E2E 測試回歸，不綁死單一框架

## 快速安裝（Claude Code 2.1.275+）

在 Claude Code 對話中執行一行指令即可獨立安裝這項 Skill（不需要複製整座 repo）：

```text
/plugin install e2e-contract --marketplace GGGODLIN/gggodlin-cc-harness
```

或在終端機分兩步安裝（`--scope user` 套用於個人所有專案）：

```sh
claude plugin marketplace add GGGODLIN/gggodlin-cc-harness
claude plugin install e2e-contract@claude-harness --scope user
```

## 使用方式與需求

- **呼叫入口**：安裝並重開 Claude Code 後，可依情境觸發或呼叫 `/e2e-contract:e2e-contract`。
- **必要條件**：支援 plugin 的 Claude Code、契約回歸需可測的應用程式。Playwright 路線需專案測試環境。TesterArmy 未接線時不可用，須自備服務與相容的 `e2e-tester-army` skill，不自動改選。依讀者的環境政策與資源限制選擇執行位置，實跑前確認測試目標、資料去向和操作授權。若有缺口，先說明補法並暫停，未經授權不外送資料。
- **授權**：MIT 授權（見本目錄 `LICENSE`）。

## 停用、重新啟用與移除

```sh
claude plugin disable e2e-contract@claude-harness --scope user
claude plugin enable e2e-contract@claude-harness --scope user
claude plugin uninstall e2e-contract@claude-harness --scope user
```

移除此 plugin 只會停用本項 Skill，不影響你已安裝的其他 plugin 或既有設定。
