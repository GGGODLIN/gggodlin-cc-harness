這支 hook 只提醒，不會啟動監看。**先接線，再註冊。** [提醒程式](/library/hooks/session-limit-nudge.sh)和[監看程式](/library/scripts/session-limit-watch.sh)各有一行 `WIRING.md` 替身，執行到該行會報錯退出（1）。只放額度檔無效。

### 用虛構資料試監看程式

需要 Bash 和 `jq`。在副本中只把監看程式的替身整行換成以下函式，勿安裝這份副本。

```bash
cc_resolve_quota_file() { printf '%s\n' "$HOME/example.json"; }
```

從副本根目錄執行，最後一個參數 `0` 讓程式查一次就結束：

```bash
(
  set -eu
  command -v jq >/dev/null || { printf '%s\n' '請先安裝 jq，確認執行 hook 的環境也能找到它。' >&2; exit 1; }
  demo=$(mktemp -d "${TMPDIR:-/tmp}/session-limit.XXXXXXXX")
  printf '%s\n' '{"data":{"five_hour":{"utilization":5}}}' > "$demo/example.json"
  HOME="$demo" bash scripts/session-limit-watch.sh 5 60 0
)
```

**公開版小數判定**：把範例中的 `utilization` 分別換成 `4.5`、`5.0` 和 `5.1`，不要改動命令的門檻 `5`。前兩次應顯示 `quota window recovered`（退出 0），不會續跑真實工作。`5.1` 或 `6` 仍高於門檻，正常監看會繼續等待；範例只查一次，所以顯示最後讀值及 `safety-timeout`（退出 2）。

改成 `null` 時應顯示 `unreadable`。這表示最後一次讀不到目前帳號的資料，不能據此斷定額度一直沒恢復，也不要拿其他帳號的數字代替。

### 接自己的資料

1. 另取乾淨副本，兩處替身都改載自己的[帳號函式](/WIRING.md#多帳號與帳號判定)。`cc_resolve_account_email` 回傳目前帳號，`cc_resolve_quota_file` 回傳其[額度檔路徑](/WIRING.md#額度資料來源)，勿借用其他帳號。
2. 監看讀 `jq -r` 從 `.data.five_hour.utilization` 取出的已用百分比。請提供 `0` 到 `100` 的數值，不帶 `%`、前置零或指數。整數門檻預設為 `5`，等於門檻也算恢復。不要先截掉小數，否則 `5.1` 變 `5` 會提早報恢復。
3. 提醒接受 `95.5`，顯示帳號和 `.data.five_hour.resets_at`。缺 `jq`、`CC_VENDOR` 非空或同機已有同名監看程序時，可能退出 0 卻不提醒。
4. 備份同名檔及設定。把兩支程式和 [session-monitor](/library/commands/session-monitor.md) 按原目錄放進 `~/.claude/`，保留執行權限。確認快取目錄可寫後，在 `settings.json` 只加一條：`PostToolUse`，matcher `*`，`command` 為 `~/.claude/hooks/session-limit-nudge.sh`，`timeout` 為 `10`。

**移除**：先撤註冊，再移除新增檔或還原備份，保留共用接線。先查監看程序屬於哪個 session；`off` 用 `pkill -f`，會連帶停止其他 session 的同名程序。
