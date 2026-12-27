# auto-choice

實作完成或合併前，列出 AI 在規格留白處替你拍板的全部自決帳本

**解決的問題**：實作完成或合併前，列出 AI 在規格留白處替你拍板的全部自決帳本

## 快速安裝（Claude Code 2.1.275+）

在 Claude Code 對話中執行一行指令即可獨立安裝這項 Skill（不需要複製整座 repo）：

```text
/plugin install auto-choice --marketplace GGGODLIN/gggodlin-cc-harness
```

或在終端機分兩步安裝（`--scope user` 套用於個人所有專案）：

```sh
claude plugin marketplace add GGGODLIN/gggodlin-cc-harness
claude plugin install auto-choice@claude-harness --scope user
```

## 使用方式與需求

- **呼叫入口**：安裝並重開 Claude Code 後，可依情境觸發或呼叫 `/auto-choice:auto-choice`。
- **必要條件**：支援 plugin 的 Claude Code、獨立判定須依包內第 2 節自備指定的模型接線；未接時依該節揭露限制，不能視為獨立同意。交付前的稽核需 `skill-verify-auditor`。若尚未配置，請參照本市集 library/agents/skill-verify-auditor.md 和所列 review-method 設定唯讀角色，缺少時稽核未完成。
- **授權**：保留上游 MIT 授權條款（見本目錄 `LICENSE`）。

## 停用、重新啟用與移除

```sh
claude plugin disable auto-choice@claude-harness --scope user
claude plugin enable auto-choice@claude-harness --scope user
claude plugin uninstall auto-choice@claude-harness --scope user
```

移除此 plugin 只會停用本項 Skill，不影響你已安裝的其他 plugin 或既有設定。
