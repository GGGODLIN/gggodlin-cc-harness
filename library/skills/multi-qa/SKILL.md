---
name: multi-qa
description: 多裝置多角色平行探索式 QA（螢幕、語系、大字體、主題、權限、空狀態與慢網速載入跳動），可加資料合理性檢查與截圖複驗。Use when 要求多裝置／多角色探索驗收、亂點抓破版或邊界 bug、上線前掃畫面跳動、檢查正式畫面各頁數字一致性，或 /multi-qa。Do not use for 常駐 E2E 腳本（e2e-route）、改前改後截圖比對（ui-diff）或建專案驗收入口（create-verify）。
---

# Multi QA

把單一視窗 happy case 升級為多組隔離角色平行探索：以統一薄底層驅動（預設純 Node.js ≥ 20＋Playwright 多分身，免裝 Bun；日後擴充 `agent-device` 真機時對齊 `cli.mjs` 同組子命令即可替換）跑零 LLM 靜態探針與截圖，再由獨立審查員逐張看圖去重、分級並誠實揭露誤報率。

## 適用邊界、安全機制與已知限制

- **定位**：產出帶原始截圖、重現步驟與三態分級的建議清單供人過目；確認值得常駐保護的真 bug 再交給 `e2e-route` 固化，不直接當發版硬擋關。
- **機械寫入保護與公司專案邊界**：目標為非本機主機（非 `127.0.0.1`/`localhost`）時，`daemon.mjs` 預設於 context 層攔截所有非 `GET/HEAD/OPTIONS` 請求並封鎖跨 origin `goto`（亦阻擋 Service Worker 繞過）；只有事前取得使用者明確確認測試帳號、資料範圍與允許動作後，才可加 `--allow-writes`。沒有測試帳號而改用使用者已登入的瀏覽器時，這層機械保護不存在：只做唯讀觀察，會改帳號、資料或持久設定的步驟先取得使用者同意。
- **受信任 `--setup-module` 與憑證邊界**：`--setup-module` 以本機完整權限載入執行，只傳入自寫或已審閱的可信任 stub 模組，不直接載入未審外部程式碼；`extraHTTPHeaders` 作用於該分身所有網域，勿填入可外洩至第三方資源的敏感 token。
- **零 repo 改動與共用裝置鎖**：本輪設定、截圖與報告一律放在本 session 的 scratchpad 目錄，不修改受測 repo 任何檔案；若目標專案有共用 dev lane 或真手機鎖規則，依 context 既有的專案慣例先拿鎖、結束放鎖。
- **已知限制（報告必列為未驗證範圍）**：需 Node.js ≥ 20 與目標專案（或 `--playwright-from` 指定目錄）已裝 Playwright；探針不穿透 Shadow DOM 或跨源 iframe；版面跳動只在 Chromium 記得到（WebKit 沒有這個 API，iOS Safari 才會跳的要真機看），只看最上層頁面（iframe 內的跳動不記），且無頭瀏覽器隱藏捲軸，捲軸出現或消失造成的跳動量不到；非本機目標開著唯讀防護時，慢網速是否生效未實測；`fontScale` 透過根元素字級縮放，寫死 `px` 的文字不受影響；`offline: true` 為「載入後斷網（warm offline）」，不等於 PWA 冷啟動；`health` 為瀏覽器啟動健康檢查，不單獨證明後端 API 就緒；真機虛擬鍵盤偏移與原生外殼須另以 `agent-device` 驗證。

## Step 1：盤點目標與設計角色矩陣

