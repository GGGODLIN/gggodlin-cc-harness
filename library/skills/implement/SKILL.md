---
name: implement
description: "Use when a spec or ticket set is ready to build and the user says implement / 開工 / 照 ticket 做 / start building, or the local pipeline reaches its implementation stage. Do not use for exploratory prototyping without a spec or debugging existing failures (debugging skill)."
upstream: mattpocock/skills
upstream-path: skills/engineering/implement/SKILL.md
upstream-pinned: 6634aff3416b6cd9cc6ac825ab68349096ff35eb
---

<!-- 本檔在契約測試底下：bash ~/.claude/skills/implement/scripts/tests/preflight-contract.test.sh && bash ~/.claude/skills/implement/scripts/tests/review-reception-contract.test.sh && bash ~/.claude/skills/implement/scripts/tests/review-implement-handoff-contract.test.sh && bash ~/.claude/skills/implement/scripts/tests/architecture-visual-gate-contract.test.sh && bash ~/.claude/skills/implement/scripts/tests/worker-guardrails-contract.test.sh && bash ~/.claude/skills/implement/scripts/tests/transport-contract.test.sh && bash ~/.claude/skills/implement/scripts/tests/review-dispatch-principles-contract.test.sh && bash ~/.claude/commands/tests/failure-mode-loop-contract.test.sh -->
<!-- 本檔在契約測試底下：python3 ~/.claude/commands/tests/test_verification_recipe_grafts.py -->
<!-- 本檔在契約測試底下：node ~/.claude/skills/implement/scripts/tests/testing-mode-contract.test.mjs -->
<!-- 本檔在契約測試底下：python3 ~/.claude/commands/tests/test_low_trigger_skill_wiring.py -->
<!-- 本檔在契約測試底下：python3 ~/.claude/commands/tests/test_independent_verification_and_consensus_gates.py -->
<!-- 本檔在契約測試底下：node ~/.claude/skills/implement/scripts/tests/agent-qa-contract.test.mjs -->

# Implement

Implement the spec or tickets (read referenced paths fully first). 進入本流程先把適用標準階段（1. Preflight → 2. Work the frontier → 3. Close out）建進待辦清單；因不適用或已獲豁免而跳過者保留該項標 `skip: <原因>`（指回原決定），不得拿待辦清單的 `skip` 當新測試或審查豁免來源。

## 1. Preflight, then ask everything at once

Front-load all probes and open questions into a single round so the user can walk away.

如果本批或續接時有權限、資料、對外行為、部署或架構假設的實質改動，就在彙整預檢問題前讀[決策回查](/library/references/decision-revalidation.md)，先對照規格備註或 Verification Log。需要重評的部分併入既有流程，不新增停點。

**分清每票測試義務與本批測試模式**：核准票的 `Tests: required|waived` 決定是否需測試（舊 `TDD:` 仍可讀，但不能把 `required` 當新批已選 TDD）。先從 context、同批有效 started manifest 或 Verification Log 找已批准模式（續接沿用、不逐票重問；已結束的另一批選擇不沿用）。有 required 票尚未選模式時，先完成下方預檢再同輪問；答案前不建立 started manifest、不載入 TDD 正文、不實作或派工。未開工退出用 `not-started --reason <preflight-only|prerequisite-blocked|user-deferred>`。

**Probe `Needs:` & repo test prerequisites cheaply** (`nc -z`, `gcloud auth list`, throwaway API call, `ls`):

When `Needs:` names nREPL or another shared daemon, a listening port is discovery only: verify owner PID, process cwd, build identity, and a real runtime probe proving it loaded the intended worktree's code (mismatch = not ready; never start a second copy).

When a ticket's acceptance explicitly requires browser E2E, the implementation owner makes that checkpoint reproducible before browser handoff: establish test data, account state, feature flags, permissions, integrations, and service state instead of leaving the browser runner to improvise through unrelated UI flows (prefer existing setup; any new test-only setup must stay inaccessible in production, gated to approved test environments, authenticated where appropriate, narrowly scoped, and safe to call repeatedly, and must not create a production backdoor, weaken production authorization, or encode the behavior under test). Tickets without browser E2E acceptance skip this branch. 換底層／重構且要求畫面或終端輸出一致時，改碼前讀 `~/.claude/references/verification-recipes-and-probes.md`「視覺零漂移基準鎖定」。驗收需實機操作時只檢查本票實際用到的既有配方與環境；目標 repo 已有可啟動程式且無涵蓋本票實機路徑的可重用配方（排除輕量 commit 前 `verify` skill）時，在唯一一輪順問是否初始化最小配方（同意即呼 `Skill(create-verify)` 最小版，記 `feature_base_sha` 前單獨 commit；綠地新專案延至首個可執行票收尾）。

