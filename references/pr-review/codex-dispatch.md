### Codex Review

Only run initial Codex cells that are `selected` in `REVIEW_SELECTION` (preset sets model/effort only, never selects angles). Step 4.2 verification is governed separately.

#### Pre-flight & Config Mutation

Verify `git -C "$REVIEW_ROOT" rev-parse HEAD` equals `PR_HEAD`. Run Codex in a subshell `(cd "$REVIEW_ROOT" && …)` so `cd` never leaks, and always run detached + poll (never foreground `--wait`, which hits the 10 min Bash timeout).

**Codex config 前置 mutation**（起任何 codex 軸前一次做完；Step 7 依 `$DELTA_JSON` 局部還原）：剝除 `~/.codex/config.toml` 的 `[mcp_servers.*]`（`-c 'mcp_servers={}'` 非確定性生效）並寫入 `$CODEX_NEUTRAL_EFFORT`：

```bash
cp ~/.codex/config.toml ~/.codex/config.toml.pr-review-bak
DELTA_JSON="$HOME/.codex/config.toml.pr-review-delta-${PR_ID}.json"
CODEX_TARGET_EFFORT="$CODEX_NEUTRAL_EFFORT" DELTA_PATH="$DELTA_JSON" python3 - <<'EOF'
import json, os, re
from pathlib import Path

cfg = Path.home() / '.codex' / 'config.toml'
lines = cfg.read_text(encoding='utf-8').split('\n')
out, removed_sections, cur_header, cur_block, orig_effort = [], [], None, [], None
target_effort = os.environ.get('CODEX_TARGET_EFFORT', '')
for ln in lines:
    if re.match(r'^\[mcp_servers[.\]]', ln):
        if cur_header is not None:
            removed_sections.append({'header': cur_header, 'lines': cur_block})
        cur_header, cur_block = ln.strip(), [ln]
        continue
    if cur_header is not None:
        if re.match(r'^\[', ln):
            removed_sections.append({'header': cur_header, 'lines': cur_block})
            cur_header, cur_block = None, []
        else:
            cur_block.append(ln)
            continue
    m = re.match(r'^model_reasoning_effort\s*=\s*"([^"]*)"\s*$', ln)
    if m:
        orig_effort = m.group(1)
        if target_effort and orig_effort != target_effort:
            ln = f'model_reasoning_effort = "{target_effort}"'
    out.append(ln)
if cur_header is not None:
    removed_sections.append({'header': cur_header, 'lines': cur_block})
cfg.write_text('\n'.join(out), encoding='utf-8')
Path(os.environ['DELTA_PATH']).write_text(json.dumps({
    'removed_sections': removed_sections,
    'orig_effort': orig_effort,
    'written_effort': target_effort or orig_effort,
}, ensure_ascii=False), encoding='utf-8')
EOF
```

（Note：影響 window 內新起的 codex，已在跑者不受影響；plugin 層 MCP 不受 `[mcp_servers.*]` 剝除影響，遇 wedge 才將對應 `[plugins."..."]` 設 `enabled = false` 並記進 `$DELTA_JSON`。）

#### Run Neutral Axis (Single PR)

```bash
LOG=/tmp/pr-review-codex-neutral-${PR_ID}.log
: > "$LOG"
LAUNCH_EPOCH=$(date +%s)
(cd "$REVIEW_ROOT" && nohup codex review \
  --base "origin/$BASE_BRANCH" \
  -c "model=\"$CODEX_MODEL\"" \
  -c 'mcp_servers={}' \
  > "$LOG" 2>&1 < /dev/null &)
sleep 5
ROLLOUTS=$(~/.claude/scripts/poll-liveness.sh find-rollout "$REVIEW_ROOT" "$LAUNCH_EPOCH")
echo "$ROLLOUTS"
```

**Poll finish**（外層 Bash timeout 必 ≥ `--deadline` + 60s，勿同 call 串長 `sleep`；對抗軸與 Step 4.2 同規則）：

