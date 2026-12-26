這支 hook 在你提問時提醒哪些試用已到期、哪些摩擦紀錄已達門檻。它只提示你執行 `/trial-review`，不會自行結案。

## 先確認工作目錄

[原註冊](/library/folder-level/.claude/settings.json)和[提醒程式](/library/folder-level/.claude/hooks/trial-review.sh)都指定 `~/Desktop/projects`。程式比對提問裡的 `cwd`，只在這個根目錄生效，子目錄不算。一般模式每個 session 第一次符合時檢查，之後看暫存標記。只把 `.claude` 放到另一個目錄不會改變這些路徑。

## 只試到期提醒

從這份 repo 的根目錄執行。需要 Bash、jq、Python 3 和系統日期工具。以下在暫存目錄放一份[虛構帳本](/library/examples/trials/active.md)和[明細](/library/examples/trials/active/demo-linter-2026-01-05.md)，不必註冊 hook。不要覆蓋原有帳本或設定。

```bash
(
  set -eu
  demo=$(mktemp -d "${TMPDIR:-$HOME}/trial-review.XXXXXXXX")
  printf '試跑目錄：%s\n' "$demo"
  mkdir -p "$demo/Desktop/projects/.claude"
  cp -R examples/trials "$demo/Desktop/projects/.claude/trials"
  jq -n --arg cwd "$demo/Desktop/projects" '{session_id:"demo",cwd:$cwd}' > "$demo/input.json"
  env -i PATH="$PATH" HOME="$demo" TRIAL_REVIEW_QUERY_ONLY=1 \
    bash folder-level/.claude/hooks/trial-review.sh < "$demo/input.json" > "$demo/result.json"
  jq -er '.systemMessage | select(contains("demo-linter") and (contains("detail-missing") | not))' "$demo/result.json"
)
```

從 2026-01-12 起，最後一行應印出 `demo-linter` 的到期訊息。只看到試跑目錄不算成功。若找不到 `jq`，先確認它在命令搜尋路徑上；缺少它時單跑 hook 可能安靜退出。若已有 `result.json`，請看其中的 `systemMessage`：`detail-missing` 表示索引欄位不齊或缺明細，`detail-mismatch` 表示名稱、指針或檔名不合。帳本末尾的 `demo-formatter` 是缺明細的反例，不是第二筆有效試用。試跑結束可刪除印出的試跑目錄。

正式接線前，核對 `UserPromptSubmit` 的這一條命令、程式內預期目錄與帳本位置，並檢查既有設定是否已註冊。停用時只移除這條命令，保留其他 hook 和帳本。這個範例未測摩擦紀錄掃描或結案搬移。