對照本批變更、Testing Decisions 與同批 Verification Log，續接沿用逐條記錄的最新有效選擇。如果涉及不變量（含權限、跨端契約），就在整理開工問題前讀 `~/.claude/references/verification-recipes-and-probes.md`「不變量驗證」。先列出未定的驗法與推薦，等下方第 4 步彙整真人待答題後再決定合問或自選。

Report as:
```
✅ <prereq> — probe passed
⚠️ <prereq> — YOUR ACTION: <exact command or click>
   why I can't: <sudo / GUI / interactive auth / secret entry>
```
If the session's usage window is heavily used, list it as a warning prereq with the number.

**Then one question round & 停點回報順序（中途與收尾同用）**：先重建已批准的功能目標，再說已做／未做與卡點，最後列選項；每項說清驗證能證明什麼、仍未驗證什麼、是否新增行為或維護責任，不把文字契約檢查當真實派工證據，未執行驗證明標未驗證。

**先分流交付前的選配 QA**：如果本批已有獨立 QA 指示，或涉及權限、重試、跨端資料、大型功能等值得探索的改動，就在整理待答題前讀 [agent-qa 第 1 步](/library/skills/agent-qa/SKILL.md)。先用下方第 1 點查模式：自動模式未指定本批範圍就跳過，不出題、不送通用自動決策；已指定或拒絕就沿用。一般模式原本自動交付才把範圍選擇與本輪合問；已有交付確認就留到交付時合問。其他題的答案不能代選 QA。開工只記選擇，不派探索席；小改未要求就略過。

收集待答題：base execution mode（Inline vs Subagent-Driven，3+ 票預設 Subagent-Driven）、高風險票（解空間寬／核心狀態機或演算法／難回滾且未定方式）是否走 `best-of-n-implement`（單一詢問點、拒絕後不重問）、以及需澄清的驗收條件。同批已有選擇沿用不重問（同批舊 started manifest 缺模式欄時相容為原 TDD、不當新批預設）；全 waived 批省略測試模式題沿舊 CLI 相容值，不宣稱真人選過 TDD。

1. 提問前跑 `python3 -IB ~/.claude/scripts/auto-mode/mode.py status --session <本回合 session ID>`。若 `enabled: true` 按第 2 步先裁決可自決項；否則照原問答同一輪再問本批尚未取得答案的**測試模式**：`a. 原 TDD（tdd）`／`b. 回歸收尾（regression-closeout）`（不預設、不從 `required` 代選、不在核票或每票重問）。若 context 已載完整 TDD 正文，說清回歸收尾不能復用該 context 作 Inline 執行（改用只接所選路線的 fresh worker 或新 session；不宣稱能卸載舊指令，不把選模式當成另起 Herdr 的授權）。
2. 自動模式開啟時，一併裁決其他預檢驗證深度選項（不變量驗法留到第 4 步）；有 required 票未選測試模式時以 `tdd` 為預設。逐題用 `python3 -IB ~/.claude/scripts/auto-mode/decision.py decide` 傳 `enabled`、`stop_kind`、`action`、`has_recommendation`、`has_default`。`allow-auto` 題照推薦／預設定案，逐筆用 `python3 -IB ~/.claude/scripts/auto-mode/records.py append` 以 `--disposition followed` 寫入（帶 `--task`，無終端機鍵加 `--session <本回合 session ID>`）；測試模式 `--recommendation` 填 `自動模式預設 TDD`、`--adopted` 填 `tdd`，保留決策 ID；壓低照共用規則。
3. 採用預設 TDD 時，於提問前把 `testing_mode=tdd`、覆蓋票號與「自動模式預設 TDD」決策 ID 寫入下方步驟 1 的 Verification Log（作本批已選模式來源）。結案用同 `--task` 跑 `records.py closeout` 列本輪自決（中途關閉亦列）。
4. **送出開工問題前，先把驗法本身排除於待答題之外**。扣掉已有答案及自動模式已處理的題目，再決定未定的不變量驗法：
   - **無其他待答題**（例如執行方式、測試模式和派工都已定，只剩驗法）：按配方自選，直接記錄並繼續，不等真人。即使在開工階段也一樣。
   - **仍要問測試模式**（TDD 或回歸收尾）或其他真人問題：把驗法放進同一輪合問，等答後才定案。
   - 重大成本、新增依賴、規格不明仍先確認。待答題清空後接下方選路，建 manifest 帶已選 `testing_mode`。

