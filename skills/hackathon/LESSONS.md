# hackathon Lessons Learned

- 2026-11-10（早期黑客松復盤）：`README.md` 寫 Docker 無網路隔離，但正式入口只跑同行程 `vm.runInContext()` 踩中跨行程隔離紅線落選 → 落地為 Stage 2 與 Stage 3「賽規指定 SDK／隔離機制必須是正式站主路徑，離線替身僅限明確標示的 Replay 模式」。
- 2026-11-11～12（9 件未截止黑客松全量健檢與真機部署）：本地測試全綠仍漏抓 6 類雲端與後台致命傷（Firebase 新專案停用 `gemini-2.5-flash-lite` 回 404、Atlassian 雲端拒絕預覽權限 `read:graph:jira`、PayPal Sandbox 商家負餘額、NEAR 合約未真上鏈、Kaggle Notebook 空目錄缺檔崩潰、公開庫誤推 `.scratch/` 與 Devpost 相對連結 404／漏填私密評審欄） → 落地為 Stage 3「Ticket 01 真環境探針 Gate 票 ＋ 末票無 `.env` 正式站實測」、`scripts/pre-submit-hygiene.py` 與 `references/portal-checklists.md`。
- 2026-11-13（RED 基準測試觀察）：未載入本 skill 的預設規劃誤把 `to-tickets` 的 `Needs:` 填成票號相依（漏列真實雲端憑證與測試帳號）、建議重洗 git 歷史掩蓋開門前原型日期、允許無來源標示的內建 Demo 與「或單行本機腳本」代替正式站實測、漏排 Opus 5.5 Max 負責 UI 與 `onetake` 影片 → 全數收斂為 Stage 2～5 的明確規則。
- 2026-11-13（首場實戰抓漏）：Stage 1 經 `multi-ai-ideate` 選完題後直接進 Stage 2 `to-spec`，漏接日常流程寫規格前的 `/review-brainstorm` 6 席打槍審查停點 → 落地為 Stage 1 第 5 點與 Stage 2 入口守門。
- 2026-12-05（`FlagRadius` 子獎項漏抄、`SPECS R2` 先送後驗退件、`Name That LLM`／`Smart Buildings`／`Gensyn` 長賽空轉）：算完片才發現子獎項必交 `SKILL.md` 與影片 token 收據、先交表單才跑 `task-verifier` 退件重剪、Ticket 01 卡在外部驗證時停工乾等、演算法長賽連番降分仍無上限續跑 → 落地為 Stage 1.4 子獎項細則前移、Ticket 01 外部卡關平行推進離線票、Track B 連 2 輪未推進或首波 0 分自動停損、Stage 5 先過雙驗收再送表單並接線單一 `contest-publish` 自動放行。
- 2026-12-07（`Even Realities PinGuard` 開獎復盤與雙顧問定稿）：Stage 4.1 舊規將未明寫不跑程式的比賽硬壓 `45–60s` 且綁死 `onetake`（該場 10/10 得主皆 `110–212s` 實錄）、YAGNI 審查推薦砍掉穿戴體驗頁與核心讀寫配分、Day 2 交件後漏看封關前公告 → 縮範圍重設 Stage 4.1（刪 `45–60s` 與二分法、實機完整流程錄影 vs `<=60s` 短預告才走 `onetake`、測試帳號抽幀防洩）、Stage 0/2/3 非純 Web 體驗頁改交本人單獨拍板並與真載體主路徑分開驗收、核心配分縮減禁標推薦、Stage 5.4 接封關 72/48/24h 巡檢。
- Self-Verify 評估（2026-11-13）：本 skill 為跨多階段的上下文路由與協調器（非單輪固定格式報告生成器），且交件階段已由確定性腳本 `scripts/pre-submit-hygiene.py` 與帶實測工具的 `task-verifier` 執行真環境驗收（唯讀 `skill-verify-auditor` 無法打雲端 API 或跑腳本），故不加 `skill-verify-auditor`。
