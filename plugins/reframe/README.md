# reframe

說得出感覺、講不出行話時，補齊專業術語並把需求重寫成 agent 聽得準的說法

**解決的問題**：說得出感覺、講不出行話時，補齊專業術語並把需求重寫成 agent 聽得準的說法

## 快速安裝（Claude Code 2.1.275+）

在 Claude Code 對話中執行一行指令即可獨立安裝這項 Skill（不需要複製整座 repo）：

```text
/plugin install reframe --marketplace GGGODLIN/gggodlin-cc-harness
```

或在終端機分兩步安裝（`--scope user` 套用於個人所有專案）：

```sh
claude plugin marketplace add GGGODLIN/gggodlin-cc-harness
claude plugin install reframe@claude-harness --scope user
```

## 使用方式與需求

- **呼叫入口**：安裝並重開 Claude Code 後，只能由你手動輸入 `/reframe:reframe`。
- **必要條件**：支援 plugin 的 Claude Code、可上網查證的工具。
- **授權**：保留上游 MIT 授權條款（見本目錄 `LICENSE`）。

## 停用、重新啟用與移除

```sh
claude plugin disable reframe@claude-harness --scope user
claude plugin enable reframe@claude-harness --scope user
claude plugin uninstall reframe@claude-harness --scope user
```

移除此 plugin 只會停用本項 Skill，不影響你已安裝的其他 plugin 或既有設定。
