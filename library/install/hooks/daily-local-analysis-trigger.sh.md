要檢查規則用量、摩擦與壞掉的路徑時，這支 hook 會把本機分析的啟動與整理步驟交給 agent。它按提問內容觸發，不看是不是當天第一句，也不會自行執行分析。

**這一版暫勿啟用**。先看[本機分析的缺件與離線測試](/library/install/workflows/local-analysis.js.md)。已在使用的人請保留可用的舊設定和配套。

**觸發**：提問含「每日本機分析」或「今日本機分析」時會注入指示。超過 300 字元或含指定系統通知標記時會略過。短句即使只是在討論這兩個詞，也可能觸發。直接輸入 [`/daily-local`](/library/commands/daily-local.md) 則由 command 讀取同一份規則。

**安裝**：把 `hooks/daily-local-analysis-trigger.sh` 複製到 `~/.claude/hooks/daily-local-analysis-trigger.sh`，保留執行權限。

**註冊**：在 `~/.claude/settings.json` 的 `hooks` 加入下列項目（與公開版 `settings.json` 相同）：
- `UserPromptSubmit`：`~/.claude/hooks/daily-local-analysis-trigger.sh`

**驗證**：從 repo 根目錄執行下列兩行，需要 Bash 和 `jq`。第一行不輸出內容。第二行應收到 `UserPromptSubmit` 的指示，提到對話回顧與其他分析。這只檢查 hook 文字，不會啟動 workflow。

```bash
printf '%s\n' '{"prompt":"早安"}' | bash hooks/daily-local-analysis-trigger.sh
printf '%s\n' '{"prompt":"今日本機分析"}' | bash hooks/daily-local-analysis-trigger.sh
```

如果第二行也沒有輸出，先用 `command -v jq` 確認找得到 `jq`。缺少它時，即使輸入符合條件，hook 也可能退出 0 卻沒有任何提示。

**只試提醒，不必註冊。** 若要跑[離線測試](/library/hooks/daily-local-analysis-trigger.test.sh)，另備 Python 3。保留兩支 shell 檔和[顧問提示範本](/library/references/advisor-checkpoint.md)在 repo 裡的相對位置，再從根目錄執行 `bash hooks/daily-local-analysis-trigger.test.sh`。本版結果是 `pass=114 fail=0`。測試會核對範本是否存在及開頭文字，不會呼叫顧問。若缺範本，請補回同一版的檔案，不要把測試中的 `~` 改成自己的家目錄。

**停用**：移除自己新增的註冊，保留其他 hook。
