---
name: review-implement
description: "Use after a spec-backed implementation reaches closeout and before shipping when a post-implementation scope or YAGNI review is needed, or when the user explicitly invokes `/review-implement`. Do not use for pre-implementation spec review, correctness code review, or code repair; use `review-spec`, `/code-review`, or `implement` instead."
---

<!-- 本檔在契約測試底下：bash ~/.claude/skills/review-implement/scripts/tests/review-implement-contract.test.sh -->
<!-- 本檔在契約測試底下：bash ~/.claude/skills/implement/scripts/tests/review-implement-handoff-contract.test.sh -->
<!-- 本檔在契約測試底下：bash ~/.claude/skills/implement/scripts/tests/architecture-visual-gate-contract.test.sh -->

# review-implement

提出選項或開始審查前，先向讀者說明所需條件；未接線時，回覆須列出缺件、影響與具體補法，不代為配置或派工。Git、可用的 `routed-judge` 與審查模型額度。若未配置，請先依本市集 library/agents/routed-judge.md 設定角色，否則審查不能成立。回報前核對 Git 狀態，未查的前提列為未驗證，不能只憑有提交就判定工作樹乾淨。

置於 implement closeout 測試、code review、修正與 local commits 後，final push／PR handback／archiving 前之唯讀 post-implementation acceptance gate。Scope 檢查實作是否留在 accepted scope 內；YAGNI 檢查 final diff 能否縮小而仍滿足同一組 confirmed acceptance。兩軸分開，Main 保留 evidence verification 與決策責任。

## 1. 自動選軸與 Opus 席，揭露後鎖定 target

1. 本 Step 1 為唯一 user-facing SSOT。Stage 啟動後、任何 reviewer dispatch 前依序輸出固定三句、自動選軸揭露、可配矩陣、`Recommended seats` 與固定選單，輸出完不等回答直接接第 2 步：

   ```text
   剛完成 implement、測試與 commit。
   現在要確認實作留在 accepted scope 內，並看看能不能縮小。
   選 a/all 跑兩軸；選 b/scope 或 c/yagni 跑單軸；選 d/skip 只記 WAIVED，不跑 review。
   ```

   - **自動選軸**：軸由推薦規則自動決定——一般 spec-backed work 跑 `scope`；符合任一 long-axis signal 時跑 `all`（存在 wayfinder、ticket count >= 3、跨 session／resume boundary、或 code review 產生 ≥3 confirmed core findings）。
   - **Opus 與 Fable 席**：自動選出的軸一律用 Claude 側的 Opus 席（`routed-judge`／`opus`：`scope` 派 `opus/scope`，`all` 派 `opus/scope` 與 `opus/yagni`）。揭露要寫明選了哪軸、哪幾席、依哪一條訊號（無則寫「無 long-axis signal」）。Fable 席耗外部額度，Fable seat 只在使用者明選時才派，沒有回答就不派、也不擋收尾。使用者若已在 invocation 或同輪訊息說 skip 或指定 seat，以使用者說的為準。
   - **可配矩陣**：先把 Scope／YAGNI 當工作目的、把 model／execution path 當執行選擇；模型／執行路徑為列、當次適用審查角度為欄，每個 cell 都標 `推薦`、`可選`、`需補材料／工具` 或 `不可用`（自動選出軸 Opus 標 `推薦` 註「自動派」，未選軸標 `可選`）：

   | 執行路徑／logical model（resolved model） | Scope | YAGNI |
   | --- | --- | --- |
   | `routed-judge`／`fable`（`fable`；native 從 model options cache 解出，vendor 從既有 mapping 取值） | `<本輪狀態>` | `<本輪狀態>` |
   | `routed-judge`／`opus`（`opus`；native 從 model options cache 解出，vendor 從既有 mapping 取值） | `<本輪狀態>` | `<本輪狀態>` |

   這兩列不是固定推薦；每次依本次任務與材料填狀態（例：需獨立觀點可標 fable `推薦` 仍等明選；這只是示例，不是預設或能力排名）。缺 mapping／材料／工具能力寫明原因不隱藏不靜默換列；只知 alias 時 resolved model 寫成 `unknown`。推薦理由只引材料完整性、本地讀取需求或獨立觀點；同級模型是選用前提，不把名稱或階級寫成量測排名。
   - **矩陣後、選單前**輸出 `Recommended seats: <model>/<axis>[, ...]`（只列 `推薦` 席）。使用者可用自然語言回「照推薦」、「scope 用 opus」、「all 都用 opus」、「scope 用 opus 和 fable」或增減角度（整句即選擇，勿接問句尾綴防授權 gate 擋下）；派出後才到的回答只增加尚未派出的 seat，已派不重派。只回 axis 或字母時僅用推薦席；未明說且非自動選出的 seat 不啟動。

   ```text
   Choose review axes:
   a. all
   b. scope
   c. yagni
   d. skip
   ```

   僅接受 top-level user 之完整 axis、固定字母或明含 model／axis 之自然語言，把字母轉成 semantic axis 後再寫 report。沒有回答不阻擋；report 記錄 semantic axes 與 selected seats。

