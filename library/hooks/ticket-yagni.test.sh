#!/bin/bash
# ticket-yagni 三支 hook ＋ runner 的 fixture 回歸。
# 四件起跳（known-good／known-bad／邊界／自身生命週期）＋ 寫檔 gate 必測（旁路未受影響／state 病態）。
# 跑法：bash ~/.claude/hooks/ticket-yagni.test.sh   全過時最後一行印 TICKET_YAGNI_TESTS_ALL_PASS_7f3a
set -u
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
HOOK=${TICKET_YAGNI_HOOK:-$SCRIPT_DIR/ticket-yagni.py}
REAL_RUNNER=${TICKET_YAGNI_REAL_RUNNER:-$(dirname "$HOOK")/ticket-yagni-runner.py}
T=$(mktemp -d "${TMPDIR:-/tmp}/ticket-yagni-test.XXXXXX")
export TICKET_YAGNI_ROOT="$T/root" MATT_TDD_ROOT="$T/matt" TICKET_YAGNI_OFF="$T/off" TICKET_YAGNI_RUNNER="$T/stub-runner.py"
export TICKET_YAGNI_PENDING_TTL=700 TICKET_YAGNI_RUNNER_TIMEOUT=20 TICKET_YAGNI_FAIL_OPEN=1
unset TICKET_YAGNI_FAKE_RESPONSE
SESSION=sess-test-0001; RUN=call_test_run
PASS=0; FAIL=0
ok(){ PASS=$((PASS+1)); echo "  PASS $1"; }
bad(){ FAIL=$((FAIL+1)); echo "  FAIL $1 :: $2"; }
check(){ if eval "$2"; then ok "$1"; else bad "$1" "$2"; fi; }

# ---- fixtures ----
mkdir -p "$MATT_TDD_ROOT/$SESSION/$RUN"
cat > "$MATT_TDD_ROOT/$SESSION/$RUN/decision.json" <<EOF
{"contract":"MATT_TDD_DECISION v1","status":"started","session_id":"$SESSION","run_id":"$RUN","tickets":[{"id":"09","decision":"required"},{"id":"03","decision":"required"},{"id":"12","decision":"waived"},{"id":"14","decision":"required"},{"id":"15","decision":"required"},{"id":"16","decision":"required"},{"id":"18","decision":"required"}]}
EOF
REPO="$T/repo"; mkdir -p "$REPO/.scratch/feat/issues"
git -C "$REPO" init -q; git -C "$REPO" config user.email t@t; git -C "$REPO" config user.name t
printf 'hello\n' > "$REPO/README.md"
cat > "$REPO/.scratch/feat/issues/09-wire.md" <<'EOF'
# 09 — Wire the watcher

**Status:** `ready-for-agent`

- [ ] Wire config and schedule — Source: Story 1
EOF
printf '# 03\n\n**Status:** `ready-for-agent`\n' > "$REPO/.scratch/feat/issues/03-other.md"
printf '# 12\n\n**Status:** `ready-for-agent`\n' > "$REPO/.scratch/feat/issues/12-late.md"
cat > "$REPO/.scratch/feat/2026-01-01-feat-yagni-review.md" <<'EOF'
# YAGNI review

## 一頁最簡版

一個 launchd watcher，每小時抓一次，Discord 發訊。

## 其他
無
EOF
git -C "$REPO" add -A; git -C "$REPO" commit -qm base
BASE=$(git -C "$REPO" rev-parse HEAD)
printf 'hello\nworld\n' > "$REPO/README.md"
printf 'class Foo:\n  pass\n\ndef bar():\n  return 1\n' > "$REPO/mod.py"
SNAP_BEFORE="$T/repo-before"
mkdir -p "$SNAP_BEFORE/.scratch/feat/issues"
cp "$REPO/README.md" "$REPO/mod.py" "$SNAP_BEFORE/"
cp "$REPO/.scratch/feat/issues/09-wire.md" "$SNAP_BEFORE/.scratch/feat/issues/"

cat > "$TICKET_YAGNI_RUNNER" <<'EOF'
#!/usr/bin/env python3
import json,os,sys,time
a=sys.argv; out=a[a.index('--out')+1]; ticket=a[a.index('--ticket')+1]
mode=os.environ.get('STUB_MODE','keep')
if mode=='hang': time.sleep(30)
if mode=='error':
  open(os.path.join(out,'error.json'),'w').write(json.dumps({'error':'relay http 500 stub'})); sys.exit(1)
if mode=='skip':
  open(os.path.join(out,'skip.json'),'w').write(json.dumps({'skip':'empty-diff','ticket':ticket})); sys.exit(0)
vs=[{'item':'FILE:mod.py','verdict':'keep','basis':'a','ticket_quote':'Wire config','reason':'core'}]
if mode=='kill':
  vs.append({'item':'Foo','verdict':'kill','basis':'c','ticket_quote':'none','reason':'unused manager class'})
  vs.append({'item':'bar','verdict':'demote','basis':'c','ticket_quote':'none','reason':'retry loop unjustified'})
counts={k:sum(1 for v in vs if v['verdict']==k) for k in ('keep','demote','kill')}
open(os.path.join(out,'verdict.json'),'w').write(json.dumps({'ticket':ticket,'verdicts':vs,'counts':counts,'elapsed':1.0,'missing_information':[]}))
EOF
chmod +x "$TICKET_YAGNI_RUNNER"

hook(){ # $1 subcmd, $2 json ; sets OUT ERR RC
  OUT=$(printf '%s' "$2" | python3 "$HOOK" "$1" 2>"$T/err.txt"); RC=$?; ERR=$(cat "$T/err.txt")
}
j(){ python3 -c 'import json,sys;print(json.dumps(dict(a.split("=",1) for a in sys.argv[1:])))' "$@"; }
reg_input(){ # desc prompt resp session [subagent_type]
  python3 - "$1" "$2" "$3" "$4" "$REPO" "${5:-routed-impl}" <<'EOF'
import json,sys
d,p,r,s,cwd,st=sys.argv[1:]
print(json.dumps({"hook_event_name":"PostToolUse","session_id":s,"cwd":cwd,"tool_name":"Agent","tool_use_id":"toolu_fg_0001","tool_input":{"description":d,"prompt":p,"subagent_type":st},"tool_response":r}))
EOF
}
notif(){ # task-id status session
  python3 - "$1" "$2" "$3" "$REPO" <<'EOF'
import json,sys
tid,st,s,cwd=sys.argv[1:]
p=f"<task-notification>\n<task-id>{tid}</task-id>\n<status>{st}</status>\n<summary>Agent done</summary>\n</task-notification>"
print(json.dumps({"hook_event_name":"UserPromptSubmit","session_id":s,"cwd":cwd,"prompt":p}))
EOF
}
gate_input(){ # tool file new session
  python3 - "$1" "$2" "$3" "$4" "$REPO" <<'EOF'
import json,sys
tool,f,new,s,cwd=sys.argv[1:]
ti={"file_path":f}
if tool=='Edit': ti.update({"old_string":"**Status:** `ready-for-agent`","new_string":new})
elif tool=='Write': ti.update({"content":new})
else: ti.update({"edits":[{"old_string":"x","new_string":new}]})
print(json.dumps({"hook_event_name":"PreToolUse","session_id":s,"cwd":cwd,"tool_name":tool,"tool_input":ti}))
EOF
}
REG="$TICKET_YAGNI_ROOT/$SESSION/workers.jsonl"; AUD="$TICKET_YAGNI_ROOT/audit.jsonl"
T09="$REPO/.scratch/feat/issues/09-wire.md"; T03="$REPO/.scratch/feat/issues/03-other.md"; T12="$REPO/.scratch/feat/issues/12-late.md"
T14="$REPO/.scratch/feat/issues/14-emptydiff.md"; printf '# 14 empty diff\n\n**Status:** in progress\n' > "$T14"
ASYNC_RESP='Async agent launched successfully. agentId: abc123def0 (internal ID). The agent is working in the background.'

