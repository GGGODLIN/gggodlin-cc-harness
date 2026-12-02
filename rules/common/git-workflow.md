# Git 工作流程

- Branch：`feat/`、`fix/`、`docs/`、`refactor/`；commit 前確認無 lint 錯誤。
- **Commit 一律自動、不問**（含公司 repo）：完成一邏輯單元即 commit，禁 `chore: sync` 與盲收 `git add -A`/`.`。含 `git commit` 的 Bash 禁串兩個 `cd`、最多一次 `git -C`、禁 `$(…)` 組訊息（多行用 `git commit -F - <<'EOF'`）。共用 checkout（如 `~/.claude`）或含 `.claude/{agents,skills,commands,workflows}` 變更須分開 `add` 與 `commit`（優先走 `/self-closeout` 的 `git commit --only`；鎖定核心檔、暫存刪除或手動提交先 `add` 並核對 `git diff --cached --name-only`）；一般 repo 獨立隔離 worktree 可同行 `git add <files> && git commit`。
- **個人單人 repo 預設 direct-to-main**：驗完直接進並 push `main`，不以 feature branch＋PR 當預設（僅使用者要求、多人協作或 repo 明訂才走 PR）。任務驗證完畢準備結案先 invoke `/self-closeout` 收本 session 寫過的每個 repo（只交可證明屬自己的變更、不對他席發 SendMessage；全機收尾留給 `/git-closeout`）。native `pre-push` 只驗 push 前 `main` inclusion（不含 `--no-verify`），push 後仍照 `/self-closeout` 第 4 步核對範圍；force push 仍須既有 human confirm。
- 安裝後另設 worktree-specific core.hooksPath 會繞過，/git-closeout 要查；命令列 -c core.hooksPath 也會繞過。
- **Branch／worktree 僅作隔離（個人單人 repo）**：收尾從最新 `origin/main` 的 clean worktree 套入 commits 直推 `main`，不碰有他席未提交改動的 shared checkout（唯一例外：`/self-closeout` 走 `merge --ff-only --no-autostash --no-overwrite-ignore` 並由 gate 驗零路徑交集）；無法安全 fast-forward 則停止回報，不得降級開 PR。
- **多 GitHub 帳號路由**：gh 登入 `example-work-account`（active 工作）、`example-owner`（個人）、`example-old-account`（舊）；**禁跑 `gh auth switch`**。個人 repo（`example-owner/*`）git 一律用 SSH（`git@github.com:example-owner/…`），gh API 用 `GH_TOKEN=$(gh auth token -u example-owner) gh …`；工作 repo 維持 https。遇 `Repository not found` 先查 remote 協定，不猜帳號。
- **Push／開 PR 依路徑分兩檔**：個人（`~/.claude`、`~/code/*`、`~/Desktop/projects/*`）免問；公司（**`~/Desktop/work/` 全樹**，唯無 remote 的頂層 `~/Desktop/work/acme` 屬個人治理層，其下子 repo 皆為公司）**一律先問**。
- **上游貢獻首次公開前先審再問**（優先於個人 repo 免問；含推公開 fork、`gh pr create` 含 `--dry-run`、comment／edit／review 留言）：
  1. 跑 `~/.claude/scripts/upstream-pr-bundle.sh --repo <repo> --base <upstream/main> --title <標題> --body-file <內文檔> --out <scratchpad>`，將輸出的 `BUNDLE_PATH`／`BUNDLE_TOTAL_LINES` 交給唯讀 `upstream-pr-reviewer`（禁改派帶工具 agent）。
  2. 驗首行 `READ_RANGE: 1-<last> / <N>` 等於 `BUNDLE_TOTAL_LINES`（不符、`INCOMPLETE`、失敗或空輸出＝未查完須補齊或明說缺口），帶 `VERDICT: CLEAR` 或 `ISSUES` 三欄進第 3 步。
  3. 問使用者必依序貼：公開風險與未查項、目標 repo 與基準分支、待送 commit SHA、標題與內文全文（一次同意涵蓋該版 push＋開 PR；任一項變動即作廢，用 `--since <上次打包檔>` 補審差異再問；此為降漏自律流程，非 hook 防外洩保證）。
- **仍要 confirm（所有 repo 一律）**：`push --force` / `--force-with-lease`、`reset --hard`、`checkout .` / `restore .`、`branch -D`、`rebase`、`commit --amend` 已 push 過的 commit、`gh repo delete`、`gh pr merge`、多人協作 repo 直推 `main` / `master`
