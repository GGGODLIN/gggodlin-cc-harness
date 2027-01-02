---
description: 工作 session 任務收尾時，列出本 session 變更的收尾計畫，依讀者授權分別處理提交與推送，不動其他 session 的東西。Use when 本 session 的任務已完成並驗證、準備回報結案；或使用者說「收掉你的部分」「self closeout」。Do not use for 全機收尾（那是使用者手打的 `/git-closeout`）、merge conflict、PR review，或任務尚未驗證完成的中途 commit。
argument-hint: 不帶參數；範圍由 closeout-provenance.py --self-repos 決定
---

<!-- 本檔在契約測試底下：bash ~/.claude/commands/tests/self-closeout-contract.test.sh -->

# Self Closeout

只收本 session 實際寫過的 repo，加兩個固定共用 repo（`~/.claude`、`~/Desktop/projects/.claude`），不以 cwd 判範圍。三類分開處理：

- **共用帳本**（`memory/`、`trials/`、`friction/`、各 skill `friction-log.md`、`references/failure-mode-taxonomy.md`、`~/.claude/settings.json`）：不收，交 `/git-closeout`。
- **一般檔案**：由 `~/.claude/scripts/closeout-provenance.py` 讀本 session（含 subagent）紀錄判歸屬——Edit／Write 為 `self_owned: true`、Bash 含路徑與寫入構造為 `self_bash_only: true`，且寫入時間晚於該檔最後一次 commit。不用檔案 mtime 或工具呼叫時間窗推歸屬。
- **操作範圍**：預設只列計畫。讀者須明列 repo 和允許的操作；僅授權 commit 不得連線或推送。推送另須指定遠端、唯一推送位置和目標分支。另行同意合併（含快轉）後才能合併；變更目標或擴大範圍須重問。使用者或遠端拒絕後停止，保留現場，不自行重試。原有較嚴格的確認及禁止條件仍優先。「收尾」、個人目錄和檔案歸屬都不是授權。沒指定時，只用讀者已允許的本機資料列出計畫，標示未執行，停在第 0 步之前。以下僅執行已授權的步驟。

## 流程

0. **記憶回看**
   回看本 session 上一次 self-closeout 回報之後的對話（首次則從頭看），篩出未寫進 `~/.claude/memory/` 且符合任一條的候選：
   - 使用者糾正或可重用偏好（含反覆微調後停下的落點、選項選定／否決推薦、使用者點名確認的選擇；只回一句「好」「可以」帶過 agent 自己報告的做法不算）。
   - 查證過的工具限制、踩坑或根因；已拍板且跨 session 有效的決策及理由；repo／git 查不到的專案狀態或約束。

   排除：一般進度、一次性下一步、未採納建議、使用者說不記、repo 文件／commit 已寫清的事（值只出現在某個元件的程式碼裡不算寫清楚）。只對單一 repo 成立時不寫進 memory，交給第 0a 步；「文件與現有程式碼不一致」也不寫進 memory，交給第 0b 步。每個候選先 `command grep -rliE '<關鍵字>' ~/.claude/memory/` 查既有檔：主題相同就併進去，沒有才新建（照 `~/.claude/memory/feedback_memory_cluster_maintenance.md` 掛索引）。記憶檔在本步寫入，它的 commit 留給 `/git-closeout`。完成後接第 0a 步。

0a. **專案規則提案**
   處理第 0 步交來的單一 repo 候選（適用全部專案者留在第 0 步）。先測一句：新 agent 在該 repo 做另一個元件或畫面時，還會犯同樣的錯嗎？單頁微調（標題字、單圖放大）→ 跳過；卡片圓角、選單速度這類同類元件還會再出現的值 → 提案。每條含四項：(1) 使用者原話（微調記最後停下的值）；(2) 適用同類元件的規則文字；(3) 使用者理由（未講則寫推測並標 `inferred`）；(4) 建議落點（規則檔與段落，否則「落點待定」）。
   這一步只提案：不改該 repo 的任何檔、不 commit（授權自由 commit 亦同），等使用者選哪幾條再寫。完成後接第 0b 步。

