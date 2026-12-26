---
description: 全機 Git 收尾的手動入口，涵蓋個人 repo 與 `~/Desktop/work/acme` 樹下的公司 repo（後者只做 inventory、快照與報告，處置對齊既有 confirm 清單）；先擬計畫，取得該工作樹的提交授權才收未提交內容。單一 session 收自己改的檔用 `/self-closeout`。Use when 使用者直接 invoke `/git-closeout`，要在新工作前「整理 Git 提醒」或「把 repo 收乾淨」。Do not use for `~/Desktop/work/` 底下非 acme 樹的 repo（oldco-shop、oldco-site、oldco-api 等前雇主快照）、merge conflict、PR review 或一般功能開發。
argument-hint: 不帶參數；使用提醒列出的 repo，沒有提醒時使用目前 cwd
disable-model-invocation: true
---

<!-- 本檔在契約測試底下：bash ~/.claude/commands/tests/git-closeout-contract.test.sh -->

# Git Closeout

預設只列計畫。讀者須明列 repo 和允許的操作；僅授權 commit 不得連線或推送。推送另須指定遠端、唯一推送位置和目標分支。另行同意合併（含快轉）後才能合併；變更目標或擴大範圍須重問。使用者或遠端拒絕後停止，保留現場，不自行重試。原有較嚴格的確認及禁止條件仍優先。 這些條件適用於每一步。只有「收尾」指示時，從已知資料列出範圍和所需授權，標示未執行，停在第 1 步前。下列路徑只作分類範例；列入清單不授予讀取、提交、推送或清理權。

將 SessionStart 提醒視為新工作前待收斂狀態；若同則訊息含新任務，先完成本 command，`READY 前不開始新工作`。

## Native pre-push 邊界

- feature session 走 `/self-closeout`（push 成功後以 `/self-closeout` 第 4 步核對發布範圍）；native `pre-push` 只驗送往 `main` 的 inclusion，不保證 `--no-verify`、被改／刪的 hook、remote API 旁路或 remote/final-read race；force push 仍須既有 human confirm，push 後全機 fresh reconciliation 由本 command 執行。
- 安裝後另設 worktree-specific core.hooksPath 會繞過，/git-closeout 要查；命令列 -c core.hooksPath 也會繞過。

## 流程

1. **鎖定目標 repo**
   - 取最近一次「個人 repo 收尾檢查」所有 `repo：` 路徑；無提醒用 cwd。提醒含「其餘 N 個未掃」或 cwd 為個人專案父目錄時重枚舉直接子 repos；無法取得完整分母回 `BLOCKED`。
   - `~/.claude` 一律納入目標（不看提醒或 cwd）；枚舉子 repo 必含 dot-prefixed 目錄（如 `~/Desktop/projects/.claude`，禁只用 `*/` 展開）。
   - 用 Git common directory 對應 canonical source repo（含異處 worktree）。
🔌 接線點：多帳號與帳號判定 — 見 WIRING.md
   - Scope 判定：`~/Desktop/work/acme` 本體標 personal scope；其下巢狀 repo 標為 **work scope**（work scope 的 trunk 取 `origin/stage`，無 stage 退 `origin/main`／`origin/master`，**不要用 `origin/HEAD`**）；位於 `~/Desktop/work/*` 其他位置（前雇主快照）停止並回「不適用」。
   - 提醒只當定位線索，不當完成證據。
   - `~/.claude/policies/personal-main-closeout/ignore.jsonl` 含 `"ref": "*"` 且 identity 相符（有 origin 用正規化 URL，無則用目錄名）的 repo：計入分母標 `EXCLUDED`，跳過第 2–6 步、不改 verdict，單列一行回報。
   - **判準**：每個 target 對應唯一 canonical source repo、未掃為 0、含 `~/.claude` 與 dot-prefixed 子 repo、每個 target 都已標記 personal 或 work scope、排除非 acme 樹 repo、多帳號 config dir symlink 檢查皆有結果。

