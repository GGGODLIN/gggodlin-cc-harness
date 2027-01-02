#!/usr/bin/env bash
set -u

ROOT="$(cd "$(dirname "$0")/../../../.." && pwd)"
SKILL="${REVIEW_BRAINSTORM_SKILL_PATH:-$ROOT/skills/review-brainstorm/SKILL.md}"
BRAINSTORM_SKILL="$ROOT/skills/brainstorm/SKILL.md"
GRILL_SKILL="$ROOT/skills/grill-me/SKILL.md"
PASS=0
FAIL=0

assert_grep() {
  local file=$1 label=$2 pattern=$3
  if grep -qE "$pattern" "$file"; then
    printf 'PASS: %s\n' "$label"
    PASS=$((PASS + 1))
  else
    printf 'FAIL: %s\n' "$label"
    FAIL=$((FAIL + 1))
  fi
}

assert_not_grep() {
  local file=$1 label=$2 pattern=$3
  if grep -qE "$pattern" "$file"; then
    printf 'FAIL: %s\n' "$label"
    FAIL=$((FAIL + 1))
  else
    printf 'PASS: %s\n' "$label"
    PASS=$((PASS + 1))
  fi
}

assert_grep "$SKILL" "marks contract test header" '本檔在契約測試底下.*review-brainstorm-contract\.test\.sh'
assert_grep "$SKILL" "frontmatter has name" '^name: review-brainstorm$'
assert_grep "$SKILL" "frontmatter has trigger and exclusions" '^description:.*Use when.*Do not use for'
assert_not_grep "$SKILL" "does not set disable-model-invocation" '^disable-model-invocation:\s*true'
assert_grep "$SKILL" "enforces CLAIM isolation on HypothesisPacket" 'CLAIM 隔離.*不放入任何來源（含主 session、使用者本人或團隊背書）的正面評價'
assert_grep "$SKILL" "forbids merging 6 seats under time or cost pressure" '禁止合併席次.*不得將 6 個視角合併塞進 1–2 隻 subagent'
assert_grep "$SKILL" "finalizes all seat prompts before batching" '事前定稿全部 6 席（或 7 席）的獨立 prompt'
assert_grep "$SKILL" "batches 6-7 isolated subagents via dynamic concurrency cap minus in-flight" 'subagent-routing\.md.*CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS.*扣除既有在途'
assert_grep "$SKILL" "exempts concurrent-limit refusal from same-turn retry and not-run" 'Concurrent subagent limit reached.*不計為失敗.*不適用同回合重試 1 次.*補派'
assert_grep "$SKILL" "pins model to opus rather than inherit" 'subagent_type: architecture-critic.*model: opus.*不設 `inherit`'
assert_grep "$SKILL" "defines Seat 1 Contrarian YAGNI & Reuse" 'Seat 1 — Contrarian / YAGNI & Codebase Reuse'
assert_grep "$SKILL" "defines Seat 2 Cost Quota & Token Economics" 'Seat 2 — Cost, Quota & Token Economics'
assert_grep "$SKILL" "defines Seat 3 UX & Developer Ergonomics" 'Seat 3 — UX & Developer Ergonomics'
assert_grep "$SKILL" "defines Seat 4 Migration Compatibility & Rollback" 'Seat 4 — Migration, Compatibility & Rollback Safety'
assert_grep "$SKILL" "defines Seat 5 Observability & 3 AM Debuggability" 'Seat 5 — Observability & 3 AM Debuggability'
assert_grep "$SKILL" "defines Seat 6 Long-Term Tech Debt & Coupling" 'Seat 6 — Long-Term Tech Debt & Coupling'
assert_grep "$SKILL" "defines conditional Seat 7 predicate and skip status" '條件式第 7 席判準.*skipped \(not applicable\)'
assert_grep "$SKILL" "defines Seat 7 Silent Third-Party & Unintended Blast Radius" 'Seat 7 — Silent Third-Party & Unintended Blast Radius'
assert_grep "$SKILL" "forbids merging Seat 7 into the first 6 seats" '不得將 Seat 7 塞進前 6 席之中'
assert_grep "$SKILL" "forbids moralizing speculation in Seat 7 and allows zero findings" '禁止空泛道德說教.*0 findings'
assert_grep "$SKILL" "marks failed seats as not run rather than zero findings" '標記 `not run`.*不得把失敗席位當成「0 個問題通過」'
assert_not_grep <(sed -n '1,/^### 3\./p' "$SKILL") "keeps the inaction question out of seat prompts" '三個月後.*後悔.*沒有做'
assert_grep <(sed -n '/^### 3\./,/^### 4\./p' "$SKILL") "asks once in synthesis for evidence of the cost of inaction" '主 session.*追問一次.*三個月後.*後悔.*沒有做.*現有證據.*支持'
assert_grep <(sed -n '/^### 2\./,/^### 3\./p' "$SKILL") "keeps proposal experiments out of the individual seats" '各席.*不各自做實驗'
assert_grep <(sed -n '/^### 3\./,/^### 4\./p' "$SKILL") "limits synthesis probes to unresolved, testable decisions" '去重後.*主 session.*足以改變.*證據不足.*唯讀.*沒有.*跳過'
assert_grep <(sed -n '/^### 3\./,/^### 4\./p' "$SKILL") "bounds the shared probe and countercheck without turning unknowns into evidence" '整輪.*初驗.*反向查核.*各一次.*停.*未驗證'
assert_grep <(sed -n '/^### 3\./,/^### 4\./p' "$SKILL") "stops when there is no effective countercheck" '沒有.*有效.*反查.*停'
assert_grep <(sed -n '/^### 3\./,/^### 4\./p' "$SKILL") "separates resolved facts from remaining choices" '已查清.*移除.*contested.*不再.*待拍板'
assert_grep <(sed -n '/^### 4\./,$p' "$SKILL") "carries each decisive unknown from the report into the chat recommendation" '第 5 節.*單獨改判.*聊天.*未驗原因.*查法.*成立條件'
assert_grep "$SKILL" "writes report to .scratch brainstorm-review file" '\.scratch/<topic-slug>/brainstorm-review-<YYYY-MM-DD>\.md'
assert_grep "$SKILL" "provides handoff gate to to-spec" '進 `to-spec` 寫正式規格'
assert_grep "$BRAINSTORM_SKILL" "brainstorm Step 5 wires to review-brainstorm" 'review-brainstorm'
assert_grep "$GRILL_SKILL" "grill-me final restate wires to review-brainstorm" 'review-brainstorm'

printf '%s\n' '----'
printf 'PASS=%s FAIL=%s\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
