主模型不同時，工作目錄提醒和派工檢查的做法也不同；兩個入口共用這支程式判斷模型。

**先選用途**。這是共用配套，不用另外註冊。備妥 Bash 和 `jq`，把[包裝程式](/library/hooks/fable-gate.sh)放到 `~/.claude/hooks/fable-gate.sh`，保留執行權限。依想用的功能安裝另一支程式及其配套。只用其中一項，就只核對[公開設定](/library/settings.json)裡對應的那一條，與各自安裝頁不重複加入。

- [工作目錄提醒](/library/install/hooks/cd-cwd-persistence-nudge.sh.md)：`PreToolUse`（matcher `Bash`）：`~/.claude/hooks/fable-gate.sh ~/.claude/hooks/cd-cwd-persistence-nudge.sh`（`timeout: 10`）
- [派工檢查](/library/install/hooks/T2-routing-gate.sh.md)：`PreToolUse`（matcher `Agent`）：`~/.claude/hooks/fable-gate.sh ~/.claude/hooks/T2-routing-gate.sh`（`timeout: 10`）

**辨識模型**：程式先讀本機 statusline 的 session 模型快取。沒有讀到模型時，才從事件指定的本機對話紀錄末段找模型名稱。這是文字判斷，不代表查過帳號或額度。兩處都讀不到時，仍會呼叫後面的程式，但不會因此標成 Fable。

辨識為 Fable 時，工作目錄提醒不執行；派工檢查仍執行，而且包裝程式會傳入 `CC_FABLE_MAIN=1`。後者按程式路徑辨認，預設比對 `~/.claude/hooks/T2-routing-gate.sh` 展開後的完整路徑，請保留檔名與位置。

**測試與移除**：核對[原測試](/library/hooks/fable-gate.test.sh)時要保留同目錄的派工檢查程式與上一層的 `agents/`，不是只測單一檔案。移除一項前先備份設定和檔案，再移除該項的註冊。若另一項仍使用此檔就保留它；恢復時先放回程式，再還原對應註冊。
