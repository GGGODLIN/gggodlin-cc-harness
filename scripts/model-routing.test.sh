#!/bin/bash
set -u

SCRIPT="$(dirname "$0")/model-routing.sh"
TMP=$(mktemp -d)
MARKER="$TMP/pwn-marker"
PASS=0
FAIL=0
trap 'rm -r "$TMP"' EXIT

check_case() {
  local name="$1" expected="$2" content="$3" shell_value shell_status
  local key="${4:-GEMINI_FLASH_MODEL}" expected_status=0
  local file="$TMP/$name.env"
  if [[ -z "$expected" ]]; then
    expected_status="${5:-1}"
  fi
  printf '%s\n' "$content" > "$file"
  shell_value=$(bash "$SCRIPT" "$key" "$file" 2>/dev/null)
  shell_status=$?
  if [[ "$shell_status" -eq "$expected_status" && "$shell_value" == "$expected" ]]; then
    PASS=$((PASS + 1)); printf 'PASS %s\n' "$name"; return
  fi
  FAIL=$((FAIL + 1)); printf 'FAIL %s shell_status=%s shell=%s\n' "$name" "$shell_status" "$shell_value"
}

check_case unquoted gemini-4-hydrogen-high 'GEMINI_FLASH_MODEL=gemini-4-hydrogen-high'
check_case quoted gemini-4-hydrogen-medium 'GEMINI_FLASH_MODEL="gemini-4-hydrogen-medium"'
check_case whitespace gemini-4-hydrogen-low 'GEMINI_FLASH_MODEL=  gemini-4-hydrogen-low  '
check_case legacy-flash gemini-3.8-flash-high 'GEMINI_FLASH_MODEL=gemini-3.8-flash-high'
check_case duplicate '' $'GEMINI_FLASH_MODEL=gemini-4-hydrogen-high\nGEMINI_FLASH_MODEL=gemini-4-hydrogen-low'
check_case inline-comment '' 'GEMINI_FLASH_MODEL=gemini-4-hydrogen-high # current'
check_case wrong-provider '' 'GEMINI_FLASH_MODEL=groq-qwen-3.8-27b'
check_case command-substitution '' 'GEMINI_FLASH_MODEL=$(touch '"$MARKER"')'

# Older routing files may still contain the removed key alongside the standalone Flash setting.
check_case retired-key-with-effort '' $'GEMINI_FLASH_MODEL=gemini-4-hydrogen-high\nGEMINI_FLASH_MAGPIE_MODEL=group/gemini-flash:high' GEMINI_FLASH_MAGPIE_MODEL 2
check_case retired-key-bare-group '' $'GEMINI_FLASH_MODEL=gemini-4-hydrogen-high\nGEMINI_FLASH_MAGPIE_MODEL=group/gemini-flash' GEMINI_FLASH_MAGPIE_MODEL 2
check_case boundary-bad-effort '' 'GEMINI_FLASH_MODEL=gemini-4-hydrogen-bogus'
check_case known-bad-group '' 'GEMINI_FLASH_MODEL=group/evil:high'
check_case direct-key-ignores-duplicate-retired-key gemini-4-hydrogen-high $'GEMINI_FLASH_MODEL=gemini-4-hydrogen-high\nGEMINI_FLASH_MAGPIE_MODEL=group/gemini-flash:high\nGEMINI_FLASH_MAGPIE_MODEL=group/gemini-flash:low'

PROD_ENV="$(dirname "$0")/../model-routing.env"
PROD_AGY=$(bash "$SCRIPT" GEMINI_FLASH_MODEL "$PROD_ENV" 2>/dev/null)
PROD_AGY_STATUS=$?
if [[ "$PROD_AGY_STATUS" -eq 0 && "$PROD_AGY" == "gemini-4-hydrogen-high" ]] && ! /usr/bin/grep -qE '^GEMINI_FLASH_MAGPIE_MODEL=|gemini-3\.' "$PROD_ENV"; then
  PASS=$((PASS + 1)); printf 'PASS lifecycle-prod-routing-env\n'
else
  FAIL=$((FAIL + 1)); printf 'FAIL lifecycle-prod-routing-env agy_status=%s agy=%s\n' "$PROD_AGY_STATUS" "$PROD_AGY"
fi

if [ ! -e "$MARKER" ]; then
  PASS=$((PASS + 1)); printf 'PASS command-substitution-not-executed\n'
else
  FAIL=$((FAIL + 1)); printf 'FAIL command-substitution-executed\n'
fi

UNKNOWN=$(bash "$SCRIPT" UNKNOWN_MODEL "$TMP/unquoted.env" 2>/dev/null)
UNKNOWN_STATUS=$?
if [ "$UNKNOWN_STATUS" -ne 0 ] && [ -z "$UNKNOWN" ]; then
  PASS=$((PASS + 1)); printf 'PASS unknown-key\n'
else
  FAIL=$((FAIL + 1)); printf 'FAIL unknown-key\n'
fi

printf '%s pass, %s fail\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ] && printf 'MODEL_ROUTING_TEST_OK\n'
[ "$FAIL" -eq 0 ]