**State degradation policy before user leaves**：明列可繞行記錄之失敗（工具斷線、可選檢查無法跑、單一路徑壞掉但另有證據）與真正停機條件（必要憑證過期、gate 票答案推翻規格前提）。

**選路接線（取回同輪答案後依序執行）**：
1. 將已批准模式、覆蓋票號與真人原話追加 Verification Log（OpenSpec：`tasks.md`；scratch：本批首票；同批有效紀錄不重寫；全 waived 記「沒有測試路線適用」）。首次派工或換 session 前，主控逐條記錄本次定案的不變量、驗法（含不適用）、範圍和選擇來源（真人／規格指定或 agent 自選）；`Testing Decisions` 已記清楚的只引用。續接先讀同一筆，不從測試模式推斷驗法。測試模式與狀態核驗的選擇（含範圍、來源與原話）寫成單獨一行、行內含 `本批開工選擇` 字樣，例如 `- <YYYY-MM-DD> 本批開工選擇（使用者原話「…」）：測試模式＝…；狀態核驗＝…，用於 <票號>`；scratch 這一行固定寫進同目錄的 `01-*.md`（本批首票不是 01 也一樣，其他紀錄仍在本批首票），因為票級 YAGNI 審查員只讀那張票的最後一筆這種行，拆成多行、少了字樣或寫在別張票就看不到。有選配驗收時，在同一份 Verification Log 記本批 QA 選擇、來源與範圍（含不跑），以及修復輪次是否已用。
2. **Create decision manifest before dispatch**：用 TDD gate 注入的 session／run ID 跑 `node ~/.claude/skills/implement/scripts/tdd-policy.mjs init --session <session> --run <run> --tickets <approved-ticket-set> --testing-mode <tdd|regression-closeout>`（scratch 傳完整 `.scratch/<feature>/issues/` 目錄；OpenSpec 傳 `openspec/changes/<change>/tasks.md`）。每票須有 `required`＋非空 seam 或 `waived`＋已批准封閉理由（錯誤豁免回核票不自補）。本 run 已有 started manifest 則 validate 沿用不重 init；新 run 的續接用真正的新身分沿用同批真人選擇或 Verification Log 自動模式自決紀錄。全 waived 可省模式旗標。
3. 只有 `testing_mode=tdd` 且有 required 票時，於 arming 後、Inline／dispatch 前真呼 `Skill(tdd)` 一次並確認成功；選 `regression-closeout` 且有 required 票時讀 [回歸收尾配方](/library/skills/implement/references/regression-closeout.md)（不呼 TDD skill、不讀其 SKILL.md）；全 waived 不載任何測試配方。配方只按已選路線載入，不把兩套配方同時交給 worker。

For Git-backed work, record `feature_base_sha` 在第一筆 feature commit 前（先單獨跑 `git rev-parse HEAD` 讀回真實 40 碼 SHA，下一輪才寫入 `work_state_write`，禁同回合平行拼湊）並全程保持穩定。

Done when: every ⚠️ resolved/waived, single round answered, 本批模式有真人來源／自動模式自決紀錄或全票已批准 waived, decision manifest validates, 只載入所選路線且需要的 `Skill(tdd)` 成功, `feature_base_sha` recorded, every shared daemon matches the intended worktree by PID/cwd/build identity plus a real runtime probe before dispatch, and browser E2E prereqs reproducible. Do not re-ask per ticket.

## 2. Work the frontier

Repeat until no frontier tickets (all "Blocked by" done) remain.

派工交接與續接先核對本批最新 QA 選擇、來源、範圍與修復輪次，只傳遞、不提早執行；主控保留交付前啟動權。逐票必驗項照常，與選配 QA 分開計次。

首次形成實作要求、改派／重派／換方案、或接受擴範圍 review 建議前，先讀並套用 `~/.claude/rules/common/dispatch-and-verify.md`「Main scope 差額檢查」（Inline 與 Subagent-Driven 皆適用，不以自寫 ticket 授權新增範圍）。

**Common per-ticket recipe**：維持已批准 `required|waived` 義務與開工所選配方／seam（controller 與 worker 不得改 required→waived 或重選模式；waived 票留原理由不補測）；Stop 仍是提示型、從不攔回合（只提醒需 TDD 批缺 `Skill(tdd)`，不證測試品質或順序）。Run typechecking regularly and single test files regularly；用 Edit 勾選票面 checkbox／Verification Log／Status（禁 Bash `python3`／`printf/echo >>` 覆寫追加）。改碼前核對本票的不變量，派工時帶上已選方法、範圍與選擇來源。若中途發現新規則或原方法不可行，就在處理前讀 `~/.claude/references/verification-recipes-and-probes.md`「不變量驗證」；worker 回報決定與原因，主控在下次交接前更新同一筆紀錄。兩種測試模式都在原定測試時機執行，由主控逐條記入 Verification Log，依配方區分首抓與補防。彙整 Verification Log 回報 TDD 時，分列新行為首次失敗、既有行為原本就通過、事後補驗。沒有逐項首跑證據就不說「全部」。非阻斷問題記為 Verification Log Minor finding。若驗收條件本身有誤，將結論與證據記進 Verification Log、修正 spec 並標 resolved-by-correction，不扭曲程式碼；需拍板時套用 Step 1 停點回報順序。

