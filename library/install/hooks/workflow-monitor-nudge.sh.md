背景 workflow 可能在額度用盡時中斷。這支 hook 提醒你啟動監看；收到提醒不代表已經能暫停或續跑。

### 先試提醒，不必註冊

需要 Bash 和 `jq`。先在公開 repo 根目錄執行[提醒測試](/library/hooks/workflow-monitor-nudge.test.sh)，不必安裝後端或提供帳號：

```bash
bash hooks/workflow-monitor-nudge.test.sh
bash hooks/workflow-monitor-nudge.test.sh --standalone
```

兩次都須退出 0。第一行使用[隨附的離線判定](/library/scripts/workflow-monitor-vendor.sh)，核對模型組合、提示內容和 command 是否存在，預期 `passed=44 failed=0`。第二行刻意模擬缺少判定或判定失敗，預期 `passed=4 failed=0`。若第一行回報 `checkout resolver is missing`，請檢查副本是否保留 `scripts/` 下的判定程式，不能只跑第二行。

### 哪些情況仍會提醒？

- 如果 `CC_VENDOR` 非空，[提醒程式](/library/hooks/workflow-monitor-nudge.sh)直接安靜結束。
- 否則，只有 `bash scripts/workflow-monitor-vendor.sh may-use-claude` 成功且輸出 `no-claude` 才會略過。沒有這支程式或判定失敗時，即使四個預設模型都用第三方，仍會提醒。
- 判定只讀 Opus、Sonnet、Haiku、Fable 的預設模型名稱和非空的 `CLAUDE_CODE_SUBAGENT_MODEL`。預設欄位留空或命中原生 Claude 名稱或別名時，保留提醒。這是依名稱判定，不會查詢實際路由、帳號或額度，也不會啟動模型。

### 接線和移除

**不要用隨附腳本覆蓋已有的同名轉接程式。** 隨附版本只支援 `may-use-claude`。呼叫 `status`、`proc` 或 `resolve <session>` 時會指向 `WIRING.md` 並退出 3，不會取得狀態或啟動監看。

要實際監看，先備妥 [workflow-monitor](/library/commands/workflow-monitor.md) 所需的[後端轉接](/WIRING.md#workflow-monitor-後端轉接)和[額度來源](/WIRING.md#額度資料來源)。由自己的 `scripts/workflow-monitor-vendor.sh` 提供上述三個操作和模型判定。如果已有轉接程式，請在副本整合判定、保留原有操作，再重跑兩種提醒測試。公開版不附後端或 `workflow-limit-watch.sh`；確認自己的監看、暫停及恢復都能運作後，再啟用提醒。

先備份同名檔與設定。將 hook、command 和自己驗過的轉接程式按原目錄放到 `~/.claude/`，保留執行權限。對照[公開設定](/library/settings.json)，只加 `PostToolUse`、matcher `Workflow`、`command` 為 `~/.claude/hooks/workflow-monitor-nudge.sh` 的那一條，保留 `timeout: 10` 和 `statusMessage`。已有同一條註冊就不要重複加。

移除時先撤掉這一條註冊，再移除本次新增的檔案或還原備份。撤掉提醒不會停止已啟動的監看，也不會替你恢復工作。
