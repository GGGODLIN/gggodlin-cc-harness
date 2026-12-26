---
name: to-tickets
description: "Break a plan, spec, or the current conversation into tracer-bullet tickets, each declaring its blocking edges (landing in the repo's OpenSpec tasks.md or .scratch/{feature-slug}/issues/). Use when a spec or plan has converged and is ready to split into executable units — 拆 ticket / 排 task / to-tickets, or when the local pipeline reaches its ticketing stage after to-spec. Do not use for: single-step fixes too small to slice, or editing an existing ticket set (edit it directly)."
upstream: mattpocock/skills
upstream-path: skills/engineering/to-tickets/SKILL.md
upstream-pinned: fe3b143d813e0d9f0b22531e4e4c5f239745d643
---

<!-- 本檔在契約測試底下：node ~/.claude/skills/implement/scripts/tests/testing-mode-contract.test.mjs && bash ~/.claude/commands/tests/failure-mode-loop-contract.test.sh -->

# To Tickets

將已收斂的規格、計畫或對話拆成可獨立驗證的縱向切片（tracer-bullet）票組並標明 `Blocked by` 依賴邊（先讀齊來源規格／留言，沿用領域詞彙與相關 ADR）。

## Process

### 1. Draft slices, verification classes & readiness

1. **Verification-shaped acceptance items（產出答案或證據而非程式碼者）必標三類並決定排程**：
   - **Gate**：答錯會讓下游白做 → 抽成獨立前置票，block 所有依賴它的票（只貼標籤不抽前無效）。有兩種結果且決定整塊工作存廢時，當下建條件票（blocked by gate、blocking 下游），待 gate 結果決定啟用或刪除。
   - **Confirmation**：預期為 yes 但需留證 → 實作後集中一批驗，不逐票串行。
   - **Contract**：產出下游文件引用的樣本／量測 → 與 confirmation 合併，但須畫 blocking edge 確保早於引用它的票。

2. **Wide refactors 走 expand–contract（縱向切片的例外）**：跨多 package／大量呼叫點的機械重構（如改共用欄名或型別，單次修改會炸全庫）不硬塞縱向切片，改排三段：① **Expand**（新增新版與舊版並存，保 CI 綠）→ ② **Migrate**（按影響範圍／package 分批遷移呼叫端，每批 blocked by expand）→ ③ **Contract**（無舊呼叫端後刪舊版，blocked by 所有遷移批；若各批無法單獨綠則共用整合分支匯入終局驗收票）。

3. **best-of-N 留到 `/implement` preflight 單點詢問**：除非使用者拆票時點名某票走 `best-of-N`，本步不另問（由 `/implement` preflight 對解空間寬／核心模組／難回滾票提議）。

4. **核票前確認每票測試義務，不選執行順序**：每票必填 `Tests: required` 或 `Tests: waived`（沉默無效）。`required` 票寫明公開測試邊界與回歸範圍；若來源規格 `Testing Decisions` 含條件式 `P1..Pn` 不變量，將本票負責的 `Pi`、輸入域與獨立 Oracle 邊界寫入該票的 `Regression scope` 與 `Validation method`。`waived` 票只准用四個封閉代碼：`docs-only`、`generated-only`、`no-stable-seam`、`non-executable-artifact`，並在編號核票審查列出每筆豁免；僅於使用者核准後寫 `ticket-breakdown-user-approved`（自動模式開啟且有標註推薦時，依 ADR 0012 經 `decision.py` 放行並寫入自決紀錄，且於票上註明自動模式自決與決策 ID、不冒充真人核准）；後續 controller／worker 不得增改 waiver。原 TDD／回歸收尾只由 implement 開頭選本批一次，這裡不另問、不預填模式、不把回歸收尾列成 waived。

