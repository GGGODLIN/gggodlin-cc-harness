---
description: Watch, pause, and resume any background Workflow so a long run survives a quota / service squeeze without re-spending tokens on already-completed agents. Vendor-aware — guards CC's 5h+7d OAuth quota or relay's service stability, selected from CC_VENDOR. GLM is retired and has no adapter. Use when launching a long workflow, when one is about to blow its limit, or to continue a suspended one. Do not use for workflow debugging or errors (squeeze survival only), nor for short workflows that finish within minutes.
---

<!-- 本檔在契約測試底下：bash ~/.claude/commands/tests/glm-workflow-monitor-retired.test.sh -->

# /workflow-monitor — watch · pause · resume any background Workflow

`$ARGUMENTS`: `watch` (guard just-launched workflow; injected by PostToolUse-on-Workflow hook) | `pause` (stop & save resume state) | `resume` (continue from cache) | `wf_...` runId | `--vendor <anthropic|relay>` (override detection) | empty → **auto** (`phase=suspended` → resume; else → pause).

📎 Provenance / lessons: `~/.claude/references/workflow-monitor-lessons.md` (read only before changing thresholds or debugging a step).

---

## Step V — resolve vendor (first)

🔌 接線點：後端標記 CC_VENDOR — 見 WIRING.md

An empty `CC_VENDOR` also selects Anthropic. Its launch hook skips the nudge only if the resolver confirms that all four default slots (Opus, Sonnet, Haiku, Fable) and any nonempty subagent override are third-party. An unset or empty default slot uses native Claude. If the check is unavailable, the hook still nudges. Manual `watch` ignores slot values.

| `CC_VENDOR` | Metric source | Watcher script |
|---|---|---|
| unset | CC 5h + 7d OAuth quota cache (`~/.claude/cache/quota-*.json`, **active account**) | `workflow-limit-watch.sh` |
| anything else (mimo / deepseek / …) | **no adapter — do NOT arm a watch.** Report and stop. | — |

`CC_VENDOR=glm` is retired and has no adapter. Stop, report that state, and do not arm `glm-quota-watch.sh` or substitute the Anthropic watcher.

Thresholds (resolver is SSOT; pause = OR, resume = AND):

| Vendor | Pause when | Resume when |
|---|---|---|
| anthropic | 5h ≥ 90% **OR** 7d ≥ 99% | 5h ≤ 60% **AND** 7d ≤ 95% |

🔌 接線點：中轉站 — 見 WIRING.md

Adding a vendor = a `case` arm in `workflow-monitor-vendor.sh` + contract test assertion; never fork this command file.

---

## Step 0 — current metric & Step 0a — per-session isolation

```bash
🔌 接線點：workflow-monitor 後端轉接 — 見 WIRING.md
```

Extract `SESSION_ID` from launch result `Transcript dir: .../projects/<proj>/<SESSION_ID>/subagents/...` (fallback when stand-alone: `~/.claude/workflow-monitor-{state,args}.json`):

```bash
SESSION_ID="<dir two levels up from /subagents/>"
STATE_FILE="$HOME/.claude/workflow-monitor-state-${SESSION_ID}.json"
ARGS_FILE="$HOME/.claude/workflow-monitor-args-${SESSION_ID}.json"
WATCH_PROC=$(bash ~/.claude/scripts/workflow-monitor-vendor.sh proc) || echo "NO ADAPTER — stop here"
bash ~/.claude/scripts/workflow-monitor-vendor.sh resolve "${SESSION_ID}"
```

Non-zero exit → no adapter: stop, report, arm nothing. Never `eval` `resolve` output (dcg blocks `eval-dynamic`); paste printed `WM_PAUSE_CMD` / `WM_RESUME_CMD` verbatim.

**Isolation rules**: filter watches by `SESSION_ID` only; never `pkill -f` or global-match; never pipe `pgrep -lf` to `| grep` (self-matches in `snapshot-bash`).

---

## Step 1 — pick mode

1. `$ARGUMENTS` specifies `watch`/`pause`/`resume`/runId → honor it.
2. Else read `$STATE_FILE`: `phase=suspended` → **RESUME** (Step 3); `phase=watching` or absent → **PAUSE** (Step 2).

---

## Mechanism (vendor-independent)

- Journal: `~/.claude/projects/<proj>/<session>/workflows/wf_<runId>.json` (absent while running; `status=killed` after `TaskStop`; `status=completed` when done).
- `Workflow({scriptPath, resumeFromRunId})` replays only the longest **deterministic prefix** of byte-identical `(prompt, opts)` calls at ~0 token cost; first differing prompt and everything after re-run live. Nondeterministic scripts gain crash survival, not token savings.
- Resume re-runs the script top-to-bottom: omitting original `args` triggers guard bailout with `agentCount=0` and **overwrites the journal**. Capture `.args` at PAUSE; replay via inject helper at RESUME.
- Wake bridge: metric polls are free/re-resolved live (following `/login` switches), and only a main-session `Bash(run_in_background=true)` exit can wake an idle main session (hook-spawned pollers cannot).

