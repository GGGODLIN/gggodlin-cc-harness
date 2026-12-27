# deep-check

對全 repo 做深度設計健檢、單模組隱含狀態機掃描與重複結構清查

**解決的問題**：對全 repo 做深度設計健檢、單模組隱含狀態機掃描與重複結構清查

## 快速安裝（Claude Code 2.1.275+）

在 Claude Code 對話中執行一行指令即可獨立安裝這項 Skill（不需要複製整座 repo）：

```text
/plugin install deep-check --marketplace GGGODLIN/gggodlin-cc-harness
```

或在終端機分兩步安裝（`--scope user` 套用於個人所有專案）：

```sh
claude plugin marketplace add GGGODLIN/gggodlin-cc-harness
claude plugin install deep-check@claude-harness --scope user
```

## 使用方式與需求

- **呼叫入口**：安裝並重開 Claude Code 後，可依情境觸發或呼叫 `/deep-check:deep-check`。
- **必要條件**：支援 plugin 的 Claude Code、交付前的稽核需 `skill-verify-auditor`。若尚未配置，請參照本市集 library/agents/skill-verify-auditor.md 和所列 review-method 設定唯讀角色，缺少時稽核未完成。突變測試另需專案適用的工具。
- **授權**：MIT 授權（見本目錄 `LICENSE`）。

## 停用、重新啟用與移除

```sh
claude plugin disable deep-check@claude-harness --scope user
claude plugin enable deep-check@claude-harness --scope user
claude plugin uninstall deep-check@claude-harness --scope user
```

移除此 plugin 只會停用本項 Skill，不影響你已安裝的其他 plugin 或既有設定。
