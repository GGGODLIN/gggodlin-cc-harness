# hackathon Lessons Learned

- 2026-11-10（早期黑客松復盤）：`README.md` 寫 Docker 無網路隔離，但正式入口只跑同行程 `vm.runInContext()` 踩中跨行程隔離紅線落選 → 落地為 Stage 2 與 Stage 3「賽規指定 SDK／隔離機制必須是正式站主路徑，離線替身僅限明確標示的 Replay 模式」。
- 2026-11-11～12（9 件未截止黑客松全量健檢與真機部署）：本地測試全綠仍漏抓 6 類雲端與後台致命傷（Firebase 新專案停用 `gemini-2.5-flash-lite` 回 404、Atlassian 雲端拒絕預覽權限 `read:graph:jira`、PayPal Sandbox 商家負餘額、NEAR 合約未真上鏈、Kaggle Notebook 空目錄缺檔崩潰、公開庫誤推 `.scratch/` 與 Devpost 相對連結 404／漏填私密評審欄） → 落地為 Stage 3「Ticket 01 真環境探針 Gate 票 ＋ 末票無 `.env` 正式站實測」、`scripts/pre-submit-hygiene.py` 與 `references/portal-checklists.md`。
- 2026-11-13（RED 基準測試觀察）：未載入本 skill 的預設規劃誤把 `to-tickets` 的 `Needs:` 填成票號相依（漏列真實雲端憑證與測試帳號）、建議重洗 git 歷史掩蓋開門前原型日期、允許無來源標示的內建 Demo 與「或單行本機腳本」代替正式站實測、漏排 Opus 5.5 Max 負責 UI 與 `onetake` 影片 → 全數收斂為 Stage 2～5 的明確規則。
- 2026-11-13（首場實戰抓漏）：Stage 1 經 `multi-ai-ideate` 選完題後直接進 Stage 2 `to-spec`，漏接日常流程寫規格前的 `/review-brainstorm` 6 席打槍審查停點 → 落地為 Stage 1 第 5 點與 Stage 2 入口守門。
- Self-Verify 評估（2026-11-13）：本 skill 為跨多階段的上下文路由與協調器（非單輪固定格式報告生成器），且交件階段已由確定性腳本 `scripts/pre-submit-hygiene.py` 與帶實測工具的 `task-verifier` 執行真環境驗收（唯讀 `skill-verify-auditor` 無法打雲端 API 或跑腳本），故不加 `skill-verify-auditor`。