0b. **文件落差登記**
   回看同段對話中 agent（含 subagent／worker）回報的「文件與現有程式碼不一致」，逐條 append 到 `~/.claude/friction/doc-drift.md` 的 `## 待折`（檔不在則照 `~/.claude/friction/PROTOCOL.md` 建三段標題），每條一行：
   ```
   - YYYY-MM-DD [source_ref=session:<id>#<turn>; signal_type=agent-observation; target=rule:<文件絕對路徑>; feedback_quote=N-A; why="<文件哪一行寫什麼、程式碼實際是什麼>"] <這次怎麼處理：照程式碼寫／未處理>。建議：<把文件改成現況，或確認是遷移中後在文件註明>
   ```
   排除：(1) 本 session 已改對；(2) 使用者說不記；(3) 無進行中上游 PR 計畫的第三方上游作者文件小落差（fork 先 `git blame` 確認非自寫）；(4) 已結案未追蹤的 `.scratch/` 施工票草稿。完成後接第 1 步。

1. **列出範圍**
   ```bash
   python3 ~/.claude/scripts/closeout-provenance.py --self-repos
   ```
   路徑只作分類範例，不能授權掃描其他 repo、讀取紀錄或更改設定。只對讀者明列的範圍執行。以 `git -C <repo> rev-parse --show-toplevel` 判 scope（確保含兩個固定共用 repo）：root 為 `~/Desktop/work/acme` 本身 → personal（無 remote 治理層）；其下巢狀 repo（如 `acme-dashboard-v2`）→ work；`~/Desktop/work/` 其他位置 → 跳過並回報；其餘 → personal。

2. **每個 repo 分三欄：本 session 成果、保留、未收**
   ```bash
   python3 ~/.claude/scripts/closeout-provenance.py --repo <repo> --plan <scratchpad>/closeout
   ```
   必以前景同步執行（禁 `run_in_background: true`、不改跑 `--json`），讀回完整輸出才進下列判斷。規則命中第一條即停：
   - `vendor_managed: true`（如 `skills/.trash/`、`skills/synced/`）→ 保留。
   - context 有明確保留條件（使用者說先不 commit、等他席 audited commit 等）→ 保留並寫條件。
   - `staged_differs: true`（同檔 staged 與工作樹不同版）→ 保留。
   - 公開 repo 的 `.scratch/` 內部材料（固定共用 repo 除外）：`has_origin: true` 且未明示公開，沒有查詢權就保留；另有查詢權才核對遠端可見性（`example-owner/*` 用 `GH_TOKEN=$(gh auth token -u example-owner) gh repo view --json visibility`），為 `PUBLIC` 或非明確 `PRIVATE` → 保留。
   - `shared: true`（僅限兩個固定共用 repo）→ 未收，留給低頻的 `/git-closeout` 統一備份（勿拿 `shared.pathspec_file` 跑 `git add`）。
   - `self_owned: true` → 進本 session 白名單。
   - `self_bash_only: true` → 能從本 session context 指認該次 Bash 改檔才進白名單，否則歸未收。
   - 其餘（無寫入者、`co_written`、`codex_touched`）→ 未收，留給 `/git-closeout`。

   白名單為 0 檔時，該 repo 不提交（即使 `staged_foreign` 非空也不算異常），直接跳過。不要取消別人的暫存，也不納入白名單。有白名單時，僅命中第 3 步共用暫存區例外（鎖定核心檔、`staged_deletions`、symlink 或尚無 `HEAD`）且 `staged_foreign` 非空，才先保留該 repo 的提交，繼續處理其他 repo；其餘走第 3 步 `git commit --only`，不受 `staged_foreign` 阻擋。完成後接第 3 步。

3. 逐一核對本 repo 的 commit 授權與檔案範圍，缺項不得 add 或 commit。**優先點名直交（`--only`），鎖定檔、暫存刪除、symlink 或尚無 `HEAD` 才走共用暫存區**
   - **預設（點名直交）**：白名單不含鎖定核心檔（`hooks/agent-contract-validator-gate*`、`hooks/agent-contract-gate-permit.sh`、`hooks/T2-routing-gate*`、`hooks/review-spec-yagni-permit*`、`scripts/agent-contract-*`）、不含 `staged_deletions`、不含 symlink 且已有 `HEAD` 時，直接點名直交（全為已追蹤檔時跳過 `--intent-to-add`；禁省 `--only`）：
     ```bash
     git -C <repo> add --intent-to-add -- <新增檔每個路徑>
     git -C <repo> commit --only -m "<訊息>" -- <白名單每個路徑>
     git -C <repo> show --stat --format= HEAD
     ```
   - **例外（共用暫存區）**：鎖定核心檔的 permit 綁定暫存區項目，且 `staged_deletions` 無法用 `--only` 提交；白名單含 symlink 或 repo 尚無 `HEAD` 時也走這條。先單獨跑 `git -C <repo> diff --cached --name-only`：暫存區含本 session 成果白名單以外的路徑（包括別人暫存的共用帳本）→ 停止該 repo 並列保留，不執行 `git add`、不取消他人暫存。勿對 `staged_deletions` 重跑 `git add`；僅 `add` 其餘路徑，讀回後只有暫存區路徑與本顆白名單完全相等時才 commit：
     ```bash
     git -C <repo> add -- <白名單每個路徑>
     git -C <repo> diff --cached --name-only
     git -C <repo> commit -m "<訊息>"
     git -C <repo> show --stat --format= HEAD
     ```
     此例外在核對至 commit 間有已知未解的並行競態窗口，故交後必核對 `show --stat`；若因他席搶收而 `Exit code 1`，標示「本次新增 commit 0 檔（已由並行 session 收走）」並重算未收 `K`，不 `git reset`。

   `<repo>` 用絕對路徑、一個 Bash call 一條 git 指令，照 Conventional Commits 一邏輯單元一顆。禁用 `git add -A`、`git add .`、`git commit -a`。交後 `show --stat` 檔案清單須完全等於白名單，不符則保留差異回報、不改寫 commit。

