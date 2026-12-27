# wayfinder

把超大且跨多輪的迷霧需求畫成可逐一解決的決策地圖

**解決的問題**：把超大且跨多輪的迷霧需求畫成可逐一解決的決策地圖

## 快速安裝（Claude Code 2.1.275+）

在 Claude Code 對話中執行一行指令即可獨立安裝這項 Skill（不需要複製整座 repo）：

```text
/plugin install wayfinder --marketplace GGGODLIN/gggodlin-cc-harness
```

或在終端機分兩步安裝（`--scope user` 套用於個人所有專案）：

```sh
claude plugin marketplace add GGGODLIN/gggodlin-cc-harness
claude plugin install wayfinder@claude-harness --scope user
```

## 使用方式與需求

- **呼叫入口**：安裝並重開 Claude Code 後，可依情境觸發或呼叫 `/wayfinder:wayfinder`。
- **必要條件**：支援 plugin 的 Claude Code、Bash。交付前的稽核需 `skill-verify-auditor`。若尚未配置，請參照本市集 library/agents/skill-verify-auditor.md 和所列 review-method 設定唯讀角色，缺少時稽核未完成。
- **授權**：保留上游 MIT 授權條款（見本目錄 `LICENSE`）。

## 停用、重新啟用與移除

```sh
claude plugin disable wayfinder@claude-harness --scope user
claude plugin enable wayfinder@claude-harness --scope user
claude plugin uninstall wayfinder@claude-harness --scope user
```

移除此 plugin 只會停用本項 Skill，不影響你已安裝的其他 plugin 或既有設定。