**條件式「獨立監工盲驗與單輪反例修正」（Inline 與 Subagent-Driven 共用，實作者過自家測試後、標記完成前）**：僅對 `Tests: required` 且受測行為屬四類之一（`核心領域邏輯`、`多步狀態機`、`演算法求解／取樣`、`資料轉換與序列化`）的票自動觸發；`Tests: waived`、純文案、設定搬移與簡單接線票跳過，並於 `Verification Log` 註記不適用原因。派發原生 `task-verifier` subagent（選路對照 `~/.claude/references/review-dispatch-principles.md`「跨模型審查與驗收」，因本步需於隔離暫存撰寫、執行並清除探針，現行 Herdr `task-verifier` 唯讀席無法執行探針，故維持原生 `task-verifier`；Step 3.4 照跨模型正本選路），僅提供核准規格／票面契約、`公開測試接縫`與公開介面簽名，**禁止閱讀實作內部程式碼與實作者自寫的測試**。監工於 session 隔離暫存寫可重播契約探針（純運算／最佳化優先小輸入窮舉對照）針對工作樹產物執行；零發現時於交回前**刪除本輪建立的臨時探針**。探針失敗時主流程先核對是否忠於規格——屬**探針誤解規格**則校正探針重跑一次；規格歧義則停下交使用者；確認真反例後，將最小可重播輸入、預期與輸出退回原實作者**最多修 1 輪**並將反例補成**正式回歸測試**、重跑既有測試，修完後由監工重跑探針仍失敗即停下交人裁決（禁多輪互打）。監工逾時或失敗時於 Verification Log 記「**獨立監工未完成**（原因）」，不冒充通過。Done when: 完成盲驗或於 Verification Log 記不適用／「獨立監工未完成（原因）」。

**Inline mode**（逐票執行）：
1. 動手前記 `ticket_base_sha`（`git rev-parse HEAD`；漏記取該票首 commit 父節點）。
2. `.scratch/<feature>/issues/NN-*.md` 票完成程式、測試與 commit 後、改 `**Status:**` 或開下票前，跑一次 ticket-level YAGNI：`python3 ~/.claude/hooks/ticket-yagni-runner.py --manual --session "$CLAUDE_CODE_SESSION_ID" --ticket NN --ticket-file <absolute ticket path> --worktree <repo root> --base <ticket_base_sha>`（若下票已動工改傳此票末 commit 臨時 detached worktree 作 `--worktree` 事後移除）。
3. 若回 kill／demote 項，自行裁剪並只跑 `ticket_base_sha` 既有測試＋本票驗收（刪移除項測試）再 commit；一票一判不重審；runner error／empty-diff skip 記 Verification Log 不改參重試。
4. 用 Edit 更新 `**Status:**`。

**Subagent-Driven mode**：每張 frontier 票派一個依實作路由的 worker。Controller 是唯一 committer：worker prompt 禁 commit、要求 `git add -N -- . && git diff --binary HEAD` 產出 patch 整合（不用 cherry-pick／merge；需 commit 先離預設分支）。平行 worker 各用隔離 git worktree（無法隔離則共用樹序列跑）；worktree 不隔離外部快取／shared daemon／port／service，平行前先分開快取或序列跑。每個 worker prompt 必帶：`既有流程續作狀態：implement`、票檔絕對路徑（`<worktree>/.scratch/<feature>/issues/NN-*.md`）、完整票文、`required`＋seam 或已核准 `waived` 理由、本批已批准 `testing_mode`／回歸保護範圍與唯一所選配方、共用 recipe、repo 測試指令、禁 commit 規則、以及禁改 ticket Status 或共用 Verification Log。Controller 保持精簡且為唯一寫入者，不加每票一般 review；僅允許兩條有界退回路徑：(1) conditional blind independent verification single-pass counterexample repair（`SendMessage` 同 worker）；(2) hook 送達的 `[ticket-yagni]`——派工 `description` 必含 `Ticket NN` 且 prompt 含絕對票檔路徑，僅用 Edit 改 `.scratch/.../NN-*.md` 的 `**Status:**`（`openspec/changes/*/tasks.md` 靠 Step 7 `review-implement`）。收到 `[ticket-yagni]` kill／demote 列表後用 `SendMessage` 送回同 worker 裁剪並跑 `dispatch_base_sha` 既有測試＋本票驗收（刪移除項測試）；明顯誤判（錯 worktree 或砍票／規格明訂需求）可附 `file:line`／規格引文於 Verification Log 覆寫並於收尾揭露。一 worker 僅一判；`pending` deny 須等喚醒、禁 `sleep` 輪詢 `pending.json` 或未處理即重送相同 Status `Edit` 繞過 `REDUCE`。

