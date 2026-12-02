# Lessons (`multi-qa`)

以下前六條源自多角色實機試跑與三席顧問審查（Codex Astra、Gemini Pro、ChatGPT Pro），已轉為 `scripts/daemon.mjs` 與 `SKILL.md` 的對應防線：

- **初始 `localStorage` 僅在頂層視窗注入一次**：`addInitScript` 需加上 `window === window.top`、`try/catch` 與 `sessionStorage` 旗標，避免 `reload` 洗掉測試者切換的語系或污染 sandboxed／第三方 iframe。
- **44px 觸控區探針須過濾 `.sr-only`、限觸控手機角色、以 `±21.5px` 抽查擴展命中區**：只量外框會誤報 28px CSS 偽元素按鈕，改 `±20px` 又會漏掉 41–43px 普通按鈕，未過濾 `.sr-only` 與桌面角色會在 Tailwind／Shadcn 專案刷爆誤報；現採 `±21.5px`、排除 `.sr-only` 與關聯 `<label>`，且僅於 `isMobile && hasTouch` 執行。
- **操作須驗證命中與焦點，且密碼欄絕不印明文**：`click @eN` 遇浮層遮擋預設中止回 `OCCLUDED_CLICK`（須 `--force` 才硬點）；`fill` 驗聚焦並回讀字數（支援 `<select>`）；`accessibleName` 嚴禁讀 `input[type="password"]` 的 `.value`。
- **非本機目標預設機械擋寫入，`--setup-module` fail-closed**：公司／staging 寫入防線不能只靠 prompt 自律，現由 `daemon.mjs` 在 context 層預設攔截非 loopback 的非 `GET/HEAD/OPTIONS` 請求（顯式 `--allow-writes` 才放行），並對無有效匯出的 `--setup-module` 直接報錯退出。
- **不用 `networkidle`、補真實 404 與優雅清理**：`networkidle` 會讓 Vite HMR／WebSocket 頁卡死 30 秒，現改 `domcontentloaded`＋可配 `--settle-ms`；`--static-dir` 改用 `realpathSync`＋`path.sep` 防穿越並對缺檔資產／`/api/*` 回真 404；啟動失敗與 `SIGINT`/`SIGTERM` 一律清掉已開瀏覽器。
- **不加常駐 `skill-verify-auditor`**：Step 4 已有獨立 `routed-judge` 逐張看圖複驗與三態分級，再疊加只看文字的 `skill-verify-auditor` 屬重複稽查（對齊 `cloud-sandbox`、`hackathon`、`multi-ai-ideate`）；報告結構由 main 寫入 `REPORT.md` 統一保證。
- **畫面上的數字要另開資料合理性軸**：2026-11-25 RED（情境不提示資料情況與時間）兩席都只按裝置分角色、只跑一輪、目標值只看標籤，也不列規格刻意但看起來怪的地方；口語「上線了去正式站看數字一不一致」也選不到本 skill。只在某些時刻出現的偏差（一個值一天變一次、相關的值隨時刻變）一輪抓不到。現由 description 觸發語、Step 1.4（值地圖、資料情況角色、第二輪時點）、Step 4／5 兩段報告與模板 `VALUE_MAP_PATH` 承接。同日 Codex 與 GPT-6 Pro 雙顧問審查補上接線：第二輪換輸出目錄（截圖依角色與編號命名，同目錄會覆蓋）並由 main 存 `round1-values.json`、資料軸開啟時 `values` 必填、比對前先核對格式／單位／期間／資料時間、改走日常瀏覽器時沒有機械寫入保護。
- **核心任務要讓幾個角色同走**：早期試跑（預約表單情境，未明提鍵盤與報讀器）兩席都把核心任務拆給不同角色各走一段、沒有只用鍵盤的角色、報讀器連未驗證都沒列；同期本機已有 5 場鍵盤焦點看不見、要按兩次、放大後擠壞的事故，都落在沒人完整走過的路徑。現由 Step 1 第 3 點「核心任務同走」與 Step 4 並排對照承接。
