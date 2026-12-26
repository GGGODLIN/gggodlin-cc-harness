#!/usr/bin/env bash
# Contract test for workflow-monitor-nudge.sh
#
# Use --standalone to test fallback with a copy of the hook and no installed resolver.
#
# Threat model of the hook under test: 提示型 (nudge). It injects context asking the
# session to arm a watch; it never blocks and holds no authorization. Only a
# confirmed all-third-party configuration suppresses the Anthropic reminder.
#
# Fixture set per gate-authoring §3:
#   known-good  : native defaults, mixed slots, and a Claude override emit the nudge
#   known-bad   : third-party-only slots and other vendors stay silent
#   boundary    : empty default slots use native Claude and an empty override is ignored
#   lifecycle   : every command name the hook emits must resolve to a file on disk,
#                 and the emitted JSON must be valid for the harness to consume
set -uo pipefail

HOOK="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/workflow-monitor-nudge.sh"
[ -f "$HOOK" ] || { echo "FAIL: $HOOK not found"; exit 1; }
COMMANDS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/commands"

PASS=0
FAIL=0

ok()   { echo "ok   - $1"; PASS=$((PASS + 1)); }
bad()  { echo "FAIL - $1"; FAIL=$((FAIL + 1)); }

unset ANTHROPIC_DEFAULT_OPUS_MODEL ANTHROPIC_DEFAULT_SONNET_MODEL \
  ANTHROPIC_DEFAULT_HAIKU_MODEL ANTHROPIC_DEFAULT_FABLE_MODEL CLAUDE_CODE_SUBAGENT_MODEL

third_party_slots=(
  ANTHROPIC_DEFAULT_OPUS_MODEL=gpt-6.2-sol
  ANTHROPIC_DEFAULT_SONNET_MODEL=gpt-6.2-sol
  ANTHROPIC_DEFAULT_HAIKU_MODEL=gpt-6.2-sol
  ANTHROPIC_DEFAULT_FABLE_MODEL=gpt-6.2-astra
)

run_hook() {
  local vendor="$1"; shift
  if [ "$vendor" = "--unset" ]; then
    env -u CC_VENDOR "$@" bash "$HOOK"
  else
    env CC_VENDOR="$vendor" "$@" bash "$HOOK"
  fi
}

expect_nudge() {
  local name="$1" vendor="$2" want="$3"; shift 3
  local out ctx
  out=$(run_hook "$vendor" "$@") || { bad "$name (non-zero exit)"; return; }
  if [ -z "$out" ]; then bad "$name (silent — expected a nudge)"; return; fi
  if ! printf '%s' "$out" | jq -e '.hookSpecificOutput.hookEventName == "PostToolUse"' >/dev/null 2>&1; then
    bad "$name (output is not valid PostToolUse hook JSON)"
    printf '%s\n' "$out" | sed 's/^/       /'
    return
  fi
  ctx=$(printf '%s' "$out" | jq -r '.hookSpecificOutput.additionalContext')
  if printf '%s' "$ctx" | grep -qF "$want"; then
    ok "$name"
  else
    bad "$name (context missing '$want')"
    printf '%s\n' "$ctx" | sed 's/^/       /'
  fi
}

expect_silent() {
  local name="$1" vendor="$2"; shift 2
  local out
  out=$(run_hook "$vendor" "$@" 2>&1) || { bad "$name (non-zero exit)"; return; }
  if [ -z "$out" ]; then ok "$name"; else
    bad "$name (output when it must stay silent)"
    printf '%s\n' "$out" | sed 's/^/       /'
  fi
}

expect_fallback() {
  local name="$1" out
  if out=$(run_hook --unset "${third_party_slots[@]}" 2>&1) && \
    [ -n "$native_nudge" ] && [ "$out" = "$native_nudge" ]; then
    ok "$name"
  else
    bad "$name (expected unchanged nudge and no diagnostics)"
  fi
}

if [ "$#" -eq 1 ] && [ "$1" = --standalone ]; then
  echo "── standalone: unavailable or failed classification preserves the original nudge"
  fixture_dir=$(mktemp -d "${TMPDIR:-/tmp}/workflow-monitor-nudge.XXXXXX") || exit 1
  trap 'rm -rf "$fixture_dir"' EXIT
  mkdir "$fixture_dir/hooks" "$fixture_dir/scripts" || exit 1
  cp "$HOOK" "$fixture_dir/hooks/" || exit 1
  HOOK="$fixture_dir/hooks/workflow-monitor-nudge.sh"
  fixture_resolver="$fixture_dir/scripts/workflow-monitor-vendor.sh"
  expect_nudge "standalone with unset slots → nudge" --unset "workflow-monitor"
  native_nudge=$(run_hook --unset) || exit 1

  expect_fallback "missing resolver → unchanged nudge"
  printf '%s\n' 'echo "usage: workflow-monitor-vendor.sh <resolve|proc|status|vendors>" >&2' 'exit 3' > "$fixture_resolver" || exit 1
  expect_fallback "resolver without classifier → unchanged nudge"
  printf '%s\n' 'echo no-claude' 'exit 1' > "$fixture_resolver" || exit 1
  expect_fallback "failed resolver with partial classification output → unchanged nudge"

  echo "passed=$PASS failed=$FAIL"
  [ "$FAIL" -eq 0 ]
  exit $?
elif [ "$#" -ne 0 ]; then
  echo "usage: $0 [--standalone]" >&2
  exit 2
fi