### Shared fallback shell-kill (ONLY if `watchTaskId` missing or `TaskStop` errored)

Always stop watches via `TaskStop({task_id: "<watchTaskId>"})` first — shell `kill`/`kill -9` can fail silently. Use this fallback only if `TaskStop` fails or `watchTaskId` is missing; never use `awk '{print $1}'` (harness rewrites `$1`/`$2`/`$NF` to task id):

```bash
pids=$(pgrep -lf "${WATCH_PROC}.*${SESSION_ID}" | cut -d' ' -f1 | grep -E '^[0-9]+$')
if [ -n "$pids" ]; then
  kill $pids 2>/dev/null; sleep 0.5
  still=$(pgrep -lf "${WATCH_PROC}.*${SESSION_ID}" | cut -d' ' -f1 | grep -E '^[0-9]+$')
  [ -n "$still" ] && kill -9 $still 2>/dev/null && sleep 0.3
fi
if pgrep -lf "${WATCH_PROC}.*${SESSION_ID}" >/dev/null; then
  echo "❌ watch for $SESSION_ID STILL ALIVE after kill+kill-9 — keeping $STATE_FILE"
  ps aux | grep -F "${WATCH_PROC}" | grep -F "${SESSION_ID}" | grep -v grep
fi
```

---

## Step W — WATCH

Arm on every background Workflow launch, except when the vendor has no adapter or the Anthropic slot check in Step V finds no native Claude model. An explicit `watch` request still arms the selected adapter when available.

1. Capture `Task ID`, `Run ID: wf_...`, `Script file`, `Transcript dir` from launch result (`task_id` is not derivable later). Run Step 0a.
2. Skip if this session already has a watch:
   ```bash
   pgrep -lf "${WATCH_PROC}.*${SESSION_ID}" >/dev/null && echo "watch already running — skip" && exit 0 || true
   ```
3. Launch verbatim from Step 0a via main-session background bash:
   `Bash(run_in_background=true): <paste WM_PAUSE_CMD verbatim>`
4. **Immediately record `watchTaskId`** (`Command running in background with ID: <id>` — unrecoverable once scrolled away) using python write (avoids dcg home-redirect block):
   ```bash
   python3 -c 'import sys; open(sys.argv[1],"w").write(sys.stdin.read())' "$STATE_FILE" <<EOF
   {"phase":"watching","runId":"<runId>","taskId":"<task_id>","watchTaskId":"<bg_id>","vendor":"<WM_VENDOR>","watchProc":"${WATCH_PROC}","scriptPath":"<scriptPath>","sessionDir":"<...workflows dir>","sessionId":"${SESSION_ID}","pauseRule":"<WM_PAUSE_RULE>"}
   EOF
   ```
5. Verify `jq -r .watchTaskId "$STATE_FILE"` is non-empty, then wait.
6. On wake-up:
   - Trip line `ACTION: invoke /workflow-monitor pause` → immediately invoke `/workflow-monitor pause`.
   - Workflow completed first → stop this session's watch with `TaskStop({task_id: "<watchTaskId>"})` first (shared fallback only if needed). If confirmed stopped, `rm -f "$STATE_FILE" "$ARGS_FILE"` and **stop here** (do not proceed to pause/resume). If `❌ STILL ALIVE`, **keep `$STATE_FILE`** (retains `watchTaskId`) and report in the same reply: lingering PID, known shell-kill failure mode (`TaskStop` is the fix), and attempts tried — never silently ignore.

---

## Step 2 — PAUSE

1. Get `taskId`, `vendor`, `watchProc` from `$STATE_FILE` (fallback: launch result).
2. `TaskStop({task_id: "<task_id>"})`, wait ~8s for queued agents to finish caching.
3. Capture session-scoped journal + `.args` (python write avoids dcg redirect):
   ```bash
   shopt -s nullglob 2>/dev/null || setopt null_glob 2>/dev/null || true
   J=$(ls -t ~/.claude/projects/*/${SESSION_ID}/workflows/wf_*.json 2>/dev/null | head -1)
   jq -r '"runId=\(.runId) status=\(.status) scriptPath=\(.scriptPath) argsType=\(.args|type)"' "$J"
   jq '.args' "$J" | python3 -c 'import sys; open(sys.argv[1],"w").write(sys.stdin.read())' "$ARGS_FILE"
   ```
   Expect `status=killed`. If `argsType=null`, resume skips args.
4. **Unconditional GOLDEN snapshot BEFORE any resume attempt** (immutable retry base; a bad resume pollutes journal + `<runId>/`):
   ```bash
   SD=$(dirname "$J" | sed 's|/workflows$|/subagents/workflows|')/wf_<runId>
   cp "$J" "$J.GOLDEN"
   [[ ! -d "${SD}.GOLDEN" ]] && cp -r "$SD" "${SD}.GOLDEN"
   echo "GOLDEN: $J.GOLDEN + ${SD}.GOLDEN ($(ls "${SD}.GOLDEN" | wc -l) entries)"
   ```
