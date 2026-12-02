## Step 2.05: Multi-target preparation（多目標才跑；單輸入可跳過）

Step 1 已解析出明確清單，Step 2 已逐目標取得平台資料。本步在 **Step 2.5 之前**將整組釘成可核對身分與版本並備妥材料；**不派任何模型、不建 worktree、不呼叫 Git 以外的外部服務**，也不自行擴大範圍。

### 2.05.1 目標清單來源
目標清單與去重規則以 Step 1 為準；只消費 Step 1 清單與 Step 2 逐目標資料，不自行擴大範圍。

### 2.05.2 逐目標核對身分與版本
目標身分 = 平台／host + 目的 repo + PR；**不把 cwd 當成所有目標的 repo**：
- 每個目的地 repo 須有各自可核對 checkout，其 `origin` remote 正規化後的 **host 與 `owner/repo` 兩者都**等於目標身分（同名不同 host 不算同一目標）。
- head／base 必須是 Step 2 回覆的精確 **full SHA**，對照 checkout 內 `origin/<head_ref>`、`origin/<base_ref>` 的 `rev-parse`；任一邊不符、解析不到或物件不在 checkout 內 → 該目標失敗，不得退回 moving branch ref。
- trunk 沿 Step 2.5 三層順序（`REPO_PROFILE.trunk` → `origin/HEAD` → `master`）逐目標各自解析、各自記 `TRUNK_SOURCE`。
- `authored_diff_base` = 該 checkout 的 `git merge-base origin/$TRUNK_BRANCH $HEAD`，逐目標各自算，**不合成任何虛構 Git 歷史**。

### 2.05.3 逐目標審查根目錄與材料
- 單輸入沿用 `<checkout>/.worktrees/review-pr-<PR_ID>`；多目標改用 `<checkout>/.worktrees/review-pr-<RUN_ID>/<platform>-<host>-<repo>-<PR_ID>`。
- 本步**只決定路徑、不建 worktree 目錄**（`git worktree add` 撞已存在路徑會失敗）；`git worktree add "$REVIEW_ROOT" "$PR_HEAD"` 留由 Step 2.5 執行。
- 材料寫在 `review_root` **之外**：`<state_root>/materials/<RUN_ID>/<slug>`（Step 7 會刪 `review_root`）。

### 2.05.4 共用材料 manifest
- 規格與共用內容可只保存一份，但每個引用都保留來源目標身分；**檔案只存一份不等於模型只讀一次**，輸出須列各目標傳遞量。
- 規格逐字原文只存于 `material_manifest.shared[shared_key]`，per-target manifest 不重複保存全文，只留 path／file／`content_sha256`／bytes／`shared_key`，不用 main 摘要替代。規則（trunk／`spec_globs`／`conventions_docs`）逐目標套用。
- main 只整理已有來源關係，**不先追完兩端依賴、不做額外預審、不建依賴圖**。

### 2.05.5 失敗處置
任一目標取得失敗、身分或版本不合 → **停在整組準備**，不悄悄只審成功取得的子集合，回報哪個目標缺什麼。

```bash
# 唯一權威狀態檔以回傳的 preparation_path 為準
PREPARATION_JSON=$(python3 ~/.claude/scripts/pr-review-targets.py prepare <<'JSON'
{"run_id": "<本輪 id>", "state_root": "~/.claude/pr-review/runs",
 "profile_path": "~/.claude/pr-review/repos.yaml",
 "inputs": [{"raw": "<URL 或本次對話指名的編號>", "named_in_conversation": true}],
 "current_repo": {"remote": "<cwd 的 origin remote>"},
 "repos": {"<owner/repo>": {"checkout": "<repo 路徑>", "remote": "<origin remote>"}},
 "platform": {"<host>/<owner/repo>#<PR>": {"status": "ok", "destination_repo": "<owner/repo>",
   "source_repo": "<owner/repo>", "head": "<full SHA>", "head_ref": "<branch>",
   "base_ref": "<branch>", "base": "<full SHA>", "changed_files": ["<path>"],
   "diff_lines": 0, "specs": [{"path": "<path>", "content": "<逐字原文>"}]}}}
JSON
)
PREPARATION_PATH=$(printf '%s' "$PREPARATION_JSON" | jq -r '.preparation_path')
```