```bash
printf '%s\n' "$ROLLOUTS" | xargs ~/.claude/scripts/poll-liveness.sh poll \
  --pgrep "codex review" --success '"type":"task_complete"' \
  --deadline 540
# 0 DONE → 讀 token + tail -80 "$LOG"；1 STILL_RUNNING → 下輪續 poll
# 2 DEAD → 查 $LOG（MCP wedge 先確認 grep -c mcp_servers ~/.codex/config.toml 為 0）retry 一次，仍死註明缺軸
# 3 STUCK_SUSPECT → 不 kill，上報使用者拍板
```

DONE 後取最大 rollout `ROLLOUT_MAIN=$(ls -S $(printf '%s\n' "$ROLLOUTS") | head -1)`（`$(…)` bash/zsh 皆 word split，禁 zsh 專用展開）讀 `token_count` 最後一筆 `total_token_usage` 與 `tail -80 "$LOG"`：

```bash
python3 -c "
import json, pathlib, sys
last_tc = None
for ln in pathlib.Path(sys.argv[1]).read_text().splitlines():
  try: obj = json.loads(ln)
  except: continue
  p = obj.get('payload')
  if isinstance(p, dict) and p.get('type') == 'token_count': last_tc = p.get('info') or {}
if last_tc:
  t = last_tc.get('total_token_usage', {})
  print(f\"total={t.get('total_tokens'):,} input={t.get('input_tokens'):,} cached={t.get('cached_input_tokens'):,} output={t.get('output_tokens'):,}\")
" "$ROLLOUT_MAIN"
tail -80 "$LOG"
```

**原則**：Run `codex review` bare (no custom prompt / trailing focus text; uses native review rubric, not plugin adversarial schema). Never route through `codex:codex-rescue` / `codex task` when worktree checkout works. Keep `$DELTA_JSON` for Step 7 restore.
- **Fallback (built-in failed)**：subshell `(cd "$REVIEW_ROOT" && …)` 跑 `codex:codex-rescue`（傳 diff＋`$REVIEW_ROOT`、允許探索、同 severity scale）。
🔌 接線點：中轉站 — 見 WIRING.md

### Codex: intentionally kept diff-only

Do **NOT** inject search-before-flag or existing-code patterns into Codex; keep its no-context diff-only first read and let Step 4 CC verification fact-check. Send same severity scale, structured output schema, and framework/language background only (specs reach bare Codex only when committed in checkout).

#### 多目標整組材料（中性軸）（Step 2.05 準備的多目標才跑；單輸入沿上方既有 Codex 段原樣執行、命令字串不變）

多目標改用原生 CLI Custom review target，**恰好一次**執行（不按 PR 或 repo 數量拆成多次完整審查）：

```bash
codex exec -C "$RUN_ROOT" -s read-only --json review --skip-git-repo-check \
  -c features.memories=false -c features.hooks=false \
  -m "$CODEX_MODEL" -c "model_reasoning_effort=\"$CODEX_NEUTRAL_EFFORT\"" -
```