1. 從目標 repo 確認五項事實：啟動方式（已跑 URL 或可靜態 serve 的 `dist` 目錄）、是否需要可信任 API stub 模組、支援的語系與主題鍵名、最容易漏測的非 happy path（如權限差異、缺欄資料、載入後斷網）、受測畫面是否顯示由資料算出的數字（總計、差值、比較值、目標或預測、狀態）。
2. 在 scratchpad 建立 `<RUN_DIR>/personas.json`（3–5 個安全 slug ID 角色；有資料合理性軸時先做完第 4 點再寫）。如果需要預設 5 角色範本，就在撰寫 `personas.json` 前讀 `references/personas-presets.json`，再依該專案覆寫 `localStorage`、`locale`、`startPath`、權限 cookie 或 `offline: true`（如目標環境未裝 WebKit，將 `webkit` 改為 `chromium` 並記錄於未驗證範圍）。
3. 確認矩陣至少覆蓋三條不同軸：裝置寬度（含 ≤375px 窄屏）、字體縮放（至少一組 `1.25–1.5x`）或不同引擎（含一組 `webkit`）、以及一組非 happy path 角色（長譯文／原地切語系／搜尋空狀態／權限或離線）。
   - **核心任務同走**：挑一條使用者最常來做的核心任務（例：送出一筆預約），讓至少三個角色的 `goal` 都從頭走完同一條，再各自疊條件：第一次來、不知道入口的人；趕時間的回訪者（桌機只用 `press` 的 Tab／Enter／Space／Escape、不用 `click`，手機單手只點畫面下半）；最大字級（`fontScale` 1.5）。為什麼：各角色各走各的目標時，鍵盤焦點看不見、要按兩次、放大後擠壞這類問題，常落在沒人走的那段；同一路徑才比得出誰卡在第幾步。
   - 驅動跑不了螢幕報讀器：沒在真機實測（VoiceOver／TalkBack）就把「報讀器」寫進未驗證範圍，不拿 `fontScale` 代替。
   - **慢網速冷載入**：核心任務裡「第一次來」的角色固定加上 `"network": "slow-4g", "cpuThrottle": 4`，並用 `engine: "chromium"`、手機寬度、`fontScale` 1（第一次來本來就沒有快取）。使用者限角色數或要求偏重 WebKit 時也照排，WebKit 交給其他角色；不疊在大字級角色上，因為 daemon 在 DOMContentLoaded 才套字級，慢載入時套字級本身會被記成跳動。daemon 會替它關快取、壓網速與 CPU，等頁面 `load` 完才回報。為什麼：開發機有快取、網路快，字型、圖片、資料和自訂元素在第一次畫面前就到齊，載入時的跳動幾乎看不到；daemon 對每個角色都記錄跳動，但只有壓速的角色載入順序接近真實使用者（部落格搜尋鈕那次跳動，壓速角色 9 次首頁載入都抓到，不壓速 5 次只抓到 2 次）。這兩個欄位只支援 chromium，設在 webkit 上 daemon 會直接報錯；目標只支援 Safari 時，這個角色仍用 chromium，並把「WebKit／iOS 上的跳動」寫進未驗證範圍。
   - **斷點成對**：受測畫面有響應式版面時，先從原始碼列出實際用到的斷點（框架的 screens 設定與 `sm:`／`md:` 這類前綴、`@media`、`matchMedia`，含高度查詢），挑本次改動碰到的 1–2 個，每個排一對角色：寬度取查詢剛成立與剛不成立的相鄰兩格（`min-width: b` 比 b−1 與 b，`max-width: b` 比 b 與 b+1），其餘條件全部相同（chromium、`fontScale` 1、同語系、同資料、同 `goal` 步驟與展開狀態）。為什麼：版面最擠的地方常在斷點那一格，例如側欄剛出現或欄數剛變；把大字級或 WebKit 疊在斷點角色上，版面會走到別的分支，問題就看不到（2026-12-10 回測：某頁的數值輸入框只在 768、1024 超出圖卡，測試環境真資料與 mock 都重現，原寬度 360／820（1.25 倍）／1280／1440 都量不到）。斷點對另計，不佔上面 3–5 個角色名額，也不取代窄屏、大字級與非 happy path 角色；報告把它寫成取樣，不寫成整段寬度都沒問題。改動不碰版面時不排。
4. 如果第 1 點最後一項為是，就加資料合理性軸，在寫 `personas.json` 前完成三件事。這一軸抓的是「畫面沒壞、數字不對」：各頁各讀各的、算式不一致、或兩個相關的值時間基準不同，只在某些時刻才看得出來。如果真實資料只能從執行中的網站看到，就先唯讀看一次再定角色；看不到的資料情況標未知，不猜實體。
   - **值地圖**：寫 `<RUN_DIR>/value-map.md`，列出本次驗收範圍內的每個值、它出現的每個位置（各頁、各元件、桌機與手機）、可用畫面上哪些數字算回來，以及哪些值會隨時間變（隨時刻變動、排程刷新、跨日切換）與各自的更新週期。探索員與審查員都讀這份。
   - **資料情況角色**：從目標環境的真實資料挑處在不同資料情況的實體，例如資料齊全、缺資料、過期或停止更新、剛建立、極端值；看得到幾種就挑幾種，不用搜尋空結果代替。每個角色的 `goal` 指名要看的實體（可多筆）；資料情況可以疊在裝置軸的角色上，不必另開角色。值地圖的每個位置都要有角色走到，要比桌機與手機時讓兩個角色至少共看一筆；走不到的位置列未驗證。
   - **第二輪時點**：值地圖裡只要有會隨時間變的值，就排第二輪：同一組角色，只複查相關的實體與位置。時點選在足以分辨預期行為與疑似偏差的時候，例如兩個相關的值更新週期不同時，相隔要久到差距顯現，而不是下一分鐘；時點寫進 `value-map.md`。

