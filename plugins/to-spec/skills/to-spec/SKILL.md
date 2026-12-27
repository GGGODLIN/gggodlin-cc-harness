---
name: to-spec
description: "Turn the current conversation into a spec — no interview, just synthesis of what was already discussed. Lands in the repo's spec convention: openspec/ change dir (validator-compliant) if present, else .scratch/{feature-slug}/spec.md. Use when a discussion has converged and it is time to write it down — 寫成 spec / 收斂成 spec / to-spec, or the local pipeline was chosen at kickoff. Do not use for: interviewing the user (grill-me / 訪談模式), reviewing an existing spec (/review-spec), or a topic that has not yet taken shape (brainstorm)."
upstream: mattpocock/skills
upstream-path: skills/engineering/to-spec/SKILL.md
upstream-pinned: 6654f6b
---
<!-- 本檔在契約測試底下：bash skills/to-spec/scripts/tests/adr-authoring-contract.test.sh && python3 ~/.claude/commands/tests/test_independent_verification_and_consensus_gates.py -->

# To Spec

將已收斂的對話與程式庫理解直接綜合成規格（不額外訪談）。

## Process

0. **Requirements gate — to-spec synthesizes, it never discovers.** 確認對話已有使用者實質決策與範圍答案；若仍模糊，停下改跑訪談（決策樹深或回覆猶豫時提議 `/grill-me`）。若未決項超出單場可收斂且多項須先查證／試做／配權限，提議 `/wayfinder`（附一句成本提醒：畫圖約耗一整場訪談）；明確同意才 invoke `wayfinder` 並停下。未決收斂完續進 Step 0a。

0a. **Sharpen offer（Step 1 前，僅未讀一手材料時）**：若本 session 已實讀目標程式碼／外部 API 文件、已跑 `/sharpen` 或使用者已答過此題，說明命中條件後跳過直進 Step 1；否則先核對可用的 skill。未安裝時，提問時明說無法直接查核，可另裝 `sharpen@claude-harness` 並重開 Claude Code，或拒絕查核繼續整理規格；不代裝、不代選。僅問一句（預設推薦跑）：「要不要先跑 /sharpen（唯讀查到底，再帶發現回來對齊）？我推薦跑，因為〈一句指出尚未實查的第一手程式碼或 API 材料〉。」同意且已接線才呼叫 `Skill(sharpen:sharpen)`（自備同名 skill 則用其實際入口） 並將其發現回帶 Step 0 檢查；拒絕則進 Step 1。

1. 必要時先查 repo 確認受影響模組與現有邊界，全程沿用領域詞彙與相關 ADR。如果這次有實質改動（只改字、排版或不改行為的整理除外），就在第 2 步前讀[決策回查](references/decision-revalidation.md)，把已查實的影響併入原討論，交接與送審依該指引分開。

2. 擬定測試 seam（優先沿用既有、越高越少越好，理想為 1 個）。如果需求涉及不變量（含權限、跨端契約），就在確認 seam 前讀 `references/verification-recipes-and-probes.md`「不變量驗證」，依該段合問或自選，不另開一輪。Check with the user that these seams match their expectations. Done when: the user has confirmed the seams. Then continue to step 2a.

2a. **ADR authoring gate — after requirements and test seams are confirmed, before drafting or landing.** Inspect each confirmed decision against the three ADR-FORMAT conditions: hard-to-reverse, surprising without context, and real trade-off. Only decisions with all three true enter one candidate decision set; if non-empty, make exactly one `domain-modeling` invoke for ADR authoring passing the complete candidate decision set with context, alternatives, and consequences (not once per decision). If any condition is false for a decision, omit only that decision and do not let it suppress other qualifying decisions; if none qualify, make zero invokes. This gate does not execute `check-decisions`; landing still follows `openspec validate`. Done when: every decision has a three-condition result, the candidate set is handed off once or empty, and the flow continues to step 3.