RESOLVER="${HOOK%/*}/../scripts/workflow-monitor-vendor.sh"
if [ ! -f "$RESOLVER" ]; then
  echo "FAIL: checkout resolver is missing: $RESOLVER (use --standalone for a hook-only install)" >&2
  exit 1
fi

echo "── Anthropic nudge follows the default slots and optional override"
expect_nudge "all default slots unset → nudge" --unset "workflow-monitor"
expect_silent "cc-pick Sol/Astra slots → silent" --unset "${third_party_slots[@]}"
expect_silent "third-party slots with third-party subagent override → silent" --unset \
  "${third_party_slots[@]}" CLAUDE_CODE_SUBAGENT_MODEL=gpt-6.2-sol
expect_silent "third-party slot gpt-6.2-sol(high) → silent" --unset \
  "${third_party_slots[@]}" 'ANTHROPIC_DEFAULT_SONNET_MODEL=gpt-6.2-sol(high)'
expect_nudge "one Claude model ID in the default slots → nudge" --unset "workflow-monitor" \
  "${third_party_slots[@]}" ANTHROPIC_DEFAULT_OPUS_MODEL=claude-opus-5-5
expect_nudge "native slot sonnet(high) → nudge" --unset "workflow-monitor" \
  "${third_party_slots[@]}" 'ANTHROPIC_DEFAULT_SONNET_MODEL=sonnet(high)'
expect_nudge "cc-luna with native Opus/Fable → nudge" --unset "workflow-monitor" \
  ANTHROPIC_DEFAULT_SONNET_MODEL=gpt-6.2-luna ANTHROPIC_DEFAULT_HAIKU_MODEL=gpt-6.2-luna
expect_nudge "third-party slots with Claude subagent override → nudge" --unset "workflow-monitor" \
  "${third_party_slots[@]}" CLAUDE_CODE_SUBAGENT_MODEL=claude-sonnet-5-5
for assignment in "${third_party_slots[@]}"; do
  slot="${assignment%%=*}"
  expect_nudge "empty $slot → nudge" --unset "workflow-monitor" \
    "${third_party_slots[@]}" "$slot="
  expect_nudge "$slot=opusplan → nudge" --unset "workflow-monitor" \
    "${third_party_slots[@]}" "$slot=opusplan"
done
expect_silent "empty subagent override → silent" --unset \
  "${third_party_slots[@]}" CLAUDE_CODE_SUBAGENT_MODEL=
expect_silent "provider-prefixed Claude IDs, free, and Gemini → silent" --unset \
  ANTHROPIC_DEFAULT_OPUS_MODEL=group/claude-opus-5-5 ANTHROPIC_DEFAULT_SONNET_MODEL=free \
  ANTHROPIC_DEFAULT_HAIKU_MODEL=gemini-flash ANTHROPIC_DEFAULT_FABLE_MODEL=devin-plugin/claude-fable-5-2
for model in opus sonnet haiku fable default best opusplan \
  'opus[1m]' 'sonnet[1m]' 'haiku[1m]' 'fable[1m]' 'opusplan[1m]' 'opus[1m](high)' 'opus(high)[1m]'; do
  expect_nudge "Claude alias $model → nudge" --unset "workflow-monitor" \
    "${third_party_slots[@]}" "CLAUDE_CODE_SUBAGENT_MODEL=$model"
done

echo "── REGRESSION GUARD: no nudge may name a deleted sibling command"
for v in --unset; do
  ctx=$(run_hook "$v" | jq -r '.hookSpecificOutput.additionalContext // ""')
  if printf '%s' "$ctx" | grep -qE 'glm-workflow-monitor|relay-workflow-monitor'; then
    bad "vendor '$v' nudge names a command deleted 2026-09-02"
  else
    ok "vendor '$v' nudge names no deleted command"
  fi
done

echo "── known-bad: non-Anthropic vendors stay silent"
expect_silent "CC_VENDOR=glm → silent (GLM monitor retired, no adapter)" glm
expect_silent "CC_VENDOR=relay → silent (nudge route killed 2026-07-24, merge did not revive it)" relay
expect_silent "CC_VENDOR=mimo → silent (credit model, no threshold gate)" mimo
expect_silent "CC_VENDOR=deepseek → silent (PAYG, no threshold gate)" deepseek

echo "── boundary: CC_VENDOR set but empty is Anthropic-native, not 'other'"
expect_nudge "CC_VENDOR='' → anthropic nudge" "" "workflow-monitor"

echo "── lifecycle: every command the hook names must exist on disk"
for v in --unset; do
  ctx=$(run_hook "$v" | jq -r '.hookSpecificOutput.additionalContext // ""')
  # command names appear as "<name> skill" in the nudge text
  names=$(printf '%s' "$ctx" | grep -oE '[a-z-]+-monitor' | sort -u)
  if [ -z "$names" ]; then bad "vendor '$v' nudge names no command at all"; continue; fi
  for n in $names; do
    if [ -f "$COMMANDS_DIR/$n.md" ]; then
      ok "vendor '$v' names existing command: $n.md"
    else
      bad "vendor '$v' names missing command: $COMMANDS_DIR/$n.md"
    fi
  done
done

echo "── execution: hook must exit 0 on every input (提示型, never blocks)"
for v in --unset glm relay mimo ""; do
  run_hook "$v" >/dev/null 2>&1
  if [ $? -eq 0 ]; then
    ok "exit 0 for vendor '${v:-<empty>}'"
  else
    bad "non-zero exit for vendor '${v:-<empty>}' — a nudge must never block"
  fi
done

echo
echo "passed=$PASS failed=$FAIL"
[ "$FAIL" -eq 0 ]