完成判準：`<RUN_DIR>/personas.json` 已落地且為合法 JSON，角色數為 3–5（斷點對另計）且覆蓋上述三條軸；有響應式版面且改動碰到版面時，已排 1–2 組斷點對，每對只差寬度、都是 chromium 與字級 1；至少三個角色的 `goal` 走同一條核心任務（含趕時間的鍵盤或單手角色與最大字級角色），報讀器未實測時已列未驗證；「第一次來」的角色是 chromium、字級 1 且設了 `"network": "slow-4g"`；如須對非本機目標開啟 `--allow-writes` 已獲使用者明確確認；有資料合理性軸時，`value-map.md` 已落地、每個資料情況角色的 `goal` 都指名實體、值地圖每個位置都有角色覆蓋或標未驗證、有會隨時間變的值時已寫好第二輪時點。完成後接 Step 2。

## Step 2：啟動隔離驅動與瀏覽器健康核對

1. 以 `scripts/daemon.mjs` 在背景啟動隔離 Playwright 控制服務（本機控制 API 自動帶隨機 Bearer token 存入 mode-0600 `server.json`，支援向上搜尋父目錄 `node_modules` 的 Playwright）：
   ```bash
   node ~/.claude/skills/multi-qa/scripts/daemon.mjs \
     --personas <RUN_DIR>/personas.json \
     --out <RUN_DIR> \
     (--url <base-url> | --static-dir <dist-dir>) \
     [--setup-module <trusted-path>] [--playwright-from <dir>] [--allow-writes]
   ```
2. 等待 `<RUN_DIR>/server.json` 出現，執行啟動健康核對與首張畫面煙霧測試：
   ```bash
   node ~/.claude/skills/multi-qa/scripts/cli.mjs --state <RUN_DIR>/server.json health
   node ~/.claude/skills/multi-qa/scripts/cli.mjs --state <RUN_DIR>/server.json <first-persona> screen 00
   ```
3. 核對 `health` 輸出中每位角色的 `httpStatus`（應為 200）、`navError`（應為 null）與 `online` 是否等於 `!expectedOffline`；慢網速角色的 `throttle.network` 應為 `slow-4g`、`throttle.cpu` 等於 `personas.json` 設的值、`throttle.cacheDisabled` 為 true；chromium 角色的 `layoutShiftObserver` 應為 true（webkit 為 false 屬預期，列未驗證）。不符合就先修環境設定再探索。

完成判準：`server.json` 已就緒、`health` 列出全部角色且連線狀態、壓速設定與跳動紀錄器都與預期一致、`screen 00` 成功產出 PNG 與元素清單。完成後接 Step 3。

## Step 3：平行多角色探索

1. 啟動每位角色的獨立探索（每位角色只操作自己的 `<persona>` ID，互不踩踏）：
   - 若環境已獲准使用 `Workflow` 工具（Ultracode 開啟或使用者明示），就在寫腳本前讀 `references/workflow-template.js` 與 `~/.claude/references/subagent-routing.md`（§B，每個 `agent()` 顯式寫 `agentType: 'routed-judge'`）。
   - 若未啟用 `Workflow`，則以平行 `Agent`（`subagent_type: routed-judge`）分派，並依 `~/.claude/references/subagent-routing.md` 讀取並發上限與扣除在途槽位分批派發。
2. 探索 prompt 規則以 `references/workflow-template.js` 為單一來源（核心要求：每步截圖並 `Read` 看圖才報缺陷、單角色預算 ≤14 步、改設定後重進或 `reload` 核對、橫向工具列先跑 `scroll right @eN` 實測、遇 `OCCLUDED_CLICK` 記錄遮擋不盲點、`LAYOUT_SHIFT` 靜態圖看不到所以改為重做觸發它的那一步來重現、致因有獨立證據才寫、明確標記 `detectedBy`）。模板的 `mission` 取自 `personas.json` 的 `goal`、`summary` 取自 `profile`，指名的實體才會進到探索 prompt。有資料合理性軸時，把模板的 `VALUE_MAP_PATH` 填成 `value-map.md` 路徑，探索員會另外回傳看到的每個值（`values`，此時為必填）。

完成判準：所有排定角色皆完成探索或明確記為 `missingPersonas`（絕不靜默丟棄），完成角色均回傳結構化 findings；有資料合理性軸時，每個完成角色都回傳了 `values`（空陣列時 `notes` 寫明看不到什麼）。完成後接 Step 4。

## Step 4：跨語系聚類、對抗式看圖複驗與落檔

