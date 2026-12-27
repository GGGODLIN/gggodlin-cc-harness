# agent-qa

交付前按需啟動獨立探索式 QA，從真實使用角度驗收前端、後端或背景任務

**解決的問題**：交付前按需啟動獨立探索式 QA，從真實使用角度驗收前端、後端或背景任務

## 快速安裝（Claude Code 2.1.275+）

在 Claude Code 對話中執行一行指令即可獨立安裝這項 Skill（不需要複製整座 repo）：

```text
/plugin install agent-qa --marketplace GGGODLIN/gggodlin-cc-harness
```

或在終端機分兩步安裝（`--scope user` 套用於個人所有專案）：

```sh
claude plugin marketplace add GGGODLIN/gggodlin-cc-harness
claude plugin install agent-qa@claude-harness --scope user
```

## 使用方式與需求

- **呼叫入口**：安裝並重開 Claude Code 後，可依情境觸發或呼叫 `/agent-qa:agent-qa`。
- **必要條件**：支援 plugin 的 Claude Code、自備獨立驗收 agent 及授權的測試環境。畫面驗收另需 Node.js 20 以上、Playwright 與 `routed-judge`，缺少時請先備妥再驗，該部分列為未驗。
- **授權**：MIT 授權（見本目錄 `LICENSE`）。

## 停用、重新啟用與移除

```sh
claude plugin disable agent-qa@claude-harness --scope user
claude plugin enable agent-qa@claude-harness --scope user
claude plugin uninstall agent-qa@claude-harness --scope user
```

移除此 plugin 只會停用本項 Skill，不影響你已安裝的其他 plugin 或既有設定。
