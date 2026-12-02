---
description: Save current session state to a dated file in ~/.claude/sessions/ so work can be resumed in a future session with full context.
---

<!-- 本檔在契約測試底下：bash ~/.claude/commands/tests/beads-task-graph.test.sh && bash ~/.claude/commands/tests/save-session-self-verify.test.sh；另有回歸考卷 ~/.claude/evals/save-session/evals/eval.yaml（`cd ~/.claude/evals/save-session && skill-up run evals/eval.yaml`）；python3 ~/.claude/commands/tests/test_skill_verify_one_shot_callers.py -->

# Save Session Command

將本 session 的進度、成功／失敗做法、決策與下一步寫入 `~/.claude/sessions/` 的獨立日期檔（供下個 session 用 `/resume-session` 接續；每次存新檔、不 append 舊檔，中途存檔請標明進行中項目）。

## Process

### Step 1: Gather context

寫檔前逐一 Read 本 session 改過的全部檔案（git diff 與對話紀錄）、回顧討論／嘗試與決策、整理每個遇到的錯誤與解法（或未解），相關時確認當前測試／build 狀態。

### Step 2: Ensure sessions folder

```bash
mkdir -p ~/.claude/sessions
```

### Step 3: Write the session file

建立唯一合法檔名格式 `~/.claude/sessions/YYYY-MM-DD-<short-id>-session.tmp`（實際今日日期 + `short-id` 僅允許小寫 `a-z`、`0-9`、`-` 且 ≥ 8 字元，禁大寫／底線／空白；例：`2026-07-08-abc123de-session.tmp`、`frontend-worktree-1`）。

### Step 4: Populate all sections

逐段據實填寫，不得省略必要 section（無內容明寫 `"Nothing yet"` / `"N/A"` / `"None stated"`）。

- **Project（repo 身分鍵）**：有 owning git repo 時，**Project 欄必須寫入 owning git repo 的絕對路徑**（`<human-readable name> — <absolute repo path>`）；純研究無 owning project 固定寫 `N/A — pure research`。不得只寫 project name；無法唯一解析時先查證，仍無法解析才問 user，不用 cwd 猜。
- **引用不重複**：spec / plan / ADR / commit / diff 已載明者只寫 path 或 commit hash，不貼全文。
- **Exact-form constraint literals（逐字保存，hard rule）**：使用者給過的精確值（DSN / connection string、port、hostname、env var 值、token 名、檔案路徑、含 flags 完整命令列、ID、seed、version pin）**必須逐 byte 原樣保存**（backticks、標點、僅差 port 的兩個 DSN 各留一份；不確定就當作是、照抄），且 resume 起手要用的識別碼優先放結構化欄位（Current State of Files / Exact Next Step / Environment）而非只埋敘述段。**唯一例外：secret 值本身**（API key / password / token 值 / private key / DSN 內嵌密碼段）改寫指位（env var 名 / `.env` 路徑＋行 / keychain 條目名），同值的非 secret 部分（host / port / db / user）照舊原樣保存。
- **Must-Keep（語意判準）**：逐句掃使用者對話中以交代語氣明示保留／之後要用的內容（看語意不限字面「記住」；agent 自判重要者不入免通膨），原文逐字收進 `Must-Keep` 並附一句出處脈絡，後續摘要／STATE.md 投影均不得壓縮改寫。即使其他 section 已提過仍必收進 Must-Keep；有交代句未判即本步未完成。完成接 Step 4.5。

### Step 4.5: Self-Verify（mandatory — 寫完檔後、呈使用者前）

寫完檔後**必須**派 verify subagent 稽核才進 Step 5（唯二例外：subagent 失敗、政策禁派 Agent）。
- `Agent` tool、`subagent_type: skill-verify-auditor`（sonnet+medium、僅 Read）
- description 固定含 marker 字串 `skill-verify:save-session`（統計 grep 用，勿改字）
- 先跑 `wc -l < {path}` 取總行數，prompt 只放下方 template（三行快照欄位填實際值，缺這三行會全判 FAIL）；auditor 回來前不改 session 檔。

Verify prompt template（原文嵌入、`{path}` 換絕對路徑、`{lines}` 換總行數）：

