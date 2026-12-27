# review-implement

實作收尾前審查範圍漂移與過度工程（Scope／YAGNI）

**解決的問題**：實作收尾前審查範圍漂移與過度工程（Scope／YAGNI）

## 快速安裝（Claude Code 2.1.275+）

在 Claude Code 對話中執行一行指令即可獨立安裝這項 Skill（不需要複製整座 repo）：

```text
/plugin install review-implement --marketplace GGGODLIN/gggodlin-cc-harness
```

或在終端機分兩步安裝（`--scope user` 套用於個人所有專案）：

```sh
claude plugin marketplace add GGGODLIN/gggodlin-cc-harness
claude plugin install review-implement@claude-harness --scope user
```

## 使用方式與需求

- **呼叫入口**：安裝並重開 Claude Code 後，可依情境觸發或呼叫 `/review-implement:review-implement`。
- **必要條件**：支援 plugin 的 Claude Code、Git、可用的 `routed-judge` 與審查模型額度。若未配置，請先依本市集 library/agents/routed-judge.md 設定角色，否則審查不能成立。回報前核對 Git 狀態，未查的前提列為未驗證，不能只憑有提交就判定工作樹乾淨。
- **授權**：MIT 授權（見本目錄 `LICENSE`）。

## 停用、重新啟用與移除

```sh
claude plugin disable review-implement@claude-harness --scope user
claude plugin enable review-implement@claude-harness --scope user
claude plugin uninstall review-implement@claude-harness --scope user
```

移除此 plugin 只會停用本項 Skill，不影響你已安裝的其他 plugin 或既有設定。
