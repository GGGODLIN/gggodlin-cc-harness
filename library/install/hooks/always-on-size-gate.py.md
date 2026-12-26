修改常駐規則檔時，若檔案變大且超過單檔或合計上限，就提示先精簡內容或移出細節。等長或縮短不受上限阻擋。

預設按 UTF-8 位元組計算，不數行數。`~/.claude/CLAUDE.md` 上限 14000，`~/.claude/rules/common/` 及 `~/.claude/rules/external/` 直屬的 `.md` 檔每份 9728，合計 46080。一般專案檔與終端機直接寫入不在範圍內。計數失敗也可能攔下寫入。

**手動安裝**：若已啟用同名 plugin，不要再註冊。先執行 `python3 --version`；找不到 Python 3 時檢查無法啟動。備份舊檔與設定，再把[程式](/library/hooks/always-on-size-gate.py)和[測試](/library/hooks/always-on-size-gate.test.py)放在 `~/.claude/hooks/`，保留執行權限。執行 `python3 ~/.claude/hooks/always-on-size-gate.test.py`，應看到 26 項測試及 OK。

**註冊**：在 `~/.claude/settings.json` 的 `hooks.PreToolUse` 只加入這一項，保留同組其他 hook：

```json
{
  "matcher": "Edit|Write|MultiEdit",
  "hooks": [{
    "type": "command",
    "command": "python3 ~/.claude/hooks/always-on-size-gate.py",
    "timeout": 5,
    "statusMessage": "檢查常駐規則淨增體積上限..."
  }]
}
```

**紀錄與移除**：預設在本機 `~/.claude/logs/always-on-size-gate.jsonl` 記錄路徑、session 識別、大小與原因。單次例外的理由也可能留下，不要填入私人資料。移除時只撤掉這條註冊，重開 Claude Code，再移除這次複製的兩個檔案或還原備份。稽核紀錄不會自動刪除。