2. **取得 fresh ground truth**（先核對獲准的 repo 及遠端；無連線許可就保留本機計畫）
   - 有 `origin` 且要比較遠端主幹先 `git fetch origin`；fetch 失敗標 remote 未驗證，禁拿 stale `origin/main`/`master` 判已整合。
   - personal scope 若 `ignore.jsonl` 含 identity 相符、帶 `"trunk": "<branch>"` 且無 `ref` 的規則紀錄，以該 branch 為 trunk（原預設主幹與已併入 branch 不列待處理，唯預設主幹領先遠端仍列）。
   - 以 `cwd=<repo>`、`source=startup` 的 JSON stdin 執行 `python3 ~/.claude/hooks/personal-main-closeout.py` 留存 baseline。
   - **判準**：每個 repo 均有 trunk、remote freshness 與 hook baseline。

3. **做 repo-wide inventory**
   - 跑 `git worktree list --porcelain`（保留 `locked`／`prunable`）並對每個 worktree 跑 `git status --porcelain=v1 --branch --untracked-files=all`。ignored path 不計入 READY 判準，刪東西前才對目標範圍枚舉。
   - 枚舉 local branches 與 trunk ancestry／commit 數、stash、trunk ahead、detached worktree、staged／unstaged／untracked。
   - 對 dirty worktree 跑 `python3 ~/.claude/scripts/closeout-provenance.py --repo <path>` 作參考（非授權）。呼叫 `ListAgents` 一次讀 busy／idle，不對任何 peer session 發 SendMessage；短 id 對不上就標「未知」，不等於已退出。
   - busy 旗標與 mtime 僅供參考，不能單獨把整個 repo 判成不可收或授權刪除。`ACTIVE` 只給有明確保留條件的項目（本輪／`ignore.jsonl` 指定、等他席 audited commit、同檔 `staged_differs`）；其餘 dirty 走 `SNAPSHOT`。
   - 讀 `ignore.jsonl`：把每筆已登記的 ref 當成使用者既有的 `PRESERVE` 處置；無 `ref` 的 `"trunk"` 與 `"pushed_equal": true`（已推遠端且本機＝遠端的非主幹 branch）為核准規則紀錄，符合 `pushed_equal` 標「不列入待處理（pushed_equal）」，不問不改不提案追加。
   - 列表呈現每個來源：路徑、dirty／ignored 數、unique commits、lock、owner 狀態與證據。領先幾個 commit 不能單獨證明內容有效或已整合。
   - **判準**：所有 worktree、未合併 branch、stash、trunk ahead 恰好出現一次，`ignore.jsonl` 已全數比對。

4. **逐項分類**

   | 分類 | 判準 | 動作 |
   |---|---|---|
   | `INTEGRATE` | 有不在 fresh trunk 的有效成果，且任務／commit 或目前 session exact paths 能證明 provenance、diff／測試證有效 | personal：驗後提出整合計畫，另准才執行。work scope：把成果搬到一條活的 feature branch 後停下，不併入 `stage`/`main`/`master` |
   | `SUPERSEDED` | 無需保留的 unique commits，且 fresh trunk 已有等價或更新實作（須實比最終內容／diff／測試，非僅看標題或落後；dirty worktree 須把工作樹最終內容與 fresh trunk 實比） | 列待清理 |
   | `PRESERVE` | 使用者核准保留、已收進 commit 且 worktree 乾淨 | 保留；需靜音則提案 policy |
   | `SAFE_REMOVE` | worktree 乾淨、branch 已整合、無保留／lock／stash／untracked，且刪除範圍 ignored 確認可重建或已另存 | 列待清理（locked 不得用 `--force` 繞過 lock） |
   | `ACTIVE` | 具第 3 步明確保留條件（busy／mtime 不算） | 保留並寫條件，不擋他項 |
   | `AMBIGUOUS` | 缺 provenance、雙邊修改、remote 未驗、locked／prunable 未處置或價值不明 | 保留並一次提出待拍板 |

   - 非 `ACTIVE` 的他席 uncommitted dirty 走 `SNAPSHOT`：以**工作樹為單位**整包收進 commit（personal 只在明列該工作樹與提交權時於當前 branch commit；work scope 存 `closeout/<repo>-<YYYYMMDD>`，原處保持 dirty 並標「已保存、原處未乾淨」）。
   - **判準**：每列唯一分類與可追溯證據；`AMBIGUOUS` 不算可刪，無 provenance dirty 不算 `INTEGRATE`。