5. Stop any lingering watch via `TaskStop({task_id: "<watchTaskId>"})` ("not running" is expected if trip woke you; shared fallback only if needed). Then **required on both paths**, write `phase=suspended` (`watchTaskId: ""`) and verify `jq -r '"\(.phase) \(.argsFile)"' "$STATE_FILE"`:
   ```bash
   python3 -c 'import sys; open(sys.argv[1],"w").write(sys.stdin.read())' "$STATE_FILE" <<EOF
   {"phase":"suspended","runId":"<runId>","vendor":"<WM_VENDOR>","watchProc":"${WATCH_PROC}","scriptPath":"<scriptPath>","sessionDir":"<...workflows dir>","sessionId":"${SESSION_ID}","argsFile":"${ARGS_FILE}","watchTaskId":"","pausedNote":"<quote watcher trip line>"}
   EOF
   ```
6. **Arm auto-resume**: launch `Bash(run_in_background=true): <paste WM_RESUME_CMD verbatim>` (carries vendor AND-condition & polarity), then back-fill `watchTaskId` and verify `jq -r .watchTaskId "$STATE_FILE"` is non-empty:
   ```bash
   python3 - "$STATE_FILE" <<'PY'
   import json, sys
   p = sys.argv[1]; d = json.load(open(p))
   d["watchTaskId"] = "<reverse-watch bg_id>"
   open(p, "w").write(json.dumps(d))
   PY
   ```
7. Tell the user: paused `<runId>` (quote trip line), auto-resume armed (quote `WM_RESUME_RULE`), keep CC open or run `/workflow-monitor` manually anytime.

---

## Step 3 — RESUME

⚠️ **NEVER manually re-pass `args` via the Workflow tool** — LLM unicode normalization alters full-width punctuation/formatting and breaks the cache prefix. Always use the byte-faithful inject helper.

1. Stop the reverse watch via `TaskStop({task_id: "<watchTaskId>"})` (shared fallback only if needed).
2. Read `$STATE_FILE` (`runId`, `scriptPath`, `sessionDir`, `argsFile`, `vendor`, `watchProc`).
3. **Same-session guard**: if current project dir ≠ `sessionDir`, stop → Cross-session fallback below.
4. Generate injected script (hardcodes byte-faithful `QUESTION` literal via python IO):
   ```bash
   ~/.claude/scripts/resume-workflow-with-injected-args.sh \
     ~/.claude/workflows/<original-workflow-name>.js \
     "$ARGS_FILE" \
     /tmp/<workflow-name>-injected.js
   ```
5. Resume **WITHOUT `args`** (all params pure ASCII):
   `Workflow({scriptPath: "/tmp/<workflow-name>-injected.js", resumeFromRunId: "<runId>"})`
6. **If resume fails** (cache miss / prompt divergence), restore from immutable GOLDEN (never overwrite GOLDEN) before retrying or abandoning:
   ```bash
   cp "$J.GOLDEN" "$J"
   rm -rf "$SD" && cp -r "${SD}.GOLDEN" "$SD"
   ```
7. **Re-arm**: The `Workflow` launch hook repeats the Anthropic slot check in Step V. For other vendors with an adapter (e.g. `relay`), manually invoke `/workflow-monitor watch --vendor <name>`.
8. **Completion & replay verification**: never infer cache replay from utilization % — count fresh `agent-*.jsonl` per launch window against journal `agentCount` delta. Clear this session's state + GOLDEN only after success:
   ```bash
   rm -f "$STATE_FILE" "$ARGS_FILE" "$J.GOLDEN" /tmp/<workflow-name>-injected.js
   rm -rf "${SD}.GOLDEN"
   ```

---

## Cross-session fallback & When NOT to resume

`resumeFromRunId` cannot rehydrate across sessions: (1) **Per-unit workflows**: completed units are already on disk — start next unit fresh. (2) **Manual aggregation rescue** (preferred if verify stage reached): `subagents/workflows/wf_<runId>/agent-*.jsonl` holds completed phases — aggregate directly via `[[reference_workflow_jsonl_cache_rescue_pattern]]` and synth in main. (3) **Last resort**: hand-author a continuation script replaying `agent-*.jsonl`.

Decision tree after pause (resume is NOT default):

| agents journaled | likely phase | preferred action |
|---|---|---|
| < 10 | scope / early search | **start fresh run** (small cost, zero inject risk) |
| 10-30 | search → fetch | inject-and-resume (verify helper byte counts first) |
| > 30, verify active | verify phase | inject-and-resume (cache-hits heavy scope+search+fetch) |
| > 75, verify mostly done | nearly complete | **manual aggregation rescue** (jsonl has content; main synth beats generic synth) |
