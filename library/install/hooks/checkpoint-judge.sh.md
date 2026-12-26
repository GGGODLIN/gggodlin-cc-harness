這支 hook 在你說「記下來」「收尾」時提醒模型回看記憶，也會在一般完成回報時檢查是否還有 Git 工作要收尾。

**啟用前先看資料範圍**：程式讀本機對話紀錄，會在 `~/.claude/hooks/state/` 留下狀態與 `checkpoint.log`。提醒可能把 Git 狀態和檔名帶進對話。它不代你 commit 或 push，也不會因為收到提醒就替你存好記憶。

**安裝**：需要 Bash、`jq`、Python 3 和 Git。把 `hooks/checkpoint-judge.sh` 複製到 `~/.claude/hooks/checkpoint-judge.sh`，保留執行權限。
同時把 [共用提醒模組](/library/hooks/memory_reminder_common.py) `hooks/memory_reminder_common.py` 放到同一資料夾。它用來查上次送出完整規則的回合。缺少它仍可能看到提醒，所以不能只看有無輸出判定配套齊全。

提醒會指向 `~/.claude/memory/feedback_memory_cluster_maintenance.md` 的 Tier 1。若你採用這套記憶規則，請先核對[隨附範例](/library/examples/memory/feedback_memory_cluster_maintenance.md)，不要覆蓋既有規則。這支 hook 不需要啟用另一支會呼叫外部模型的記憶提醒。

**註冊**：先備份 `~/.claude/settings.json`。只合併[公開設定](/library/settings.json)中的這筆命令，保留其他項目：
- `Stop`：`~/.claude/hooks/checkpoint-judge.sh`，`type` 為 `command`，`timeout` 為 `5`。

**需要自己接**：[後端標記](/WIRING.md) `CC_VENDOR` 留空或為 `gpt` 時才繼續，其他非空值會跳過。自動檢查會參考目前分支與本機追蹤分支的差距，不會向遠端確認每筆 commit。沒有遠端且沒有偵測到未交編輯時，可能不提醒。沉默不代表工作一定已交付。

**停用與復原**：只移除上述註冊，重開對話。保留其他提醒也會用到的共用模組和規則。若要恢復，先確認檔案仍在，再從備份補回這筆命令。

**測試**：`hooks/checkpoint-judge.test.sh` 使用臨時 Git repo。程式會略過特定暫存目錄下的編輯，請勿把這些路徑當成一般專案來驗證未交編輯提醒。
