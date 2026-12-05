---
name: hackathon
description: "黑客松與開發者競賽（Devpost/Kaggle/LabLab/DoraHacks/Web3）的全程或中途總控流程。Use when /hackathon、規劃或推進已定題比賽的規格、拆票、部署與交件合規健檢。Do not use for 非競賽一般開發（brainstorm/to-spec/implement）或純平行發想點子（multi-ai-ideate）。"
---

<!-- 本檔在契約測試底下：bash ~/.claude/skills/hackathon/scripts/tests/hackathon-contract.test.sh -->

# Hackathon End-to-End Conductor (`hackathon`)

一般工程流程（`to-spec` → `to-tickets` → `implement`）以「本機測試全綠」為主要完成信號，因此黑客松特有的致命斷點——新雲端專案已停用舊模型回 `404`、雲端部署拒絕預覽版權限、測試沙盒負餘額、重現 Notebook 在空目錄缺檔、公開倉庫誤推 `.scratch/`，以及比賽後台「私密評審欄位」與 GitHub 脫節——在離線替身測試下全都呈現綠燈，直到送件後才在評審端爆開。

本 skill 不複製既有開發工具鏈，而是作為輕量協調層：零參數呼叫時自動依當前脈絡與倉庫狀態接手，用「第 01 票真雲端探針 Gate」與「末票無本機 `.env` 正式站實測」從頭尾包夾既有 `/to-spec` → `/to-tickets` → `/implement`，並在最後串接門面資產、公開庫衛生腳本與外部比賽後台雙軌完封。

## When to Use / Do Not Use

- **Use when**：使用者輸入 `/hackathon`、要求「開打這場黑客松」「帶我跑黑客松流程」「規劃黑客松從規格到交件」「檢查黑客松交件有沒有漏／合規健檢」，或在已選定參賽題目後準備進規格、拆票、雲端部署與外部比賽後台送件時。
- **Do not use for**：非競賽的一般個人或公司專案開發（直接走 `brainstorm` / `to-spec` / `to-tickets` / `implement`）、尚未決定推進實作而只想單純平行發想點子（直接走 `multi-ai-ideate`）、或製作非參賽的一般產品發布片。

## Process

### Stage 0. 零參數現況對位與賽道判定（Context-Aware Entry）

不要求使用者輸入階段參數。從當前對話與目標目錄既有產物（`git log`、`.scratch/*/spec.md`、`.scratch/*/issues/`、部署設定、`devpost/` 或 `writeup/`）自動判斷：
1. **賽事型態**：標定 **Track A（開放命題產品／工具賽，如 Devpost / LabLab / Web3 專場）** 或 **Track B（固定命題演算法／Agent／論文賽，如 Kaggle）**。
2. **當前落點**：找出第一個尚未完成的階段（Stage 1～5），用一句白話向使用者確認理解與切入點，已完成的前置階段直接跳過不重跑。

**Done when**：已在對話中標明 `Track A` 或 `Track B`、目前切入階段編號（Stage 1～5）與待確認的範圍邊界。完成後接對應的 Stage 1～5。

### Stage 1. 選題、真環境可取得性與時間分界守門（Feasibility & Provenance Gate）

1. **選題接力**：若尚未選定參賽題目，呼叫 `Skill(multi-ai-ideate)` 產出候選並等使用者拍板選題；若題目已定則直接進入第 2 點。
2. **免費真環境可取得性盤點**：逐一核對構想依賴的雲端服務、指定模型代號、專屬編譯器（如商業授權 SDK）、硬體機密運算（TEE）或鏈上測試網，在現有或免費免綁卡帳號下是否真能開通。拿不到真環境的能力當場縮減宣稱或移除不符的加分賽道（如無真 TEE 就不勾 `privacy`），不留到實作時用本地假替身硬湊。
3. **Git 時間線與模板分界清查**：若倉庫已存在，執行 `git log --reverse --format='%h %ai %s'` 比對官方徵件起算時刻。若含開門前的早期原型提交或官方 starter 模板提交，保留真實 git 歷史（改寫或洗白提交時間會踩資格審查紅線），改在規格、README 與後台私密表單誠實列出 commit SHA 分界與徵件期內的新增實作範圍。
4. **提前抄出外部後台必填欄**：在寫規格前先讀完官方規則頁與交件表單（含 Devpost `Additional info` 私密題目、Kaggle 提交格式與討論區分享規定、或鏈上報名 JSON 欄位），列出所有必填欄位（如真實 `App ID`、市集安裝連結、開源授權檔網址、影片秒數上限）。
5. **進規格前的早期打槍審查停點（`/review-brainstorm` Gate）**：`multi-ai-ideate` 擅長發散點子但容易順著入選方案自我合理化，直接寫長篇規格可能把工時花在有現成輪子或配額爆表的死路上。若本題在當前對話與 `.scratch/` 內尚未跑過也未明確跳過 `review-brainstorm`，在進入 Stage 2 前停下來問使用者是否先執行 `Skill(review-brainstorm)` 做 6 席零記憶打槍審查（等使用者回覆執行或跳過後再前進；若選擇執行，收斂拍板結論後再帶入規格）。