**Transport baseline**: Before the first worker, pre-create every sibling worktree for the same frontier from one `dispatch_base_sha`, record each canonical worktree path, and never let active workers share a physical workspace. If worktree creation fails, stop new dispatch and join/cancel started workers; when safe, the controller completes the frontier sequentially, else mark blocked. Shared-tree fallback stays controller-owned: no writing worker and no patch to apply. Each isolated worker returns dispatch-bound provenance (`canonical worktree path`, `dispatch_base_sha`, `changed-file evidence`, `patch file path`). The controller treats the exact patch as authoritative, recomputes changed files from the patch, verifies canonical worktree and dispatch base, and treats later same frontier patches with the same base as not stale until their own checks fail. Inside an exclusive integration window, verify target tree and dirty state, then run `git apply --check` before formal apply in ticket order; on check／apply failure, leave the target workspace unchanged, mark blocked, and record in Verification Log the failure, patch, provenance, expected/current SHA, exit/stderr, and before/after status. Dirty target means no parallel transport; cache, daemon, port, or service isolation failure must serialize affected tickets. This remains prompt-level only (no deterministic helper, hook, gate, worker commit, or merger).

**`/pi-on` 路由**：僅使用者已在本 session 打過 `/pi-on` 才在 dispatch 前呼 `pi-subtask` 核對選路（未打過沿原 loop 不問）；已授權則以外部 pi 執行同票並維持測試模式、義務、worktree、patch provenance、票 Status 與 main-only commit 合約，SendMessage／進度檢查改對應 pi job 的 call／status（背景 Bash handle 記 `workerTaskId`），首交接 `pi-deliver`、YAGNI 裁剪回同 job 不重審；不相容沿原 loop 記例外。

**累犯探針條件注入**：若 `~/.claude/references/failure-mode-taxonomy.md`「累犯決策紀錄」有最新狀態 `open` 且指定「交實作 worker 交件前自檢」之細項，核對 `~/Desktop/projects/.claude/trials/active.md` 只納 `ref=` 屬有效觀察期且具備明確到期複查日（`YYYY-MM-DD`）的 trial 的 `[Fn.m]` 原文；全系統同時啟用上限為 1–3 條（超過取最新 3 條並於 Verification Log 記超額提示；缺複查日／已結案略過；0 條不加段、絕不注入整張 47 題探針表），附於 worker prompt（或 Inline 勾選前自檢）。

**Subagent-Driven control loop**:
1. Before dispatching each worker, append both control clauses:
   - `Do not call Agent yourself. If you need a fresh agent or reviewer, return NEEDS_DELEGATION: <role> — <bounded task> alongside whatever else you have finished, and keep working on anything that does not depend on it.` (worker never creates its own child Agent)
   - `If a tool call is denied by a hook or permission boundary, do not retry it. Return BLOCKED: <denied action> unless a safe path that does not use that tool exists; when using the safe path, report the fallback to the controller before continuing.`
2. Dispatch background worker (`workerTaskId`) and launch main-session background Bash reminder (`reminderTaskId`):
   `Bash(run_in_background=true): sleep 1200; printf 'WORKER-WATCHDOG worker=<workerTaskId> ACTION=inspect-once\n'`
   Worker finishes first → `TaskStop({task_id: reminderTaskId})`.
3. On `NEEDS_DELEGATION`: cancel `reminderTaskId`; the controller owns every delegated Agent call, collects its result, resumes via `SendMessage`, and treats that resumed turn as a new background dispatch (record `workerTaskId`, return to step 2, create fresh `reminderTaskId`).
4. When reminder finishes first: inspect the worker once non-destructively (read output file / receipt / worktree `git status` — do not rely on the removed `TaskOutput` tool). Verified new progress → let the worker continue and immediately arm a fresh `reminderTaskId` (20-minute progress check that is re-armed on every continue decision so no live worker is ever left without a scheduled next look). Explicit blocked or no verifiable progress → `TaskStop({task_id: workerTaskId})`. Elapsed time alone must not automatically stop a worker.

