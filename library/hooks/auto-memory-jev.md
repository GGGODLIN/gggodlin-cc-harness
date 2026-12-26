# 記憶提醒與共用模型判讀

🔌 接線點：單一模型判讀 — 見 WIRING.md

## 單一模型接口

讀者把 [kura_model.py](/library/hooks/kura_model.py) 和選用的 hook 放在同一個受信任的目錄。每個 hook 都只呼叫自己啟用的用途。若本機程式可連網，資料就可能離開你的電腦。請先審閱程式，確認資料接收者、費用上限、重送、紀錄與停用方式。不得把憑證放在設定值或回覆中。

在該 hook 的環境中設定以下三項。舊版模型、金鑰與代理設定不能代替這三項。

- `KURA_MODEL_COMMAND`：一支可信任的本機可執行檔的絕對路徑，不帶參數。Kura 不透過 shell 解析，工作目錄是程式所在目錄。只轉交 `HOME`、`PATH`、`LANG`、`LC_CTYPE`、`TMPDIR`、`TZ` 與防遞迴標記 `ASK_EXPLAINER_INNER=1`。這不是沙盒。
- `KURA_MODEL_ID`：讀者設定的模型或路由識別，1 到 128 字，首字為英數，其餘限英數及 `_./:+-`。程式須回報相同識別；這不證明實際供應商或計費結果。
- `KURA_MODEL_TASKS`：只列願意交付的用途，半形逗號分隔，不含空白。例如只設 `ask-explainer` 不會同時啟用記憶判讀。

每次啟動只讀一份 UTF-8 JSON，從標準輸出回一份 JSON，退出碼 0。不輸出除錯文字。以下是確認框的合成範例：

```json
{"task":"ask-explainer","model":"reader","input":{"system":"請以繁體中文說明","user":"列出目錄"}}
```

```json
{"model":"reader","result":{"does":"列出目錄","touches":"目前目錄","reversible":"不修改資料","mismatch":"無","risk":"低"}}
```

| 用途 | `input` 與時間上限 | `result` |
|---|---|---|
| `memory-reminder` | `state` 含當輪與上一輪裁短的提問、答覆和工具名稱；`questions` 含題目與判定條件。整個 Stop 預算 9.2 秒內的剩餘時間 | `score` 為 0 到 1 的數字。可在最外層另附數值型 `usage.input_tokens`、`usage.output_tokens`、`usage.cost`，缺值不當作零 |
| `memory-ripple` | `system` 與 `user` 含判讀規則、檔名、修改前後片段。上限 12 秒 | 只回布林 `should_fire`、規則列出的 `kind` 和 0 到 1 的數值 `confidence` |
| `ask-explainer` | `system` 與 `user` 含規則、工具輸入與第一層腳本。上限 15 秒 | 如上例，風險為高、中或低。不代替原 hook 的決定 |

連帶檢查程式另保留原有的 `c068` 子命令相容入口，以上三種用途都不會啟動它。須單獨明列 `c068` 並自備原有提示檔才會送出裁短的問答；只接受 `verdict` 為 `YES` 或 `NO` 和字串 `reason`。

每次判讀至多啟動一次。異常退出、逾時、格式或型號不符時，不重送、不換服務。程式內部的費用、備援、子程序與資料保護由讀者負責。拿掉設定即可停用判讀。沿用既有檔名、停用開關與稽核欄名是為了相容舊安裝，不指定供應商。

## 自動記憶提醒的界線

`Stop` 只處理主對話的人類回合。要求不留存、出現敏感內容、已寫入記憶或要求手動收尾時會略過。裁切和遮罩不保證移除所有敏感內容。模型分數達 0.5 才暫存，不沿用舊版特定服務的校準。下一次人類輸入才會送出提醒；新回合、壓縮、答覆改變或已寫入時重新核對。提醒不代表已核准寫入記憶。

本機每小時最多 250 次、1,000,000 位元組，每天最多 1,000 次、4,000,000 位元組。送出前先預留；這不是實扣上限。狀態與鎖放在 `hooks/state/auto-memory-jev/`，待提醒項可含裁短的回答。`logs/auto-memory-jev.jsonl` 記錄去識別的事件、門檻、用量與狀態，不記對話正文。設定 `JEV_MEMORY_DISABLE=1` 或建立 `hooks/state/auto-memory-jev.disabled` 可停用自動提醒；手動收尾仍獨立。安裝與復原見[說明](/library/install/hooks/auto-memory-jev.py.md)。
