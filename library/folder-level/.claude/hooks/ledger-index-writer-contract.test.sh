#!/bin/bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd -P)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd -P)"
COMMAND="$REPO_ROOT/commands/trial-review.md"
ACTIVE="$REPO_ROOT/trials/active.md"
EXT_ROOT="${CLAUDE_EXT_ROOT:-$HOME/.claude}"
CLI_EXPLICIT=0
if [ -n "${LEDGER_INDEX_CLI:-}" ]; then
  CLI="$LEDGER_INDEX_CLI"
  CLI_EXPLICIT=1
else
  CLI="$EXT_ROOT/scripts/ledger-lifecycle/ledger-index.py"
fi
TMP="$(cd "$(mktemp -d)" && pwd -P)"
trap 'rm -rf "$TMP"' EXIT

for pair in "$COMMAND|ledger-index.py append" "$COMMAND|index-pending" "$COMMAND|reconcile" "$ACTIVE|ledger-index.py append" "$ACTIVE|trial-archive-resources.py" "$ACTIVE|detail"; do
  file="${pair%%|*}"
  needle="${pair#*|}"
  [ -f "$file" ] || {
    printf 'FAIL missing contract file: %s\n' "$file"
    exit 1
  }
  grep -F -- "$needle" "$file" >/dev/null || {
    printf 'FAIL missing trial review contract: %s in %s\n' "$needle" "$file"
    exit 1
  }
done

if [ ! -f "$CLI" ]; then
  if [ "$CLI_EXPLICIT" -eq 1 ] || [ "${TRIAL_REVIEW_REQUIRE_EXTERNAL:-0}" = "1" ] || [ -d "$EXT_ROOT" ]; then
    printf 'FAIL missing ledger-index CLI: %s (ext_root=%s)\n' "$CLI" "$EXT_ROOT"
    exit 1
  fi
  printf 'SKIP-EXT=1 external ledger-index CLI absent in isolated HOME: %s\n' "$CLI"
  exit 0
fi

SOURCE="$TMP/archived.md"
INDEX="$TMP/missing/index.md"
ANCHOR='### ✅ [結案 2026-02-03 · KEEP — fixture] fixture trial (原 review 2026-02-01)'
LINE="fixture-trial｜KEEP｜2026-02-03｜fixture reason｜$ANCHOR"
append_entry() {
  PYTHONDONTWRITEBYTECODE=1 python3 "$CLI" append --kind archived --source "$SOURCE" --index "$INDEX" --anchor "$ANCHOR" --line "$LINE"
}
printf '%s\n' "$ANCHOR" > "$SOURCE"

if append_entry > "$TMP/error.log" 2>&1; then
  printf '%s\n' 'FAIL trial review append failure unexpectedly passed'
  exit 1
fi
grep -F '[index-pending]' "$SOURCE" >/dev/null || {
  printf '%s\n' 'FAIL trial review append failure did not mark source'
  exit 1
}
printf '%s\n' "$ANCHOR" '<!-- [index-pending] -->' > "$TMP/expected-source"
diff -u "$TMP/expected-source" "$SOURCE"
[ ! -e "$INDEX" ]

mkdir "${INDEX%/*}"
printf '%s\n' '# Archived index' > "$INDEX"
append_entry >/dev/null
append_entry >/dev/null
printf '%s\n' '# Archived index' "$LINE" > "$TMP/expected-index"
diff -u "$TMP/expected-index" "$INDEX"
printf '%s\n' "$ANCHOR" > "$TMP/expected-source"
diff -u "$TMP/expected-source" "$SOURCE"
printf '%s\n' 'SKIP-EXT=0'
printf '%s\n' 'trial-review ledger append contract: PASS'