Done when: all control clauses & non-empty `workerTaskId`/`reminderTaskId` handles active, and every ticket's acceptance criteria are checked or parked with reason in Verification Log.

## 3. Close out

In order:

1. **測試收口、修正還原與刪改斷言護欄**：回歸收尾批補齊 required 票回歸並跑最近單測（有缺口就仍未達驗收，不進最後 review）；原 TDD 批依其 reference 完成；全 waived 留原理由；兩路到這裡才合流。
   - **修正還原檢查**（跑全套件前，針對驗證修 bug／改邏輯之新增／修改測試）：在 repo 外暫存副本把非測試檔還原至 `feature_base_sha`、留測試檔（`git diff --binary <feature_base_sha> -- <非測試檔> | git apply -R`；未 commit 時 `git stash push -- <非測試檔>`），僅跑新增／修改測試；還原後仍綠的測試分不出有修與沒修，重寫到會紅或刪除（不判全新功能的測試與票上已同意要保護的既有行為〔記進 Verification Log〕；副本跑不動才原地做，做完用同一份 patch 復原並確認 `git status --short` 與檢查前一致）。此檢只證測試分得出有修沒修，不證預期值正確，也抓不到只斷言 mock 的測試。
   - **刪／併／下移既有測試護欄**：以「重複／已覆蓋」為由刪併下移時，不能只憑讀碼判斷加上全套綠燈就保留刪除；對每一條被刪斷言寫明由哪一條留下的測試接手保護，並對源碼檔擇一實證：(a) 將被刪測試對應的所有源碼檔全數納入變異測試確認原行為仍被殺死，或 (b) 暫改壞目標行為、確認具名接手測試因預期值差異變紅（排除編譯錯誤或無關斷言造成的假紅燈），還原產品碼驗 `git status --short` 乾淨；缺接手實證的既有測試先保留。
   - **重構／移植原地改寫既有測試而改動既有斷言護欄**：於 Verification Log 逐條列「舊行為斷言 → 新斷言（或票面明訂的規格變更依據）」；凡新斷言檢查範圍變窄、變鬆且非票面明訂規格變更者，須補回同等強度斷言，或依前項改壞目標行為實證覆蓋未掉，無法實證前不得放行。
   - Run the full test suite once (red blocks everything after).
