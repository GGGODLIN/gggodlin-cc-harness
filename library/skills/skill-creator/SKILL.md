---
name: skill-creator
description: "Guide for creating effective skills. This skill should be used when users want to create a new skill (or update an existing skill) that extends Claude's capabilities with specialized knowledge, workflows, or tool integrations. Chinese triggers include: 固化 / 記錄下來 / 流程化 / 做個 skill / 做個 slash / 做個 command. Do not use for one-off solutions, standard practices already well-documented elsewhere, project-specific conventions (those belong in CLAUDE.md), project-level live verification skills (use create-verify), or mechanical constraints enforceable by regex/validation (automate those instead)."
license: Complete terms in LICENSE.txt
---
<!-- Modified from the original work at https://github.com/anthropics/skills/tree/main/skills/skill-creator (Apache-2.0, copyright Anthropic, PBC). See THIRD_PARTY_NOTICES.md. -->
<!-- 本檔在契約測試底下：bash ~/.claude/skills/skill-creator/scripts/tests/skill-authoring-contract.test.sh；python3 ~/.claude/commands/tests/test_skill_verify_one_shot_callers.py -->

# Skill Creator

> 底本為官方 anthropics/skills `0f77e501`；刻意不跟官方 eval-loop 重寫（#350），維持下方 RED → GREEN → REFACTOR 驗證鏈，勿同步上游覆蓋。

## Core Principles & Anatomy

- **Concise is key**: Assume Claude is already smart; include only non-obvious procedural knowledge and concise examples.
- **Degrees of freedom**: Match specificity to fragility — **high** (text heuristics for open choices), **medium** (pseudocode/parameterized scripts), **low** (exact scripts/sequences for fragile steps).
- **Anatomy**:
  ```
  skill-name/
  ├── SKILL.md (required: YAML frontmatter `name` + `description`, Markdown body)
  └── Bundled Resources (optional): scripts/ (deterministic code) | references/ (on-demand docs) | assets/ (output templates/files)
  ```
- **Do NOT include** auxiliary docs (`README.md`, `INSTALLATION_GUIDE.md`, `QUICK_REFERENCE.md`, `CHANGELOG.md`, etc.) — keep only files an agent needs to execute.
- **Progressive disclosure**: Three loading levels — metadata (~100 words always loaded) → `SKILL.md` body (<500 lines when triggered) → bundled resources on demand. Keep references one level deep, link directly from `SKILL.md`, avoid duplicating content between `SKILL.md` and `references/`, add TOC for reference files >100 lines, and include grep patterns in `SKILL.md` for large (>10k words) references.
  如果要把 SKILL.md 拆成多檔，就在動手前讀 [references/progressive-disclosure-patterns.md](references/progressive-disclosure-patterns.md) 對照三種拆分範式。

### Separate invocation capability from trigger condition

Document these as separate fields:

- **Invocation capability**: State whether the model can call the skill, which explicit user entry points exist, and which parent `Skill(...)` edges are active. Preserve Skill-to-Skill wiring by default.
- **Trigger condition**: State the observable authoring guidance for when to choose the skill. For a pipeline-gated child, keep it model-callable; describe the trigger condition as authoring guidance, not a runtime hard gate.

Do not turn a trigger condition into a hard flag that suppresses an active parent edge. Keep `disable-model-invocation` omitted by default；預設不使用它，因為 it removes a model-callable path and can silently break a parent→child edge. 使用 `disable-model-invocation` 前，先記錄 user-only 理由，再完成 inbound wiring inventory.

### Frontmatter field classes

Keep frontmatter claims in three separate classes:

- **runtime required**: Fields the Claude runtime actually consumes.
- **local validator accepted**: Fields accepted by the local validator, such as `quick_validate.py`; acceptance only describes this repository's parser.
- **local convention**: Fields or metadata used by local tooling or authoring convention, with no implied runtime behavior.

The validator `ALLOWED_PROPERTIES` is an allowlist for local validation, not evidence of platform support. Verify platform behavior from the platform contract or a real invocation before documenting it.

### Inbound wiring inventory