```
AUDIT_INPUT_MODE: FILE_SNAPSHOT
SNAPSHOT_PATH: {path}
SNAPSHOT_TOTAL_LINES: {lines}

你是 adversarial 合規審查員。逐段 Read 上面的快照檔讀到最後一行，檢查這份 session 檔是否遵守 save-session command 的規矩。偏置是「找違規」：無法確認有遵守就判 FAIL，不要善意推定。

逐條檢查（每條回 PASS / FAIL + 一句證據引述）：

R1【檔名】檔名是否符合 `YYYY-MM-DD-<short-id>-session.tmp`，short-id 全小寫 a-z0-9- 且 ≥ 8 字元？（short-id 可以是人類可讀的摘要式命名；只依字元集合與長度判斷，不要求隨機 token。缺 short-id 或含大寫 / underscore / 空白 = FAIL）

R2【section 完整】必要 section 是否全在：What We Are Building / Task Constraints / Must-Keep / What WORKED / What Did NOT Work / What Has NOT Been Tried Yet / Current State of Files / Decisions Made / Blockers & Open Questions / Exact Next Step？空 section 是否明寫 "Nothing yet" / "N/A" / "None stated" 類句子而非缺段？語意等效的空內容句子 = PASS；`Environment & Setup Notes` 是合法選填 section，不得因此 FAIL。

R3【證據紀律】What WORKED 每項是否附具體證據（confirmed by / 證據：…）？What Did NOT Work 每項是否寫出確切失敗原因（錯誤訊息 / 具體機制），而非「didn't work」「沒成功」類空話？

R4【exact-form literals】檔內引用的精確值（命令列 / 路徑 / DSN / port / version pin / ID）是否以原樣形式保存（backtick 或 code block 包、含完整 flags）？出現「使用者給了一個 XX 設定」「某個命令」類摘要化句子 = FAIL。

R5【Exact Next Step 可執行】Next Step 是否具體到恢復時零思考可起手（指名檔案 / 指令 / 動作）？「繼續做」「接著處理」類 = FAIL；明寫「Next step not determined — review …」= PASS。

R6【secret 形跡】本欄是封閉列舉：只有檔內出現下列 secret 原文 pattern 才 FAIL——`sk-` / `ghp_` / `AKIA` / `xoxb` / `password=` / `://user:pass@` 內嵌密碼形式 / PEM block；不得類推清單外形狀。sha256 內容雜湊、UUID、spreadsheet／document ID 未命中上述 pattern 時固定 PASS。命中值改寫指位：env var 名 / `.env` 路徑＋行 / keychain 條目名。secret 值已遮蔽或改為佔位符時，非 secret 部分保留原樣 = PASS；不得因 user / host / port / db name 仍存在而 FAIL。

輸出格式（固定，最後一行必須是 verdict 行）：

R1: PASS|FAIL — <一句證據>
R2: PASS|FAIL — <一句證據>
R3: PASS|FAIL — <一句證據>
R4: PASS|FAIL — <一句證據>
R5: PASS|FAIL — <一句證據>
R6: PASS|FAIL — <一句證據>
VERDICT: COMPLIANT | VIOLATIONS: <R 編號逗號列表>
```

**本回合這個 command 只有一次 auditor 額度**：不論結果皆不得重派，也不得用 SendMessage 續問同一個 auditor。結果收尾：
- 全 PASS → 進 Step 5，末尾附 `🔎 self-verify: COMPLIANT (6/6)`
- 任一 FAIL 且已修正 → **先修檔案再進 Step 5**，末尾列 `🔎 self-verify: FIXED_AFTER_AUDIT — R#（…）` 並明寫「未經第二次獨立稽查」。修 R6 時只將 secret 段改指位，保留非 secret 部分（host / port / db / user）免變 R4 違規
- 任一 FAIL 且修不掉 → 標 `🔎 self-verify: FAILED — R#（缺口）`，並將無法佐證的項目從檔案刪除或收窄後才進 Step 5
- subagent 失敗（timeout / 空輸出 / 格式錯 / agent error）→ 進 Step 5 末尾標 `🔎 self-verify: SKIPPED (agent error)`，不靜默省略
- 政策禁派 Agent（system prompt 含 `Do not call the AgentTool unless the user requested it` 等禁令）→ main 依同一 rubric inline 逐條判並附證據句（判不出標 FAIL），照常標 self-verify 行並加註「inline 執行」與降級原因，不得省略或標 SKIPPED

（R4 限制：auditor 無對話 context，僅驗格式面；有無漏抄由 Step 5 使用者過目把關。）

### Step 5: Show the file to the user

貼出檔案全文並問：
```
Session saved to [actual resolved path to the session file]

Does this look accurate? Anything to correct or add before we close?
```
Must-Keep 非空時在過目訊息明列清單請使用者確認（指出錯標者當場從 Must-Keep 移除）；超過 5 條附「must-keep 已達 N 條，建議回收不再需要的」。等確認並依要求修改後才進 Step 6。

### Step 6: Sync STATE.md via /state-update (handoff layer 2)

`.tmp` 是全域全集來源；STATE.md 只是專案精簡投影（frontmatter + key decisions + blockers + exact next step；投影中引用的 exact-form literals 照抄 `.tmp` 逐字版、不改寫）。