2. Run `tdd-policy validate` for the current session run and list preserved decision manifest path and `testing_mode` in Done conditions (do not consume here; 不是人類選擇或測試品質的機器證明).
3. 已有可重用驗證配方者於清理寫回前讀 `~/.claude/references/verification-recipes-and-probes.md`「驗證配方維護」（只維護受影響檔不建全站地圖）；含效能／延遲宣稱、視覺零漂移或不變量驗證者判 PASS 前讀對應段並照做。按選法紀錄逐條核對實際方法、實際範圍、未驗項、首抓與補防，沿用同版同範圍的有效證據。若涉及事件交錯，判 PASS 前另讀「狀態與併發三版核驗」，按所選版本核對反例確認條件與宣稱邊界。凡 spike／驗證型驗收項必將結論（含「票面前提有誤」）寫回 spec/design 與 Verification Log（僅存對話不算完成）。
4. Review the work with /code-review or a model-pinned reviewer subagent. Do not invoke the built-in `code-review` *workflow* directly (`Workflow({name: "code-review"})` pins no model and fans out unboundedly). 含程式碼改動時派審前讀 `~/.claude/references/review-dispatch-principles.md`：不論走哪條路都至少派一個語言 reviewer 並審完分到的每個檔，只跑 `/code-review` 不算滿足底線（沒有程式碼改動的收尾不觸發底線）；彙整前讀 `~/.claude/references/verification-recipes-and-probes.md`「程式碼品質簡單版」（函式 CRAP 與全 repo 結構重複各查一次，命中時收尾僅問一次要不要跑 `/deep-check`，不擋 commit、不另開 review 輪）；安全結論依賴尚未證明的行為事實時讀該檔「安全假設 probe」由同 reviewer 完成（不另開 review 輪）。Whichever route, hand the reviewer `~/.claude/references/failure-mode-taxonomy.md` with the ticket text beside it：每個抓到失敗模式的 finding 先對票的驗收清單：對得上標 `Acceptance-miss`，對不上標 `Failure-miss: Fn`；皆寫進 Verification Log（`Acceptance-miss — <驗收項> → <實際>`／`Failure-miss: Fn — <condition → symptom>`）；拿不到票的驗收清單（票檔缺失）時，finding 保留並註明「缺驗收依據」，不標記、不 append；append 留待 step 5 判定成立後。
5. Receive the review before changing code. Collect every reviewer result from the current review round before acting. If every reviewer reports no findings, do not invoke `receiving-code-review`; continue to step 6. On the first review round with one or more findings after the current `Skill(implement)` invocation, invoke `Skill(receiving-code-review)` once and ensure its matching tool result succeeds before triaging or implementing. Later review rounds in the same implement run reuse the loaded method. A later `Skill(implement)` invocation starts a new run. Verify each claim against code and record verdict + action in Verification Log. 判定成立之帶標記 finding（`Acceptance-miss`／`Failure-miss: Fn`）在同一步、判定成立後 append 一行到 `~/.claude/references/failure-mode-taxonomy.md` 的「案例登記」區（`>>`、七欄格式、發現於填 `implement-review`；被推翻的不 append；Inline 與 Subagent-Driven 兩種模式都由主 session 寫）。同步檢查同 repo 同類寫碼錯是否累計 ≥2 張不同票（或本批 ≥2 處）且可由架構／型別／lint 擋下且無近期無新事件拒絕，命中則於 Verification Log 記 `repo-guard candidate: <錯類>` 留 Step 10 提議。This reception step does not change the current severity or scope policy. Fix permitted findings one at a time with focused verification; among fixes that satisfy the accepted criteria and current severity or scope policy, prefer deleting, narrowing, or reusing existing mechanisms (new state/sync/retry must state preserved contract and why narrower options fail). **Subagent-Driven 合批派工分支**：`execution_mode=Subagent-Driven`、非 acme 主對話、非使用者明示直改，且判定成立之實質修補達 **≥ 3 條且跨 ≥ 2 個生產檔**（單一生產檔＋配對單測不算跨檔）時，主 session 只做收齊／驗證／分流，核准修補**合批派給單一 `routed-impl` subagent** 依序修完跑聚焦測試；其餘由主 session 直接逐條修。Do not start a new full review solely because findings were fixed. 本輪修補收完、進 step 6 前，逐條對照票面勾選與 Verification Log：判定成立但仍未修的 `Acceptance-miss`，其對應驗收項不得維持 `[x]`，改回 `[ ]` 並在 Log 補一行 `parked: <驗收項> — <未修原因>`（已修附 commit、或判定不成立者照舊）；勾選與 Log 矛盾時，下游 handback 與回顧都會把未達的驗收讀成已完成。
6. Invoke `Skill(auto-choice)` on this run's work and wait for its matching tool result (writes choices ledger, changes no code). Then commit only when the user explicitly requested it or repo git-workflow authorizes automatic commits (leave default branch first when forbidden). 完成後接 Step 7。
7. After the local commit succeeds (or when uncommitted, invoke `Skill(review-implement)` only to record an explicit skip `WAIVED` or stop as `BLOCKED`), invoke `Skill(review-implement)` and wait for its matching tool result.
   - `review-implement` is the canonical owner of the fixed user-facing preface, axis question, recommendation, Scope／YAGNI mapping, `WAIVED`／`BLOCKED`／`PASS` status, and report schema. It also owns the model matrix, selected `<model, axis>` seats, and resolved-model attribution for this stage. Follow `review-implement` Step 1 verbatim as the sole user-facing SSOT rather than duplicating those details in implement. After the matching tool result succeeds, do not wait for an axis answer: the stage runs its Opus seats on its own recommendation, and Fable seats stay unselected without a user choice, so an unanswered selection never stops closeout; wait for the stage's terminal outcome.
   - Keep final push／PR handback／archive／completed 宣告 behind the terminal outcome: a stage whose Opus seats have not returned keeps implement at `implementation-complete / review-pending` (that wait is for reviewers, not for a user answer); a `BLOCKED` outcome also stops closeout; continue only for `PASS` or an explicitly recorded `WAIVED` outcome. A `skip` completes only after the waiver is recorded, and never claim review `PASS`. A skip received after Opus seats were dispatched is handled by the stage under its Step 8. Implement must carry the selected seats and resolved models from the stage report forward and must not assume a fixed Fable seat.
   - A `BLOCKED` Run may continue only through an accepted-obligation repair loop (final shipping／closeout remains prohibited): for each accepted repair obligation returned by the stage, run focused verification first (符合 Step 3.5 Subagent-Driven 合批派工條件者同樣合批派單一 `routed-impl` 實作並跑聚焦驗證，回主 session commit 與 recheck). If focused verification fails, do not commit or run a targeted recheck; return the same finding-ID within the existing per-root-cause correction budget and keep Run `BLOCKED`.
   - After focused verification passes, follow the existing commit policy to create a new stable commit and `head_sha`; do not change that policy. A working-tree-only repair stays `BLOCKED` without rechecking.
   - Only after the stable commit, Main performs a read-only targeted recheck against the original finding ID and acceptance evidence; it cannot add findings, dispatch a reviewer, or start a new axis selection. A failed recheck returns the same ID within budget. Ask the top-level user only for budget exhaustion or scope expansion; until the decision, do not expand, commit, or recheck, while independent obligations may continue and dependent obligations wait.
   - After all accepted obligations' targeted rechecks pass, run the final full suite against the new `head_sha`; a red suite keeps Run `BLOCKED`. Do not automatically start a full review after a targeted recheck; a new round requires the user's explicit invocation through the same stage entry.
   - Handoff report requires review target `base_sha／head_sha`; an uncommitted target-scope is `BLOCKED` and must not be reviewed as a moving working tree. A `BLOCKED` handoff stops closeout. 完成後接 Step 8。