echo "== register =="
hook register "$(reg_input 'Ticket 09 wire' "work in $REPO" "$ASYNC_RESP" other-session)"
check "R1 non-implement session silent" '[ $RC -eq 0 ] && [ -z "$OUT" ] && [ ! -e "$REG" ]'
hook register "$(reg_input 'Ticket 09 wire watcher' "既有流程續作狀態：implement。worktree: $REPO" "$ASYNC_RESP" $SESSION)"
check "R2 registers ticket/agent/base" "[ \$RC -eq 0 ] && grep -q '\"ticket\": \"09\"' '$REG' && grep -q 'abc123def0' '$REG' && grep -q '$BASE' '$REG'"
N_BEFORE=$(wc -l < "$REG")
hook register "$(reg_input 'do some stuff' 'no ticket here' "$ASYNC_RESP" $SESSION)"
check "R3 unmatched ticket -> audit, no registry line" "[ \$RC -eq 0 ] && [ \$(wc -l < '$REG') -eq $N_BEFORE ] && grep -q register-unmatched '$AUD'"
N_BEFORE_PROMPT_ONLY=$(wc -l < "$REG")
hook register "$(reg_input '<review-implement-selection:v1 model=opus axis=scope>' "review the diff, see .scratch/foo/issues/03-wire-watcher.md for context" "$ASYNC_RESP" $SESSION)"
check "R3b relative prompt-only ticket path does not register" "[ \$RC -eq 0 ] && [ \$(wc -l < '$REG') -eq \$N_BEFORE_PROMPT_ONLY ] && grep -q register-unmatched '$AUD'"
hook register "$(reg_input '<review-implement-selection:v1 model=opus axis=scope>' "review the diff, see $T03 for context" "$ASYNC_RESP" $SESSION routed-judge)"
check "R3c non-worker reviewer with absolute ticket path in prompt does not register" "[ \$RC -eq 0 ] && [ \$(wc -l < '$REG') -eq \$N_BEFORE_PROMPT_ONLY ] && grep -q register-non-worker '$AUD'"
hook register "$(reg_input '票 03實作' "work in $REPO" 'Async agent launched successfully. agentId: cjk0300001 (internal)' $SESSION)"
check "R2b Unicode CJK-adjacent ticket description ('票 03實作') registers" "[ \$RC -eq 0 ] && grep -q 'cjk0300001' '$REG'"
hook register "$(reg_input '實作Ticket 03完成' "work in $REPO" 'Async agent launched successfully. agentId: cjk0300002 (internal)' $SESSION)"
check "R2c Unicode CJK-wrapped Ticket description ('實作Ticket 03完成') registers" "[ \$RC -eq 0 ] && grep -q 'cjk0300002' '$REG'"
hook register "$(reg_input 'implement watcher wiring' "既有流程續作狀態：implement\n票檔：$T03" 'Async agent launched successfully. agentId: fb03000001 (internal)' $SESSION)"
check "R2d WORKER_AGENT_TYPES fallback to unique absolute prompt ticket path registers" "[ \$RC -eq 0 ] && grep -q 'fb03000001' '$REG' && grep -q '\"ticket_file\": \"$T03\"' '$REG'"
STUB_MODE=keep hook register "$(reg_input 'ticket 03 inline' "path $REPO" 'Final result: done, all tests green.' $SESSION)"
check "R4 foreground agent reviewed immediately (all keep -> exit 0)" "[ \$RC -eq 0 ] && ls '$TICKET_YAGNI_ROOT/$SESSION/${RUN}__03/'fg-*/verdict.json >/dev/null 2>&1 && grep -q review-done '$AUD'"

