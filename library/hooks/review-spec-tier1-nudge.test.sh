#!/bin/bash

set -euo pipefail

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
HOOK="$SCRIPT_DIR/review-spec-tier1-nudge.sh"
PASSES=0
FAILURES=0

hook_output() {
  local file_path=$1
  jq -nc --arg file_path "$file_path" '{tool_input:{file_path:$file_path}}' | "$HOOK"
}

context_for() {
  local output
  output=$(hook_output "$1")
  if [ -n "$output" ]; then
    printf '%s' "$output" | jq -r '.hookSpecificOutput.additionalContext'
  fi
}

assert_contains() {
  local label=$1 actual=$2 needle=$3
  if printf '%s' "$actual" | grep -Fq "$needle"; then
    PASSES=$((PASSES + 1))
    printf 'PASS %s\n' "$label"
  else
    FAILURES=$((FAILURES + 1))
    printf 'FAIL %s\n' "$label"
  fi
}

assert_silent() {
  local label=$1 actual=$2
  if [ -z "$actual" ]; then
    PASSES=$((PASSES + 1))
    printf 'PASS %s\n' "$label"
  else
    FAILURES=$((FAILURES + 1))
    printf 'FAIL %s\n' "$label"
  fi
}

OPEN_SPEC_CONTEXT=$(context_for '/tmp/project/openspec/changes/example/design.md')
assert_contains 'local openspec design path fires' "$OPEN_SPEC_CONTEXT" '/review-spec 3 <本次 file_path 的絕對路徑>'
assert_contains 'Tier 3 waits for real invocation' "$OPEN_SPEC_CONTEXT" '只有使用者真正送出 command 才執行'
assert_contains 'review can be skipped' "$OPEN_SPEC_CONTEXT" 'e) 跳過 review、直接進 to-tickets'
assert_contains 'skip does not reprompt' "$OPEN_SPEC_CONTEXT" '不再重問'
assert_contains 'YAGNI review is offered' "$OPEN_SPEC_CONTEXT" 'f) YAGNI 軸'
assert_contains 'model-written spec recommends YAGNI' "$OPEN_SPEC_CONTEXT" '模型代寫 spec 建議至少先跑'
assert_contains 'YAGNI stays separate from tiers' "$OPEN_SPEC_CONTEXT" '與 T1–T4 分開執行'
assert_contains 'menu ends with the YAGNI entry marker' "$OPEN_SPEC_CONTEXT" '選單最後一行固定放 `<review-spec-entry-menu:v1>`'

SCRATCH_SPEC_CONTEXT=$(context_for '/tmp/project/.scratch/example/spec.md')
assert_contains 'local scratch spec path fires' "$SCRATCH_SPEC_CONTEXT" 'design/spec doc 落檔'

TASK_CONTEXT=$(context_for '/tmp/project/openspec/changes/example/tasks.md')
assert_contains 'local openspec tasks path fires' "$TASK_CONTEXT" 'best-of-N 候選拍板'

UNRELATED_CONTEXT=$(context_for '/tmp/project/docs/design.md')
assert_silent 'unrelated path stays silent' "$UNRELATED_CONTEXT"

LEGACY_CONTEXT=$(context_for '/tmp/project/docs/superpowers/specs/example-design.md')
assert_silent 'legacy docs/superpowers boundary stays silent' "$LEGACY_CONTEXT"

SCRATCH_TICKET_CONTEXT=$(context_for '/tmp/project/.scratch/example/issues/001.md')
assert_silent 'scratch ticket path stays silent' "$SCRATCH_TICKET_CONTEXT"

STATE_TMP=$(mktemp -d)
trap 'rm -rf "$STATE_TMP"' EXIT
DEDUP_SPEC="$STATE_TMP/.scratch/demo/spec.md"
mkdir -p "$(dirname "$DEDUP_SPEC")"
: > "$DEDUP_SPEC"
FIRST_OUT=$(jq -nc --arg file_path "$DEDUP_SPEC" --arg sid "sess-dedup-1" '{session_id:$sid,tool_input:{file_path:$file_path}}' | REVIEW_SPEC_NUDGE_STATE_DIR="$STATE_TMP/seen" "$HOOK")
SECOND_OUT=$(jq -nc --arg file_path "$DEDUP_SPEC" --arg sid "sess-dedup-1" '{session_id:$sid,tool_input:{file_path:$file_path}}' | REVIEW_SPEC_NUDGE_STATE_DIR="$STATE_TMP/seen" "$HOOK")
assert_contains 'same session first edit fires' "$FIRST_OUT" 'design/spec doc 落檔'
assert_silent 'same session second edit stays silent (deduped)' "$SECOND_OUT"

REVIEWED_DIR="$STATE_TMP/.scratch/reviewed"
mkdir -p "$REVIEWED_DIR"
: > "$REVIEWED_DIR/spec.md"
: > "$REVIEWED_DIR/2026-11-19-yagni-review.md"
REVIEWED_OUT=$(jq -nc --arg file_path "$REVIEWED_DIR/spec.md" --arg sid "sess-dedup-2" '{session_id:$sid,tool_input:{file_path:$file_path}}' | REVIEW_SPEC_NUDGE_STATE_DIR="$STATE_TMP/seen" "$HOOK")
assert_silent 'sibling *-review.md silences nudge' "$REVIEWED_OUT"

tasks_nudge() {
  jq -nc --arg file_path "$1" --arg sid "$2" '{session_id:$sid,tool_input:{file_path:$file_path}}' | REVIEW_SPEC_NUDGE_STATE_DIR="$STATE_TMP/seen" "$HOOK"
}
TASKS_A="$STATE_TMP/openspec/changes/a/tasks.md"
assert_contains 'tasks first edit fires' "$(tasks_nudge "$TASKS_A" sess-tasks-1)" 'best-of-N 候選拍板'
assert_silent 'tasks second edit in the same session stays silent' "$(tasks_nudge "$TASKS_A" sess-tasks-1)"
assert_contains 'another tasks file still fires' "$(tasks_nudge "$STATE_TMP/openspec/changes/b/tasks.md" sess-tasks-1)" 'best-of-N 候選拍板'
assert_contains 'similar path a+b fires' "$(tasks_nudge "$STATE_TMP/openspec/changes/a+b/tasks.md" sess-tasks-1)" 'best-of-N 候選拍板'
assert_contains 'similar path a_b fires separately' "$(tasks_nudge "$STATE_TMP/openspec/changes/a_b/tasks.md" sess-tasks-1)" 'best-of-N 候選拍板'
LONG_TASKS="$STATE_TMP/$(printf 'a/%.0s' {1..140})openspec/changes/long/tasks.md"
assert_contains 'very long path fires once' "$(tasks_nudge "$LONG_TASKS" sess-tasks-1)" 'best-of-N 候選拍板'
assert_silent 'very long path is deduped' "$(tasks_nudge "$LONG_TASKS" sess-tasks-1)"
assert_contains 'a new session still fires' "$(tasks_nudge "$TASKS_A" sess-tasks-2)" 'best-of-N 候選拍板'

printf 'RESULT %d/%d\n' "$PASSES" "$((PASSES + FAILURES))"
[ "$FAILURES" -eq 0 ]