8. Architecture visual candidate gate (獨立於 `review-implement`；不得修改 `review-implement` 的 scope／YAGNI axes 或 waiver 語意)：
   1. 依 spec／tickets、穩定 `feature_base_sha..head_sha` 與最終 diff 判定：領域／部署／信任／資料所有權邊界改變，或 component／service／module／package／process 跨邊界連線新增／移除／改道／protocol 改變才是 `candidate`（API／schema／config／retry／lifecycle 不單獨觸發）；否則記 `not-applicable`、reason、diff evidence、`head_sha`。`candidate` 僅顯 `a. 產生回填頁  b. 這次不用`，等 top-level human 回覆。`no response` = 0 次 SeeCode built invoke、0 次 Plannotator invoke，closeout `BLOCKED`。`b` 記 `waived` 人類決策、reason、`feature_base_sha`、最終 `head_sha`，不啟動 Plannotator。
   2. 如果是 `not-applicable` 且沒有開工前計畫頁，就不產頁、不啟動 adapter、不擋出貨，接 Step 9。如果是 `not-applicable` 或 `waived` 且有開工前計畫頁，就在產頁前讀 `~/.claude/skills/implement/references/architecture-visual-gate.md`，只執行第 3 點，以原計畫產 `built` 回填頁並附連結，不啟動 adapter、不擋出貨。產頁失敗就記原因，仍接 Step 9。如果是 `waived` 且沒有開工前計畫頁，就直接接 Step 9。
   3. 如果是 `candidate` 且選 `a. 產生回填頁`，就在產頁前讀 `~/.claude/skills/implement/references/architecture-visual-gate.md`，依序執行第 3–11 點。僅 `not-applicable`、`waived` 或有 evidence 的 accepted adapter outcome 算完成，其餘 `BLOCKED`。完成後接 Step 9。
9. Follow the repo's own close-out conventions (openspec repos: validate + PR-bound archive flow). 在實際交付動作前，若原有交付確認且尚未選 QA，依預檢分流與 [agent-qa 第 1 步](/library/skills/agent-qa/SKILL.md) 合問並記錄。只在本批真人已選有效範圍時，由主控呼叫 `Skill(agent-qa)`，帶入最新選擇與同批進度，驗完再依原交付條件處理；同意 QA 不代表同意發布。若有修正，對新版重核受影響的測試、審查及交付批准，不沿用舊版結論或重開修復輪次。完成後接 Step 10。
10. For a started implement run in either testing mode, consume started manifest only after Step 7 `PASS`／explicit `WAIVED` and Steps 8–9 complete (failure blocks handback; `BLOCKED`／unanswered keep manifest; `not-started` already consumed). Before declaring closeout blocked or waiting for another owner, reuse `/git-closeout` as ground truth and record three checks: raw gate deny, fresh remote merge-tree, and local dirty 與部署路徑的交集（無關本地 main dirty 不可擋；只有交集非空才等待 local dirty owner）. 待拍板項套用 Step 1 停點回報順序；若 Verification Log 有 `repo-guard candidate`，於 handback 順提一次是否跑 `Skill(repo-guard)`（與 `/deep-check` 合併同一次提問，已知單一錯類優先窄提）。實際改到 harness 或 ≥3 檔時，交 handback 前讀 `~/.claude/references/advisor-checkpoint.md`「4. 改檔入口」，僅命中未覆蓋新風險並發問時暫停。Hand back in fixed shape: what shipped + evidence; verified first step & observable result if user-facing entry point changed (omit for pure internal refactor); what you decided on their behalf and why (cite the Step 6 auto-choice presentation and its ledger link); what you did not do; what still needs their call. 完成後 closeout 結束。