- `-c features.memories=false -c features.hooks=false` 隔離記憶與啟動 hook（不改 `~/.codex/config.toml`）。整組 instructions 走 stdin（`-`），**絕不帶 `--base`／`--commit`／`--uncommitted`**；保留原生 review task／rubric 與輸出契約，不改成泛用 `codex task`／rescue。`$RUN_ROOT` 為私有材料目錄、`--skip-git-repo-check` 允許非 Git 目錄、read-only sandbox 不放寬。
- 接線：`scripts/pr-review-codex-set.mjs` 的 `materializeTargetDiffs(targets)`、`buildNativeCustomInstructions(targets)`、`runNeutralAxis(...)`。Helper 在每個 `review_root` 跑 `git diff --no-color --no-ext-diff <authored_diff_base>..<head>`（不回退 `<base>..<head>`；空 diff／Git 失敗回 `BLOCKED`），每節帶 `target_identity`、`review_root`、head／base ref 與 full SHA、`authored_diff_base`、非空 `changed_files` 與逐字 diff。
- **範圍模式（`kind: range`）**：`materializeTargetDiffs` 直接讀 `review_diff.file`，節標頭列 kind、`target_branch`、R（`start`）、T（`end`）與 `review_diff.file` 路徑（同 repo 單 PR 也走本段，不走單輸入 bare `codex review --base`）。
- **派工前 contract 檢查與解析**：派工前必逐目標檢查 `target_identity`、`review_root`、head／base ref 與 full SHA、`authored_diff_base`、非空 `changed_files`、逐字 diff 與容量決策狀態——容量待裁決回 `NEEDS_DECISION`、缺材料或欄位缺失回 `BLOCKED`（executor 呼叫 0、不截斷材料、不把未執行的角度算通過）。Native 回覆解析到原生 contract（含合法 `findings: []`）或最後一則 `item.completed` `agent_message` 內建格式 `- [P<n>] 標題 — 絕對路徑:起-迄` 全數讀全才 `OK`；不完整／沒有任何 finding 段落／未知事件一律 `FAILED reason=parse-failure` 留原文不重跑。位置讀 `code_location.absolute_file_path` 與 `line_range.start/end`；priority 只認明確欄位或標題 `[P0-P3]`，缺則保留參考用。
- **定位與失敗**：absolute path 須落於恰好一個 `review_root`（同 head 不同 PR、同名檔以 target label 唯一回映；刪除／rename 舊側以 target label 或 old path 且須屬於該目標的舊側清單才唯一回映，不唯一就標未定位、不猜）；成功經 `toGroupFindings` 轉 Step 4.8 `source: codex`。軸失敗只標 `FAILED`，不按 target 重跑、不換 role／model，保留其他 selected 軸。
- **報告措辭**：隔離生效後才可以寫「兩個獨立軸」；未帶隔離覆寫（含單輸入 bare `codex review`）寫「沒看過本輪 CC 結果，但讀到了以前的審查記憶」。

#### 多目標整組材料（對抗軸）（Step 2.05 準備的多目標才跑；單輸入沿上方既有對抗軸命令字串不變）

`scripts/pr-review-codex-set.mjs` 動態載入已安裝 plugin 的 `${CODEX_PLUGIN_DIR%/}/prompts/adversarial-review.md` 與 `${CODEX_PLUGIN_DIR%/}/schemas/review-output.schema.json`，重用原 exports `loadPromptTemplate`、`interpolateTemplate`、`runAppServerTurn`、`parseStructuredOutput`、`readOutputSchema`（只替換 `REVIEW_INPUT`／target labels；不複製或改寫 plugin bytes、不編輯 plugin cache、不新增 provider adapter；sandbox read-only、使用選定 model／effort、每軸恰好一次）。
- 接線：`buildAdversarialReviewInput(targets)`、`runAdversarialAxis(..., pluginDir=CODEX_PLUGIN_DIR)`（`CODEX_PLUGIN_DIR` 整輪只由 command 解析一次；共用上述多目標欄位與容量 preflight 檢查）。Plugin 缺檔、exports 不合或輸出 schema 不合回 `BLOCKED`（`plugin-seam-missing`）、executor 呼叫 0、不悄悄換角色；cwd 缺失回 `cwd-missing`。
- **範圍目標改傳路徑**：`kind: range` 的 `REVIEW_INPUT` 不再內嵌 diff 全文，改列 `target_identity`、R／T、`review_root`、`review_diff.file` 絕對路徑並要求從頭讀到尾（一般 PR 維持內嵌逐字 diff）。
- **送出前字數上限**：實量插值後完整 prompt 字元數；超過 1,048,576 字元回 `NOT_DISPATCHABLE`（`input-over-cap`）帶 `prompt_chars`、executor 呼叫 0，使用者接受也不能繞過。派工前確認先跑 `precheckAdversarialAxis({targets, pluginDir: CODEX_PLUGIN_DIR})`；上限內照常派工，執行時失敗照舊走下方失敗處置。
- **容量與失敗**：容量未裁決回 `NEEDS_DECISION`（executor 呼叫 0）；Parse failure／partial failure 明報，該軸 `FAILED`，不按 target 重跑、不換 role／model、不按 repo 重跑，保留其他已選軸的有效結果。Findings 經 `toGroupFindings` 轉 `pr-review-group-report.py`（`source: codex`，標 `[Codex-adversarial]`）；只帶 requested／reported（`verified=false`／`unverified=true`），不冒稱 runtime 模型驗證；單 PR 接法與命令字串不變。

