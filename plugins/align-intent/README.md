# align-intent

動手前先回讀原話並把推測與確認分開，避免誤解需求就開工

**解決的問題**：動手前先回讀原話並把推測與確認分開，避免誤解需求就開工

## 快速安裝（Claude Code 2.1.275+）

在 Claude Code 對話中執行一行指令即可獨立安裝這項 Skill（不需要複製整座 repo）：

```text
/plugin install align-intent --marketplace GGGODLIN/gggodlin-cc-harness
```

或在終端機分兩步安裝（`--scope user` 套用於個人所有專案）：

```sh
claude plugin marketplace add GGGODLIN/gggodlin-cc-harness
claude plugin install align-intent@claude-harness --scope user
```

## 使用方式與需求

- **呼叫入口**：安裝並重開 Claude Code 後，可依情境觸發或呼叫 `/align-intent:align-intent`。
- **必要條件**：支援 plugin 的 Claude Code、無額外依賴。
- **授權**：MIT 授權（見本目錄 `LICENSE`）。

## 停用、重新啟用與移除

```sh
claude plugin disable align-intent@claude-harness --scope user
claude plugin enable align-intent@claude-harness --scope user
claude plugin uninstall align-intent@claude-harness --scope user
```

移除此 plugin 只會停用本項 Skill，不影響你已安裝的其他 plugin 或既有設定。
