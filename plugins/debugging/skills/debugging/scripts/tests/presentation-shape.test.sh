#!/bin/bash
set -u

SKILL_DIR=$(CDPATH='' cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd) || exit 1
SKILL="$SKILL_DIR/SKILL.md"
PASS=0
FAIL=0

check() {
  local text="$1"
  local label="$2"
  if grep -Fq "$text" "$SKILL"; then
    printf 'PASS: %s\n' "$label"
    PASS=$((PASS + 1))
  else
    printf 'FAIL: %s\n' "$label"
    FAIL=$((FAIL + 1))
  fi
}

check '本檔在契約測試底下：bash ~/.claude/skills/debugging/scripts/tests/presentation-shape.test.sh' 'skill declares its contract test'
check '觀察到什麼 → 哪一步首次由正確變錯誤 → 根因 → 下一步' 'root-cause report has a fixed shape'
check 'call tree／狀態流' 'multi-layer failures show one shape line'
check '先輸出問題形狀，再附假設表與證據表' 'evidence follows the failure shape'
check 'shape-first report' 'quick reference exposes the reporting criterion'
check '每次確認根因後、選修法前' 'consider prevention before choosing a fix'
check '即使首次發生，也優先選原授權範圍內能消除錯路或讓既有檢查提早抓錯的修法' 'prefer in-scope prevention even on the first occurrence'
check "額外規則、檢查或架構改造，沿用 Phase 4 的 \`repo-guard\` 門檻與授權" 'broader safeguards still require post-fix eligibility and consent'
check '停手回報必附換人看的詢問' 'three failed fixes offer a blind advisor'
check "明確同意才走 \`/advisor --blind\`" 'blind advisor runs only after consent'
check '不提試過的修法與當時的判斷' 'blind advisor brief excludes prior attempts'
check '拒絕、未答或不明確就直接討論架構，同一個問題不重問' 'declined offer falls back without nagging'

printf '%s\n' '----'
printf 'PASS=%s FAIL=%s\n' "$PASS" "$FAIL"
test "$FAIL" -eq 0
