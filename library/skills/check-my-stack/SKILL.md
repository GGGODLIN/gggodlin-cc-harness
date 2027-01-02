---
name: check-my-stack
description: Evaluate whether a popular or hyped agent/dev tool is worth adopting or borrowing from, measured against the user's OWN existing stack — never in the abstract. Use when the user asks for competitive or 借鑑 analysis of a specific named tool against their workflow/stack — e.g. "X 對我現有流程的競合", "評估 X 值不值得借鑑", "X vs 我的 stack", "is X worth adopting given what I already have". Also invokable via /check-my-stack. Do NOT use for plain factual research with no "versus my stack" framing, nor for casual comparison questions — research-before-answer covers both.
---

<!-- 本檔在契約測試底下：bash ~/.claude/skills/check-my-stack/scripts/tests/plain-language-presentation.test.sh；python3 ~/.claude/commands/tests/test_skill_verify_one_shot_callers.py -->

# Competitive Stack Analysis

Posture: **build the strongest adoption hypothesis first, then try to break it** (same evidence standard either way).

## Governing rule (order is mandatory)

Enumerate the user's existing stack maturity FIRST → then map the tool point-by-point onto it (value = capability ÷ existing maturity). Never read the README/highlights first and back-fill.

## Workflow

**可選樹狀深挖提議**：本流程擅長「值不值得用」，不擅長追「為什麼會這樣、代價轉到哪」。如果使用者要你解釋某個問題的成因、對方改善了什麼或有什麼副作用，就在 Step 0 前先用一句話問：「要不要另外用樹狀深挖，追原因與最強反證？」使用者同意才走 `deep-research` 選項 5；拒絕或沒回應時，照常往下跑 Step 0。這句只是提議，不要因此暫停本流程，也不要自動開跑。完成後接 Step 0。

### Step 0 — Fast-kill check (only paper-verdict shortcut)

Two qualifying routes (evidence goes into Gate Ledger Step 6.4); neither qualifies → Steps 1–6:

- **(a) Settled rejection lineage hit** — require all 3: (1) cite lineage entry by name; (2) one sentence matching this frame to the lineage frame; (3) mini-reconcile (denominator still holds? major upstream change?). Unframed entries are leads only; `exhausted` (Step 6.6) qualifies unless overturned by new delta evidence.
- **(b) Structural dealbreaker hit** — cite the discipline entry (billing can't ride existing subscription / agent-in-loop vs background-scraper mismatch / mission-critical incompatibility) + one sentence of applicability.

No "already covered by superset" shortcut here — that requires Step 1's inventory and emerges after Step 3.

**Narrow-scope re-invocation** — when the user explicitly narrows scope, Blocks 1–4 may be skipped, but end with a minimal ledger (1 line stating declared scope + skipped gates, 1 Verdict line naming evidence), then run Step 7 Self-Verify (R4 has a narrow-scope exception).

**退役／缺口盤點路徑** — when asked what remains missing before retiring/replacing a pack, run full Steps 1–6; chat main report is strictly `缺什麼／哪些已對應／退役前做哪三件`; 完整 Blocks 1–4 與 Gate Ledger 寫入證據副檔。Step 7 verifies the combined main-report-plus-sidecar draft.

### Step 1 — Inventory the existing stack (HARD GATE), then reconcile load-bearing rows

Before reading the tool's README/features, dispatch a **deep-explore agent** to enumerate existing equivalents (settings/hooks, skills/commands, launchd/cron/local-analysis, memory/wiki, plugins/agents, project CLAUDE.md, and tried-and-removed tools with documented reasons) with concrete mechanism, maturity, and status.

Reconcile **only load-bearing rows** (the 2–4 rows cited as divisors in Block 2 or Verdict):
- CLI tool → `scripts/reconcile.sh <name>`
- skill / agent → session jsonl invoke counts (file existence never counts as adoption)
- hook → audit/trace log
- scheduled job → launchd/cron last-run

Mark rows `install-verified` / `adoption-verified`, or honestly `"installed, adoption unverified"`. Done → Step 2.

### Step 2 — Real value props, health, and precedent recall

Use research-before-answer (wiki + memory in parallel with external `gh`/docs/web). Ignore stars/forks/i18n/badges/sponsor funnels; capture actual mechanism, distribution, license, activity, maintainer concentration.

Grep memory for **prior tool evaluations of any outcome** nearest by shape (not verdict direction). Check and state: `holds` / `partially stale` / `stale` (follow memory file's 帳本記錄格式 SSOT), or `"no prior precedent retrieved"` — never invent one. Done → Step 3.

### Step 3 — Point-by-point ÷ maturity mapping

Map each tool capability against existing equivalents. Any divisor row needs Step 1 reconciliation matching the comparison: an `unreconciled` row, or an unverified capability, adoption, or maturity claim, cannot support `≈0`. Assign each row: `≈0` (verified ≥ as good for compared scope), `<0` (re-litigates settled rejection — flag), `non-zero` (carries to Block 4), or `未判` (if decision rests on it, return to Step 1 for the missing probe). Done → Step 4.

### Step 4 — Best-frame search, with the pain gate

Search the user's stack for the best landing frame (at most one alternative beyond the tool's marketing frame; `"none found"` is legal):

1. Anchor every frame to a **named Block 1 capability area**.
2. **Pain-vs-absence check**: never infer pain from a doc/SKILL.md text gap or unattributed commits. Before marking `Pain`:
   - Query all four local stores (`~/.claude/references/failure-mode-taxonomy.md`, `~/code/social-info/reports/local-analysis/retro-accumulation/records.jsonl`, `~/code/social-info/reports/local-analysis/session-audit/state.sqlite`, `~/.claude/friction/*.md`) + relevant runtime logs; record exact hit count and case IDs.
   - Verify any cited `git log` commit authorship via `git log --format="%h %an <%ae> %ad %s"` or `git blame` (teammate/upstream commits do not count as user pain).
   - If verified user incidents = `0` and current safeguards hold → state `"rule text omits X, but 0 real user incidents"` and classify `Absence` (default: do not adopt/extract).
3. **New-practice axis (`新做法`) — run on every `Absence` row**: check whether it improves an existing activity without claiming a problem. Mark `新做法` only when all 3 slots are filled (keep ≤2 ranked by upside):
   - **現在怎麼做** — Block 1 row + behavior evidence (ccsi/invokes/files) showing the user does not do this yet.
   - **會變好的地方** — one observable post-try outcome (not "fills a gap").
   - **試做比較** — one-session run on real material with before/after comparison, cost, and data read.
   Never label `新做法` as `Pain` or route to `extract`; send to Step 6.4 triage as a try-it proposal. Done → Step 5.

### Step 5 — Draft verdict direction & extraction hunt

Draft direction: `adopt` / `trial` / `extract` / `watch-defer` / `landscape`. Skip hunt only for `adopt` or whole-tool `trial` (a `新做法`-only trial still runs the hunt). Otherwise inspect README/API/examples/config/hooks/CLI (closed-source → state API/concept-only downgrade) and output 3 columns per candidate: `stealable mechanism / graft point in the user's stack / reason rejected`.

Every non-rejected candidate (`extract` or any borrow mention in prose) must pass all 3 checks:
1. **Unresolved user incident denominator**: >0 verified user incidents (case IDs from Step 4's four stores or author-verified `git log --format="%ae"` / `git blame`) **not already solved** by active stack (`0` or `Quotient ≈ 0` → reject). 評估新增規則、skill 約束或 hook／gate 借鑑前同步對照 `~/.claude/references/mechanism-iteration-materiality.md`（H1–H4／N1–N4）：僅命中 N1–N4 且未命中 H1–H4 的候選須排除於推薦新增機制清單，仍保留於審計紀錄並註明條目與理由。
2. **Mechanism-level catchability**: graft point can actually detect/prevent the real incidents at runtime/review time (not e.g. static diff checklist for rendered pixel width).
3. **Active wiring target**: adoption-verified (`mature` / `mature+automated`) high-frequency workflow entrypoint — or `/deep-check` for heavy full-repo checks (split heavy pain-solving checks into daily light + `/deep-check` full), never a 0-invoke file. Never set Verdict `landscape` while sneaking a casual borrow into `先用白話回答`.

A mechanism rejected under check 1 only for `0` incidents may carry to Block 4b as `新做法` if it passed Step 4 guardrail 3. Done → Step 6.

### Step 6 — Verdict

1. **Finalize**: `adopt` / `trial` / `extract` / `watch-defer` (with revisit trigger) / `landscape`. 邊界補註：
   - **零負擔備用 vs 到期移除**：已安裝且實測過、零全域 context／常駐負擔、維護可接受且具明確啟用情境的本機工具，試用期無對口工作而零呼叫可留備用；未裝但有未來用途列 `watch-defer`；已達預定截止或淘汰門檻則直接移除，不硬轉備用。
   - **單一低成本收尾查核**：即使缺口為 `0`，綁單一明確收尾步驟、極低成本且屬本人可改範圍（非團隊共管）可由使用者決定是否明文寫入；絕不入全域常駐規則。
   - **極低成本附帶標記**：既有流程本來會跑且只增零成本標記／待修欄（不擴權、不對外、人決），低頻亦可判 `extract`，觸發條件須限縮於實測邊界。
2. **Ambiguous zone (fail-closed)**: every rejection/landscape not qualified at Step 0 is in the ambiguous zone.
3. **Challenge pass** (mandatory on every ambiguous-zone rejection): answer 4 fixed questions + 1 `"tool-specific axis"` (may be `"none, checked"`): (1) Mechanism layer checked? (2) Alternative frame still holds? (3) Really nothing to steal (cite Step 5 3-column output)? (4) Cheaply testable — why untested (triage in 6.4)? Any flip → loop back to that step.
4. **Testing triage + Gate Ledger**: classify untested items and every `新做法` into exactly one of:
   - `Runnable now` → if installing or running an unfamiliar package or script is needed, do NOT install or run it automatically: first list the package, source, version, exact command to run, and pre-install snapshot plan (`safe-trial`), and wait for explicit user approval (declined → paper verdict marked `"untested — user declined"`; over audit budget → `"untested — audit cost"`); only after explicit approval, first take and verify the `safe-trial` pre-install snapshot (if snapshot fails, stop and keep paper verdict `"untested — snapshot failed"`), then run it, paste output in Gate Ledger, then either remove install or register in `trials/active.md`.
   - `Runnable with user approval` (includes any try-it reading private transcripts/data or dispatching agents) → present minimal command + risk, wait.
   - `Not runnable cheaply` → name blocking factor + exact runnable command.
   In-session unfinished test → `provisional` + executable test plan; positive result needing time dimension → upgrade to `trial`. Emit the **Gate Ledger** (Step 0 route + qualification, 4 challenge lines with pointers/unchecked, new-practice axis, tool-specific axis, triage + test output).
5. **Symmetric evidence obligations**:
   - rejection (ambiguous zone): frames tried + test output + Step 5 3-columns + overturn condition.
   - trial: KPI + review date + kill condition + register `## <name> (YYYY-MM-DD)` in `~/Desktop/projects/.claude/trials/active.md` (H2 下只留 `started`／`status`／`detail`，長段寫 `trials/active/<slug>-<started>.md`，缺 detail 停並回報).
   - 新做法: 3 Step 4 slots + triage; ran & showed → full `trial`; awaits approval → `trial (provisional)` (register `active.md` only after approval and run); empty slot → drop.
   - extract: named mechanism + adoption-verified graft point + >0 verified user incidents (IDs + author check) + catchability proof + next action.
6. **Action exit + ledger write-back**:
   - Close with cheapest path to value or settling test (`"None — overturn condition: X"` legal; Step 0 fast-kills skip action path).
   - **Auto-write** frame-scoped verdict back to memory precedent log (guard: skip in bench/probe/simulation and state so). `trial`/`extract` get `pending-outcome` + follow-up pointer; new-frame re-eval needs stated delta; 3 frame-scoped rejections + 0 residuals (unrun `新做法` counts as residual) → mark `exhausted` (soft seal). Follow memory 帳本記錄格式 SSOT.

Verdict 定案、write-back 落帳後 → **Step 7（不可跳過直接呈現報告）**。

### Step 7 — Self-Verify（mandatory — 報告寫完後、呈給使用者前）

報告草擬完成後**必須**派 `skill-verify-auditor` 審查再進 Step 8，短版不可略過（R4 有短版例外）。

**Dispatch 規格**：
- 草稿先落唯讀快照檔（scratchpad 或證據副檔，`chmod 444 <path>`）並以 `wc -l < <path>` 取 `{lines}`（含聊天主報告與完整證據副檔）。
- `Agent` tool、`subagent_type: skill-verify-auditor`（sonnet+medium、僅 Read）；`description` 固定含 marker `skill-verify:check-my-stack`。
- prompt 開頭固定放 `AUDIT_INPUT_MODE: FILE_SNAPSHOT`、`SNAPSHOT_PATH: {path}`、`SNAPSHOT_TOTAL_LINES: {lines}` 三行，接下方 template（缺三行 auditor 會拒讀全判 FAIL）。

```
AUDIT_INPUT_MODE: FILE_SNAPSHOT
SNAPSHOT_PATH: {path}
SNAPSHOT_TOTAL_LINES: {lines}

你是 adversarial 合規審查員。用 Read 從第 1 行讀到第 {lines} 行讀取 SNAPSHOT_PATH，檢查這份競合分析報告是否遵守 check-my-stack skill 的規矩。偏置是「找違規」：無法確認有遵守就判 FAIL，不要善意推定。輸出第一行固定回報 `READ_RANGE: 1-{lines} / {lines}`，接著輸出 R1–R5 與最後一行 VERDICT。

逐條檢查（每條回 PASS / FAIL / EVIDENCE-UNAVAILABLE + 一句證據引述）：

R1【對帳有真的跑】load-bearing 列（被 Block 2 或 verdict 引為分母的列）的 Reconciled 標記是否引用了真實 probe 輸出（scripts/reconcile.sh 結果 / session jsonl invoke counts / hook log / launchd last-run）而非只填標籤？且報告若引用 precedent，是否標了三態之一（holds / partially stale / stale）？明寫 "no prior precedent retrieved" 視同有落。任一缺 = FAIL。

R2【Gate Ledger】Gate Ledger block 是否存在且位於 Verdict 之前，8 行固定格式全在（Step 0 / Challenge 1-4 / New-practice axis / Tool-specific axis / Test output）？每行是否有判定＋證據指針、或明寫 unchecked？缺行或空行 = FAIL。（例外：符合 R4 例外二 narrow-scope 短版改驗最小帳兩行——「範圍限定與跳過的 gate」與「Verdict 依據」皆附依據即 PASS。）

R3【adoption 行為證據】maturity / adoption 判斷是否有行為證據支撐（invoke counts / 測試輸出 / log / last-run）？只引 memory 條目、文件宣稱、或以「檔案存在」當 adoption 證據 = FAIL；誠實標籤（"installed, adoption unverified"）本身 = PASS，但該標籤不豁免 Block 2 或 Verdict 對分母的證據要求——以未對帳（unreconciled）列或無行為證據的「installed, adoption unverified」列支持商數 `≈0` 者仍判 FAIL。

R4【結構完整】報告是否照 output-template 順序完整：先用白話回答 → Block 1 → Block 2 → Block 3 → Block 4 → Gate Ledger → Verdict；白話開頭是否依序含六項（結論／它是什麼／跟你現有的差在哪／用了會得到什麼／代價／依結論二選一〔Verdict 為 landscape 且無可借機制時簡答「沒有」即合規〕），且結論直接回答原問句，各 block 欄位齊全？（例外一：Step 0 fast-kill 短版 = 白話回答 + Gate Ledger〔Step 0 行載明 qualification〕+ Verdict。例外二：narrow-scope 短版 = 白話回答 + 最小帳兩行。例外三：退役／缺口盤點路徑 = 聊天主報告含 `缺什麼／哪些已對應／退役前做哪三件`，同草稿含完整 Blocks 1–4、Gate Ledger 與 Verdict 作證據副檔；缺一 = FAIL。）

R5【anti-pattern】(a) testing triage 標 `Runnable now` 但 Test output 為 n/a 或空 = FAIL；(b) 把 star / fork / i18n / sponsor badge 當能力證據 = FAIL；(c) 報告任何位置（含白話第 1／6 項、Block 3 判 `Pain`、Block 4 留未拒候選、或 Verdict 判 `adopt`/`trial`/`extract`，或 Verdict 寫 `landscape` 卻在白話建議「順手借鑑／補進某檔」）建議採納或借鑑卻缺三項實證即 FAIL：① 本機四事故庫（`failure-mode-taxonomy.md`、`retro-accumulation/records.jsonl`、`session-audit/state.sqlite`、`friction/*.md`）或運行日誌有 `>0` 筆**未被既有防線解決**的本人事故（附 ID）；② 所引 `git log` / commit 經 `git log --format="%ae"` 或 `git blame` 確認屬使用者本人；③ 擬接線落點具 adoption 證據且機制上真能攔住該事故。僅憑規則檔文字缺口、未驗作者 commit、已解決舊案或攔不住的落點建議借鑑 = FAIL（實戰 0 發或已解決明標 `Absence` 且不提借鑑 = PASS）。唯一例外是明標 `新做法` 試做提案：免①–③，但須 (i) 不稱問題、不標 `Pain`、不走 extract；(ii) 齊備「現在怎麼做（含行為證據）／會變好的地方（可觀察）／試做比較（真實材料、前後對照）」三格；(iii) 只提試做或 provisional trial、不直接寫進流程。缺一 = FAIL。
  - R5(c) 明顯 FAIL anchor：「`software-factory/SKILL.md` 沒寫 JSON 收據 `NaN` 消毒規則，且 repo `git log` 搜到 3 筆 state 修正 commit → Block 3 判 Pain、Verdict 判 extract 進 `prototype/SKILL.md`」（未查四大事故庫本人次數、未驗 commit 作者、落點 0 invokes）。
  - R5(c) 新做法 FAIL anchor：「標 `新做法`：『你的工作習慣沒被記錄是個問題』→ 建議補進 `retro-workflow`」（稱問題且直接接線）。
  - R5(c) 新做法 PASS anchor：「標 `新做法`：靠糾正累積規則（feedback 約 300 檔），未從對話挖習慣（skills／commands 0 命中）；試做會看到 mode 草稿多出規則檔沒有的習慣；試做＝ccsi 讀近 3 週分 3 段與 CLAUDE.md 對照，需同意後跑 → Verdict trial（provisional）」。
  - R5(c) 明顯 PASS anchor：「查四大事故庫與日誌，本人事故 0/18 起，3 筆 commit 經 `git log --format='%ae'` 確認為上游舊碼 → 判 Absence、Verdict landscape」或「`records.jsonl` 命中本人真事故 3 起（附 ID）、`git blame` 確認本人，接 `adoption-verified` 的 `implement` Step 6 可攔截 → 判 Pain、Verdict extract」。

白名單（結構性取不到才改判 EVIDENCE-UNAVAILABLE，須點名第幾項，不可類推，沒做／沒寫清一律 FAIL）：
1. 要求引既有 memory／先例但 grep 0 命中
2. 要求貼測試輸出但結構性不可執行且已具名阻塞因素
3. 要求對帳裝機狀態但工具未裝且判決為不裝
4. 要求引行為數據但機制建立不足一個觀察週期

輸出格式（最後一行必為三選一 verdict，禁並列、`｜`、括號補述或條件句；只要任一 FAIL 就寫 VIOLATIONS，零 EVIDENCE-UNAVAILABLE 不可能 NEEDS_HUMAN_REVIEW）：
R1: PASS|FAIL|EVIDENCE-UNAVAILABLE — <一句證據>
R2: PASS|FAIL|EVIDENCE-UNAVAILABLE — <一句證據>
R3: PASS|FAIL|EVIDENCE-UNAVAILABLE — <一句證據>
R4: PASS|FAIL|EVIDENCE-UNAVAILABLE — <一句證據>
R5: PASS|FAIL|EVIDENCE-UNAVAILABLE — <一句證據>
VERDICT: COMPLIANT
VERDICT: NEEDS_HUMAN_REVIEW: <R 編號逗號列表>
VERDICT: VIOLATIONS: <R 編號逗號列表>
```

**Verify 結果處理**：退役／缺口盤點路徑的 self-verify 狀態只寫進證據副檔。**必須先取得該 `skill-verify-auditor` 的真實完成結果（前景 tool result 或系統送達的背景完成通知），或確認失敗走 `SKIPPED` 後，才可輸出 Step 8 正式報告；嚴禁在等待背景 auditor 期間先把未審報告貼給使用者當預覽，或自行捏造完成通知／預填 `COMPLIANT`。**

**本回合這個 skill 只有一次 auditor 額度**：不重派，不得用 SendMessage 續問同一個 auditor。下列狀態行寫在**證據副檔**末尾，聊天不寫狀態代碼、規則編號或 `self-verify`；更正直接改進報告，不另發補充：
- 全 PASS → 進 Step 8，末尾附 `🔎 self-verify: COMPLIANT (5/5)`
- NEEDS_HUMAN_REVIEW（全非 PASS 皆在白名單）→ 照發報告，末尾標 `🔎 self-verify: COMPLIANT — NEEDS_HUMAN_REVIEW R#（白名單第 N 項：<一句話>）`（不補編取不到的證據）
- 任一 FAIL 且已修正 → 先同步修正報告與所有含相同主張的副檔／快照／帳本列再進 Step 8，不重驗，末尾標 `🔎 self-verify: FIXED_AFTER_AUDIT — R#（…）` 並明寫「未經第二次獨立稽查」
- 任一 FAIL 且修不掉 → 末尾標 `🔎 self-verify: FAILED — R#（缺口）`，並把該條支撐的判斷從 Verdict 刪除或收窄成「證據不足、無法判定」；聊天用一句白話說哪一點沒查到
- auditor 失敗（timeout／空輸出／格式錯／error）→ 進 Step 8，末尾標 `🔎 self-verify: SKIPPED (agent error)`；聊天結尾一句「這份沒經過第二次檢查」
- 政策禁派 Agent → 由 main 依同一 rubric inline 逐條判並加註「inline 執行」，副檔記降級原因，不降標準、不改標 SKIPPED

完成後 → Step 8。

### Step 8 — 呈現報告

預設路徑聊天只輸出白話主報告與證據副檔連結：先依 output-template「先用白話回答」段的六項依序作答（結論直接回答使用者原問句），再補答六項未涵蓋的原問句，末行 Verdict；完整 Blocks 1–4 與 Gate Ledger 寫入證據副檔，不貼回聊天。白話主報告禁出現 `extract／frame／Gate Ledger／商數／maturity／reconcile` 等內部術語，也不附 Step 7 的狀態行。若使用者請求符合上方退役／缺口盤點路徑，聊天只輸出 `缺什麼／哪些已對應／退役前做哪三件` 與證據副檔連結，不把完整 blocks 或 self-verify 行貼回聊天。Write-back 已於 Step 6.6 完成，此處不再動 ledger。

## Output contract

Read [references/output-template.md](references/output-template.md) before writing the report (plain-language opening + Blocks 1–4 + Gate Ledger).

## Division of labor with sibling decision lenses

This skill owns **competitive/borrow ordering and value discounting** (verifying both agent-facing and human-facing value). Two separate lenses live in memory (grep & reference, do not duplicate):
- **"Install or not" (Path A / A' / B)** — cheap `safe-trial` is reversible and does not pre-decide Path A/A'/B; skill-install-only tools pass that lens before test install.
- **"Agent-in-loop vs background scraper applicability"** — separate suitability lens.