`status` 三態：`NEEDS_INPUT`（要求補正，`targets` 空）、`BLOCKED`（整組停，`failures[]` 含目標與 `reason_code`）、`READY`（輸出 `set_identity`、每目標 `target_identity`／head／base／trunk／`authored_diff_base`／`review_root`／`materials`、`material_manifest`）。後續狀態讀寫一律用 `$PREPARATION_PATH`（prepare 回傳的 canonical 路徑，不要用 stdout 內容當狀態來源），`status=READY` 前不得進 Step 2.5。完成後接 Step 2.1。

## Step 2.06: Merged range preparation（`--merged` 才跑；一般 PR 路線跳過）

將每個 repo 的這批已合併 PR 換算成範圍目標（`kind: range`）：起點 R 到 prepare 固定的目的分支版本 T，只含實際落地且 R→T 仍有差異的入口檔案；審 T 上現況，宣稱「T 上這個範圍完成一輪回歸審查」（夾一張開著 PR 時 `end.source: open-pr-head`，T 為其 head，宣稱「這張 PR 的 head 上這個範圍完成一輪回歸審查」，PR 再推新 commit 就要重審）。下游一律看 `target.kind` 分流（同 repo 單 PR 亦走範圍流程），不跑 Step 2.05。

1. **逐 PR 取合併資料**：對每張 PR 跑 `gh pr view <URL> --json state,baseRefName,headRefName,headRefOid,author,mergeCommit` 組 platform map（key `github.com/<owner/repo>#<PR>`）；填 `state`，`OPEN` 另填 `head_ref`；`mergeCommit` 取不到填空值交 prepare 判 `MERGE_COMMIT_UNAVAILABLE`。每 repo 跑一次 `gh repo view <owner/repo> --json id`。prepare 前對每個不重複 repo checkout 跑 `git -C <checkout> fetch origin <baseRefName>`（有開著 PR 同一次加 `<headRefName>`：`git -C <checkout> fetch origin <baseRefName> <headRefName>`）；任一 fetch 失敗就停整組並回報，不在過期的 ref 上跑 prepare。每個範圍目標的 `checkout` 就是它的 repo root，不用 cwd。
2. **準備**（不派模型、不建 worktree）：
   ```bash
   PREPARATION_JSON=$(python3 ~/.claude/scripts/pr-review-targets.py prepare <<'JSON'
   {"run_id": "<本輪 id>", "state_root": "~/.claude/pr-review/runs",
    "profile_path": "~/.claude/pr-review/repos.yaml", "merged": true,
    "since": ["<owner/repo>=<full SHA>"],
    "reports_root": "~/.claude/pr-review-reports",
    "start_report": ["<使用者本輪明示綁定的前次報告路徑>"],
    "inputs": [{"raw": "<PR URL>", "named_in_conversation": true}],
    "current_repo": {"remote": "<cwd 的 origin remote>"},
    "repos": {"<owner/repo>": {"checkout": "<repo 路徑>", "remote": "<origin remote>"}},
    "platform": {"github.com/<owner/repo>#<PR>": {"status": "ok", "destination_repo": "<owner/repo>",
      "state": "<state>", "base_ref": "<baseRefName>", "head": "<headRefOid>", "head_ref": "<headRefName>",
      "merge_commit": "<mergeCommit.oid>", "author": "<author.login>"}}}
   JSON
   )
   PREPARATION_PATH=$(printf '%s' "$PREPARATION_JSON" | jq -r '.preparation_path')
   ```
   沒給 `--since` 就省略 `since`；僅有開著 PR 且無 `--since` 時 `start.source: open-pr-target-tip`。首次不帶 `start_report`。起點優先序固定為 `--since` > 本輪綁定的 `start_report` > 最早合併的 fallback。`review_diff.file` 是唯一權威的已裁切 R→T 差異，下游直接讀它不自算 merge-base。
