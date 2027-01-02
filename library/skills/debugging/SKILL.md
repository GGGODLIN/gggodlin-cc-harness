---
name: debugging
description: Use when encountering any bug, test failure, or unexpected behavior, before proposing fixes. Do not use for planning a feature before its spec is settled or reviewing an existing spec (review-spec).
upstream: mattpocock/skills
upstream-path: skills/engineering/diagnosing-bugs/SKILL.md
upstream-pinned: 5beb35b040e3de97e54fa9e386d7e42d15c295c2
---

<!-- 本檔在契約測試底下：bash ~/.claude/skills/debugging/scripts/tests/presentation-shape.test.sh -->

# Systematic Debugging

## The Four Phases

進入流程時先把適用階段（Phase 1 → Phase 4）建進待辦清單；不適用的階段保留並標 `skip: <原因>`（不得拿 `skip` 免除 Phase 4 必跑測試）。若轉為單一量化指標多輪調優，先轉 `Skill(hillclimb)`。

### Phase 1: Root Cause Investigation

1. **取證基本功（修前必做）**：完整讀完錯誤訊息與 stack trace、穩定重現、查近期 `git diff`/commits 與設定變動，並沿呼叫鏈反推錯誤源頭（詳見同目錄 `root-cause-tracing.md`）。

2. **Non-repro decision tree（無法穩定重現時先分類再動手）**：
   - **Timing-dependent（race）** → 加人為延遲放大視窗、記帶時間戳的事件順序、併發／高壓下重跑。
   - **Environment-dependent** → diff env／config／依賴版本，對照空／有資料的 DB 與 cache。
   - **State-dependent** → 對照單跑 vs 全套跑後的順序敏感度，查跨測試殘留狀態。
   - **Truly random** → 先在可疑路徑加 structured logging + correlation id，再等下次觸發取證。

3. **多元件邊界打點 ＋ Redact before showing（所有要呈現給使用者的指令、輸出、log、抓包與 Phase 3 證據表）**：
   - 多元件系統（如 CI → build → signing、API → service → DB）先在**每個元件邊界**記錄進出資料與環境／設定傳遞，跑一次定位哪一層斷掉再深入該元件（不直接改最後一層）。
   - Secret 值（API key／password／token／DSN 密碼段）不逐字印出，改寫**指位**（env var 名、`.env` 路徑＋行、keychain 條目名）；非 secret 部分（host／port／db 名）原樣保留。
   - 探針必印存在性不印值：`[ -n "${IDENTITY:-}" ] && echo SET || echo UNSET`（禁 `${VAR:-UNSET}`，有值時會印出原值）。
   - 帶 auth header 的抓包只引有訊號的行；遮完不足以診斷時明說並問使用者，不印 secret。

4. **Large Diagnostic Artifacts and Live Runtime Probes（單／多元件皆適用）**：
   - 大型 `.cpuprofile`、`.heapsnapshot`、trace 或巨型 JSON log 禁止直讀主對話：先派 subagent 或用腳本轉 SQLite／結構化查詢，只帶回 hotspots、retainers 與對應 `file:line`。
   - 重啟或重整會洗掉現場時，在**原故障實例**注入觀測（不開乾淨隔離設定檔冒充原現場）；自加探針每筆輸出必帶唯一實體 ID 與牆鐘時間。
   - 涉及效能量測或速度宣稱前，先讀 `~/.claude/references/verification-recipes-and-probes.md` 的「效能宣稱核驗」。

### Phase 2: Pattern Analysis

修前先找同 repo 正常運作的類似實作完整閱讀，逐項比對正常與故障版本的差異（含 middleware、設定與環境依賴），不憑空猜改。

### Phase 3: Hypothesis and Testing