**Done when**：題目已定、每項外部依賴皆確認可取得真環境（或已砍除無法兌現的賽道宣稱）、既有 git 提交時間分界已查清且零歷史改寫計畫、外部後台公開與私密必填欄位清單已列齊，且已完成 `/review-brainstorm` 詢問停點（已執行完畢或使用者明示跳過）。完成後接 Stage 2。

### Stage 2. 賽規硬約束鎖入規格（Rule-Bound `/to-spec`）

若從 Stage 0 中途切入 Stage 2 且本題尚未問過或跑過 `review-brainstorm`，先補問 Stage 1 第 5 點停點並取得回覆，再呼叫 `Skill(to-spec)`。呼叫 `Skill(to-spec)` 合成規格時，將以下四條競賽不變量寫進規格需求（讓後續拆票與 `/review-implement` 自動守門）：
1. **指定技術必在正式主路徑**：規則要求的官方 SDK、跨行程沙盒或鏈上合約必須在正式站與提交產物的主路徑實際執行，不可只寫在 README 而執行期退回記憶體 Map 或同行程模擬。
2. **即時與預錄收據誠實分標**：內建免設定範例供評審一鍵體驗時，介面徽章與收據必須明確區分真雲端／鏈上即時回應（如 `LIVE`）與離線確定性重播（如 `DETERMINISTIC_REPLAY` / `SEEDED_FIXTURE`），缺少憑證時明確揭露而不偽造即時成功。
3. **評審真實入口對位**：證據與導覽直接落在該場評審或自動評分器實際打開的入口材料（Track A 為公開線上站＋影片＋後台表單；Track B 為獨立重現 Notebook／`submission.zip`＋Writeup）。
4. **條件式屬性測試（Conditional PBT）**：核心邏輯符合純函式狀態機、金額／配額分攤守恆、編解碼 round-trip 或冪等合併時，依 `to-spec` 規則寫入 `P1..Pn` 不變量與獨立 Oracle。

**Done when**：規格檔已依 `to-spec` 落檔，且上述四項競賽約束與後台交付物皆有對應的明確需求條目。完成後接 Stage 3。

### Stage 3. 頭尾真環境雙守門拆票與實作（Sandwiched `/to-tickets` & `/implement`）

呼叫 `Skill(to-tickets)` 拆垂直切片票時，嚴格區分 `Blocked by:`（填前置票號）與 `Needs:`（填真實雲端帳號、API 金鑰、測試網或本機工具鏈，讓 `/implement` 預檢在派工前實測探針），並強制包夾頭尾兩張真環境守門票：

1. **Ticket 01 — `[Gate]` 真實雲端／鏈上最小探針票（阻擋後續整合票）**：
   - `Needs:` 明確列出目標雲端專案／開發者空間帳號（注意避開日常瀏覽器已登入的公司帳號，個人參賽一律走個人帳號）、強制安全驗證（如 App Check / Attestation）、指定 SDK 或測試網水龍頭。
   - **驗收條件**：完成真實雲端專案／App 註冊或測試網合約部署，並打通 1 次最小即時推論／鏈上狀態轉換與未授權攔截測試（讓停用模型 `404`、禁用預覽權限或沙盒餘額不足在第 1 票當場爆出並修妥）。
2. **中間核心與介面票**：
   - 實作領域核心、錯誤處理與自動化測試。
   - 若為 **Track A** 且包含前端網頁工作台 UI，依 context 裡已有的專案指示與分工慣例，將前端頁面設計與實作透過 `agent-dispatch`（先取得當次派工同意）交由 **Opus 5.5 Max Herdr worker** 執行，不交給非 Opus 模型硬刻介面。
3. **最後一張實作票 — 無本機 `.env` 正式環境端到端實測票**：
   - **Track A**：部署至正式公開網址（如 Vercel / Render / Cloud VM / Forge `production` 並開啟公開安裝連結），在不依賴本機 `.env.local` 下實測線上真雲端／真合約回 `HTTP 200`（不接受用「或單行本機啟動腳本」替代正式站驗收）。
   - **Track B**：在完全隔離的空白暫存目錄（模擬 `/kaggle/working` 無本地儲存庫環境）或透過雲端 Kernel 實跑重現 Notebook／提交包至 `COMPLETE`，確認零 `FileNotFoundError` 與資源超限。

拆票經使用者核准後，呼叫 `Skill(implement)` 跑完實作、程式碼審查與 `/review-implement` 收尾。