3. Draft the spec using `<spec-template>` below. Every User Story and Implementation Decision MUST carry a provenance tag（`[inferred]` 在 yagni 審查負舉證責任，編造引文算 finding）。寫 Testing Decisions 時逐條帶入步驟 2 的選擇，若此時才辨認出規則就先依同一配方選法。權限與跨端契約不因不是純函式而略過。已核准的條件式性質測試（`P1..Pn`）保留原編號、適用域及義務。對四類純函式（多步狀態機／聯鎖轉換、守恆算帳不變量、編解碼 round-trip、冪等／順序無關合併），只有該規則在該適用域選用性質測試時才新增 `P1..Pn`；已選其他方法或不適用的，不因模組形狀再加一套。若有條件式 PBT，就在寫 `## Testing Decisions` 前讀 [tests.md](references/tests.md)「Conditional Property-Based Testing (PBT)」，列明各條的輸入域與獨立 Oracle 邊界（衍生新產品承諾則退回補來源標記；一般 CRUD／UI 省略）。續進 Step 3a。

3a. **Behavior completeness pass**：只補該功能實際會遇到的非正常路徑行為並折入 User Stories 或 Implementation Decisions（保留來源標記），不加空標題或行為矩陣。Then continue to step 3b.

3b. **規格矛盾獵手（落檔前快篩）**：正式落檔前（同時覆蓋 OpenSpec 與 `.scratch` 兩條落檔路徑），自動派一席 `routed-judge`，**只讀待審規格草稿**、**禁止讀取本機其他檔案**、禁改檔且**不夾帶主 session 的結論傾向**，構造**最多 3 組**具體輸入／數字／事件時序證明條文互斥。回傳 0 組矛盾時**靜默**依 Landing convention 落檔；抓到 ≥1 組矛盾時暫停落檔，呈現反例與影響供使用者拍板，修正後直接落檔，**不自動進入第二輪**。逾時／429／格式異常則記「**規格矛盾獵手未完成**（原因）」，不冒充已驗證零矛盾，繼續落檔。Done when: 0 組矛盾落檔、≥1 組拍板修正後落檔、或記錄未完成並完成落檔。

4. Hand off with one question before ticketing: 「要不要先跑 /review-spec？spec 是模型代寫時建議至少跑 yagni 軸（審值不值得，可單獨跑）。」拒絕則建議接 `/to-tickets`。

<spec-template>
## Problem Statement
## Solution
## User Stories
編號列：`1. As an {{actor}}, I want a {{feature}}, so that {{benefit}} {{source-tag}}`
必填 `{{source-tag}}` 三選一：`[user: "<verbatim quote>"]`（若回覆為短指代如 `a`／`照推薦`／`可以`，須核對所指選項範圍，超出標 `[inferred]`）、`[evidence: <data source>]`、`[inferred]`。
## Implementation Decisions
每條尾附必填 `{{source-tag}}`。**Do NOT include specific implementation file paths or code snippets**（極易過時；唯一例外：prototype 產出比散文精確的決策片段如 state machine／schema 可精簡內嵌並標註來源）。
## Testing Decisions
公開行為測試原則、受測模組、既有測試先例；有不變量時逐條列出規則來源、適用域、方法和選擇來源，依步驟 3 在對應規則下列適用的 Conditional PBT 規格（[tests.md](references/tests.md)）。
## Out of Scope
明確列出本次規格排除的範圍邊界（不可省略）。
## Further Notes
- **Referenced rules (when applicable)**：凡受既有 repo 規則、ADR、`CLAUDE.md` 或 skill 慣例驅動的決策，必在此列「檔名 — 章節標題」（如 `~/Desktop/projects/CLAUDE.md — 「規則：何時開新資料夾」`、`skills/tdd/tests.md — 「Conditional Property-Based Testing (PBT)」`），供 `/review-spec` yagni 附檔核對，避免被誤判為無據 `[inferred]`；無則省略。
</spec-template>

## Landing convention (單一功能只選一條路徑，不混用)

- **有 OpenSpec 骨架**（存在 `openspec/AGENTS.md`、`openspec/changes/` 或 `openspec/specs/`）→ 依其 `openspec/AGENTS.md` 落地：`proposal.md`（Problem＋Solution＋User Stories＋Out of Scope）、`design.md`（Implementation＋Testing Decisions；小改可併進 `proposal.md`）、`specs/<capability>/spec.md` delta（`## ADDED/MODIFIED/REMOVED Requirements`；validator 硬規：無編號 `### Requirement: <title>`、正文含英文 `SHALL` 或 `MUST`、至少一個 `#### Scenario:`）。Done when: `openspec validate <change-name>` 全綠。
- **無 OpenSpec 骨架**（無 `openspec/`，或僅有 `domain-modeling` 的 `decisions/`／`glossary*`）→ 依模板寫入 `.scratch/{feature-slug}/spec.md` 並告知路徑。