1. **REFRAME + 3-5 Ranked Hypotheses（先去框架再列多假設）**：
   - **先剝除回報者的歸因框架**：移除未附證據的猜測位置／機制／元件及無據排除（「已排除 X」），完整保留所有可觀察事實（精確錯誤、stack trace、版本、路徑、時間、重現步驟、近期改動），用無機制詞重述「觀察到什麼 vs 預期是什麼」。後續假設生成以去框架重述為準，Phase 4 證據核對對回原始描述；兩者對 bug 定義分歧本身就是一個假設。
   - **測試前列 3–5 個可證偽假設並依可能性排序**（不禁用最顯眼的假設，讓它排第一），每條寫明預測（「若 X 為因，改 Y 會修好／改 Z 會惡化」）；清單至少跨兩個不同視角，單調時輪換：**hardware-eyes**（延遲／記憶體／cache／時序）、**ant-colony**（分散式競態／無中樞事件順序）、**biology**（回饋迴路／重試放大）、**speedrunner**（邊界／off-by-one／空輸入／冷門例外）。
   - **Verify-then-discuss（shape-first report）**：列出後立刻用自家唯讀工具自驗所有低成本假設，不停下等使用者排序（僅破壞性、高成本或需使用者權限的測試先停問）。討論存活假設固定先輸出形狀：`觀察到什麼 → 哪一步首次由正確變錯誤 → 根因 → 下一步`；跨三層以上元件加一行 `call tree／狀態流`。**先輸出問題形狀，再附假設表與證據表**（證據格遵守 Phase 1 Redact 規則）。
   - **左移**：每次確認根因後、選修法前，先自問：「最早在哪一步就能可靠地發現或避免這個錯？」即使首次發生，也優先選原授權範圍內能消除錯路或讓既有檢查提早抓錯的修法。若需額外規則、檢查或架構改造，沿用 Phase 4 的 `repo-guard` 門檻與授權。

2. **Bounded Same-Root-Cause Variant Scan**：
   - 根因確認後，用文字問使用者要不要跑有界同根因巡查（exact→general）；僅在明確同意後才跑（拒絕／未答／不明確直進 Phase 4）。
   - 同意後固定只跑兩輪：精確符號／錯誤樣式一次 → 相鄰 caller／同類實作一次；滿兩輪、命中 > 20 或達 10 分鐘先到即停，不擴大成全庫稽查。

### Phase 4: Implementation

**Entry check**：根因已確認但 Phase 3 同根因巡查還沒問過？動手修之前補問一次。

1. **Create Failing Test Case（修前必備）**：
   - 寫最小重現失敗測試（遵循 `tdd` skill）；無框架用一次性腳本時必開 `set -euo pipefail` 或累積 `FAIL` 計數器，禁裸 `;` 串檢或未開 `pipefail` 把 runner pipe 進 `tail`/`head`/`cat`。
   - 負向／不變量斷言（「不含 X」「狀態 Y 未變」）必先 pre-seed 受保護狀態，並用同一 matcher 配一組正向對照組證明斷言真能失敗（secret 遮罩測試用假 canary 字串）。

2. **Verify & Post-Fix Offer**：
   - 修完驗綠且未破壞其他測試後，若根因是單一產品 repo 內重複發生（≥2 次獨立事件）且可用架構／型別／lint 預防的寫碼錯，詢問一次是否呼叫 `Skill(repo-guard)` 固化（未同意不擴大修改）。

3. **If 3+ Fixes Failed: Question Architecture**：
   - 累積嘗試 ≥3 次修復仍失敗，**STOP**，禁止無架構討論就試第 4 次；檢查是否每修一次就暴露新耦合／新症狀、需大重構，或同一 workaround 跨無關檔案反覆出現／為過關反覆加違反資料所有權假設的轉型（cast／`any`）與同步鎖（合法邊界轉型與既有共享資源鎖除外）。先與使用者討論架構再動手。
   - **停手回報必附換人看的詢問**：你和使用者可能正順著同一條錯路想，所以同一則訊息用白話問一次「要不要叫一席 `/advisor` 盲審，讓沒看過前情的模型重想？」，附上你的建議與一句理由。明確同意才走 `/advisor --blind`：只給原始需求、已核對事實與硬限制，不提試過的修法與當時的判斷，席位由使用者選；拿回意見後和自己的方向並列再討論。拒絕、未答或不明確就直接討論架構，同一個問題不重問。

- 使用者回頭質疑（「是這樣嗎 / 停止猜測 / 我們卡住了嗎」）＝目前路線不成立，立即回 Phase 1 重新取證，不繼續疊修法。

## Supporting Techniques（同目錄）

`root-cause-tracing.md`（沿呼叫鏈反推源頭）· `defense-in-depth.md`（找根因後多層驗證）· `condition-based-waiting.md`（條件輪詢取代固定 sleep）。