2. 使用者說 `skip` 時直接接第 8 節寫 `WAIVED`（不需 target／model）。其餘確認 stable `base_sha` 與 `head_sha` 皆為 feature commit 並取 final diff；未 commit 的 working tree 記為 `BLOCKED`（不審 moving target、不設 speculative size gate）。

3. 一個 feature 只使用一份 report（`openspec/changes/<change>/review-implement.md` 或 `.scratch/<feature>/review-implement.md`）。新 Run 先 append input 與 start event（記選擇來源（auto 或 user））再派工。

## 2. 組兩個互斥的 context

1. **Scope packet**：Main 從 save／resume handoff 遞迴追蹤 handoff path、session IDs 與 transcript references；每條 edge 都記錄一個唯一 handoff／session-ID evidence tuple。缺 edge、多候選、ID 不符或歧義皆將 Scope axis 記為 `failed`、Run 記為 `BLOCKED`（不猜 chain、不丟回使用者）。Authority 順序：最新 explicit top-level user-authored decision → accepted wayfinder／grill resolution → spec → ticket → code convention（assistant／tool／agent／外部引用只作 evidence，後續 top-level user 明確接受後才升為 scope；同層衝突留 `PLAUSIBLE` scope finding）。Scope packet 只交 raw-session paths、authority contract 與 stable diff（按需 Read／search），禁附 Main conclusion、YAGNI output 或複製整段 raw session。
2. **YAGNI packet**：只放 confirmed requirements、acceptance clauses／IDs 與 stable final diff；排除 raw sessions、作者辯護、implement-author conclusion、前輪 findings 與 Main final judgment。每條 YAGNI finding 要求 diff hunk、較小替代方案，以及仍滿足的 acceptance IDs。

## 3. 依選定 seat 沿既有 routing 形狀派 reviewer

logical model 與 resolved model 分開記錄（native 取 model options cache、vendor 取 mapping、僅知 alias 記 `unknown`、派完由 subagent jsonl `message.model` 補實值）；缺 mapping、材料或工具能力的 cell 不派工。自動選出的 Opus 席不等回答直派（hook 對無使用者選擇之 Opus 席留 `would_deny` 稽核列並放行屬預期，不補使用者選擇、不改 marker、不換 `subagent_type`）：

```text
Agent(
  subagent_type: "routed-judge",
  model: "opus",
  description: "<review-implement-selection:v1 model=opus axis=scope>",
  prompt: "<Scope packet + scope-only instructions>"
)
```

Fable 席用 `model: "fable"` 與 `<fable-ok> <review-implement-selection:v1 model=fable axis=scope>`；YAGNI 換 `axis=yagni`。既有 `<review-implement-fable:v1 axis=scope|yagni>` 仍可讀作相容快捷方式，新選用記 generic selection marker；不改 `subagent_type`、不裸派 Fable、不加新 permit。
- 每 `<model, axis>` 恰派一次；同一 axis 可選兩個不同 model，不暗加未選席；選 `all` 時平行派出本輪 selected 的 seat，兩個不同 model 的 prompt 不放對方 output、finding 或結論。報告只列本輪 selected seats。
- failed-seat retry 先以新的成功 `Skill(review-implement:review-implement)` invocation 重新顯示同一份矩陣與固定選單，使用者重選後只派失敗的 `<model, axis>` seat（成功 seat 不重派）。

## 4. 收齊結果，對失敗 fail closed

等本輪所有 selected seat reviewer results 都回來後才進 Main triage。Reviewer failure、實際發生的 context overflow 或 Scope chain 不完整皆判該 seat 失敗、軸 `failed`、Run `BLOCKED`（不靜默換模型、不要用 speculative session／byte limit 先拒絕）。同軸一成一敗時成功 seat output 仍附在同一 Run，供使用者選 retry（重呼 skill 顯示同一份矩陣與固定選單後只派失敗的 `<model, axis>` seat）、換 mapping 或 waive（記 `waived`，不改寫為 `completed`）。

## 5. Main 逐條驗證與決策

收齊後逐條查 evidence 再定案：合成只使用本輪 selected seats 的 output（按 `<model, axis>` 留來源；未選 seat 不補成缺席、不寫成完成）。每條查 source／requirements evidence；僅 behavioral claim 跑 regression test；僅 safety／risk claim 查 threat model。去重後依授權缺口分流：

