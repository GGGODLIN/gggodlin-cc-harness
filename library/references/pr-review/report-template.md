### Report Structure

````markdown
# PR #<number> Code Review 比較報告 · SHA <short reviewed source SHA>

只有 `review_input_basis.input_binding: verified` 才加 `· SHA <short reviewed source SHA>`；未驗證時維持 `# PR #<number> Code Review 比較報告`，並明寫「review input 未驗證；不宣稱 Reviewed SHA」。

**Report projection schema**: 2

**PR**: [owner/repo#number](URL)
**標題**: ...
**作者**: ...
**分支**: `head` → `base`
**變更**: N 檔案, +A / -D
**審查日期**: YYYY-MM-DD
**Review input basis**: source repo `<source_repo_uuid>` + source SHA `<full source SHA>`；destination repo `<destination_repo_uuid>` + destination SHA `<full destination SHA>`；`input_binding: verified | unverified`
**Trunk**: `TRUNK=<x> (source: profile <path> | origin/HEAD | default master)`（Step 2.5）
**Review continuity**: `source_continuity=CURRENT|NEW_COMMITS|HISTORY_REWRITE|UNKNOWN`；`base_changed=true|false|unknown`；`review_context_changed=true|false`
**Prior review continuity**: `N-A (no prior audit)` / `SKIPPED (<reason>)` / `CHECKED (fixed F / still-open O / stale S)`
**Review selection**: `REVIEW_SELECTION` 完整 cell 狀態與 selection reason；selected set=<叫用指令或矩陣回覆明確選定的組合>；`not-selected` 且 `recommended` 標「推薦但未選」
**Selected set**: 只列 `status=selected` 路徑與角度；只有選定的初次模型／角度才進入審查工具、Reviewer models 與發現總覽欄。cancelled／not-selected／unavailable／needs-material 不派工、不算必須完成、不算成功；既有 verification role 依 4.1／4.2 contract 呈現。
**審查工具**: 只列 selected set 路徑，reviewer 名稱與 runtime model 對齊 dispatch receipt；無 selected seat 寫 `REVIEW_SELECTION=SKIPPED`
**Reviewer model 記錄規則**: 不以 preset／frontmatter／logical alias 猜 observed model；requested 與 observed 分開記，模型識別未知就寫 `UNAVAILABLE`。
**Reviewer models**: orchestrator=<main model>；selected initial reviewers=<逐支 receipt 實際 model>；既有 verification roles=<receipt model 或 N-A>；selected formal-spec reviewer=<SPEC_COMPLIANCE requested／observed／effort／tools>；未選定／cancelled 不列入。
**覆蓋 (ENH-A)**: selected primary `|F|=N` → covered C / no-issues R / skipped S / **missed M**（未選 primary：`N-A (primary not selected)`；chunked: 是/否，門檻 15 檔 or 800 行）；範圍模式照 `coverage.counts` 寫三個數字：`|F|=N` → 已審 A / 明確跳過 S / **未交代 U**（A+S+U=N），不寫 covered／missed
**定位 (ENH-B)**: selected findings anchored exact X / ambiguous Y / **FAILED Z**
**React-doctor (2.97)**: 新引入 N 條 / 未引入新問題（既有 M 條不計）/ SKIPPED (<reason>) / N-A（非 React PR）
**Type-aware diff-lint (2.975)**: 新引入 N 條 / 改動檔內未引入新問題 / SKIPPED (<reason>) / N-A（無 TypeScript 檔）；有 `skipped_files`／`unchecked_files`／`unbaselined_files`／`generated_files`／`unmatched_files` 時附在行尾；只查改動檔、不涵蓋改動波及的未改動檔；只出現在單一 PR 報告；非初次 reviewer selection cell
**Formal spec traceability (2.65)**: selected formal-spec cell 的 `SKIPPED (<reason_code>)` 加三態之一——`SKIPPED (no normative source)` / `SKIPPED (normative sources scanned, none intersect)` / `SKIPPED (scan not run: <原因>)`——/ `DISPATCHED（clauses C / findings F / observations O / invalidated I）` / `FAILED (<reason_code>)`；未選定寫 `N-A (not selected)`
**審查軸狀態**: 只列 selected initial set 與既有 4.1／4.2 verification results（PASS／FAIL／N-A + 證據或原因，禁 PENDING；取消初次 reviewer 不算未完成，也不算已完成）。

---

## 待確認問題

（Step 3 彙整後仍答不了的 `OPEN_QUESTION` 才出現，無則整段省略；非 finding、不分級、不進發現總覽／inline comment／Step 4，無題數上限。）

段首第一句固定寫：「本輪有 N 題重要未知尚未排除；發現總覽沒有 Must Fix 或 Should Fix，不代表這些風險已經排除。」

| # | 問題 | 相關的已確認改動 | 未知 | 查過 | 答案好／壞時的處置 |
|---|---|---|---|---|---|
| Q-01 | <問句，不下斷言> | `<path:line>` | <剩下前提> | <查過來源與原因> | <兩種答案處置> |

再審時不自動承接上輪題目，由 Main 依現況決定是否仍列。

## Spec 依據

- 偵測到 spec/plan：列檔名＋關鍵 goals / non-goals / decisions 摘要＋transport mode；標 spec 作者（同人→「⚠️ spec 作者 = PR 作者（out-of-scope 判定以此 spec 為據時，注意利益重疊）」；不同人→「spec 作者：<name>（≠ PR 作者）」）。未偵測到→「此 PR 未附 spec／plan 文件，按一般 PR 流程 review」。
- 僅 selected formal-spec cell 列 `SPEC_COMPLIANCE` receipt（`gate`、`dispatch`、`dispatch_count`、`reason_code`、`requested_model`、`observed_model`、`effort`、runtime tool call count/names；未選定寫 `N-A (not selected)`；`SKIPPED` 明列 0 clauses／0 findings 與 2.65.1 掃描三態之一：`SKIPPED (no normative source)`、`SKIPPED (normative sources scanned, none intersect)`（附掃到的來源數 N）或 `SKIPPED (scan not run: <原因>)`；`FAILED` 留穩定錯誤碼不補派，缺 runtime model 或未綁 dispatch 記 `observed_model=UNAVAILABLE`）。
- `DISPATCHED` 時僅從最後一次 reducer `human_projection` 列 clause classification counts、admitted finding／observation／invalidated counts 與 stable reason codes（可列 admitted clause ID 與 spec anchor；禁列 invalidated ID 或語意內容；C4 finding 併入 selected 欄，不增獨立軸欄）。

## 變更概要

Per-file table: filename, change type, description（一般 PR 加 Step 2.55 的 provenance 欄。段首列 `authored`／`inherited`／`未知` 實際分佈、可取得的固定提交範圍與未知原因）。

## 上一輪 findings 對帳

無 prior audit 寫 `N-A — no prior audit`；載入失敗寫 `SKIPPED — <reason>`；載入成功但 0 actionable 寫 `CHECKED — 0 actionable findings`；其餘僅用 Step 4.7 `PRIOR_REVIEW_RECHECK`，每個 prior actionable finding_uid 恰一列：

| 前輪 finding_uid | 問題 | 狀態 | 本輪證據 |
|---|---|---|---|
| `<20-hex>` | <前輪問題> | `FIXED | STILL_OPEN | STALE` | <current file:line／test／binding evidence> |

`STILL_OPEN` 不因本輪沉默省略；`FIXED` 不因 anchor 消失成立；`STALE` 禁寫已修；不把前輪算成新 reviewer consensus。

## React-doctor 機械掃描

（僅「新引入 N 條」時出現；每條列 rule id + file:line + 修法提示 + CC 建議級別；與模型 finding 重合者改於該 finding 複查欄註佐證。）

## 型別新增違規機械掃描

（僅 Type-aware diff-lint header 為「新引入 N 條」時出現；格式同上：rule id + file:line + 一行修法提示 + CC 建議級別。`no-unsafe-assignment` 的修法寫在輸入端驗證或收窄型別，不寫「改型別註記」。Step 2.975）

## 發現總覽

**Row ordering**: 依最終建議分組排序 Must Fix → Should Fix → Nice to Have → 參考用（組內依編號重排 `#1, #2, ...`；raw severity 保留於儲存格但不主導排序）。每條 selected finding 給定：

```text
finding_uid = sha256(file path + verbatim anchor + normalized root cause)[:20]
display_ordinal = current report order, such as F-01
action = auto-fix | ask-user | no-op
action_reason = one sentence
```

若前提改變會影響權限、資料正確性、對外承諾或難以撤回的取捨，且前提有據，在原 Action 理由同一句標明「審查建議」、成立前提與可揭露的來源。引用既有決定只指回原決策者與出處，別把本輪建議寫成真人處置。

Use `finding_uid` for selection and mutation operations; `display_ordinal` is human-facing only. Uncertain ownership defaults to `ask-user`. 表下方逐字加一句：`auto-fix 只是處置建議；沒有使用者另行下令，不修改 code、commit、push 或 PR。`

**動態欄位（α 結構為唯一結構，禁折疊成單一 Sources 欄）**：每個 selected source cell 才產一欄（未選／cancelled／unavailable／needs-material 不產欄）；選定單席就以單席報告（仍保留 4.1／4.2 交叉驗證與 Main adjudication，失敗寫 `FAILED`／`INCONCLUSIVE`）；多軸複查以 `/` 分隔。

| # | 問題 | CC | Cdx-N | Cdx-A | Gem-P | Gem-F | CC 複查（非 CC 軸） | 最終建議 | Action | Action 理由 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | XSS | CRIT | CRIT | — | CRIT | HIGH | Cdx-N CONS / Gem-P CONS / Gem-F CONS | Must Fix | `auto-fix` | 修法明確且局部 |

表後每條 finding 輸出一行 canonical internal record（與表格一致）：
```text
F-01 finding_uid: <20-hex> action=<action>
```
僅 `action=no-op` 且無可定位 `file:line` 的純架構觀察才可在行尾加 `inline=none`；`auto-fix`／`ask-user` 禁加此 marker 並必出 Inline Comments block。

### Inline Comments per Finding（直接複製貼到 PR review）

依發現總覽順序為每條可定位 finding 產出可直接貼上 PR 的獨立區塊（不寫「見上方 #3」，多位置拆 `#Na`/`#Nb`）：
- **Heading**: `#### #N <口語短標題>`（描述發生什麼事，非分類標籤；內部保留 `finding_uid` 不暴露作標題）
- **File / Line / Comment**：繁中 fenced ` ``` `，像同事順手留言的口語短句，指名具體變數／位置＋精簡修法（僅真的跟 spec 衝突時附 `Spec line NNN: "..."`）。
- **Severity tag 分場景**：report 內 inline-comment block 開頭**不加** `[Must Fix]` tag；實際 Step 8 post 到平台時才自動 prepend `**[Must Fix]**`／`**[Should Fix]**`。
- OUT_OF_SCOPE / REFUTED 亦出 block（歸「參考用」），開頭口語標明「不是 PR 缺陷」與原因；無 `file:line` 的純架構觀察不出 block。

### CC 原始 findings (first-pass, context-aware; selected cells only)
Verbatim per selected CC cell: Severity, File:line_start-line_end, Problem, Impact, Suggested fix, Search-proof.

### Codex 原始 findings (first-pass, diff-only; selected cells only)
Verbatim per selected Codex cell (never edit/filter): Severity, File:line_start-line_end, Problem, Impact, Suggested fix, `confidence`.

### CC 對 Codex 的複查結果
For each selected Codex finding, show 4.1 verdict (`CONFIRMED`/`REFUTED`/`PARTIAL`/`OUT_OF_SCOPE`/`INCONCLUSIVE`/`SKIPPED (strict-liability passthrough)`), CC evidence, and 備註（verifier 失敗寫 `FAILED`／`INCONCLUSIVE`）。

### Codex 對 CC 的複查結果
For each Step 4.2 finding (non-strict-liability selected CC + all selected C4), show 4.2 verdict, 原始→校正 severity, Codex evidence, 備註（非 C4 strict-liability 與 4.1 已 CONFIRMED 標 SKIPPED；C4 必驗）。**Codex verify pass 失敗時**標「Codex 複查 CC 失敗 — 本輪 Step 4.2 輸入 findings 無 cross-axis 證據」，該批（含 strict-liability C4）視同 INCONCLUSIVE。

## Action Items

All selected findings shown below (refuted ones in「參考用」; never from unselected/cancelled cells).

**分級前先看證據**：若 Step 4 因審查者自寫的重現測試缺證而列「待查證」，即使 HIGH 或多席同意也只列「參考用」與 `action=no-op`。保留原判和缺口，行內留言只寫待查事項，不建議修碼。多目標在送 `reconcile` 前對缺證的各來源同樣處理。其餘 `INCONCLUSIVE` 照原分級。

**Severity calibration**（SSOT = `~/.claude/skills/bitbucket-pr-review/SKILL.md` 6c + 6d；有 `corrected_severity` 時以它作為下列分級門檻判定依據並保留原 severity 與 `severity_reason`，列順序仍依最終建議分組）：
1. **6c Refactor Intent Gate**：移除／削弱防護類先驗 spec / PR description / commit message 三層意圖並追蹤接手 invariant，結論寫備註。
2. **6d rules**：6d-1 hedge cap / 6d-3 Must Fix 雙半條件（具體重現路徑＋不修就壞「會出貨的東西」）；lone finding 依 Step 4.3b。
3. **Provenance cap（Step 2.55）**：inherited 檔 finding 視同範圍外，即使 CONFIRMED 也 cap 參考用＋建議另開 ticket（comment 開頭標明該檔沿用 PR base），理由寫備註。歸因 `未知` 的 finding 照一般規則分級並在備註保留原因。
4. **重要性上限（最後一關）** — 如果 finding 的 Step 4 結論是 CONFIRMED 或 PARTIAL（不分 CC 或外部來源），或是沒被 4.3a 判 OUT_OF_SCOPE 的 consensus finding（跳過 4.1／4.2 真實性驗證），就在定最終建議前讀 `~/.claude/references/final-gate-materiality.md` 判重要性；INCONCLUSIVE、REFUTED、OUT_OF_SCOPE 不套用，M5 不用於本步。判為「成立但不重要」的 finding 最終建議最高 Nice to Have，只降不升；與上面幾項及作者校準並存時取最低。備註寫「重要性：<條目編號>＋一句理由」（M2 附保護位置或前提組合），照列不刪；必報項與整體方向意見不可判不重要（G1–G4）。多目標模式下，同一根因的每個來源都套同一個判定，並在 Step 4.8 送 `reconcile` 前套用。

**Author calibration (Step 2.2)**：必印「校準套用」一行（已套用項目須逐筆標明 `finding # + calibration entry cited`／「校準檔已載入、本輪無套用」／「無作者校準檔（<author-slug>.md 不存在）、本輪無套用」／「範圍模式不套作者校準」）。

### Must Fix（合併前必修）
候選（consensus、CRITICAL／strict-liability、4.1/4.2 CONFIRMED）皆須過 6d-3 雙半條件（不阻擋發布的 consensus 落 Should Fix；strict-liability 豁免）。

### Should Fix（強烈建議）
selected CC HIGH（4.2 非 REFUTED/OUT_OF_SCOPE）、4.1/4.2 PARTIAL、selected Codex/CC HIGH INCONCLUSIVE。

### Nice to Have（可選優化）
selected MEDIUM / LOW。

### 參考用（REFUTED、OUT_OF_SCOPE 或自寫重現測試待查證）
保留對偶來源（4.1 CC 驗 Codex / 4.2 Codex 驗 CC），呈現雙方證據交使用者自判（不寫成「CC 錯了」）。

## 審查工具比較

投影進拍板主報告；數字只寫有出處者，取不到寫 `UNAVAILABLE` 不估。

### 誰抓到

| 組 | <席位>（<實際模型>） | <席位>（<實際模型>） | 裁決 |
|---|---|---|---|
| F-01 <問題短名> | ✅ HIGH→MEDIUM | — | ✅ 採納（Must Fix） |
| F-02 <問題短名> | — | ✅ HIGH（OUT_OF_SCOPE） | ❌ 不採納（規格已明訂部署順序） |

每組一列；每席有交件初審席一欄（`requested→observed` 或 `UNAVAILABLE`；多 chunk 併一欄；查證席不當欄；失敗席列於表下 `FAILED：<席位>（<原因>）`）；格子標 `✅ <原始 severity>`／下修／`（REFUTED）`／`（OUT_OF_SCOPE）`／`—`；裁決標 `✅ 採納（<最終建議>）` 或 `❌ 不採納（<理由>）`。

### 各席位短評
每欄 2–4 行：(1) 抓到幾組與獨有成立 F 編號；(2) 推翻／OUT_OF_SCOPE／下修數；(3) 漏掉的 Must/Should Fix F 編號或「無」；(4) 本輪觀察（不寫成長期結論）；(5) 成本（token／金額／耗時或 `UNAVAILABLE`）。

### 交叉驗證統計
重疊率、4.1/4.2 結果分佈、對抗式第三軸獨有成立組數（未選寫 `N-A（本輪沒選對抗軸）`）、獨立性（查證席與被驗席同模型須寫明獨立性較弱）。

## 沒做的部分（結案對帳）

- 逐項列失敗軸、工具失敗、未啟用條件關卡、缺證據、未驗證前提（無寫「無」）；缺 `conventions_docs` 列 `conventions_docs 缺檔：<path>`。
- 每項寫 `PASS / FAIL / N-A` 與理由；零 finding 亦完整列軸狀態、覆蓋、C4／spec 與本節。
- Self-Verify 修正缺口須列規則編號、原缺口、修正方式並寫「未經第二次獨立稽查」。

## 這次審查範圍

合併各 reviewer 末段「這次審查範圍」（格式照 `~/.claude/references/review-dispatch-principles.md`「合併與揭露」，無關標準不寫）：
- 套用的標準／相關但沒套用（各附理由）、證據不足、沒完成（含未審整合面與沒回來的席位）。
- 底線：已完成 | 底線未完成：<原因>（語言 reviewer 停審、沒回來、方法組沒載入都寫底線未完成；只做註解清掃寫「只做註解清掃，沒有程式碼正確性與品質審查」，不宣稱底線已滿足）。
- C4：C4 部分由主 session 從 spec-compliance-reviewer 既有的 `contract_accounting`／`spec_file_accounting` 整理（以 reducer `human_projection.clause_accounting` 為準），不改 C4 的輸出契約。
- 推薦但未選：`status: not-selected` 且 `recommendation: recommended` 的席位與補跑方式（再叫用 `/pr-review` 並在指令點名席位），不算未完成。
- 派出後才到的回覆：寫明影響哪些未派出席位；已派出的席位照常完成並進報告。
- 外部額度：未另准就標未複查；實際派出的 Step 4.2 的驗證仍用 Codex 額度；不得把「外部額度席沒選」寫成外部成本為零。
````

### Report Generation Rules

- 單 PR：`PR` 連結文字為 `owner/repo#號碼`，標準網址用 GitHub 的 `/pull/號碼` 或 Bitbucket 的 `/pull-requests/號碼`。照範本保留兩組 repo 與 SHA 標籤和分隔符。草稿不填 `Report round`、`Report generation`，由發布器產生。若缺平台身分或輸入未驗證，不造值；僅無既有報告的首發可用原三路徑命令且不帶 `PR_REVIEW_TARGET`。
- **僅供本機操作，以下不進報告。** 已核准舊輪的兩檔在設定根的 `state/pr-review-history/<REPO_KEY>/pr-<號碼>/<輪次>/`。只有非隱藏的正式輪次可用；`.saving-*` 是未完成的寫入。若查公司或混合資料許可，就在發布前核實操作者自行維護的 `state/pr-review-retention.tsv`（本人所有、0600），不要代填。每行由 Tab 分隔：`host/owner/repo`、來源 ID、目的 ID、舊輪 `Report round` 或 `all-rounds`（明確包含過去與未來各輪）、`allow-local-indefinite` 或 `revoked`、核准出處代號。只適用現行、允許整輪長期本機保存的依據；有期限、不涵蓋混合來源或已撤回時不得標允許。檔案不連外查證，權限變更時以原始依據為準。若有撤回或效力不明，依 Step 6.4 帶 `deny` 繼續原獲准的最新發布，另告知操作者更新，不要等更新才略過封存。

- **Model-name fidelity**：分開記 main orchestrator 與每個 reviewer 的實際 runtime model（observed 僅來自 receipt，缺寫 `UNAVAILABLE`，禁補猜）。
- **Never drop a selected Codex finding**；**Never fabricate verification evidence**（無法搜尋標 `INCONCLUSIVE`）；嚴重度分歧於發現總覽並列；strict-liability Codex finding 標「Codex strict-liability 採納」。
- **Final suggestion column**：Must Fix / Should Fix / Nice to Have / 參考用。
- **Inline Comments per Finding is mandatory**：每條可定位 finding（含 OUT_OF_SCOPE/REFUTED）皆須自足可貼（不寫「見上方 #N」，多位置拆 `#Na`/`#Nb`）。