Before changing invocation behavior, scan skills, commands, workflows, registry entries, and frontmatter for inbound edges. Also scan `Skill(...)` calls, slash-command references, and prose references. Record every edge as `path:line`. A dynamic or planned edge without a registry entry is `unverified`, not an available trigger.

### Context pointers

Write every pointer in this form: `如果 X，就在 Y 前讀 Z`.

- `X` must be an observable（可觀察）condition.
- `Y` must name the execution timepoint（時點）.
- `Z` must name a concrete location to read.

A pointer is incomplete when it omits any slot.

## Skill Creation Process

Follow Steps 1–6 in order, skipping only when clearly inapplicable:

1. **Understand with concrete examples** (skip if usage is already clear): Clarify representative prompts and triggers. Clarify facts in one round. For open decisions, follow the question rule already in context (how many at a time, with a recommended answer).
2. **Plan reusable contents**: For each example, decide what belongs in `scripts/` (repeated/deterministic code), `references/` (schemas/policies/detailed guides), or `assets/` (output templates/boilerplate).
3. **Initialize** (new skill only): Run `scripts/init_skill.py <skill-name> --path <output-directory>`, then customize or delete unused example files/dirs.
4. **Edit the skill**:
   - Design patterns: multi-step processes → `references/workflows.md`; output formats/quality → `references/output-patterns.md`.
   - Implement and run-test added `scripts/` (representative sample if many similar scripts); delete unneeded init examples.
   - Write `SKILL.md` in imperative/infinitive form.
   - **Frontmatter**: `name` and `description` are the sole router-read trigger fields; put every trigger and exclusion in `description` (keep any body When-to-use mirror in sync per 本地規範 #12 or omit it). Classify any optional frontmatter field per Frontmatter field classes above.
5. **Package** (external distribution only): 個人單機 skill **預設跳過**（走 config repo git，避免殘留 stale `.skill` 檔）；僅對外分發時跑 `scripts/package_skill.py <path/to/skill-folder> [./dist]`（先自動驗證再打包，跳過不算漏步驟）。
6. **Iterate**: Observe real-task struggles, plan updates, and follow the RED → GREEN → REFACTOR behavior validation below (GREEN owns the first text change; mechanical edits use the three deterministic checks instead). Before finalizing a rule or prompt change, prefer backtesting against historical sessions or recent real tasks rather than relying solely on wording edits or synthetic mocks.

### RED → GREEN → REFACTOR：行為驗證

Text changes need behavior evidence because a static contract can confirm wording is present but cannot show that a fresh agent follows it under pressure. Keep the loop tight:

**A mechanical edit takes deterministic checks instead of the loop.** An edit is mechanical when it only renames, re-points a path, link or pointer, and changes nothing about what an agent decides or does; adding a step, a rule, a condition or a trigger is not mechanical, and an edit you cannot classify is not mechanical. Run all three checks and keep their output:

1. Every path, file and link on each changed line exists (`test -e` or `ls`, one per reference, from the reader's resolution directory).
2. Every changed command is checked against `--help` or its source for its subcommands and flags.
3. `command grep -rn` the old name or path across the skill and its callers returns nothing left behind.

Fix any failure and rerun all three. Done when all three pass with output recorded; no RED/GREEN/REFACTOR runner is dispatched.

如果受測檔案屬於 session 開頭載入並快取的常駐設定（例如 `CLAUDE.md`、`rules/` 下的規則檔），同場派出的 `Agent` subagent 仍會繼承開場快照而看不到本場的刪除或修改；此時 RED、GREEN 與 REFACTOR 的正式重跑一律改開全新獨立工作階段（依終端機路由開 Herdr 唯讀席位，或僅在使用者已就這件工作明確點名時跑 `claude -p`，不自行偷跑無頭指令、不拿同場 `Agent` subagent 代替），且必須確認受測版本已落在該工作階段實際讀取的常駐載入路徑上；若改動仍在隔離 worktree 尚未落到常駐載入路徑，同場指名讀檔的測試只能當過渡參考，等落到實際載入路徑後再補跑正式驗證。

**聚合入口免點名**：替聚合型 skill／command 新增或修改分流、子功能時，在母入口寫出適用條件，從這裡設計下方對照題。只給入口名稱、白話目標與當下可見的線索，不透露子功能名、旗標或選單答案，也不先要求那個子功能。別把「會照點名做」當成「能自己發現」。

- 適用時，在決策點主動推薦具體做法和理由，或沿已授權的預設處理。只列選單、等人索取選單或只測捷徑都不算。保留快捷入口；資訊不足只問會改變選路的事。
- 需授權時，先說明做法、代價和範圍再等確認，不代答、不越過明文禁問或真人專用限制。用不適用的反例驗證：不加問、不加跑。若原流程要求列判定表，照列跳過原因。

1. **RED** — Before changing skill text, have a fresh agent run the scenario against the pre-change skill and record observed behavior. If wording was already changed, restore the pre-change version and discard the untested wording before collecting this baseline. The RED scenario must be 同型 with the production call path (same prompt text, input shape, self-judged). 設計 fixture 前先滿足受測規則上游的前置條件，不把待驗規則或答案寫進 fixture、不繞過真實權限；若 runner 因前置規則未到達受測決策點，記為無效 baseline，修正 fixture 後再跑 RED。 If RED does not turn red, estimate the original failure rate and statistical power of this n, record as 無效 baseline (never treat "no red" as fixed), and stop the loop: do not run GREEN or REFACTOR. Report 「無法證明有問題」 with the run, estimate, and fixture, and let the user decide (change anyway / collect more evidence / drop). Only a fixture that leaked the answer or stopped before the decision point gets one rerun. For a newly created file already live in the skill/command list: Close both routes in the RED prompt — the file's directory and the Skill／slash-command invocation path — and treat any run whose trace shows the runner read the file under test as an 無效 baseline. 節錄式 runner 須在證據副檔寫明節錄邊界，節錄外偏差一律標 `out-of-scope`。若因 production worker 不可實例化而得無效 baseline，標「行為驗證不可得」停止補跑，把落地保證改放在 caller 對 sentinel／artifact 產物的確定性檢查，文字強化記為未驗證。行為驗證碰到 Self-Verify「一次 auditor」硬限制時不得另開例外繞過；同型 production auditor 結構上叫不到時改用最接近合法 runner 並明寫 worker mismatch 與證據降級。
2. **GREEN** — Give the same scenario to another fresh agent using the changed skill; compare behavior, not quoted instructions. 新增或修改 CLI 用法時，驗收前以 `--help` 或原始碼逐項核對本次改動的子指令、旗標與列舉值並記下輸出（僅證用法有效，不替代行為證據）。 When the scenario requires external action (filesystem, settings, process), require 外部可觀察 evidence (tool receipt + expected sentinel／artifact); `tool_uses=0` or missing artifact is `invalid`, and agent final 自述不算行為證據. Frame every runner as a 行為單元測試 (do not start full command infrastructure; give explicit output shape + line cap e.g. ≤30 lines).
3. **REFACTOR** — Add a new pressure or loophole scenario that could pass while evading intent. After fixing, rerun the original scenario and every regression scenario; keep only wording surviving all of them.

Red flags: "keep the candidate as reference" or "retrofit tests around it". Do not archive, consult, reapply, or adapt that candidate; after RED, write the GREEN change from the observed failure.

Failure-form selector:

| Failure form | Guidance form | Why |
|---|---|---|
| discipline skip | prohibition / rationalization table / red flags | Close the escape route instead of restating a rule. |
| wrong shape | positive recipe | Show the desired form directly. |
| omission | required slot | Make the missing artifact/decision impossible to overlook. |
| conditional | observable predicate | Tie the branch to an inspectable signal. |

Static validation (grep or contract test) does not replace behavioral evidence; keep this loop in `skill-creator` as the single local SSOT.

## 使用者本地規範（每次建/改 skill 都適用）

### 寫 skill 的判斷標準

1. **先過濾**——只固化「領域性解題流程」，純基礎對話能力（追問 / 清單 / 推薦）不做成 skill；提議新增規則或固化前先對照 `~/.claude/references/mechanism-iteration-materiality.md`（H1–H4／N1–N4）並檢查是否僅對單一對話偶發錯誤過擬合（需跨 ≥2 個獨立場景或屬不可逆高風險邊界）：AI 主動提案若僅命中 N1–N4（零 H1–H4）不得標為推薦新增規則或約束，但須照列理由且不新增停點；使用者當面點名替 skill 新增長期行為約束且實查僅命中 N1–N4（零 H1–H4）時，先簡短提醒兩句引用條目並請求**單次確認**後再動工，命中 H1–H4 紅線需求與一般非約束性微調不另設確認停點；能做成確定性檢查腳本／hook 或放入按需載入的 skill／reference 時優先走該處，不塞入 always-on `CLAUDE.md`／`rules/common/`
2. **寫「為何有效／關鍵轉折」**而非步驟流水帳；`description` 只寫觸發與排除條件、絕不摘要流程（防 Claude 照 description 走捷徑跳讀 body）。
3. **踩坑進 `LESSONS.md`**：body 只留改出的規則本身；每條一行、規則落地後刪敘事，段落不得只增不減。
4. **少用全大寫剛性命令**：ALWAYS / NEVER /「必須」多半是理由沒講清，改寫「為什麼」。
5. **重複手寫的 code 收進 `scripts/`**：反覆現場寫同形狀 helper/jq → 抽成固定腳本直接執行。
6. **description 寫完自測**：手列 3–5 句應觸發＋3–5 句不應觸發的說法逐句核對排除準確度。應觸發句至少一半取自使用者要這個功能時實際說過的話（本場對話或歷史查得的高頻說法）。如果新功能包含某個既有入口本來在做的事，而使用者平常用某句話叫那個入口，就把新功能掛到那個既有入口（擴充它的 description 或由它分流），讓那句話也叫得到，不另開新入口、也不把那句排進「不應觸發」；新功能做的是既有入口明文排除的事，照樣新建，也不拿那句當應觸發句。
7. **Self-Verify 評估與一回合一次契約**：僅在同時滿足「有結構化可對表 output ＋ 低中頻（<10/週）＋ 寫得出 3+ 條可判 PASS/FAIL 項」才加（任一否即跳過並記一行原因）。已出現判定漂移的條目附最短 PASS/FAIL 成對 anchor。結構照 `~/.claude/commands/save-session.md` Step 4.5（`subagent_type: skill-verify-auditor`，放於產出後、呈現前並加前一步指針）。
   - **一個回合、一個 skill、一次 auditor**（由 `hooks/skill-verify-once-gate.py` 硬擋）：**marker 一定放 description**（`skill-verify:<skill名>`，prompt-only 為舊寫法）；寫明不得重派 auditor 或用 `SendMessage` 續問；收尾必落四個 canonical token 之一（禁自創第五態，rubric 層字彙如 `NEEDS_HUMAN_REVIEW` 須明寫併入哪一態）：
     - `COMPLIANT` — 全 PASS／N-A
     - `FIXED_AFTER_AUDIT` — 有 FAIL 且已修；同句明寫「未經第二次獨立稽查」
     - `FAILED` — 有 FAIL 且修不掉；**刪除或收窄**撐不住的主張，禁原樣交付
     - `SKIPPED (<reason>)` — timeout／空輸出／格式錯誤／agent error，如實揭露
   - **token 寫進證據副檔，聊天只說人話**：給真人看的報告不出現 token、規則編號或 `self-verify`；修不掉的用一句白話說哪一點沒查到，稽核沒跑成就說「這份沒經過第二次檢查」。更正改進內文、只交一份；auditor 用 `run_in_background: false` 派，等回件才輸出。rubric 只對會誤導讀者的事判 FAIL，格式毛病不算，並要求逐處列全。
   - `deterministic test、lint、build 這類不是 auditor 的檢查不受此限`；此採用率結論不外推至 always-on 規則。
8. **同步更新 `~/.claude/skills/INVENTORY.md` 與詳檔**（`INVENTORY.md` 為 SSOT）：
   - **薄主表＋詳檔雙層結構**：主表保留前 6 欄（Project 前 4 欄）原字串，備註欄限 ≤180 字元一句定位＋詳檔連結；完整改版史與驗證紀錄寫進 `~/.claude/skills/inventory/<cluster>.md` 對應 `### <skill>`（Project 進 `skills/inventory/projects.md`）。
   - **局部讀取紀律**：更新前先 `command grep -n "<skill-name>"` 定位行號，再 `Read` `offset`/`limit` 局部讀取後 `Edit`，禁止整檔讀入。
   - 列規則：新 global（Audit=`yes`）／新 project（建或補 `## Project: <name> (<path>)`）／改 cloned description（Audit=`yes (patched)`＋日期理由）／回上游（`no`＋日期）／退役（刪除線＋日期理由）。
9. **Leading word**：同一組性質重複出現 3 處以上時，收斂成 pretraining 既有短詞（如 `tight loop`、`red`）在 description 與 body 共用。
10. **Completion criterion 要 checkable + exhaustive**：每步結尾寫可判 done/not-done 且窮盡範圍的條件，防 premature completion。
11. **用 context reference 不指名根部 instruction 檔**：查專案慣例寫「用 context 裡已有的專案指示與慣例」，不寫「讀 CLAUDE.md / AGENTS.md」（例外：寫回目標檔、不繼承 context 的 fresh subagent、不會自動載入的選配 doc）；描述 capability 不硬綁單一 CLI。
12. **改 description 必同日對齊 body 觸發段**：防止 router 看的與執行時讀的兩表面漂移。
13. **同段不混 instruction altitude**：高海拔原則與低海拔硬規則勿交錯擠同段（例外：硬規則緊跟其量化的原則）。
14. **環境即權威、文件只 cache 查不到的**：scripts/config/`--help` 本身即權威，文件只留不成文慣例、設計理由與 gotcha（理由落點仍守三層分工）。
15. **規則不釘模型名**：主力模型由使用者切換決定，寫死型號的規則換代就過期；需要指定執行模型時引用 `~/.claude/references/subagent-routing.md`。

**收工動線**：上列判斷標準＋Step 1–6 → 上方 `RED → GREEN → REFACTOR`（機械替換改跑三項程式檢查）→ 下方「6 種失敗模式」自檢 → 摩擦盤點（有摩擦就照 `~/.claude/friction/PROTOCOL.md` 用 Edit 插進該 skill `friction-log.md` 或 `~/.claude/friction/workflow-general.md` 的 `## 待折` 段，不接在檔尾；新 skill 依 `PROTOCOL.md` 評是否配檔）→ 帳本盤點（引入被 append 且供未來 agent 讀的檔須登記 registry）。如果本次實際改動會改 harness 或改到 3 個以上檔案，就在交回報前讀 `~/.claude/references/advisor-checkpoint.md` 的「4. 改檔入口」段判斷是否命中未覆蓋新風險；未命中直接交回報。預設不補 `~/.codex` 端入口，使用者明確要求才補。

### 診斷：6 種失敗模式（authoring 自檢＋debug）

先分軸：**紀律違反軸**（明知規則卻 skip）走上方 failure-form selector 的 discipline 列；**內容形式軸**對照下 6 種：

1. **Premature completion**：completion criterion 模糊 → 改 checkable + exhaustive（#10）。
2. **Duplication**：同義多處重複 → single source of truth。
3. **Sediment**：只加不減殘留 → 定期 prune。
4. **Sprawl**：單檔過長 → progressive disclosure 拆 external reference。
5. **No-op**：刪除模型本來就會的廢話；若模糊形容詞藏著真正要求，就改寫成可觀察結果或驗證條件；不要只換成更強的形容詞。
6. **Negation**：避免 `don't think of elephant` 反向錨定；優先用 failure-form selector 分類再跑 RED → GREEN → REFACTOR。

### 修改既有 skill 的接線判準

補新段必補接線，避免段落存在卻不在執行動線上：

1. **補新段必補指針**：前一步末尾加「完成後接 Step X / 段名」。
2. **副作用動作必是編號步驟**：寫檔／append／launchctl 等升格為編號步驟或 checklist，不藏散文。
3. **行動約束放決策點旁**：「不要做 X／此路退役／唯一例外 Y」放決策點旁，不放末尾說明段。
4. **自我檢查訊號**：非步驟段出現「必須／不可跳過／記得」＝位置錯了，須接線。
