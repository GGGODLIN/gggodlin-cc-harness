Bash 工具的工作目錄會跨呼叫保留，一次相對 cd 之後的指令可能在錯的目錄跑；這支 hook 偵測相對 cd 並提醒。

**安裝**：先確認有 Bash 和 `jq`。備份既有設定與同名檔案，把[提醒程式](/library/hooks/cd-cwd-persistence-nudge.sh)和[共用包裝程式](/library/install/hooks/fable-gate.sh.md)放在 `~/.claude/hooks/`，保留檔名與執行權限。只用提醒不必安裝派工檢查。

**註冊**：在 `~/.claude/settings.json` 的 `hooks` 只核對[公開設定](/library/settings.json)中的這一條。已有就不要重複加入。
- `PreToolUse`（matcher `Bash`）：`~/.claude/hooks/fable-gate.sh ~/.claude/hooks/cd-cwd-persistence-nudge.sh`（`timeout: 10`）

**預期結果**：辨識為 Fable 時不提醒。其他情況下，`cd sample` 會提醒，`cd /example` 不提醒。程式只檢查常見寫法，不會執行輸入的指令。拿掉包裝程式會改變 Fable 的行為，缺 `jq` 也可能沒有提醒。

**停用與移除**：建立 `~/.claude/hooks/.cd-cwd-disabled` 可暫停提醒。要恢復就移除自己建立的停用檔。若要移除功能，先移除這條註冊，再移走提醒程式；保留派工檢查仍在用的共用檔。
