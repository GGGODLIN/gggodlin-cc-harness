這支 hook 在回合結束後請模型判斷是否值得保留記憶，符合條件時在下一則提問提醒，不會代寫記憶。

**先確認你接受的資料去向**：`stop` 會把當輪和上一輪的提問、回答片段與當輪的工具名稱交給你設定的程式。裁短與過濾不保證移除所有私人資料。接收者、費用及備援由你控制。若不能交付這些內容，請勿啟用。

**安裝**：把 `hooks/auto-memory-jev.py` 複製到 `~/.claude/hooks/auto-memory-jev.py`，保留執行權限。
同時把必備隨附檔案複製到 `~/.claude/hooks/`：`hooks/memory_reminder_common.py`（與 `checkpoint-judge.sh` 共用的提醒文字與注入狀態模組，缺少時本 hook 會直接靜默退出）、`hooks/auto-memory-jev-question.json`（判官題目）、`hooks/auto-memory-jev.md`（設計與邊界說明）。
另外把 `examples/memory/feedback_memory_cluster_maintenance.md` 複製到 `~/.claude/memory/feedback_memory_cluster_maintenance.md`（自動入口一律送簡短 checklist 並指路在需要寫入前先讀 `feedback_memory_cluster_maintenance.md` 的 Tier 1；手動 `checkpoint-judge.sh` 的 Stop 回饋同樣只指路、不注入全文，需含 `## Tier 1:` 與 `## Tier 3:` 標題供 `memory_reminder_common.py` 抽取兩層索引維護規範）。

**註冊**：如果接受下列資料去向並備妥接線，先備份 `~/.claude/settings.json`，再照[公開設定](/library/settings.json)只合併兩筆 `command`：
- `Stop`：`python3 ~/.claude/hooks/auto-memory-jev.py stop`，`"async": true`、`"timeout": 10`。
- `UserPromptSubmit`：`python3 ~/.claude/hooks/auto-memory-jev.py deliver`，`"timeout": 3`。

**需要自己接**：把 [kura_model.py](/library/hooks/kura_model.py) 複製到同一目錄。依[單一模型接口](/library/hooks/auto-memory-jev.md#單一模型接口)設定 `KURA_MODEL_COMMAND`、`KURA_MODEL_ID` 和 `KURA_MODEL_TASKS=memory-reminder`。未設定或判讀失敗就不產生新提醒，不換服務。分數達 `0.5` 只會暫存，送出提醒前還要核對對話狀態。舊版設定不能啟用新接口。

**停用與復原**：設定 `JEV_MEMORY_DISABLE=1` 或建立 `~/.claude/hooks/state/auto-memory-jev.disabled` 可一起停用自動判斷和提醒。要解除註冊，只移除上面的兩筆命令，保留其他提醒共用的檔案。若要恢復，先確認資料去向，再從備份補回兩筆命令並解除停用。

**測試**：在公開 repo 根目錄執行 `python3 -IB hooks/auto-memory-jev.test.py`。其中共存測例還需要手動收尾 hook 及配套。`hooks/auto-memory-jev.harness.test.py` 會另啟 Claude Code，需獨立確認執行環境與授權，不能用單元測試代替。
