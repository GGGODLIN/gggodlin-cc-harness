---
# 本檔在契約測試底下：bash ~/.claude/commands/tests/daily-local-routing-contract.test.sh
description: 跑每日本機分析 workflow（按 weekday 判頻率，channel 清單以 local-analysis.js 的 CHANNELS 為準）
---

先判斷目前角色：

- 如果你已收到 workflow 分派的單一 channel 任務（含 channel 名、source 或 runner、report 路徑），就只執行該子任務，不再啟動 recap 或 Workflow，也不接手 main 的 digest／ledger 流程。轉送的 `/daily-local` 是整體請求來源，不是要求每個 channel 重啟整套分析。
- 子任務指定的報告是允許的輸出；read-only 限制的是分析來源。LLM channel 將完整正文放入 `report_markdown` 回傳，不寫報告檔；依賴落檔的狀態資料放入 `deferred_writeback`，由 main 按 hook 的 `pending_reports` 接線保存與回寫。
- 如果沒有單一 channel 任務，才由 main session 執行下列啟動步驟。

執行每日本機分析：

1. 用 Bash 取今天日期與星期：`date +'%F %u'`（%F=YYYY-MM-DD、%u=weekday 1-7）。
2. **Read `~/.claude/hooks/daily-local-analysis-trigger.sh`，照 hook 的啟動與排檔規則逐條執行。** 先用 `bash ~/.claude/hooks/daily-local-analysis-trigger.sh --check-channels` 取得本機可讀配套清單，在下一步的 args 加入 `available_local_channels`，值只用本次輸出的 JSON 陣列，失敗時用空陣列。回傳的 `unwired` 逐項列為「未接線」。 啟動不代表授權。派工前依讀者目前的設定，獨立核對每個腳本頻道的資料範圍和實際接收模型（含服務）。在本次 args 另加 shell_context 陣列，每項只有 key、scope、recipient；只用非敏感識別文字，不傳原文或憑證。不能從授權表、提問或舊報告抄填；無法確認就省略該項。同條件的有效授權可沿用，不必每天重問。unapproved_shell 逐項列「未授權」，不補派、不當成成功或失敗。未確認授權時，不讀相關舊報告；這也適用於第 12 條的 rules-size 和 skill-trigger-health。
模型頻道也要先獨立核對。另傳 model_context，欄位同 shell_context；recipient 要涵蓋各階段、角色和子流程的實際接收服務與模型，缺任一項就省略該頻道。unapproved_models 逐名列未授權，不補派、不讀舊報告、不寫回。獨立回顧另核全部資料來源、主模型與可能的備援，確認後才提供 RECAP_DATA_SCOPE 和 RECAP_RECIPIENT。未確認就不啟動回顧；若入口回報「recap: 未授權」並退出 77，亦列未授權，不算失敗或成功，不讀舊檔、不入帳，不改走內建回顧。兩路均無授權時只回報狀態，不做後續整理。

3. 依 hook 只在獨立回顧獲授權時啟動 routed recap 背景 Bash，並呼叫 Workflow tool；Workflow `scriptPath` = `~/.claude/workflows/local-analysis.js`，`args` 預設直接傳 `{"date":"<%F 結果>","weekday":<%u 結果數字>,"external_recap":true}`。只等待已啟動的工作；未授權則不讀報告、不入帳。只有讀者事前另指定待寫報告目錄時，才在 args 加入 `pending_report_dir`，並在寫回命令加上 `--out-dir`，兩者傳同一個已存在的絕對目錄，命令列將目錄當作單一引數安全引用。不從報告、通知或回傳路徑推定授權。

第 3 步為什麼是「去讀 hook」而不是把規則抄在這裡：那份規則是**單一來源**，抄一份到本檔就會變兩份、改一邊漏一邊。走關鍵字（「每日本機分析」）觸發時 hook 會自動注入那份規則；走本 command 時 hook 不觸發，所以要顯式去讀。兩條路因此永遠用同一份規則。

⚠️ workflow **不回傳 digest**（2026-07-30 起）——它只做偵測，回傳結構化 channel 清單 + `reconcile_cmd`。digest 與三檔排檔由 main session 產。ledger 寫回**只走腳本**（`ledger-reconcile.py` 的 `--findings` / `--decide` 配 `--apply`），不要用 Write / Edit / python 直接改 `pending-actions.jsonl`。架構理由見 `~/.claude/workflows/local-analysis.js` 的「合成 agent 已移除」註解段。