3. **狀態處置**：
   - `NEEDS_INPUT`／`BLOCKED` → 依 `failures[].reason_code`（`MERGE_TOPOLOGY_UNSUPPORTED`、`MERGE_NOT_IN_TARGET`、`SINCE_UNRESOLVED`、`SINCE_REPO_MAPPING_REQUIRED`、`START_REPORT_NOT_CANDIDATE`、`OPEN_PR_BEHIND_TARGET`、`OPEN_PR_MULTIPLE`、`OPEN_PR_HEAD_UNVERIFIED`）回報並停整組；不轉空差異、不審子集合，`--since` 解析失敗也不退回下一層起點（其中 `OPEN_PR_HEAD_UNVERIFIED` 先重新 fetch 該 PR 分支後重跑 prepare；`OPEN_PR_BEHIND_TARGET` 由使用者決定先更新 PR 分支或等合併）。
   - `NO_NET_DIFF` → 不派審查軸，直接接 Step 4.7／4.8 產「本次沒有淨差異可審」範圍報告（`findings: []`，前輪未結案照對帳）；不宣稱歷史 PR 已審查通過。
   - `READY` 且 `no_net_diff[]` 非空 → 該等 repo 記沒有淨差異、不對它派工，其餘範圍目標照常。
4. **派工前確認（範圍）**：先呈現並取得本輪明確確認才進下一步——逐範圍目標列 `target_identity`、`related_prs`（編號與作者）、R＝`start.sha`（40 hex）與 `start.source`／`start.detail`、T＝`end.sha` 與 `end.ref`（`end.source` 是 `open-pr-head` 時寫明 `end.pr` 與 `end.target_branch_tip`）、`start_candidates`（path 與 sha，無則寫「無」）、入口檔數、`excluded_files` 數、`review_diff.file` 路徑與 bytes，以及 `no_net_diff[]`。僅使用者明示採用候選才帶 `start_report` 重跑步驟 2 並核對 `start.source=prior-report`；該 repo 已有 `--since` 而綁定被忽略時，確認內容要明寫這次綁定沒採用。若跑 Codex 對抗軸，確認前先讀 `~/.claude/references/pr-review/codex-dispatch.md` 並跑 `precheckAdversarialAxis` 列 `prompt_chars`，回 `input-over-cap` 明寫「對抗軸塞不下、不派工」與原因碼，使用者接受也不能繞過。未確認不派工；取消時先讀 `~/.claude/references/pr-review/multi-target-finalize.md` 走 Step 2.98.1 的 `cancel`。
5. **逐範圍目標建 worktree（checkout 在 T）**：
   ```bash
   jq -c '.targets[]' "$PREPARATION_PATH" | while IFS= read -r TARGET_JSON; do
     CHECKOUT=$(printf '%s' "$TARGET_JSON" | jq -r '.checkout')
     REVIEW_ROOT=$(printf '%s' "$TARGET_JSON" | jq -r '.review_root')
     RANGE_T=$(printf '%s' "$TARGET_JSON" | jq -r '.end.sha')
     [ ! -e "$REVIEW_ROOT" ]
     git -C "$CHECKOUT" worktree add --detach "$REVIEW_ROOT" "$RANGE_T"
     [ "$(git -C "$REVIEW_ROOT" rev-parse HEAD)" = "$RANGE_T" ]
   done
   ```
   不重新 fetch、不改用 `origin/<目的分支>`（執行中目的分支前進也不替換已釘材料）。Step 2.1 以各 review root HEAD = `end.sha` 判 `input_binding: verified`。Step 2.5 的 2.5.0–2.5.2 不重建；Step 7 逐目標移除。
6. **下游分支索引**：Step 2.1、2.2、2.52、2.55、2.6、2.65／C4、2.9、2.95、2.97、2.975、Step 3 CC shared prompt、Codex／Gemini／web 多目標段、4.5、4.8 與 Step 7 尾皆走 `kind: range` 分支。派工授權走 Step 2.98.1 `finalize`＋`authorize-dispatch`（`allowed:false` 前不進 Step 3）。
7. **不發布**：設 `REPORT_DIR="$HOME/.claude/pr-review-reports"`，草稿落 `$REPORT_DIR/sets/set-<stable_id>-review.audit.draft.md`。範圍模式不接 Step 8（不改 code、不 push、不建／留言 PR），Step 6 發布、Step 7 清理後即結束。
8. **已知限制：不支援同時跑兩輪**（Codex 改全域 `~/.codex/config.toml`、部分軸用固定 `/tmp` 檔名，兩輪互踩）；報告「沒做的部分」照列。

完成條件：`status=READY`（或 `NO_NET_DIFF` 已接報告）、使用者已確認 R 來源與候選、各 review root HEAD = `end.sha`。完成後接 Step 2.1。