**Done when**：票組含頭尾真環境守門票、每張票的 `Needs:` 皆填真實外部環境前置而非票號、`/implement` 全數票與正式站／空目錄實測皆已通過。完成後接 Stage 4。

### Stage 4. 賽道分流門面與展示資產（Showcase & Writeup Assets）

- **Track A（開放產品／工具賽）**：
  1. **演示短片**：若尚未製作影片，經使用者當次派工同意後以 **Opus 5.5 Max Herdr worker** 製作動效配音展示片，片長嚴格壓在官方上限內，上傳公開或無密碼 Unlisted 連結並實測可播放。若賽規明寫評審**不 clone／不執行專案、改以影片檢視完整端到端流程與設計過程**，善用上限（如 3 分鐘上限配 `2–3` 分鐘完整實操與設計解說）；其餘一般宣傳片於 3 分鐘上限時控制在 `45–60` 秒內，絕不超秒。
  2. **零破圖送件稿與圖庫**：擷取 3～5 張高解析度實機截圖，撰寫獨立於工程 README 的 `devpost/DEVPOST_SUBMISSION.md`（或對應平台文稿）——首屏先講清解決誰的痛點、為何值得存在與核心互動，再補技術細節；補齊官方規定的必寫段落（如 `Who it's for`），並為圖庫重要截圖準備一句人話圖說。所有內嵌圖片與檔案連結一律使用完整 `https://raw.githubusercontent.com/<owner>/<repo>/main/...` 絕對網址，不使用根相對路徑 `/docs/...`。
- **Track B（固定命題演算法／Agent／論文賽）**：
  1. 除非規則要求否則不拍宣傳片；整理本地與線上消融數據表（極小檢定 $p$ 值保留科學記號如 `3.73e-9`，不用 `round()` 截成 `0.0`），確認論文／Writeup 字數與頁數低於上限，並核對內文函式名、重試參數與圖表數字完全一致。

**Done when**：對應賽道的展示影片／圖庫或重現 Notebook／論文資產皆已產出並完成長度、字數與絕對連結核對。完成後接 Stage 5。

### Stage 5. 公開庫衛生掃描、外部後台雙表單同步與獨立完封簽核（Portal Sync & Final Verification）

1. **執行公開庫與文稿確定性衛生掃描**：
   ```bash
   python3 ~/.claude/skills/hackathon/scripts/pre-submit-hygiene.py --repo <專案絕對路徑>
   ```
   若回傳任何 `FAIL`（缺根目錄 `LICENSE`、`.scratch/` 被追蹤入庫、殘留 `/Users/...` 本機路徑、疑似金鑰或公開除錯 Token 字面量、送件稿含會 `404` 的相對路徑連結、或未推送至 `origin/main`），先全數修妥並重跑至 `SUMMARY: PASS`。
2. **外部比賽後台全欄位同步**：如果準備建立或更新 Devpost、Kaggle 或鏈上黑客松外部後台，就在填寫表單前讀 [references/portal-checklists.md](references/portal-checklists.md)。依該清單同步更新**公開展示頁**與**私密評審表單（`Additional info`／安裝連結／真實 App ID／commit 時間分界／Kaggle `Submitted!` 狀態與規則 3.6.b 討論區貼文）**，並留存送件完成截圖。此後若程式碼、網址或模型名稱有任何異動，必須同步回頭更新外部後台雙表單。
3. **獨立 `task-verifier` 完封簽核與凍結**：派出唯讀 `task-verifier` subagent，附上官方規則原文、公開 GitHub 網址、線上正式站／雲端 Kernel 網址、**渲染後的外部公開提交頁網址**（讓 verifier 直接檢查公開頁有無破圖、404 連結、未渲染 LaTeX、漏寫官方必交段落或無圖說截圖）與私密表單已填欄位摘要，逐條實測驗證 `VERDICT: PASS`。如果賽規明寫有 AI 初篩或評審會 clone／執行 repo，一併請 verifier 在隔離目錄依 README 核對關鍵量化宣稱與乾淨啟動流程；通過後於截稿鎖死前凍結倉庫不再改動。

**Done when**：`pre-submit-hygiene.py` 輸出 `SUMMARY: PASS`、外部比賽後台公開與私密欄位均已同步並截圖確認為已正式送出狀態、獨立 `task-verifier` 回傳 `VERDICT: PASS`。

## 踩過的坑

- 歷史踩坑紀錄已收斂為上方規則並歸檔於 [LESSONS.md](LESSONS.md)。
- Self-Verify 評估（2026-11-13）：本 skill 為跨階段協調流程，且 Stage 5 已由確定性腳本 `scripts/pre-submit-hygiene.py` 與帶實測工具的 `task-verifier` 驗證雲端真況，故不重複加唯讀 `skill-verify-auditor`。