5. **Acceptance-readiness pass（進 Step 2 前）**：
   - 每條重要驗收項映射到 `Story <N>` 或 `Requirement: <title>`、寫明可觀察訊號，並由 `Validation method` 與 `Evidence required` 覆蓋；`Needs` 無法支援可行驗證時標 `blocked`（不標 `ready-for-agent`）。
   - 凡涉及非同步、後端資料、第三方或跨處共用規則，寫負向驗收前先讀 `~/.claude/references/failure-mode-taxonomy.md`，走過適用分類（先看檔頭 top-2：F1 timing、F2 data shape、F3 third-party contract、F4 external failure、F5 multi-entry drift、F6 boundaries），為規格或已知入口隱含的每個不同可觀察失敗結果補條目並標 `— Failure: Fn.m`（單條涵蓋多個耦合細項可合併如 `— Failure: F2.8, F4.2`；無對應細項才用 `— Failure: Fn`），不適用類省略。風險觸及既有行為時加 must-not-change 條目；極簡票只留一條映射驗收＋精簡驗證。
   - Done when: every important criterion is traceable and observable, no applicable probe class has an uncovered distinct failure outcome implied by the current spec or known entrypoints, applicable non-regression behavior is present, and every ready ticket has feasible validation and evidence.

### 2. Quiz the user

以編號清單呈現每票：**Title**、**Blocked by**、**What it delivers**、**Tests**（`required`＋邊界／回歸，或 `waived`＋封閉代碼，非執行模式）、**Validation**（方法／證據／來源映射及任何 blocked 項）。詢問粒度、blocking edges 是否正確、有無須合併或再拆，迭代至使用者核准後進 Step 3（自動模式開啟且有標註推薦時，依 ADR 0012 經 `decision.py` 放行並寫入自決紀錄）。

### 3. Land the tickets

- **有 OpenSpec 骨架**（存在 `openspec/AGENTS.md`、`openspec/changes/` 或 `openspec/specs/`）→ 依 blockers-first 寫入 `openspec/changes/<change-name>/tasks.md`（每票 `## <NN> — <title>` 含下方欄位），檔尾必加空白 `## Verification Log`。
- **無 OpenSpec 骨架**（無 `openspec/`，或僅有 `domain-modeling` 的 `decisions/`／`glossary*`）→ 每票獨立寫 `.scratch/<feature-slug>/issues/<NN>-<slug>.md`（`01` 起編，禁合併單檔）。
- **交接前用 parser 驗欄位一次**：跑 `MATT_TDD_ROOT=$(mktemp -d) node ~/.claude/skills/implement/scripts/tdd-policy.mjs init --session check --run check --tickets <canonical-ticket-set>`（scratch 傳 `.scratch/<feature-slug>/issues/`，OpenSpec 傳 `tasks.md`），僅驗欄位不當正式 run 或開工批准；非 0 照錯誤修正（舊 `TDD:` 欄位族仍相容但單票不能混用兩族），確認印出 `ticket_count` 等於核准票數。
- 禁關閉或修改父 issue／Asana 卡片（卡片是卡層 SSOT，票組是 plan 層產物）；依 frontier 交給 `/implement` 執行。
- 避寫易過時的檔案路徑與程式碼片段（例外：prototype 產出比散文精確的決策片段如 state machine／schema 可精簡內嵌並標註來源）。

<local-ticket-template>
# {{NN}} — {{Ticket title}}

**Parent (optional):** 父 issue 標題與追蹤器連結（來源非既有 issue 時省略）。
**What to build:** 使用者視角端到端行為（非分層待辦清單）。
**Blocked by:** 依賴票號／標題，或 `None — can start immediately`。
**Status:** `ready-for-agent` 或 `blocked — validation method unresolved`
**Needs:** 驗證前置資源（真帳號／VPN／dev server／瀏覽器／同事回覆），或 `None — a worker can check every item unaided`。
**Validation method:** 覆蓋全部重要驗收的最小可行檢查
**Evidence required:** 證明通過的確切可觀察輸出／狀態／收據
**Tests:** `required` or `waived`
Required →（每欄獨立成行，行首須為 `**欄名:**`）：
**Test seam:** 公開觀察邊界
**Regression scope:** 需維持行為與不可改壞既有行為（引驗收來源，不鎖實作細節）
Waived →（每欄獨立成行，行首須為 `**欄名:**`）：
**Test waiver:** `docs-only` | `generated-only` | `no-stable-seam` | `non-executable-artifact`
**Test waiver approved:** `ticket-breakdown-user-approved`
- [ ] {{Observable acceptance criterion}} — Source: {{Story N | Requirement: title}}
</local-ticket-template>