4. **push（personal 且在 trunk 上時）**
   只有讀者明選 origin 和該 trunk 才進入本步。用 `git -C <repo> remote get-url --push --all origin` 核對唯一推送位置，另核對來源、目前分支、目標分支與將推出的 commit。任一未授權、不符或查不清就保留並停止。 未授權推送就只報本機結果。
   如果該 repo 的專案規則寫明不推、只推別的分支、由使用者自己推或要先放行，就不 push（trunk 上別席的 commit 也一樣），寫「已本機保存，未推：等<什麼>」，照 `DONE` 回報、不算 `BLOCKED`。其餘照下面做。
   先看 `--plan` 的 `has_origin`／`has_upstream`：缺 origin 寫「無 origin，已本機保存」，缺 upstream 寫「有 origin 但目前分支未設 upstream，已本機保存」並跳過。皆為 `true` 時各用一個 Bash call 依序跑：`git -C <repo> fetch origin` → `git -C <repo> rev-list --left-right --count <trunk>...origin/<trunk>`（左＝本機獨有、右＝遠端獨有）→ `git -C <repo> log --format='%h %s' origin/<trunk>..<trunk>`（報告點名「含 N 顆非本 session 的 commit：<hash>…」）。全程不用 `pull`、不 rebase、不 force：
   - **只領先**：`git -C <repo> push origin HEAD:refs/heads/<trunk>`。如果 push 被拒，立即停止，不重試或合併；取得新授權才能重新單獨跑 `git -C <repo> fetch origin` 並重核。
   - **只落後**：停下列計畫。另獲合併同意才可執行 `git -C <repo> merge --ff-only --no-autostash --no-overwrite-ignore origin/<trunk>`。
   - **分岔**：先停下。讀者另准合併、推送合併結果和清理臨時副本後才從 `origin/<trunk>` 開臨時 clean worktree 逐條跑：(1) `git -C <repo> worktree add --detach <scratchpad>/closeout-wt-<repo名> origin/<trunk>`；(2) `git -C <scratchpad>/closeout-wt-<repo名> merge --no-edit <trunk>`（衝突則在 worktree 跑 `merge --abort` 並 `worktree remove` 後標 `BLOCKED`）；(3) `git -C <scratchpad>/closeout-wt-<repo名> push origin HEAD:refs/heads/<trunk>`（被拒就停止，報 `BLOCKED` 與 worktree 路徑）；(4) `git -C <repo> worktree remove <scratchpad>/closeout-wt-<repo名>`；(5) 移除後重新單獨跑 `git -C <repo> fetch origin`，再單獨跑 `git -C <repo> merge --ff-only --no-autostash --no-overwrite-ignore origin/<trunk>`。
   - **已同步**：直接做最後核對。

   最後跑 `git -C <repo> rev-parse HEAD origin/<trunk>` 驗 SHA 相等。原地快轉若遭 gate 或 ignored／未追蹤檔擋下，保留髒檔並跑 `git -C <repo> log --format='%h %s' origin/<trunk>..<trunk>`：輸出空則維持 `DONE` 單行註明「成果已推上 origin，本機未同步（留待夜間／`/git-closeout`）」；輸出非空或臨時 worktree 失敗則標 `BLOCKED`。push 與收 dirty 分開判。
   work scope：不 push、不開 PR、不在 `stage`／`main`／`master` 產生 commit（在 trunk 有改動先開 `feat/<描述>`）。

