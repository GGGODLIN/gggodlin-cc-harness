# debugging

遇 bug 或測試失敗時依四階段收斂根因、去框架假設驗證與補寫會紅測試

**解決的問題**：遇 bug 或測試失敗時依四階段收斂根因、去框架假設驗證與補寫會紅測試

## 快速安裝（Claude Code 2.1.275+）

在 Claude Code 對話中執行一行指令即可獨立安裝這項 Skill（不需要複製整座 repo）：

```text
/plugin install debugging --marketplace GGGODLIN/gggodlin-cc-harness
```

或在終端機分兩步安裝（`--scope user` 套用於個人所有專案）：

```sh
claude plugin marketplace add GGGODLIN/gggodlin-cc-harness
claude plugin install debugging@claude-harness --scope user
```

## 使用方式與需求

- **呼叫入口**：安裝並重開 Claude Code 後，可依情境觸發或呼叫 `/debugging:debugging`。
- **必要條件**：支援 plugin 的 Claude Code、無額外依賴。
- **授權**：保留上游 MIT 授權條款（見本目錄 `LICENSE`）。

## 停用、重新啟用與移除

```sh
claude plugin disable debugging@claude-harness --scope user
claude plugin enable debugging@claude-harness --scope user
claude plugin uninstall debugging@claude-harness --scope user
```

移除此 plugin 只會停用本項 Skill，不影響你已安裝的其他 plugin 或既有設定。