**依 session 檔 `Project` 欄解析 owning dir（不看 cwd）**：
1. 唯一絕對 git repo path → 驗證 `.git` 存在後呼叫 `/state-update <owning-dir>`（由其負責缺檔時按模板建檔並處理 `docs/owner/` gitignore、既有檔增量 Edit、Bitbucket PR 檢查——非 Bitbucket 或 API 失敗自動略過、ship／merge 時導向 `/state-archive` 與 Step 9 bd（beads）支線捕捉；本 command 不 inline 改 STATE.md、不自行跑任何 `bd` 指令）。
2. `Project: N/A — pure research` → **跳過 STATE.md**（絕不在 `~/Desktop/projects/` 根目錄寫 STATE.md），記 `BD_CAPTURE: not-evaluated no owning project`。
3. 缺絕對 path、無效或有多候選 → 不以 cwd 補猜，先修 session 檔 Project 欄並讓 user 過目再 sync。

`/state-update` 返回後驗收最後一個 `BD_CAPTURE` 收據（只接受 `created`、`existing`、`not-needed`、`skipped-error`、`not-evaluated` 五終態）；缺收據不自行補跑，記 `BD_CAPTURE: not-evaluated beads 捕捉未驗證：state-update 未回傳收據`。完成或跳過接 Step 6.5。

### Step 6.5: 摩擦盤點（通用摩擦協議）

回顧本 session 執行型摩擦（卡住、繞路、重複踩坑、規則未遵守；含 pure research）：
1. 有主（屬某 skill / command / agent / hook）→ append 該機制目錄 `friction-log.md`
2. 無主（工作流級）→ append `~/.claude/friction/workflow-general.md`
3. 在 Step 7 最終訊息（`BD_CAPTURE` 行前）必帶一行：`摩擦盤點：無` 或 `摩擦盤點：N 筆 → <落點檔>`（無摩擦也要寫，friction-log 則無摩擦不留紀錄）。格式與門檻見 `~/.claude/friction/PROTOCOL.md`，只 append 不折入。

### Step 7: Final handoff receipt

Step 6 與 Step 6.5 完成後送最終訊息；**最終訊息最後一行**固定放且只放一個 `BD_CAPTURE` 終態（有合法收據逐字轉貼，否則用 Step 6 的 `not-evaluated`），該行之後不得再加 self-verify、解釋或問句。

---

## Session File Format

```markdown
# Session: YYYY-MM-DD

**Started:** [approximate time if known]
**Last Updated:** [current time]
**Project:** [project name — absolute git repo path / N/A — pure research]
**Topic:** [one-line summary]

---

## What We Are Building
[1-3 段說清目標、原因與在系統中的位置，讓零記憶者可看懂]

---

## Task Constraints (must survive into every future session)
[逐字保留使用者在開場或途中提出的禁令、正向義務、相容要求與範圍限制；無則寫 "None stated."]
- [constraint]

---

## Must-Keep（使用者明示要保留的內容）
[語意判準；原文逐字＋出處脈絡；無則寫 "None."]
- [content] — 出處：[脈絡]

---

## What WORKED (with evidence)
[只列已驗證者＋具體證據；無證據移到 Not Tried Yet；無則寫 "Nothing confirmed working yet — all approaches still in progress or untested."]
- **[thing]** — confirmed by: [specific evidence]

---

## What Did NOT Work (and why)
[最關鍵段：列出本輪每個已試而失敗的做法，每項必寫確切失敗原因／錯誤訊息避免重踩；無則寫 "No failed approaches yet."]
- **[approach]** — failed because: [exact reason / error message]

---

## What Has NOT Been Tried Yet
[具體可起手的未試方向；無則寫 "No specific untried approaches identified."]
- [approach / idea]

---

## Current State of Files
[列出本 session 碰過的每個檔案與確切狀態]
| File | Status | Notes |
| --- | --- | --- |
| `path/to/file.ts` | ✅ Complete / 🔄 In Progress / ❌ Broken / 🗒️ Not Started | [state] |
[未改檔寫 "No files modified this session."]

---

## Decisions Made
- **[decision]** — reason: [why over alternatives]
[無重大決策寫 "No major decisions made this session."]

---

## Blockers & Open Questions
- [blocker / open question]
[無則寫 "No active blockers."]

---

## Exact Next Step
[已知時只列恢復後最優先的一個動作（具體到零思考可起手的檔案／指令／動作），其餘放對應段；未定則寫 "Next step not determined — review 'What Has NOT Been Tried Yet' and 'Blockers' sections to decide on direction before starting."]

---

## Environment & Setup Notes
[選填：跑專案指令、env vars、需啟動服務；無則省略整段]
```