echo "== deliver =="
hook deliver "$(j hook_event_name=UserPromptSubmit session_id=$SESSION prompt='hello there')"
check "D1 plain prompt silent" '[ $RC -eq 0 ] && [ -z "$OUT" ] && [ -z "$ERR" ]'
hook deliver "$(notif zzz999 completed $SESSION)"
check "D2 unregistered task-id -> audit" "[ \$RC -eq 0 ] && grep -q deliver-unregistered '$AUD'"
hook deliver "$(python3 -c 'import json;print(json.dumps({"hook_event_name":"UserPromptSubmit","session_id":"'$SESSION'","prompt":"<task-notification>\n<summary>Stop hook feedback</summary>\n</task-notification>\n<system-reminder>x</system-reminder>"}))')"
check "D3 rewake-shaped notification (no task-id) silent" '[ $RC -eq 0 ] && [ -z "$OUT" ] && [ -z "$ERR" ]'
STUB_MODE=kill hook deliver "$(notif abc123def0 completed $SESSION)"
V09="$TICKET_YAGNI_ROOT/$SESSION/${RUN}__09/abc123def0"
check "D4 registered delivery with kill -> exit 2 + summary + destination reminder" "[ \$RC -eq 2 ] && echo \"\$ERR\" | grep -q 'kill 1／demote 1' && echo \"\$ERR\" | grep -q 'Foo' && echo \"\$ERR\" | grep -q '去處' && [ -f '$V09/verdict.json' ] && [ ! -e '$V09/pending.json' ]"
STUB_MODE=kill hook deliver "$(notif abc123def0 completed $SESSION)"
check "D5 same worker second delivery not re-reviewed" "[ \$RC -eq 0 ] && grep -q deliver-already-reviewed '$AUD'"
hook register "$(reg_input 'Ticket 03 second worker' "$REPO" 'Async agent launched successfully. agentId: def456abc0 (internal)' $SESSION)"
STUB_MODE=keep hook deliver "$(notif def456abc0 completed $SESSION)"
check "D6 all-keep delivery -> exit 0, no wake" '[ $RC -eq 0 ] && [ -z "$ERR" ]'
hook register "$(reg_input 'Ticket 03 third worker' "$REPO" 'Async agent launched successfully. agentId: errr010000 (internal)' $SESSION)"
STUB_MODE=error hook deliver "$(notif errr010000 completed $SESSION)"
check "D7 runner error -> exit 2 + failure notice + error.json" "[ \$RC -eq 2 ] && echo \"\$ERR\" | grep -q '審查失敗' && [ -f '$TICKET_YAGNI_ROOT/$SESSION/${RUN}__03/errr010000/error.json' ]"
hook register "$(reg_input 'Ticket 03 hang worker' "$REPO" 'Async agent launched successfully. agentId: hang010000 (internal)' $SESSION)"
STUB_MODE=hang TICKET_YAGNI_RUNNER_TIMEOUT=2 hook deliver "$(notif hang010000 completed $SESSION)"
check "D8 runner timeout -> error.json with timeout, exit 2" "[ \$RC -eq 2 ] && grep -q 'timeout' '$TICKET_YAGNI_ROOT/$SESSION/${RUN}__03/hang010000/error.json'"
echo "== gate =="
DONE_LINE='**Status:** `completed`'
hook gate "$(gate_input Edit "$REPO/src/app.py" "$DONE_LINE" $SESSION)"
check "G1 non-ticket file silent" '[ $RC -eq 0 ] && [ -z "$OUT" ]'
hook gate "$(gate_input Edit "$T09" '- [x] done wiring' $SESSION)"
check "G2 boundary: 'done' outside Status line silent" '[ $RC -eq 0 ] && [ -z "$OUT" ]'
hook gate "$(gate_input Edit "$T09" "$DONE_LINE" other-session)"
check "G3 non-implement session silent" '[ $RC -eq 0 ] && [ -z "$OUT" ]'
hook gate "$(gate_input Edit "$REPO/.scratch/feat/issues/05-none.md" "$DONE_LINE" $SESSION)"
check "G4 ticket not in decision silent" '[ $RC -eq 0 ] && [ -z "$OUT" ]'
hook gate "$(gate_input Edit "$T09" "$DONE_LINE" $SESSION)"
check "G5 verdict with kill -> deny with item list, per-item destination guidance, no single-deny bypass wording, no delivered state file" "[ \$RC -eq 0 ] && echo \"\$OUT\" | grep -q '\"permissionDecision\": \"deny\"' && echo \"\$OUT\" | grep -q 'kill Foo' && echo \"\$OUT\" | grep -q 'demote bar' && echo \"\$OUT\" | grep -q 'Verification Log' && echo \"\$OUT\" | grep -q '承接票' && echo \"\$OUT\" | grep -q '不涉原義務' && ! echo \"\$OUT\" | grep -q '這個 deny 只出現一次' && [ ! -e '$V09/delivered' ]"
hook gate "$(gate_input Edit "$T09" "$DONE_LINE" $SESSION)"
check "G6a immediate identical retry without destinations -> still deny" "[ \$RC -eq 0 ] && echo \"\$OUT\" | grep -q '\"permissionDecision\": \"deny\"' && [ \$(grep -c 'gate-deny-verdict' '$AUD') -ge 2 ]"
vlog_edit(){ printf '%s\n\n## Verification Log\n\n%s' "$DONE_LINE" "$1"; }
hook gate "$(gate_input Edit "$T09" "$(vlog_edit '- 2026-11-14 YAGNI disposition: Foo/bar kept per Story 1.')" $SESSION)"
check "G6b known-bad: generic disposition line naming items without destination category -> deny" 'echo "$OUT" | grep -q deny'
hook gate "$(gate_input Edit "$T09" "$(vlog_edit '- kill `Foo` → 不涉原義務：票原文只要求 Wire config')" $SESSION)"
check "G6b2 boundary: only Foo has a destination -> deny listing bar, not Foo" 'echo "$OUT" | grep -q deny && echo "$OUT" | grep -q "demote bar" && ! echo "$OUT" | grep -q "kill Foo"'
hook gate "$(gate_input Edit "$T09" "$(vlog_edit '- kill `Foo` → 替代斷言：
- demote `bar` → 承接票：')" $SESSION)"
check "G6b3 boundary: destination category with empty content after colon -> deny" 'echo "$OUT" | grep -q deny && echo "$OUT" | grep -q "kill Foo"'
hook gate "$(gate_input Edit "$T09" "$(vlog_edit '- kill `Foo` → 不涉原義務：多餘的管理類別
- demote `barista` → 承接票：10')" $SESSION)"
check "G6b4 boundary: item name inside a longer identifier does not count" 'echo "$OUT" | grep -q deny && echo "$OUT" | grep -q "demote bar"'
hook gate "$(gate_input Edit "$T09" "$(vlog_edit '- kill `Foo`、demote `bar` → 不涉原義務：票原文只要求 Wire config，兩項都是 worker 自加')" $SESSION)"
check "G6c known-good: one grouped line gives both items a destination -> allow + audit" "[ \$RC -eq 0 ] && [ -z \"\$OUT\" ] && grep -q '\"progress\": \"disposition\"' '$AUD'"
# Isolated repo fixture to test git working-tree, git HEAD, checkbox-only boundary, and inspect error without touching $REPO ($SNAP_BEFORE)
PROG="$T/prog-repo"; mkdir -p "$PROG/.scratch/feat/issues"
git -C "$PROG" init -q; git -C "$PROG" config user.email t@t; git -C "$PROG" config user.name t
PROG_T09="$PROG/.scratch/feat/issues/09-wire.md"
cat > "$PROG_T09" <<'EOF'
# 09 — Prog ticket

**Status:** `ready-for-agent`

- [ ] Item A
EOF
printf 'class Foo:\n  pass\n' > "$PROG/mod.py"
git -C "$PROG" add -A; git -C "$PROG" commit -qm base
printf 'class Foo:\n  pass\n\ndef extra():\n  return 1\n' > "$PROG/mod.py"
PROG_SESS="sess-prog-0001"; mkdir -p "$MATT_TDD_ROOT/$PROG_SESS/$RUN"
cp "$MATT_TDD_ROOT/$SESSION/$RUN/decision.json" "$MATT_TDD_ROOT/$PROG_SESS/$RUN/decision.json"
python3 - "$PROG_SESS" "$PROG" "$PROG_T09" <<'EOF' | python3 "$HOOK" register >/dev/null
import json,sys
s,cwd,tf=sys.argv[1:]
print(json.dumps({"hook_event_name":"PostToolUse","session_id":s,"cwd":cwd,"tool_name":"Agent","tool_input":{"description":"Ticket 09 prog","prompt":f"work in {cwd} {tf}","subagent_type":"routed-impl"},"tool_response":"Async agent launched successfully. agentId: prog090001 (internal)"}))
EOF
STUB_MODE=kill hook deliver "$(python3 - "$PROG_SESS" "$PROG" <<'EOF'
import json,sys
s,cwd=sys.argv[1:]
print(json.dumps({"hook_event_name":"UserPromptSubmit","session_id":s,"cwd":cwd,"prompt":"<task-notification>\n<task-id>prog090001</task-id>\n<status>completed</status>\n</task-notification>"}))
EOF
)"
prog_gate(){
  python3 - "$PROG_T09" "$DONE_LINE" "$PROG_SESS" "$1" <<'EOF'
import json,sys
f,new,s,cwd=sys.argv[1:]
print(json.dumps({"hook_event_name":"PreToolUse","session_id":s,"cwd":cwd,"tool_name":"Edit","tool_input":{"file_path":f,"old_string":"**Status:** `ready-for-agent`","new_string":new}}))
EOF
}
hook gate "$(prog_gate "$PROG")"
check "G6d prog first deny" 'echo "$OUT" | grep -q deny'
sed -i '' 's/- \[ \] Item A/- [x] Item A/' "$PROG_T09"
hook gate "$(prog_gate "$PROG")"
check "G6e boundary: editing ticket checkbox outside Verification Log does NOT unlock gate" 'echo "$OUT" | grep -q deny'
printf 'class Foo:\n  pass\n' > "$PROG/mod.py"
hook gate "$(prog_gate "$PROG")"
check "G6f reverse: trimming dirty file without destinations no longer unlocks gate" 'echo "$OUT" | grep -q deny'
git -C "$PROG" commit -am "trim extra" -q
hook gate "$(prog_gate "$PROG")"
check "G6g reverse: new git commit without destinations no longer unlocks gate" 'echo "$OUT" | grep -q deny'
cp "$PROG_T09" "$T/prog-t09-before-vlog.md"
printf '\n## Verification Log\n\n- kill `Foo` → 保留：核心類別，誤判\n- demote `bar` → 替代斷言：tests/test_mod.py:12\n' >> "$PROG_T09"
hook gate "$(prog_gate "$PROG")"
check "G6g2 destinations already on disk before the Status edit -> allow on that attempt (no forced first deny)" '[ $RC -eq 0 ] && [ -z "$OUT" ]'
check "G6g3 gate writes no delivered state file" "! find '$TICKET_YAGNI_ROOT/$PROG_SESS' -name delivered | grep -q ."
cp "$T/prog-t09-before-vlog.md" "$T/prog-t09-target.md"; rm -f "$PROG_T09"; ln -s "$T/prog-t09-target.md" "$PROG_T09"
TICKET_YAGNI_FAIL_OPEN=1 hook gate "$(prog_gate "$PROG")"
check "G6h ticket file unreadable (symlink) with FAIL_OPEN=1 -> allow + audit" '[ $RC -eq 0 ] && [ -z "$OUT" ] && grep -q gate-allow-fail-open-inspect "$AUD"'
TICKET_YAGNI_FAIL_OPEN=0 hook gate "$(prog_gate "$PROG")"
check "G6i ticket file unreadable with FAIL_OPEN=0 -> deny" 'echo "$OUT" | grep -q deny'
check "G6i2 unreadable ticket: symlink target untouched" 'cmp -s "$T/prog-t09-target.md" "$T/prog-t09-before-vlog.md"'
prog_custom(){ python3 - "$PROG_T09" "$PROG_SESS" "$PROG" "$1" <<'EOF'
import json,sys
f,s,cwd,tool=sys.argv[1:]
vlog="## Verification Log\n\n- kill `Foo`、demote `bar` → 承接票：16\n"
if tool=='MultiEdit':
  ti={"file_path":f,"edits":[{"old_string":"**Status:** `ready-for-agent`","new_string":"**Status:** `completed`\n\n"+vlog}]}
else:
  ti={"file_path":f,"content":"# 09\n\n**Status:** `completed`\n\n"+vlog}
print(json.dumps({"hook_event_name":"PreToolUse","session_id":s,"cwd":cwd,"tool_name":tool,"tool_input":ti}))
EOF
}
TICKET_YAGNI_FAIL_OPEN=0 hook gate "$(prog_custom MultiEdit)"
check "G6j unreadable ticket + MultiEdit fragments carrying destinations, FAIL_OPEN=0 -> deny" 'echo "$OUT" | grep -q deny && echo "$OUT" | grep -q "fail-closed"'
TICKET_YAGNI_FAIL_OPEN=0 hook gate "$(prog_custom Write)"
check "G6k unreadable ticket + Write full content with destinations, FAIL_OPEN=0 -> allow" '[ $RC -eq 0 ] && [ -z "$OUT" ]'
T15="$REPO/.scratch/feat/issues/15-cross-view.md"; printf '# 15\n\n**Status:** `ready-for-agent`\n' > "$T15"
mkdir -p "$TICKET_YAGNI_ROOT/$SESSION/${RUN}__15/manual"
printf '%s' '{"verdicts":[{"item":"reject_cross_view","verdict":"kill","basis":"a","ticket_quote":"兩種 JSON 視圖都命中時拒絕自動修補","reason":"簡化版只需同視圖"},{"item":"helper_cache","verdict":"demote","basis":"c","ticket_quote":"none","reason":"快取沒有驗收要求"}],"counts":{"keep":0,"demote":1,"kill":1}}' > "$TICKET_YAGNI_ROOT/$SESSION/${RUN}__15/manual/verdict.json"
gate15(){ python3 - "$T15" "$1" "$SESSION" "$REPO" <<'EOF'
import json,sys
f,new,s,cwd=sys.argv[1:]
print(json.dumps({"hook_event_name":"PreToolUse","session_id":s,"cwd":cwd,"tool_name":"Edit","tool_input":{"file_path":f,"old_string":"**Status:** `ready-for-agent`","new_string":new}}))
EOF
}
hook gate "$(gate15 "$(vlog_edit '- kill `reject_cross_view` → 不涉原義務：看起來多餘
- demote `helper_cache` → 不涉原義務：快取是 worker 自加')")"
check "G19 known-bad: basis a item cannot be closed as 不涉原義務" 'echo "$OUT" | grep -q deny && echo "$OUT" | grep -q "reject_cross_view" && echo "$OUT" | grep -q "basis a"'
hook gate "$(gate15 "$(vlog_edit '- kill `reject_cross_view` → 承接票：.scratch/feat/issues/16-cross-view.md
- demote `helper_cache` → 不涉原義務：快取是 worker 自加')")"
check "G20 known-good: basis a item with a follow-up ticket -> allow" '[ $RC -eq 0 ] && [ -z "$OUT" ]'
hook gate "$(gate15 "$(vlog_edit '- kill `reject_cross_view` → 不涉原義務：本票沒要求；demote `helper_cache` → 承接票：16')")"
check "G21 known-bad: basis a item cannot borrow a later item's destination on the same line" 'echo "$OUT" | grep -q deny && echo "$OUT" | grep -q "kill reject_cross_view" && ! echo "$OUT" | grep -q "demote helper_cache"'
hook gate "$(gate15 "$(vlog_edit '- kill `reject_cross_view` → 不涉原義務：參考既有承接票：16；demote `helper_cache` → 不涉原義務：x')")"
check "G21b known-bad: category word inside the explanation does not count (既有承接票)" 'echo "$OUT" | grep -q deny && echo "$OUT" | grep -q "kill reject_cross_view"'
hook gate "$(gate_input Edit "$T09" "$(vlog_edit '- kill `Foo` → 替代斷言：test_foo，只驗 Foo，bar 的原驗收待補')" $SESSION)"
check "G21c known-bad: item named only in a later explanation has no destination" 'echo "$OUT" | grep -q deny && echo "$OUT" | grep -q "demote bar" && ! echo "$OUT" | grep -q "kill Foo"'
hook gate "$(gate15 "$(vlog_edit '- kill `reject_cross_view` → 尚未豁免：等核准；demote `helper_cache` → 不涉原義務：x')")"
check "G22 known-bad: 尚未豁免 is not a 豁免 destination" 'echo "$OUT" | grep -q deny && echo "$OUT" | grep -q "kill reject_cross_view"'
hook gate "$(gate_input Edit "$T09" "$(vlog_edit '- kill `Foo`、demote `bar` → 承接票　：　16')" $SESSION)"
check "G23 known-good: full-width spaces around the colon with content -> allow" '[ $RC -eq 0 ] && [ -z "$OUT" ]'
hook gate "$(gate_input Edit "$T09" "$(vlog_edit '- kill `Foo`、demote `bar` → 承接票：　')" $SESSION)"
check "G23b boundary: only full-width space after the colon -> deny" 'echo "$OUT" | grep -q deny'
hook gate "$(gate_input Edit "$T09" "$(printf '%s\n\n## **Verification Log**\n\n%s' "$DONE_LINE" '- kill `Foo`、demote `bar` → **承接票**：16')" $SESSION)"
check "G24 known-good: bold heading and bold category -> allow" '[ $RC -eq 0 ] && [ -z "$OUT" ]'
hook gate "$(gate_input Edit "$T09" "$(vlog_edit '- kill `Foo`、demote `bar` → **承接票：**')" $SESSION)"
check "G24b boundary: bold markers alone are not destination content -> deny" 'echo "$OUT" | grep -q deny'
FENCE_BAD=$(printf '%s\n\n## Format example\n\n```markdown\n## Verification Log\n- kill `Foo`、demote `bar` → 承接票：16\n```\n\n## Verification Log\n\n- unfinished' "$DONE_LINE")
hook gate "$(gate_input Edit "$T09" "$FENCE_BAD" $SESSION)"
check "G26 known-bad: a fenced template above the real log does not count" 'echo "$OUT" | grep -q deny'
FENCE_GOOD=$(printf '%s\n\n## Format example\n\n```markdown\n## Verification Log\n- example\n```\n\n## Verification Log\n\n- kill `Foo`、demote `bar` → 承接票：16' "$DONE_LINE")
hook gate "$(gate_input Edit "$T09" "$FENCE_GOOD" $SESSION)"
check "G26b known-good: fenced heading earlier does not hide the real log" '[ $RC -eq 0 ] && [ -z "$OUT" ]'
hook gate "$(gate_input Edit "$T09" "$(vlog_edit '<!-- - kill `Foo`、demote `bar` → 承接票：16 -->
- todo')" $SESSION)"
check "G26c known-bad: destination inside an HTML comment does not count" 'echo "$OUT" | grep -q deny'
value_only(){ python3 - "$1" "$2" "$3" "$SESSION" "$REPO" <<'EOF'
import json,sys
tool,f,old,s,cwd=sys.argv[1:]
new=old.replace('ready-for-agent','completed')
ti={"file_path":f}
if tool=='Edit': ti.update({"old_string":old,"new_string":new})
else: ti.update({"edits":[{"old_string":old,"new_string":new}]})
print(json.dumps({"hook_event_name":"PreToolUse","session_id":s,"cwd":cwd,"tool_name":tool,"tool_input":ti}))
EOF
}
hook gate "$(value_only Edit "$T09" 'ready-for-agent')"
check "G27 known-bad: Edit replacing only the Status value is still gated (pre-existing bypass)" 'echo "$OUT" | grep -q deny && echo "$OUT" | grep -q "kill Foo"'
hook gate "$(value_only MultiEdit "$T09" 'ready-for-agent')"
check "G27b known-bad: MultiEdit replacing only the Status value is still gated" 'echo "$OUT" | grep -q deny'
T18="$REPO/.scratch/feat/issues/18-done.md"; printf '# 18\n\n**Status:** `completed`\n\n- [ ] follow-up\n' > "$T18"
mkdir -p "$TICKET_YAGNI_ROOT/$SESSION/${RUN}__18/manual"
printf '%s' '{"verdicts":[{"item":"Zed","verdict":"kill","basis":"c","ticket_quote":"none","reason":"x"}],"counts":{"keep":0,"demote":0,"kill":1}}' > "$TICKET_YAGNI_ROOT/$SESSION/${RUN}__18/manual/verdict.json"
hook gate "$(python3 - "$T18" "$SESSION" "$REPO" <<'EOF'
import json,sys
f,s,cwd=sys.argv[1:]
print(json.dumps({"hook_event_name":"PreToolUse","session_id":s,"cwd":cwd,"tool_name":"Edit","tool_input":{"file_path":f,"old_string":"- [ ] follow-up","new_string":"- [x] follow-up"}}))
EOF
)"
check "G27c boundary: editing a checkbox on an already-completed ticket stays silent" '[ $RC -eq 0 ] && [ -z "$OUT" ]'
T16="$REPO/.scratch/feat/issues/16-config.md"; printf '# 16\n\n**Status:** `ready-for-agent`\n' > "$T16"
mkdir -p "$TICKET_YAGNI_ROOT/$SESSION/${RUN}__16/manual"
printf '%s' '{"verdicts":[{"item":"FILE:src/config.json","verdict":"kill","basis":"c","ticket_quote":"none","reason":"x"},{"item":"two\nwords","verdict":"demote","basis":"c","ticket_quote":"none","reason":"y"}],"counts":{"keep":0,"demote":1,"kill":1}}' > "$TICKET_YAGNI_ROOT/$SESSION/${RUN}__16/manual/verdict.json"
gate16(){ python3 - "$T16" "$1" "$SESSION" "$REPO" <<'EOF'
import json,sys
f,new,s,cwd=sys.argv[1:]
print(json.dumps({"hook_event_name":"PreToolUse","session_id":s,"cwd":cwd,"tool_name":"Edit","tool_input":{"file_path":f,"old_string":"**Status:** `ready-for-agent`","new_string":new}}))
EOF
}
hook gate "$(gate16 "$(vlog_edit '- kill `FILE:src/config.json.bak` → 保留：備份供比對
- demote `two words` → 承接票：16')")"
check "G25 known-bad: a longer path with the same prefix does not count for FILE item" 'echo "$OUT" | grep -q deny && echo "$OUT" | grep -qF "kill FILE:src/config.json（" && ! echo "$OUT" | grep -q "demote two"'
hook gate "$(gate16 "$(vlog_edit '- kill `FILE:src/config.json` → 不涉原義務：設定檔沒被票要求.
- demote `two words` → 承接票：16')")"
check "G25b known-good: exact FILE path and a multi-line item written on one line -> allow" '[ $RC -eq 0 ] && [ -z "$OUT" ]'
hook gate "$(gate_input Edit "$T03" "$DONE_LINE" $SESSION)"
check "G7 latest worker has error.json -> fail-open allow + audit" "[ \$RC -eq 0 ] && [ -z \"\$OUT\" ] && grep -q gate-allow-fail-open-error '$AUD'"
hook register "$(reg_input 'Ticket 03 pending worker' "$REPO" 'Async agent launched successfully. agentId: pend010000 (internal)' $SESSION)"
PD="$TICKET_YAGNI_ROOT/$SESSION/${RUN}__03/pend010000"; mkdir -p "$PD"
python3 -c "import json,time;open('$PD/pending.json','w').write(json.dumps({'started':time.time()}))"
hook gate "$(gate_input Edit "$T03" "$DONE_LINE" $SESSION)"
check "G8 fresh pending -> deny" "echo \"\$OUT\" | grep -q deny && echo \"\$OUT\" | grep -q '還在跑'"
python3 -c "import json,time;open('$PD/pending.json','w').write(json.dumps({'started':time.time()-800}))"
hook gate "$(gate_input Edit "$T03" "$DONE_LINE" $SESSION)"
check "G9 stale pending -> fail-open allow + audit" "[ -z \"\$OUT\" ] && grep -q gate-allow-fail-open-stale-pending '$AUD'"
TICKET_YAGNI_FAIL_OPEN=0 hook gate "$(gate_input Edit "$T03" "$DONE_LINE" $SESSION)"
check "G14 fail-closed policy: stale pending -> deny" 'echo "$OUT" | grep -q deny'
hook gate "$(gate_input Edit "$T12" "$DONE_LINE" $SESSION)"
check "G10 unregistered ticket -> deny with remedy" "echo \"\$OUT\" | grep -q deny && echo \"\$OUT\" | grep -q '沒有登記' && echo \"\$OUT\" | grep -q -- '--manual'"
# 2026-10-14：Inline（沒有 worker）時補救指令要直接可跑——票檔與 worktree 填好、不要求不存在的 worker worktree
REPO_TOP=$(git -C "$REPO" rev-parse --show-toplevel)
check "G10b unregistered remedy is runnable for Inline: --run + ticket-file + toplevel worktree filled, no worker placeholder" "echo \"\$OUT\" | grep -qF -- '--run $RUN' && echo \"\$OUT\" | grep -qF -- '--ticket-file $T12' && echo \"\$OUT\" | grep -qF -- '--worktree $REPO_TOP ' && ! echo \"\$OUT\" | grep -qF '<worker worktree>' && echo \"\$OUT\" | grep -q '開工前'"
hook gate "$(gate_input Edit "$T12" '**Status:** implementation complete — thin runner verified' $SESSION)"
check "G11 boundary: R1-style 'implementation complete' counts as completion" 'echo "$OUT" | grep -q deny'
hook gate "$(gate_input Write "$T12" "# 12\n\n$DONE_LINE\n" $SESSION)"
check "G12 Write tool content also gated" 'echo "$OUT" | grep -q deny'
hook register "$(reg_input 'nodeliver' "$REPO" 'Async agent launched successfully. agentId: nodl010000 (internal)' $SESSION)"
hook gate "$(gate_input Edit "$T12" "$DONE_LINE" $SESSION)"
check "G13 registered but no delivery -> deny" 'echo "$OUT" | grep -q "沒有交件審查紀錄"'
mkdir -p "$TICKET_YAGNI_ROOT/$SESSION/${RUN}__12/manual"; printf '{"verdicts":[],"counts":{"keep":0,"demote":0,"kill":0}}' > "$TICKET_YAGNI_ROOT/$SESSION/${RUN}__12/manual/verdict.json"
hook gate "$(gate_input Edit "$T12" "$DONE_LINE" $SESSION)"
check "G15 manual runner verdict unlocks close" '[ -z "$OUT" ]'
hook register "$(reg_input 'Ticket 03 failed worker' "$REPO" 'Async agent launched successfully. agentId: fail010000 (internal)' $SESSION)"
hook deliver "$(notif fail010000 failed $SESSION)"
check "D9 failed task status -> not reviewed" "[ \$RC -eq 0 ] && grep -q deliver-not-completed '$AUD' && [ ! -e '$TICKET_YAGNI_ROOT/$SESSION/${RUN}__03/fail010000/verdict.json' ]"

echo "== cross-project same ticket number (2026-12-24: 前一專案的 kill 擋下新專案的票) =="
XS="sess-cross-0001"; XA="$T/proj-a"; XB="$T/proj-b"
XTA="$XA/.scratch/alpha/issues/09-wire.md"; XTB="$XB/.scratch/beta/issues/09-wire.md"
xrun(){ # run_id：寫成最新的 decision
  mkdir -p "$MATT_TDD_ROOT/$XS/$1"
  printf '{"status":"started","run_id":"%s","tickets":[{"id":"09","decision":"required"}]}' "$1" > "$MATT_TDD_ROOT/$XS/$1/decision.json"
  python3 -c 'import os,sys,time;t=time.time()+float(sys.argv[2]);os.utime(sys.argv[1],(t,t))' "$MATT_TDD_ROOT/$XS/$1/decision.json" "$2"
}
xreg(){ # run agent ticket_file verdict
  mkdir -p "$TICKET_YAGNI_ROOT/$XS/${1}__09/$2"
  python3 - "$TICKET_YAGNI_ROOT/$XS/workers.jsonl" "$@" <<'EOF'
import json,sys,time
reg,run,agent,tf,verdict=sys.argv[1:]
e={'ts':time.time(),'agent_id':agent,'ticket':'09','run_id':run,'worktree':'/w','base_sha':'x'}
if tf: e['ticket_file']=tf
open(reg,'a').write(json.dumps(e)+'\n')
vs=[{'item':'OldThing','verdict':verdict,'basis':'c','reason':'r'}]
open(f"{reg.rsplit('/',1)[0]}/{run}__09/{agent}/verdict.json",'w').write(json.dumps({'verdicts':vs}))
EOF
}
for f in "$XTA" "$XTB"; do mkdir -p "$(dirname "$f")"; printf '# 09\n\n**Status:** `ready-for-agent`\n' > "$f"; done
xrun run-a 0; xreg run-a workera0001 "$XTA" kill
xrun run-b 10
hook gate "$(gate_input Edit "$XTB" "$DONE_LINE" $XS)"
check "X1 other project's kill does not list its items on this ticket; unreviewed ticket denied as unregistered" 'echo "$OUT" | grep -q "沒有登記" && ! echo "$OUT" | grep -q OldThing'
xreg run-a workera0002 "$XTA" keep
hook gate "$(gate_input Edit "$XTB" "$DONE_LINE" $XS)"
check "X2 other project's clean review does not let an unreviewed ticket close" 'echo "$OUT" | grep -q "沒有登記"'
xreg run-b workerb0001 "$T/worktrees/b/.scratch/beta/issues/09-wire.md" keep
hook gate "$(gate_input Edit "$XTB" "$DONE_LINE" $XS)"
check "X3 known-good: this ticket's review registered from a worker worktree path -> allow" '[ $RC -eq 0 ] && [ -z "$OUT" ]'
xreg run-b workerb0002 "$XTB" kill
hook gate "$(gate_input Edit "$XTA" "$DONE_LINE" $XS)"
check "X4 back to the first project after a newer run: its own clean review counts, the newer project's kill does not" '[ $RC -eq 0 ] && [ -z "$OUT" ]'
xrun run-c 20; xreg run-c workerc0001 "" kill
hook gate "$(gate_input Edit "$XA/.scratch/gamma/issues/09-new.md" "$DONE_LINE" $XS)"
check "X5 entry without ticket_file falls back to the current run" 'echo "$OUT" | grep -q OldThing'
xrun run-d 30
hook gate "$(gate_input Edit "$XA/.scratch/gamma/issues/09-new.md" "$DONE_LINE" $XS)"
check "X6 entry without ticket_file from an older run is ignored" 'echo "$OUT" | grep -q "沒有登記" && ! echo "$OUT" | grep -q OldThing'

# 兩個 repo 用同樣的功能資料夾與票檔名，只有 repo 身分分得開
YA="$T/repo-a"; YB="$T/repo-b"; TAIL=".scratch/init/issues/09-wire.md"
for d in "$YA" "$YB"; do mkdir -p "$d/.scratch/init/issues"; printf '# 09\n\n**Status:** `ready-for-agent`\n' > "$d/$TAIL"
  git -C "$d" init -q; git -C "$d" -c user.email=t@t -c user.name=t add -A; git -C "$d" -c user.email=t@t -c user.name=t commit -qm base; done
xrun run-ya 40; xreg run-ya workerya001 "$YA/$TAIL" keep; xrun run-yb 50
hook gate "$(gate_input Edit "$YB/$TAIL" "$DONE_LINE" $XS)"
check "X7 same feature folder and file name in another repo does not count" 'echo "$OUT" | grep -q "沒有登記"'
git -C "$YB" worktree add -q --detach "$T/yb-wt"
xreg run-old workeryb001 "$T/yb-wt/$TAIL" keep
hook gate "$(gate_input Edit "$YB/$TAIL" "$DONE_LINE" $XS)"
check "X8 known-good: earlier run, same ticket file, registered from a linked worktree -> allow" '[ $RC -eq 0 ] && [ -z "$OUT" ]'
xreg run-yb workeryb002 "$YB/.scratch/init/issues/09-old-name.md" kill
hook gate "$(gate_input Edit "$YB/$TAIL" "$DONE_LINE" $XS)"
check "X9 ticket renamed within this run: this run's kill wins over an older keep" 'echo "$OUT" | grep -q OldThing'
xreg run-yb workeryb003 "$YB/.scratch/init/issues/09-old-name.md" keep
hook gate "$(gate_input Edit "$YB/$TAIL" "$DONE_LINE" $XS)"
check "X10 ticket renamed within this run and reviewed clean -> allow" '[ $RC -eq 0 ] && [ -z "$OUT" ]'
XS=sess-cross-0002; xrun run-yc 0; mkdir -p "$TICKET_YAGNI_ROOT/$XS/run-yc__09/manual"
printf '{"verdicts":[],"ticket_file":"%s"}' "$YA/$TAIL" > "$TICKET_YAGNI_ROOT/$XS/run-yc__09/manual/verdict.json"
hook gate "$(gate_input Edit "$YB/$TAIL" "$DONE_LINE" $XS)"
check "X11 manual review of another repo's ticket does not unlock this one" 'echo "$OUT" | grep -q "沒有登記"'
hook gate "$(gate_input Edit "$YA/$TAIL" "$DONE_LINE" $XS)"
check "X12 known-good: manual review unlocks the ticket it reviewed" '[ $RC -eq 0 ] && [ -z "$OUT" ]'
# 真的走一次登記：票放在上層 repo、程式碼在子 repo
SUB="$YA/sub"; mkdir -p "$SUB"; printf 'x\n' > "$SUB/f"; git -C "$SUB" init -q; git -C "$SUB" -c user.email=t@t -c user.name=t add -A; git -C "$SUB" -c user.email=t@t -c user.name=t commit -qm base
hook register "$(reg_input 'Ticket 09 sub' "worktree: $SUB 票檔：$YA/$TAIL" 'Async agent launched successfully. agentId: suba090001 (internal)' $XS)"
mkdir -p "$TICKET_YAGNI_ROOT/$XS/run-yc__09/suba090001"; printf '{"verdicts":[{"item":"SubThing","verdict":"kill","basis":"c","reason":"r"}]}' > "$TICKET_YAGNI_ROOT/$XS/run-yc__09/suba090001/verdict.json"
hook gate "$(gate_input Edit "$YA/$TAIL" "$DONE_LINE" $XS)"
check "X13 ticket in a parent repo with code in a nested repo still matches its registration" 'echo "$OUT" | grep -q SubThing'
XS=sess-cross-0003; xrun run-e 0
xreg run-gone workergone01 "$T/removed-wt/$TAIL" keep
hook gate "$(gate_input Edit "$YB/$TAIL" "$DONE_LINE" $XS)"
check "X14 older run whose ticket location can no longer be identified does not count" 'echo "$OUT" | grep -q "沒有登記"'
for d in pkg-a pkg-b; do mkdir -p "$YB/$d/.scratch/init/issues"; cp "$YB/$TAIL" "$YB/$d/$TAIL"; done
xreg run-e workerpkga01 "$YB/pkg-a/$TAIL" keep
hook gate "$(gate_input Edit "$YB/pkg-b/$TAIL" "$DONE_LINE" $XS)"
check "X15 same feature and file name in a sibling package of one repo does not count" 'echo "$OUT" | grep -q "沒有登記"'
xreg run-e workerown001 "$YB/$TAIL" kill
OS="$YA/openspec/changes/init"; mkdir -p "$OS"; printf -- '- [ ] 09 x\n' > "$OS/tasks.md"
xrun run-os 10; mkdir -p "$TICKET_YAGNI_ROOT/$XS/run-os__09/workeros0001"
printf '{"error":"openspec tasks.md tickets are not reviewable yet"}' > "$TICKET_YAGNI_ROOT/$XS/run-os__09/workeros0001/error.json"
printf '{"ts":9999999999,"agent_id":"workeros0001","ticket":"09","run_id":"run-os","ticket_file":"%s"}\n' "$OS/tasks.md" >> "$TICKET_YAGNI_ROOT/$XS/workers.jsonl"
hook gate "$(gate_input Edit "$YB/$TAIL" "$DONE_LINE" $XS)"
check "X16 a later OpenSpec task's review error does not mask this ticket's kill" 'echo "$OUT" | grep -q OldThing'
printf '{"status":"started","run_id":"run-os","tickets_source":"%s","tickets":[{"id":"09","decision":"required"}]}' "$OS/tasks.md" > "$MATT_TDD_ROOT/$XS/run-os/decision.json"
printf '{"ts":9999999999,"agent_id":"workeros0001","ticket":"09","run_id":"run-os"}\n' >> "$TICKET_YAGNI_ROOT/$XS/workers.jsonl"
hook gate "$(gate_input Edit "$YB/$TAIL" "$DONE_LINE" $XS)"
check "X17 same without a ticket_file: the run's ticket source tells them apart" 'echo "$OUT" | grep -q OldThing'
XS=sess-cross-0005; xrun run-p 0; BW="$T/broken-wt"; mkdir -p "$BW/.scratch/init/issues"; cp "$YB/$TAIL" "$BW/$TAIL"
printf 'gitdir: %s/.git/worktrees/pruned\n' "$YB" > "$BW/.git"
xreg run-p workerprun1 "$BW/$TAIL" keep
hook gate "$(gate_input Edit "$YB/$TAIL" "$DONE_LINE" $XS)"
check "X19 known-good: this run's registration from a worktree whose git data was pruned still counts" '[ $RC -eq 0 ] && [ -z "$OUT" ]'
XS=sess-cross-0004; xrun run-m 0; MD="$TICKET_YAGNI_ROOT/$XS/run-m__09/manual"; mkdir -p "$MD"
printf '{"verdicts":[{"item":"OldThing","verdict":"kill","basis":"c","reason":"r"}],"ticket_file":"%s"}' "$YA/$TAIL" > "$MD/verdict.json"
printf '{"skip":"empty-diff","ticket_file":"%s"}' "$YB/$TAIL" > "$MD/skip.json"
hook gate "$(gate_input Edit "$YB/$TAIL" "$DONE_LINE" $XS)"
check "X18 manual folder with another ticket's verdict still honours this ticket's own result" '[ $RC -eq 0 ] && [ -z "$OUT" ]'

XS=sess-cross-0006; MD="$TICKET_YAGNI_ROOT/$XS/run-n__09/manual"; mkdir -p "$MD" "$MATT_TDD_ROOT/$XS/run-n"
printf '{"status":"started","run_id":"run-n","tickets_source":"%s","tickets":[{"id":"09","decision":"required"}]}' "$YB/.scratch/init/issues" > "$MATT_TDD_ROOT/$XS/run-n/decision.json"
printf '{"verdicts":[],"ticket_file":"%s"}' "$T/removed-wt/$TAIL" > "$MD/verdict.json"
hook gate "$(gate_input Edit "$YA/$TAIL" "$DONE_LINE" $XS)"
check "X20 manual review from a removed worktree is checked against the run's ticket source" 'echo "$OUT" | grep -q "沒有登記"'
hook gate "$(gate_input Edit "$YB/$TAIL" "$DONE_LINE" $XS)"
check "X21 known-good: same result counts for the ticket the run covers" '[ $RC -eq 0 ] && [ -z "$OUT" ]'
XS=sess-cross-0007; xrun run-q 0; MD="$TICKET_YAGNI_ROOT/$XS/run-q__09/manual"; mkdir -p "$MD"
printf '{"skip":"empty-diff","ticket_file":"%s"}' "$YA/$TAIL" > "$MD/skip.json"
python3 -c 'import os,sys,time;t=time.time()-60;os.utime(sys.argv[1],(t,t))' "$MD/skip.json"
xreg run-q workerlate01 "$YA/$TAIL" kill; sleep 1
printf '{"verdicts":[],"ticket_file":"%s"}' "$YB/$TAIL" > "$MD/verdict.json"
hook gate "$(gate_input Edit "$YA/$TAIL" "$DONE_LINE" $XS)"
check "X22 another ticket's later manual result does not revive this ticket's stale skip over a newer kill" 'echo "$OUT" | grep -q OldThing'

echo "== empty-diff skip path (2026-09-13 review: 空 diff 佔 runner 失敗 29%) =="
hook register "$(reg_input 'Ticket 03 skip worker' "$REPO" 'Async agent launched successfully. agentId: skip010000 (internal)' $SESSION)"
STUB_MODE=skip hook deliver "$(notif skip010000 completed $SESSION)"
check "D10 empty diff delivery -> exit 0, skip audit, no wake, no error.json" "[ \$RC -eq 0 ] && [ -z \"\$ERR\" ] && grep -q review-skip-empty-diff '$AUD' && [ -f '$TICKET_YAGNI_ROOT/$SESSION/${RUN}__03/skip010000/skip.json' ] && [ ! -e '$TICKET_YAGNI_ROOT/$SESSION/${RUN}__03/skip010000/error.json' ]"
SKIPD="$TICKET_YAGNI_ROOT/$SESSION/${RUN}__14/manual"; mkdir -p "$SKIPD"; printf '{"skip":"empty-diff"}' > "$SKIPD/skip.json"
hook register "$(reg_input 'Ticket 14 skiponly' "$REPO" 'Async agent launched successfully. agentId: skiponly00 (internal)' $SESSION)"
mkdir -p "$TICKET_YAGNI_ROOT/$SESSION/${RUN}__14/skiponly00"; printf '{"skip":"empty-diff"}' > "$TICKET_YAGNI_ROOT/$SESSION/${RUN}__14/skiponly00/skip.json"
hook gate "$(gate_input Edit "$T14" "$DONE_LINE" $SESSION)"
check "G16 skip.json -> allow + gate-allow-empty-diff audit" "[ \$RC -eq 0 ] && [ -z \"\$OUT\" ] && grep -q gate-allow-empty-diff '$AUD'"
TICKET_YAGNI_FAIL_OPEN=0 hook gate "$(gate_input Edit "$T14" "$DONE_LINE" $SESSION)"
check "G17 skip allow is policy-independent: fail-closed still allows empty diff" "[ \$RC -eq 0 ] && [ -z \"\$OUT\" ]"
printf '{"error":"relay http 500 stub"}' > "$TICKET_YAGNI_ROOT/$SESSION/${RUN}__14/skiponly00/error.json"
TICKET_YAGNI_FAIL_OPEN=0 hook gate "$(gate_input Edit "$T14" "$DONE_LINE" $SESSION)"
check "G18 boundary: error.json + skip.json both present -> error wins (fail-closed deny)" 'echo "$OUT" | grep -q deny && echo "$OUT" | grep -q "fail-closed"'
rm -f "$TICKET_YAGNI_ROOT/$SESSION/${RUN}__14/skiponly00/error.json"

echo "== lifecycle: recovery sentinel =="
touch "$TICKET_YAGNI_OFF"
hook gate "$(gate_input Edit "$T12" "$DONE_LINE" $SESSION)"; G=$RC; GO=$OUT
STUB_MODE=kill hook deliver "$(notif abc123def0 completed $SESSION)"; D=$RC; DE=$ERR
hook register "$(reg_input 'Ticket 09 x' "$REPO" "$ASYNC_RESP" $SESSION)"; R=$RC
check "S1 sentinel silences all three" '[ $G -eq 0 ] && [ -z "$GO" ] && [ $D -eq 0 ] && [ -z "$DE" ] && [ $R -eq 0 ]'
rm -f "$TICKET_YAGNI_OFF"

echo "== state pathology =="
mv "$AUD" "$AUD.bak"; mkfifo "$AUD"
( printf '%s' "$(gate_input Edit "$T12" "$DONE_LINE" $SESSION)" | python3 "$HOOK" gate >/dev/null 2>&1; echo $? > "$T/p1.rc" ) &
P1PID=$!; for i in 1 2 3 4 5 6 7 8 9 10; do kill -0 $P1PID 2>/dev/null || break; sleep 0.5; done
if kill -0 $P1PID 2>/dev/null; then kill $P1PID 2>/dev/null; RC=124; else RC=$(cat "$T/p1.rc"); fi
check "P1 audit as FIFO: no hang, no crash" '[ $RC -eq 0 ]'
rm -f "$AUD"; mv "$AUD.bak" "$AUD"
mv "$REG" "$REG.bak"; ln -s "$AUD" "$REG"
hook register "$(reg_input 'Ticket 09 symlink' "$REPO" "$ASYNC_RESP" $SESSION)"
check "P2 registry as symlink: write refused, audit untouched by registry line" "[ \$RC -eq 0 ] && grep -q register-write-refused '$AUD' && ! grep -q '\"description\": \"Ticket 09 symlink' '$AUD'"
rm -f "$REG"; mv "$REG.bak" "$REG"

echo "== bypass untouched =="
check "B1 gate/deliver never wrote to repo or ticket files" 'cmp -s "$REPO/README.md" "$SNAP_BEFORE/README.md" && cmp -s "$REPO/mod.py" "$SNAP_BEFORE/mod.py" && cmp -s "$REPO/.scratch/feat/issues/09-wire.md" "$SNAP_BEFORE/.scratch/feat/issues/09-wire.md"'

echo "== runner =="
RO="$T/runner-out"; mkdir -p "$RO"
python3 "$REAL_RUNNER" --session $SESSION --run $RUN --ticket 09 --agent t --worktree "$REPO" --base "$BASE" --cwd "$REPO" --out "$RO" --dry-run --ticket-file "$REPO/.scratch/feat/issues/09-wire.md" > "$T/rn1.out" 2>&1; RC=$?
check "RN1 dry-run builds packet with ticket, spec-min, items, diff" "[ \$RC -eq 0 ] && grep -q '## 票原文' '$RO/packet.md' && grep -q '一頁最簡版' '$RO/packet.md' && grep -q -- '- FILE:mod.py' '$RO/packet.md' && grep -q -- '- Foo' '$RO/packet.md' && grep -q -- '- bar' '$RO/packet.md' && grep -q -- '- FILE:README.md' '$RO/packet.md' && grep -q '^+world' '$RO/packet.md'"
cat > "$T/fake.json" <<'EOF'
{"model":"gpt-5.6-sol","choices":[{"message":{"content":"{\"verdicts\":[{\"item\":\"FILE:README.md\",\"verdict\":\"keep\",\"basis\":\"a\",\"ticket_quote\":\"Wire\",\"reason\":\"ok\"},{\"item\":\"FILE:mod.py\",\"verdict\":\"keep\",\"basis\":\"a\",\"ticket_quote\":\"Wire\",\"reason\":\"ok\"},{\"item\":\"Foo\",\"verdict\":\"kill\",\"basis\":\"c\",\"ticket_quote\":\"none\",\"reason\":\"unused\"}],\"missing_information\":[],\"summary\":\"s\"}"},"finish_reason":"stop"}],"usage":{"completion_tokens":10}}
EOF
RO2="$T/runner-out2"; mkdir -p "$RO2"
TICKET_YAGNI_FAKE_RESPONSE="$T/fake.json" python3 "$REAL_RUNNER" --session $SESSION --run $RUN --ticket 09 --agent t --worktree "$REPO" --base "$BASE" --cwd "$REPO" --out "$RO2" --ticket-file "$REPO/.scratch/feat/issues/09-wire.md" > "$T/rn2.out" 2>&1; RC=$?
check "RN2 fake relay response -> verdict.json with counts and coverage" "[ \$RC -eq 0 ] && grep -q '\"kill\": 1' '$RO2/verdict.json' && grep -q '\"missing\"' '$RO2/verdict.json' && grep -q '\"bar\"' '$RO2/verdict.json'"
check "RN2b verdict.json carries no packet digest field (packet is saved as packet.md)" "[ -f '$RO2/packet.md' ] && ! grep -q 'sha256' '$RO2/verdict.json'"
printf '{"model":"x","choices":[{"message":{"content":"sorry, cannot"}}]}' > "$T/fake-bad.json"; RO3="$T/runner-out3"; mkdir -p "$RO3"
TICKET_YAGNI_FAKE_RESPONSE="$T/fake-bad.json" python3 "$REAL_RUNNER" --session $SESSION --run $RUN --ticket 09 --agent t --worktree "$REPO" --base "$BASE" --cwd "$REPO" --out "$RO3" --ticket-file "$REPO/.scratch/feat/issues/09-wire.md" > "$T/rn3.out" 2>&1; RC=$?
check "RN3 non-JSON model reply -> error.json, exit 1" "[ \$RC -eq 1 ] && [ -f '$RO3/error.json' ] && grep -q 'no JSON object' '$RO3/error.json'"
RO4="$T/runner-out4"; mkdir -p "$RO4"
python3 "$REAL_RUNNER" --session $SESSION --run $RUN --ticket 77 --agent t --worktree "$REPO" --base "$BASE" --cwd "$REPO" --out "$RO4" --dry-run --manual > "$T/rn4.out" 2>&1; RC=$?
check "RN4 manual review, missing ticket file -> error.json, exit 1" "[ \$RC -eq 1 ] && grep -q 'not found' '$RO4/error.json'"
mkdir -p "$REPO/.scratch/other/issues"; printf '# 09 dup\n' > "$REPO/.scratch/other/issues/09-dup.md"
RO6="$T/runner-out6"; mkdir -p "$RO6"
python3 "$REAL_RUNNER" --session $SESSION --run $RUN --ticket 09 --agent t --worktree "$REPO" --base "$BASE" --cwd "$REPO" --out "$RO6" --dry-run --manual > "$T/rn6.out" 2>&1; RC=$?
check "RN6 manual review, ticket number in two feature dirs -> error listing both, exit 1 (2026-09-10 票 12 被解成別 feature 的 12)" "[ \$RC -eq 1 ] && grep -q 'matches 2 files' '$RO6/error.json' && grep -q 'ticket-file' '$RO6/error.json' && grep -q '09-dup.md' '$RO6/error.json'"
RO7="$T/runner-out7"; mkdir -p "$RO7"
python3 "$REAL_RUNNER" --session $SESSION --run $RUN --ticket 09 --agent t --worktree "$REPO" --base "$BASE" --cwd "$REPO" --out "$RO7" --dry-run --ticket-file "$REPO/.scratch/feat/issues/09-wire.md" > "$T/rn7.out" 2>&1; RC=$?
check "RN7 same layout with --ticket-file -> resolves, exit 0" "[ \$RC -eq 0 ] && grep -q '## 票原文' '$RO7/packet.md'"
rm -rf "$REPO/.scratch/other"
CLEAN="$T/clean-repo"; mkdir -p "$CLEAN/.scratch/feat/issues"
git -C "$CLEAN" init -q; git -C "$CLEAN" config user.email t@t; git -C "$CLEAN" config user.name t
printf '# 09 wire\n\nWire config.\n' > "$CLEAN/.scratch/feat/issues/09-wire.md"; printf 'x\n' > "$CLEAN/keep.txt"
git -C "$CLEAN" add -A; git -C "$CLEAN" commit -qm base
CLEAN_BASE=$(git -C "$CLEAN" rev-parse HEAD)
RO8="$T/runner-out8"; mkdir -p "$RO8"
python3 "$REAL_RUNNER" --session $SESSION --run $RUN --ticket 09 --agent t --worktree "$CLEAN" --base "$CLEAN_BASE" --cwd "$CLEAN" --out "$RO8" --ticket-file "$CLEAN/.scratch/feat/issues/09-wire.md" > "$T/rn8.out" 2>&1; RC=$?
check "RN8 empty diff -> skip.json, exit 0, no error.json, no relay call (firing branch, not stub)" "[ \$RC -eq 0 ] && [ -f '$RO8/skip.json' ] && grep -q 'empty-diff' '$RO8/skip.json' && [ ! -e '$RO8/error.json' ] && [ ! -e '$RO8/packet.md' ]"
check "RN5 relay key never written into outputs" "! grep -rq 'Authorization' '$RO2' '$RO3' 2>/dev/null"
TRUNC_REPO="$T/trunc-repo"; mkdir -p "$TRUNC_REPO/.scratch/feat/issues"
git -C "$TRUNC_REPO" init -q; git -C "$TRUNC_REPO" config user.email t@t; git -C "$TRUNC_REPO" config user.name t
printf '# 09 wire\n\nWire config.\n' > "$TRUNC_REPO/.scratch/feat/issues/09-wire.md"
printf 'def untouched_existing():\n  return 1\n\ndef target_fn():\n  return 2\n' > "$TRUNC_REPO/a_first.py"
printf 'seed\n' > "$TRUNC_REPO/m_big.txt"
printf 'def cut_off_existing():\n  return 3\n' > "$TRUNC_REPO/z_last.py"
git -C "$TRUNC_REPO" add -A; git -C "$TRUNC_REPO" commit -qm base
TRUNC_BASE=$(git -C "$TRUNC_REPO" rev-parse HEAD)
printf 'def untouched_existing():\n  return 1\n\ndef target_fn():\n  return 22\n\ndef newly_added_fn():\n  return 99\n' > "$TRUNC_REPO/a_first.py"
python3 -c "from pathlib import Path; Path('$TRUNC_REPO/m_big.txt').write_text(('y' * 80 + '\n') * 4600)"
printf 'def cut_off_existing():\n  return 3\n\ndef cut_off_new_fn():\n  return 4\n' > "$TRUNC_REPO/z_last.py"
cat > "$T/fake-trunc.json" <<'EOF'
{"model":"gpt-6.1-sol","choices":[{"message":{"content":"{\"verdicts\":[{\"item\":\"FILE:a_first.py\",\"verdict\":\"keep\",\"basis\":\"a\",\"ticket_quote\":\"Wire\",\"reason\":\"ok\"},{\"item\":\"newly_added_fn\",\"verdict\":\"keep\",\"basis\":\"a\",\"ticket_quote\":\"Wire\",\"reason\":\"ok\"}],\"missing_information\":[],\"summary\":\"s\"}"},"finish_reason":"stop"}],"usage":{"completion_tokens":10}}
EOF
RO9="$T/runner-out9"; mkdir -p "$RO9"
TICKET_YAGNI_FAKE_RESPONSE="$T/fake-trunc.json" python3 "$REAL_RUNNER" --session $SESSION --run $RUN --ticket 09 --agent t --worktree "$TRUNC_REPO" --base "$TRUNC_BASE" --cwd "$TRUNC_REPO" --out "$RO9" --ticket-file "$TRUNC_REPO/.scratch/feat/issues/09-wire.md" > "$T/rn9.out" 2>&1; RC=$?
check "RN9 diff-aligned items: untouched existing symbols and truncated files excluded from prompt items, but truncated files stay in coverage.missing" "[ \$RC -eq 0 ] && grep -q -- '- FILE:a_first.py' '$RO9/packet.md' && grep -q -- '- newly_added_fn' '$RO9/packet.md' && ! grep -q -- '- untouched_existing' '$RO9/packet.md' && ! grep -q -- '- FILE:z_last.py' '$RO9/packet.md' && ! grep -q -- '- cut_off_new_fn' '$RO9/packet.md' && grep -q '\"FILE:z_last.py\"' '$RO9/verdict.json' && grep -q '\"FILE:m_big.txt\"' '$RO9/verdict.json'"
check "RN10 repo without minimal spec marks (b) not applicable and forbids missing_information" "grep -q '本功能未另立最簡版 spec；(b) 不適用，僅依 (a) 票原文與適用本票的本批開工與測試決策及 (c) 判定，不因此列 missing_information' '$RO9/packet.md'"
printf 'untracked review note\n' > "$CLEAN/.scratch/feat/2026-11-02-yagni-review.md"
RO11="$T/runner-out11"; mkdir -p "$RO11"
python3 "$REAL_RUNNER" --session $SESSION --run $RUN --ticket 09 --agent t --worktree "$CLEAN" --base "$CLEAN_BASE" --cwd "$CLEAN" --out "$RO11" --ticket-file "$CLEAN/.scratch/feat/issues/09-wire.md" > "$T/rn11.out" 2>&1; RC=$?
check "RN11 untracked .scratch/ review files are excluded from collect_diff (empty code diff still skips)" "[ \$RC -eq 0 ] && [ -f '$RO11/skip.json' ] && [ ! -e '$RO11/packet.md' ]"
cat > "$REPO/.scratch/feat/issues/01-first.md" <<'EOF'
# 01 — First ticket

正文示例：本批開工選擇（不应被掃入：DECOY_BODY_CHOICE）

## Verification Log

- 2026-11-01 本批開工選擇（舊批紀錄：STALE_PREV_CHOICE）
- 2026-11-02 本批開工選擇（範例選擇紀錄）：狀態與併發核驗＝簡單版（有限狀態巡檢），用於 07、09。
EOF
RO12="$T/runner-out12"; mkdir -p "$RO12"
python3 "$REAL_RUNNER" --session $SESSION --run $RUN --ticket 09 --agent t --worktree "$REPO" --base "$BASE" --cwd "$REPO" --out "$RO12" --dry-run --ticket-file "$REPO/.scratch/feat/issues/09-wire.md" > "$T/rn12.out" 2>&1; RC=$?
check "RN12 packet head includes batch decision and latest Verification Log choice from 01-*.md while excluding .scratch/ and earlier/body lines" "[ \$RC -eq 0 ] && grep -q '## 本批開工與測試決策（屬 (a) 已核准範圍）' '$RO12/packet.md' && grep -q '本票測試義務：required' '$RO12/packet.md' && grep -q '狀態與併發核驗＝簡單版（有限狀態巡檢），用於 07、09。' '$RO12/packet.md' && ! grep -q 'DECOY_BODY_CHOICE' '$RO12/packet.md' && ! grep -q 'STALE_PREV_CHOICE' '$RO12/packet.md' && ! grep -q 'FILE:.scratch/' '$RO12/packet.md'"
RO13="$T/runner-out13"; mkdir -p "$RO13"
python3 "$REAL_RUNNER" --session $SESSION --run run-missing-dec --ticket 09 --agent t --worktree "$REPO" --base "$BASE" --cwd "$REPO" --out "$RO13" --dry-run --ticket-file "$REPO/.scratch/feat/issues/09-wire.md" > "$T/rn13.out" 2>&1; RC=$?
check "RN13 missing decision.json for explicit run does not borrow another run's decision.json" "[ \$RC -eq 0 ] && ! grep -q '本票測試義務：required' '$RO13/packet.md'"

echo
echo "PASS=$PASS FAIL=$FAIL  (tmp: $T)"
if [ $FAIL -eq 0 ]; then rm -rf "$T"; echo "TICKET_YAGNI_TESTS_ALL_PASS_7f3a"; exit 0; fi
exit 1