1. 派一支獨立 `routed-judge` 審查員（Workflow Phase 2 或獨立 Agent）彙整全部原始 findings（回傳上限 ≤600 字，遵守 `subagent-routing.md`，**不由 subagent 直接 Write `.md` 報告**）：
   - 跨語系合併描述同一根因的重複發現。
   - **逐群呼叫 `Read` 打開關鍵原始 PNG 截圖**（必要時讀對應元件源碼確認是否為有意設計）。
   - 每群嚴格歸類為 `CONFIRMED_BUG`、`DESIGN_TRADEOFF_OR_MINOR`、`FALSE_POSITIVE`（證據不足無法判定者歸入「未驗證／待重測」，不硬塞三態）。
   - 把同走核心任務的角色並排：各自完成與否、走了幾步、卡在哪一步。只有單一角色卡住的，先查鍵盤焦點、觸控範圍或放大後版面。
   - 有斷點對時，把同一對同一步的截圖並排，說明跨過斷點時版面怎麼換、哪一側擠壞或空得奇怪；每條 `CONFIRMED_BUG` 註明是否只在斷點那一格出現。
   - 單獨標註 `CONFIRMED_BUG` 中「靜態探針先標記（`static_probe`／`both` 可由探針直接抓到）」與「純靠互動探索／看圖才發現（`llm_visual_exploration`）」的精準比例。
   - 有資料合理性軸時，交叉比對所有角色（第二輪時連同第一輪）的 `values`：同一實體的同一個值在各位置是否一致、能否用畫面數字算回、相關的值放在一起說不說得通。判定不一致前先核對語系格式、單位、期間與資料時間（`capturedAt` 對照更新週期）；輸入不齊或時間對不上的列待重測，不判不一致。規格刻意設計、但使用者看了會覺得怪的，歸 `DESIGN_TRADEOFF_OR_MINOR` 並標「看起來不合理」（模板裡是標題前綴 `LOOKS_ODD:`），附規格出處；這類是要帶去問規則提供者的，不能因為「符合規格」就略過。
2. 由 **main** 將完整複驗結果、統計漏斗（原始發現數 → 去重群組數 → 各態計數與群組誤報率）、`missingPersonas`、每條 `CONFIRMED_BUG` 截圖路徑／重現步驟／翻案條件與已知未驗證範圍寫入 `<RUN_DIR>/REPORT.md`，並含「核心任務對照」一段（每個同走角色：完成與否、步數、卡點）。有資料合理性軸時另加兩段：「各位置數值對照」（實體 × 值 × 位置，第二輪時並列兩輪）與「看起來不合理的地方」（含規格刻意的）。排了第二輪時，main 同時把各角色的 `values` 合併寫成 `<RUN_DIR>/round1-values.json`，給第二輪的審查員讀。

完成判準：所有群組皆已逐圖複驗，`<RUN_DIR>/REPORT.md` 已由 main 寫出並含完整漏斗、誤報率、角色覆蓋、核心任務對照與未驗證範圍；有資料合理性軸時，含數值對照與「看起來不合理的地方」兩段（沒有就寫「無」）；排了第二輪時，`round1-values.json` 已落地。完成後接 Step 5。

## Step 5：清理與呈現

1. 關閉本輪啟動的驅動服務並確認背景進程已退出、受測 repo 無任何新增或修改檔案：
   ```bash
   node ~/.claude/skills/multi-qa/scripts/cli.mjs --state <RUN_DIR>/server.json shutdown
   ```
2. 在回合最終訊息以白話呈現：核心數據（完成／缺席角色數、總群組數、真 bug 數、誤報率、探針 vs 探索比例）、每條 `CONFIRMED_BUG` 附可點截圖連結、完整報告檔連結與未驗證範圍，並詢問使用者哪些真 bug 要修或交給 `e2e-route` 固化成常駐回歸。有資料合理性軸時，「看起來不合理的地方」逐條列進最終訊息，不只放在報告。
3. 如果 Step 1 排了第二輪，就在最終訊息寫明第二輪時點，並說明是否有排程會自動觸發；沒有就寫明需要再叫起來，跨 session 沒人接手時報告標「待重測」。到時間從 Step 2 用同一份 `personas.json` 重跑，但換新的輸出目錄（例如 `--out <RUN_DIR>/round2`，截圖檔名依角色與編號，同目錄會蓋掉第一輪），模板的 `PREVIOUS_ROUND_VALUES_PATH` 填 `round1-values.json`，報告追加兩輪對照。

完成判準：背景驅動已停止、受測 repo 乾淨、最終訊息含完整摘要與報告連結；排了第二輪時，第二輪已跑完並寫進報告，或最終訊息已寫明時點與尚未跑。