### Codex Adversarial Review — selectable existing angle

Selectable red-team cell (not auto-added by preset). Uses installed plugin verbatim (never rewrite prompt with `codex exec`). Run in parallel with neutral only when both are `selected`; if `$CODEX_ADVERSARIAL_EFFORT != $CODEX_NEUTRAL_EFFORT` (deep preset), update effort in `~/.codex/config.toml` **after** neutral launches (and update `$DELTA_JSON` `written_effort`):

```bash
if [ "$CODEX_ADVERSARIAL_EFFORT" != "$CODEX_NEUTRAL_EFFORT" ]; then
  sed -i '' 's/^model_reasoning_effort = ".*"$/model_reasoning_effort = "'"$CODEX_ADVERSARIAL_EFFORT"'"/' ~/.codex/config.toml
fi
```

Must launch with `env -u CODEX_COMPANION_SESSION_ID -u CLAUDE_PLUGIN_DATA` (prevents broker config error). Use `${CODEX_PLUGIN_DIR%/}/scripts/…` because `ls -d */` 結尾斜線 differs between bash and zsh:

```bash
CODEX_PLUGIN_DIR=$(ls -d ~/.claude/plugins/cache/openai-codex/codex/*/ 2>/dev/null | sort -V | tail -1)
LOG=/tmp/pr-review-codex-adversarial-${PR_ID}.log
: > "$LOG"
(cd "$REVIEW_ROOT" && env -u CODEX_COMPANION_SESSION_ID -u CLAUDE_PLUGIN_DATA \
  nohup node "${CODEX_PLUGIN_DIR%/}/scripts/codex-companion.mjs" \
  adversarial-review --wait --base "origin/$BASE_BRANCH" --scope branch \
  -m "$CODEX_MODEL" \
  > "$LOG" 2>&1 < /dev/null &)
sleep 8
grep -q "Thread ready" "$LOG" || { echo "companion 起不來"; head -20 "$LOG"; exit 1; }
```

**Poll finish**（ephemeral thread 不寫 rollout，看 `$LOG`）：

```bash
~/.claude/scripts/poll-liveness.sh poll \
  --pgrep "app-server-broker.mjs.*${REVIEW_ROOT##*/}" \
  --success '# Codex Adversarial Review' \
  --stuck 300 --deadline 540 "$LOG"
# 0 DONE → 讀 findings + token；1 STILL_RUNNING → 續 poll；2 DEAD → retry 一次
# 3 STUCK_SUSPECT → (a) log 含「Turn completed」只剩 broker 卡 shutdown → pkill -f "app-server-broker.mjs.*${REVIEW_ROOT##*/}" 照 DONE；(b) 無「Turn completed」→ 不 kill，上報使用者
```

**Finish → 讀 findings + token**：

```bash
awk '/# Codex Adversarial Review/{flag=1} flag' "$LOG"
TID=$(grep -oE "Thread ready \([a-f0-9-]+\)" "$LOG" | head -1 | sed -E 's/.*\(([a-f0-9-]+)\).*/\1/')
sqlite3 ~/.codex/logs_2.sqlite "SELECT feedback_log_body FROM logs WHERE thread_id='$TID' AND feedback_log_body LIKE '%post sampling token usage%'" \
  | grep -oE "total_usage_tokens=[0-9]+" | sort -t= -k2 -n | tail -1
```

Tag all findings `[Codex-adversarial]`, keep diff-only/ephemeral; retry once on failure else fallback to foreground `--wait` or mark「對抗軸 FAILED、沒有結果」（保留其他 selected seat 結果）。