5. **先整合，再清理**
   - 逐項核對本 repo 的操作授權，缺項就停在計畫。用 `git -C <repo> remote get-url --push --all origin` 核對唯一推送位置，另核對來源、目前分支、目標分支與將推出的 commit。任一未授權、不符或查不清就保留並停止。 僅指定 commit 的工作樹不執行推送、合併或清理。
   - `INTEGRATE` 只接已驗證現成成果，測試失敗停為 `BLOCKED`。`SNAPSHOT` commit 前跑 `git diff --cached --name-only` 確認無他物，訊息用 `chore(closeout): snapshot uncommitted work in <worktree>` 附 provenance 資訊；personal trunk push 前核對 `git log origin/<trunk>..<trunk>`，含他席 unpushed commit 時列明清單，未涵蓋就不推。`PRESERVE` 先收進 commit 使 worktree 乾淨。遵守既有 commit／push／trunk 政策，本 command 不覆蓋公司或多人協作 repo 確認規則。
   - **work scope 的處置邊界**：
     - 只在已授權範圍內免再問：inventory、分類、報告、`git fetch`、`git add`+`commit`（收散落 dirty 進 branch）、`git branch -d`、`git worktree prune`、cherry-pick 至活 branch。
     - 一律先問：`git push`、`gh pr create`、`branch -D`、`reset --hard`、`checkout .`/`restore .`、`rebase`、`commit --amend`、丟 dirty 的 `worktree remove`、discard dirty、drop stash。
     - 一律不做：在 `stage`／`main`／`master` 上產生任何新 commit 或合併進它們（**本機 commit 同樣算**）。
   - 刪 worktree／目錄前，先對那個範圍跑 `git status --porcelain=v1 --ignored --untracked-files=all`，未證可重建的 ignored 納入破壞性清單。
   - 一次列出所有破壞性操作（完整路徑、branch、遺失內容與證據），取得一次明確同意才執行；每批 mutation 前重核 HEAD、tip、完整 status／diff、ignored、`locked`／`prunable` 與 owner，變動即使原授權失效，須停止、重新分類並重問。未授權或已變動項保持原狀並使 verdict 為 `BLOCKED`。
   - 安全 gate 阻擋時原樣轉交 `dcg allow-once`，放行後原樣重發指令、驗證另發。不能用 ignore.jsonl 讓驗收假綠，新增靜音須先提案獲准。
   - **判準**：有效成果已整合／保留、`SNAPSHOT` 已進 commit、破壞性操作皆具 fresh fingerprint 與授權，未授權／已變動項維持原狀並標 `BLOCKED`，work scope 未寫入 `stage`/`main`/`master`。

