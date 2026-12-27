# resolving-merge-conflicts

處理進行中的 git merge／rebase 衝突，依兩邊意圖安全整合並驗證

**解決的問題**：處理進行中的 git merge／rebase 衝突，依兩邊意圖安全整合並驗證

## 快速安裝（Claude Code 2.1.275+）

在 Claude Code 對話中執行一行指令即可獨立安裝這項 Skill（不需要複製整座 repo）：

```text
/plugin install resolving-merge-conflicts --marketplace GGGODLIN/gggodlin-cc-harness
```

或在終端機分兩步安裝（`--scope user` 套用於個人所有專案）：

```sh
claude plugin marketplace add GGGODLIN/gggodlin-cc-harness
claude plugin install resolving-merge-conflicts@claude-harness --scope user
```

## 使用方式與需求

- **呼叫入口**：安裝並重開 Claude Code 後，可依情境觸發或呼叫 `/resolving-merge-conflicts:resolving-merge-conflicts`。
- **必要條件**：支援 plugin 的 Claude Code、Git、Python 3.11 以上。先執行 `python3 -c 'import tomllib'`，若缺少模組，請改用含 tomllib 的 Python 3.11 以上版本，否則無法建立合併複查材料。
- **授權**：保留上游 MIT 授權條款（見本目錄 `LICENSE`）。

## 停用、重新啟用與移除

```sh
claude plugin disable resolving-merge-conflicts@claude-harness --scope user
claude plugin enable resolving-merge-conflicts@claude-harness --scope user
claude plugin uninstall resolving-merge-conflicts@claude-harness --scope user
```

移除此 plugin 只會停用本項 Skill，不影響你已安裝的其他 plugin 或既有設定。