- **Scope finding 用 `S1`、`S2`…**：附 session path、event／turn ID、verbatim top-level user quote 與 implementation file:line，標 `CONFIRMED` 或 `PLAUSIBLE`（誤讀則 dismiss）。`CONFIRMED` scope finding block completion；`PLAUSIBLE` scope finding 按授權缺口與信心分流——留在已批准目標內、不新增對外介面或承諾、不改 acceptance 與風險承擔之高信心內部細節由 Main 查證後自決 `accept`（轉 repair obligation）或 `dispute`（留 evidence 與理由）；涉及未批准的需求縮減、新承諾、範圍擴張、風險承擔改變，或低信心無法確認授權的 `PLAUSIBLE` scope finding 才上呈使用者。
- **YAGNI finding 用 `Y1`、`Y2`…**：附 diff hunk、較小替代方案，以及仍滿足的 acceptance IDs。是否上呈只看授權缺口，不看 finding 數量、reviewer 異議或可撤回性：留在已批准授權內、且不改既有 acceptance 的條目由 Main 查證後自決 `accept` 或 `dispute`（無實益 `dispute`）；屬未批准的需求縮減、新承諾、範圍擴張或風險承擔改變，才標使用者待決策，且只暫停依賴該決定的工作，已批准且不相依的工作繼續。
- 列數只影響呈現：列數多時先給完整 overview 再逐條分流；不因列數 >5 停止自動處理，也不隱藏、刪除或合併到使用者看不到的 finding。

**橡皮圖章訊號（實算不靠記得）**：派 reviewer 前先讀回同一份 report 既有 Run 的 disposition 行（`grep -h '^- disposition:' <report 路徑>`），計算前幾輪 substantive finding 與 accepted 數並印給使用者（首輪查無前輪 disposition 就明寫查無，不要當成乾淨）。**連續 2+ 輪有 substantive findings 而 0 條 accepted** 即停下攤開 Main 判定理由供查。

## 6. 保持唯讀，讓 implement 完成既有 obligation

Reviewer 與 review-implement 不修改 production code，只將 accepted findings 交回 implement 並 append report event。每次 repair 後只對 accepted 的原始 finding IDs 與驗收證據做 targeted recheck：targeted recheck 不得新增 finding；失敗就維持 `BLOCKED` 依既有 correction budget 退回 implement（僅 budget 用盡、擴 scope 或開新 full review 問使用者）。不要在 targeted recheck 後自動開新的 full review；所有 targeted recheck 通過且 implement 對新 `head_sha` 跑完 final suite 後 Run 轉 `PASS`。

## 7. 單一 append-only report 與 disposition 格式

歷史 event 不覆寫，僅 summary 更新現況；Axis status 只列 selected axes（未選不算 `waived`），selected seats 記 `<logical model, axis>`：

```text
## Run 1
### Input
- target:
- base_sha:
- head_sha:
- spec:
- tickets:
- raw_session_paths:
- selected_axes:
- selected_seats:
- logical_models:
- resolved_models:
- started_at:
- session_count:
- total_raw_bytes:
- elapsed_time:
- token_use:
### Axis status
- scope: completed | failed | waived
- yagni: completed | failed | waived
### Events
### Findings
### Main decisions
### Dispositions
### Repair obligations
### Targeted rechecks
### Summary
- Run status: PASS | BLOCKED | WAIVED
```

Run status 僅三態：`WAIVED`（`skip` 或 selected seat／axis 明 waive）、`BLOCKED`（seat failed／未決／chain 缺／obligation 未過 recheck）、`PASS`（每個 selected seat 所屬 axis 都是 `completed`、全部 recheck `pass`、且對新 `head_sha` 完成 final suite）。

`### Dispositions` 逐條固定一行（與 /review-spec 落檔共用同一形狀；無上呈也寫全 `user=n/a`）：
```text
- disposition: <ID> | <class> | main=<verdict> | user=<verdict> | <一行理由>
```
`<ID>` 為 `S`/`Y` 編號；`<class>` 為 `scope`/`yagni`；`main=` 為 `CONFIRMED`/`PLAUSIBLE`/`dismissed`（Scope）或 `accept`/`dispute`（YAGNI）；`user=` 為 `accepted`／`dismissed`／`deferred`／`n/a`（`n/a` 代表 Main 自決、沒上呈；上呈者不預填）。

## 8. `skip` 只代表明確 waiver

使用者選 `skip` 或固定選單的 `d` 時不派 reviewer，寫入 explicit `WAIVED` Run event（`selected_axes: none`、`selected_seats: none`，Scope 與 YAGNI 記 `waived`），可說 waived、不可以宣稱 review `PASS`。

Opus 席派出後才收到 `skip`：已派的 seat 不中止、照常完成並記錄（各軸照實 `completed`/`failed`）；Events 補記使用者 waive，Run 記下使用者的 waive、Run status 寫 `WAIVED`、Summary 註明已派 seat 與結果、已回 findings 照第 5 節揭露，不宣稱 `PASS`。

## 首版邊界

僅提供 stage 指令、既有 routing gate 授權形狀與 contract test；不新增 Workflow、hook、binary、reducer、manifest、agent definition、context-size gate 或 session-chain producer，不重做 `/review-spec`、`/code-review`、測試或 TDD，也不宣稱 reviewer reasoning、dedupe 或 status reduction deterministic。
