# Git 工作流程

- **【最優先】收尾與提交權限**：預設只列計畫，**絕不執行 `git add`、`git commit`、`git push` 或合併**。只說「收尾」「幫我收尾」、或 repo 位於個人目錄，都**不是**提交或推送授權。讀者必須明列 repo 與允許的操作（commit、push、merge 各自獨立授權），才可執行該步驟。

- Branch：`feat/`、`fix/`、`docs/`、`refactor/`；commit 前確認無 lint 錯誤。
- **收尾權限**：預設只列計畫。讀者須明列 repo 和允許的操作；僅授權 commit 不得連線或推送。推送另須指定遠端、唯一推送位置和目標分支。另行同意合併（含快轉）後才能合併；變更目標或擴大範圍須重問。使用者或遠端拒絕後停止，保留現場，不自行重試。原有較嚴格的確認及禁止條件仍優先。 只對明列允許提交的檔案分邏輯單元 commit，禁 `chore: sync` 與盲收 `git add -A`/`.`。含 `git commit` 的 Bash 禁串兩個 `cd`、最多一次 `git -C`、禁 `$(…)` 組訊息（多行用 `git commit -F - <<'EOF'`）。共用 checkout（如 `~/.claude`）或含 `.claude/{agents,skills,commands,workflows}` 變更擇一路徑、不混用（細節見 `/self-closeout` 第 3 步）：預設不先 `add`，直接 `git commit --only -- <路徑>`（新檔只先 `add --intent-to-add`）；只有鎖定核心檔、暫存刪除、symlink 或尚無 `HEAD` 時，才先 `add`、核對 `git diff --cached --name-only` 再 `commit`（不帶 `--only`）；一般 repo 獨立隔離 worktree 可同行 `git add <files> && git commit`。
- 如果推送即交件或計分，就不能只憑已有的推送權限交件。即使開啟自動模式，也要等本人核准該版後才能推送。
- **個人單人 repo**：路徑與所有權不表示同意。用 `git -C <repo> remote get-url --push --all origin` 核對唯一推送位置，另核對來源、目前分支、目標分支與將推出的 commit。任一未授權、不符或查不清就保留並停止。如果專案規則寫明不推、只推別的分支、由使用者自己推或要先放行，就照專案停在本機並回報「已提交、未推：等什麼」；公開建 repo 同樣照專案。任務驗證完畢準備結案先 invoke `/self-closeout` 收本 session 寫過的每個 repo（commit 只收可證明屬自己的變更；push 可帶上他席已在 `main` 的 commit，回報點名；不對他席發 SendMessage；全機收尾留給 `/git-closeout`）。native `pre-push` 只驗 push 前 `main` inclusion（不含 `--no-verify`），push 後仍照 `/self-closeout` 第 4 步核對範圍；force push 仍須既有 human confirm。
- 安裝後另設 worktree-specific core.hooksPath 會繞過，/git-closeout 要查；命令列 -c core.hooksPath 也會繞過。
- **Branch／worktree 僅作隔離（個人單人 repo）**：讀者明選 `origin/main` 且逐項同意整合、推送後，才能用最新 `origin/main` 的 clean worktree 操作。不碰有他席未提交改動的 shared checkout（唯一例外：`/self-closeout` 走 `merge --ff-only --no-autostash --no-overwrite-ignore` 並由 gate 驗零路徑交集）；無法安全 fast-forward 則停止回報，不得降級開 PR。
- **多 GitHub 帳號路由範例**：讀者自備帳號與協定；以下只示範對應關係，不執行範例帳號指令。gh 登入 `example-work-account`（active 工作）、`example-owner`（個人）、`example-old-account`（舊）；**禁跑 `gh auth switch`**。個人 repo（`example-owner/*`）git 一律用 SSH（`git@github.com:example-owner/…`），gh API 用 `GH_TOKEN=$(gh auth token -u example-owner) gh …`；工作 repo 維持 https。遇 `Repository not found` 先查 remote 協定，不猜帳號。
- **Push／開 PR**：推送同意不含開 PR。公司 repo 或歸屬不明時**一律先問**，不可用路徑推斷授權。
- **上游貢獻首次公開前先審再問**（即使已有一般推送權限也適用；含推公開 fork、`gh pr create` 含 `--dry-run`、comment／edit／review 留言）：
  0. 程式碼／文件品質把關（純留言免）：先依 `~/.claude/references/review-dispatch-principles.md`「上游開源 PR 送出前雙層把關與顧問優先順序」依改動大小分級，完成語言審查席（有邏輯改動時並行盲測 Codex 對抗審查席）、裁決修妥後，再由依序擇一可用的 `/advisor` 顧問（原生 Fable → `advisor-codex`；兩席都不可用時停下問）對最終待送 commit 做最後把關並修妥問題。
  1. 跑 `~/.claude/scripts/upstream-pr-bundle.sh --repo <repo> --base <upstream/main> --title <標題> --body-file <內文檔> --out <scratchpad>`，將輸出的 `BUNDLE_PATH`／`BUNDLE_TOTAL_LINES` 交給唯讀 `upstream-pr-reviewer`（禁改派帶工具 agent）。
  2. 驗首行 `READ_RANGE: 1-<last> / <N>` 等於 `BUNDLE_TOTAL_LINES`（不符、`INCOMPLETE`、失敗或空輸出＝未查完須補齊或明說缺口），帶 `VERDICT: CLEAR` 或 `ISSUES` 三欄進第 3 步。
  3. 問使用者必依序貼：程式碼與顧問審查收據（實際跑通席位＋跳過原因）及公開風險與未查項、目標 repo 與基準分支、待送 commit SHA、標題與內文全文（一次同意涵蓋該版 push＋開 PR；任一項變動即作廢，重驗最終 diff 並用 `--since <上次打包檔>` 補審差異再問；此為降漏自律流程，非 hook 防外洩保證）。
- **仍要 confirm（所有 repo 一律）**：`push --force` / `--force-with-lease`、`reset --hard`、`checkout .` / `restore .`、`branch -D`、`rebase`、`commit --amend` 已 push 過的 commit、`gh repo delete`、`gh pr merge`、多人協作 repo 直推 `main` / `master`
