# to-spec

把已收斂的討論整理成具備驗收條件與測試決策的正式規格書

**解決的問題**：把已收斂的討論整理成具備驗收條件與測試決策的正式規格書

## 快速安裝（Claude Code 2.1.275+）

在 Claude Code 對話中執行一行指令即可獨立安裝這項 Skill（不需要複製整座 repo）：

```text
/plugin install to-spec --marketplace GGGODLIN/gggodlin-cc-harness
```

或在終端機分兩步安裝（`--scope user` 套用於個人所有專案）：

```sh
claude plugin marketplace add GGGODLIN/gggodlin-cc-harness
claude plugin install to-spec@claude-harness --scope user
```

## 使用方式與需求

- **呼叫入口**：安裝並重開 Claude Code 後，可依情境觸發或呼叫 `/to-spec:to-spec`。
- **必要條件**：支援 plugin 的 Claude Code、唯讀查核是選配，未安裝時無法直接呼叫；可另裝 `sharpen@claude-harness` 並重開 Claude Code，或拒絕查核繼續整理規格。需可用的 `routed-judge` 做規格矛盾快篩，若環境未配置請先設定該角色，否則標明快篩未完成。OpenSpec 專案須備妥 openspec 指令。
- **授權**：保留上游 MIT 授權條款（見本目錄 `LICENSE`）。
- **測試指引**：`skills/to-spec/references/tests.md` 改寫自 Matt Pocock 的 [TDD 指引（上游對照版 6634aff）](https://github.com/mattpocock/skills/blob/6634aff3416b6cd9cc6ac825ab68349096ff35eb/skills/engineering/tdd/tests.md)。隨附版本已修改，MIT 授權與著作權聲明見本目錄 `LICENSE`。

## 停用、重新啟用與移除

```sh
claude plugin disable to-spec@claude-harness --scope user
claude plugin enable to-spec@claude-harness --scope user
claude plugin uninstall to-spec@claude-harness --scope user
```

移除此 plugin 只會停用本項 Skill，不影響你已安裝的其他 plugin 或既有設定。
