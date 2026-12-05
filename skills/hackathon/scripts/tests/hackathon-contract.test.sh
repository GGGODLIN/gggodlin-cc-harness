#!/usr/bin/env bash
set -euo pipefail

SKILL_DIR=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd) || exit 1
SKILL="${SKILL_DIR}/SKILL.md"
REF="${SKILL_DIR}/references/portal-checklists.md"
SCRIPT="${SKILL_DIR}/scripts/pre-submit-hygiene.py"
PASS=0
FAIL=0

assert_grep() {
  local label="$1"
  local pattern="$2"
  local target="${3:-$SKILL}"
  if command grep -qE "$pattern" "$target"; then
    printf 'PASS: %s\n' "$label"
    PASS=$((PASS + 1))
  else
    printf 'FAIL: %s\n' "$label"
    FAIL=$((FAIL + 1))
  fi
}

assert_absent() {
  local label="$1"
  local pattern="$2"
  local target="${3:-$SKILL}"
  if command grep -qE "$pattern" "$target"; then
    printf 'FAIL: %s\n' "$label"
    FAIL=$((FAIL + 1))
  else
    printf 'PASS: %s\n' "$label"
    PASS=$((PASS + 1))
  fi
}

assert_grep "skill marks its contract test" '本檔在契約測試底下.*hackathon-contract\.test\.sh'
assert_grep "frontmatter has Use when and Do not use for" '^description:.*Use when.*Do not use for'
assert_absent "model invocation remains enabled" '^disable-model-invocation:'
assert_grep "context-aware zero-arg stage entry" 'Stage 0\..*Context-Aware Entry'
assert_grep "gates Stage 1->2 transition on review-brainstorm prompt" 'Stage 1.*review-brainstorm|review-brainstorm.*Stage 2'
assert_grep "guards mid-flight Stage 2 entry when review-brainstorm unasked" '尚未問過或跑過 `review-brainstorm`.*補問 Stage 1 第 5 點'
assert_grep "preserves git history and forbids history rewrite" '保留真實 git 歷史.*commit SHA 分界'
assert_grep "enforces primary-path SDK and LIVE vs replay attribution" 'DETERMINISTIC_REPLAY.*SEEDED_FIXTURE'
assert_grep "separates Blocked by from Needs" '區分 `Blocked by:`.*與 `Needs:`'
assert_grep "mandates Ticket 01 live gate" 'Ticket 01 — `\[Gate\]`'
assert_grep "mandates final no-local-env live verification ticket" '最後一張實作票 — 無本機 `\.env` 正式環境端到端實測票'
assert_grep "routes Track A UI and onetake video to Opus 5.5 Max Herdr worker" 'Opus 5\.5 Max Herdr worker'
assert_grep "uses executable context pointer form for portal checklists" '如果準備建立或更新.*就在填寫表單前讀 \[references/portal-checklists\.md\]'
assert_grep "wires pre-submit-hygiene.py in Stage 5" 'pre-submit-hygiene\.py --repo'
assert_grep "portal checklist covers Devpost Additional info and Kaggle 3.6.b" 'Additional info' "$REF"
assert_grep "portal checklist covers Kaggle Rule 3.6.b" '3\.6\.b' "$REF"
assert_absent "hygiene script stays hash-free" 'sha256|md5|hashlib|checksum' "$SCRIPT"

# Negative calibration: ensure secret assertion does not echo secret values
TMP_NEG="$(mktemp -d)"
trap 'rm -rf "$TMP_NEG"' EXIT
git -C "$TMP_NEG" init -q
printf 'LEAK=sk-or-v1-abcdefghijklmnopqrstuvwxyz123456\n' > "$TMP_NEG/config.txt"
git -C "$TMP_NEG" add config.txt
OUT="$(python3 "$SCRIPT" --repo "$TMP_NEG" || true)"
if command grep -q 'abcdefghijklmnopqrstuvwxyz123456' <<< "$OUT"; then
  printf 'FAIL: secret value echoed in hygiene output\n'
  FAIL=$((FAIL + 1))
else
  printf 'PASS: secret value never echoed in hygiene output\n'
  PASS=$((PASS + 1))
fi

printf 'PASS=%s FAIL=%s\n' "$PASS" "$FAIL"
if (( FAIL > 0 )); then
  exit 1
fi