5. **自己開的 worktree**（須另有清理同意）
   本 session 自建的 worktree，待 commit 整合進 trunk 且乾淨後移除；別人的 worktree 不碰。完成後接第 5a 步。

5a. **自己留下的編譯檔**
   本 session 沒編譯過就跳過，不掃硬碟。有編譯過，就從自己跑過的指令列出編譯輸出：`CARGO_TARGET_DIR` 或 `GOCACHE` 另外指到的資料夾、自建 worktree／`.scratch/`／scratchpad 裡的編譯資料夾、比對新舊版用的執行檔。壓縮後記不清就查本 session 紀錄；指不出是自己哪個指令建的就不刪。

   四項都成立才刪：對應的工作已送出、已結案或已放棄；用原始碼就能重建；`lsof +D <資料夾>` 沒有程式在用；使用者沒說要留。比對用的執行檔另留最新上游版與還在做的那版。先 `du -sh` 記大小，再用寫死的絕對路徑一次刪一個，不用萬用字元。

   不刪：主 checkout 平常用的 `target/` 與 `node_modules`、`~/.cargo` 這類全域快取、別的 session 建的、原始碼、修補檔、筆記與 PR 草稿。有刪才在回報加一欄 `編譯檔：刪 N 個（約 X GB）`，沒刪不寫。

6. **回報**
   沒有異常時整份回報只有一行（多 repo 用「；」串接；有未收 `K > 0` 或保留項的 repo 即使收 0 檔也必列）：
   ```text
   Self closeout：DONE｜記憶：新增 N、併入 M／0（<一句理由>）｜專案規則提案：N／0｜文件落差：新增 N／0｜<repo 名> 收 N 檔，已推／本機保存／留在 <branch>｜未收 K
   ```
   第 0a 步有提案時另起「專案規則提案」段（每條：`<編號>. 「<使用者原話>」→ <規則文字>｜理由：<原話或 inferred：…>｜落點：<檔與段落／落點待定>`），末句問要寫哪幾條。
   兩種格式皆取最新 `--plan`：未收 K = `unclaimed` + `shared.count`；未收只寫數字、不列路徑。命中任一異常則該 repo 改列完整段落（不包 code block 確保 `file:///` 可點）：
   - `BLOCKED`：臨時 worktree 衝突、發布受阻（`origin/<trunk>..<trunk>` 非空）或提交檔案清單與白名單不符（單純原地快轉受阻但 `origin/<trunk>..<trunk>` 為空不算異常，照正常單行註明「成果已推上 origin，本機未同步」）。
   - 共用暫存區例外且 `staged_foreign` 非空，該 repo 的提交被擋下（本場 0 檔待收，或已改由 `git commit --only` 成功提交時，不因 `staged_foreign` 標為異常）。
   - personal repo 的 `branch` 不是 trunk；或本 session 的檔沒進 commit（`self_owned`／`self_bash_only` 落保留或未收且非使用者指定，或 repo 因 scope 跳過）。

   - Self closeout：<DONE 或 BLOCKED>
   - 記憶：新增 N、併入 M（<檔名>…）／0（<一句理由>）｜專案規則提案：N／0｜文件落差：新增 N（doc-drift.md）／0
   - repo：<path>（scope：personal／work）｜異常：<命中條款與待處理事項>
   - 已收：<N 檔，commit <hash>…>｜已推：origin/<trunk>（含 N 顆非本 session 的 commit：<hash>…）／無 origin，已本機保存／有 origin 但目前分支未設 upstream，已本機保存／未授權推送，已本機保存／推送被拒，已停止／work scope 留在 <branch>
   - 保留：<path（原因）>…或 0｜未收：<數字>（明細見 [closeout 明細](file:///<detail 檔絕對路徑>)）

   「記憶」不論哪種格式都要寫，「專案規則提案」與「文件落差」同樣不跳過；不寫「乾淨」，除非 fresh `git status` 為空。

## 邊界

- 只收證明屬本 session 的變更，證明不了（含無輸出路徑參數的 hook／固定路徑 script 寫檔）留待 `/git-closeout`。
- 不對其他 session 發 SendMessage、不等它們；僅判斷 worktree 是否有人用時讀一次 ListAgents。
- 多帳號 config dir（`~/.claude-alt-*`、`~/.claude-max`）只從 `~/.claude` 正本操作，不在替代目錄 add。