6. **從外部來源重新驗證**
   - 重新枚舉 `git worktree list --porcelain`、各 worktree status、未合併 branches、stash、trunk ahead，並重新執行 `python3 ~/.claude/hooks/personal-main-closeout.py`（預期無 `systemMessage`）。hook 沉默仍不夠，inventory 須無未解列；未改碼不重跑同測試。
   - personal 判準：hook 無 `systemMessage`、無保留條件 worktree 皆乾淨、stash／trunk ahead／未掃為 0、未合併 branch 僅限核准 `PRESERVE` 或 `pushed_equal`；有保留項可 READY 但寫「本輪收尾完成，仍有進行中修改」、不寫「全機乾淨」（有人持續寫入時不承諾全機零 dirty）。
   - **work scope 的完成判準不同**：不靠 hook 靜默，改驗 inventory 全分類、所有必問項已列且未擅動、無跳過；待決項列 `待處理`、verdict 用 `BLOCKED`。
   - Git 判定完成後接第 7 步，再依「回傳格式」回報（不加 Self-Verify，以本步真實 repo probe 驗收）。

7. **附上開發快取提醒**
   - 每次回報前只執行 `df -h /System/Volumes/Data` 讀取當下 `Avail`（df 失敗時空間欄寫「讀取失敗」，仍附提醒），不設空間門檻、不量快取大小、不掃家目錄；提醒不影響 READY／BLOCKED 判定，也不擋新工作。使用者沒回或說不用就結束，不追問；只有使用者回「要清」時進下方清理。

### 開發快取清理（使用者回「要清」後）

1. **限時盤點**：只查已知位置與本輪已盤點的專案，不整批掃家目錄；每個 `du -sh <path>` 都加 30 秒 timeout（逾時標未知跳過、不把未知當 0）。範圍：`uv cache dir`、已知專案 `target/`（例如 `demo-app/target`）／`build/`／`dist/`（先核對專案設定並以第 5 步確認只含可重建且 ignored 產物、排除仍在使用者）、`docker system df -v`（30s timeout，列 context 與資源 ID，不清 volumes，不刪 Docker 資料目錄）。永遠排除 Go module cache（`~/go/pkg/mod`）、cc-session-index 與 semble 的索引、任何 Git 追蹤或未提交的內容，混合或用途不明者排除。
2. **一次列出、一次同意**：一次列出要刪的完整絕對路徑、實測大小（或逾時）、重建代價與擬執行操作（Docker 列精確資源 ID，不能以概括 prune 代替刪除清單）。「要清」只授權盤點，不是刪除同意。
3. **清理讀回**：刪前重核狀態，範圍改變就停止並重新取得同意；只清核准項並回報結果，最後重讀 `df -h /System/Volumes/Data`。

## 回傳格式

報告表每 worktree 分欄寫 `已保存` 與 `原處已乾淨`（不得合併）。

- **personal READY**：
```text
Git closeout：READY
repo：<canonical path>（scope：personal）
處理：<整合／快照／移除項目與數量>
實際證據：hook 無 systemMessage；worktree=<N>；dirty=0；unresolved=0；preserved=<N>；stash=0；trunk ahead=0
保留／收尾後新增：<path（原因）>…或 0
未處理：0
```
- **work READY**：
```text
Git closeout：READY
repo：<canonical path>（scope：work）
處理：<搬到哪條 branch／收進哪個 commit，含數量>
實際證據：trunk=<origin/stage 或退回 ref>；inventory=<N> 列全部已分類；已搬上活 branch=<N>；等你決定=<N>；stage／main／master 未被寫入
未處理：0
```
- **EXCLUDED**：`交給其他工具：<canonical path>（ignore.jsonl：<reason 摘要>）；未做 inventory 與任何 Git 變更`
- **非 acme 樹停止**：
```text
Git closeout：不適用
repo：<canonical path>
理由：canonical source repo 在 ~/Desktop/work/ 底下、不在 acme 樹內，第 1 步明訂停止
處理：0 項；未做任何 Git 變更
```
- **BLOCKED**：
```text
Git closeout：BLOCKED
repo：<canonical path>
已確認：<事實>
待處理：<逐項>
下一個唯一動作：<單一授權／決策／修 remote>
```

上述每種回報（含 READY、BLOCKED、不適用）都在既有格式之後接第 7 步，只附一次末行：

```text
資料碟可用空間：<Avail>。要不要順便清開發快取？
```
