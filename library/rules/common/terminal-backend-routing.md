# Terminal backend routing

- 只認身分變數，不認 CLI 有裝。Herdr 身分二擇一（六審查角色的 `open-seat.py` 僅認 `HC_TERMINAL_ID`，見 `pi-subtasks.md`）：舊版 TUI 須 `HERDR_PANE_ID` 與 `HERDR_WORKSPACE_ID` 齊全（缺一算無身分）；新版 App/Core 看 `HC_TERMINAL_ID`（搭 `herdr-app`／`hc`）。
🔌 接線點：終端後端 — 見 WIRING.md
- 第二意見或委派任務：不照貼顧問給的 headless 指令，不跑 `claude -p`、`codex exec` 或 launcher 加 `-p`，不以 subagent model override 換模型，不自寫啟動器；僅 `config/second-opinion-seats.json` 明列者例外，pi-subtask 照現行規則保留。如果使用者明確點名要用 `claude -p`、`codex exec` 這類 headless 呼叫，就照做；同一場對話的同一件工作做完前都算數，不逐輪重問，換工作才重問。第一次用時提醒會繼承本 session 的模型映射、可能未跑到目標模型。顧問建議或「用什麼都行」不算點名。尚未遷移的呼叫端既有路徑照舊（advisor 的原生 Fable Agent）。
- 實作 worker 須先取得綁定任務、repo、worker 數的同意（同意實作不等於同意開 worker）；唯讀單席不另問，但外部額度席仍須使用者明選（選通道不授選席權）。
- 只有 ccroute Router main 可將使用者這次直接要求的任務與 repo 視為這次派 Herdr pi worker 的同意（含在 Herdr 控制列把總管切到「嚴格」的互動 main，「寬鬆」與「日常」不算）：同時最多 4 個，在回覆中一行公告數量、repo 與工作（非 repo 寫目標目錄）。超出範圍仍先問，不取代高風險動作的本人確認。
- 承 `dispatch-and-verify.md`：workflow agent 不自開 Herdr，僅 workflow 內部席位走目錄例外。
- 跨模型需求缺完整身分或目錄無該席／未啟用 → 回報該席目前不可用，不退回 headless（使用者明點照上條）或換模型。無身分的一般 shell 不叫終端 skill；提到 Herdr 不等於授權連線。
- 不自動拉起 Herdr server。只有 ccroute Router main 的一般派工（含總管為「嚴格」的互動 main），如果 Herdr 未運行、無身分或開席失敗，就改派原生 `Agent` 並用一句說明原因；其他 main 遇 server 未運行就停下回報讓使用者決定。
