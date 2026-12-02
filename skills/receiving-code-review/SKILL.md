---
name: receiving-code-review
description: Use when receiving code review feedback, before implementing suggestions, especially if feedback seems unclear or technically questionable - requires technical rigor and verification, not performative agreement or blind implementation
metadata:
  upstream: obra/superpowers
  upstream-path: skills/receiving-code-review/SKILL.md
  upstream-pinned: b36e082
---

<!-- 本檔在契約測試底下：bash ~/.claude/skills/implement/scripts/tests/review-reception-contract.test.sh -->
<!-- desc-audit-suppress: when_not_to_use — 2026-08-20 拍板維持 obra/superpowers 上游 description 原文，避免 fork 同步漂移；implement 主場景走明文接線，不靠 description，自動匹配只服務外部 review feedback。 -->
# Code Review Reception

For your human partner's feedback: implement once scope is understood (ask if unclear), skip performative praise, and state the fix/location directly.

### From External Reviewers

Verify every suggestion against codebase reality, existing functionality, why the current implementation exists, platform/version scope, and full context before implementing.
- If technically wrong or breaking: push back with technical reasoning.
- If unverifiable: state what is missing and ask whether to investigate, ask, or proceed.
- If it conflicts with your human partner's prior decisions: Stop and discuss with your human partner first.
- If correct and non-conflicting: ask whether it is worth fixing. Read `~/.claude/references/final-gate-materiality.md` before deciding.
  - If it matches a criterion (M1-M6) with a one-line reason and hits no guardrail (G1-G4), do not implement it; record it as a known limitation with the criterion and reason (in `implement closeout`: add to the closeout's not-done list; anywhere else: list it in your reply).
  - On a re-review after a correction round, apply M6 before adding more behavior code.

## YAGNI Check

Before implementing a suggested "proper" feature, grep codebase for actual usage; if unused, propose removing it instead of expanding it.

## Implementation Order

Read the full feedback batch first; if any item is unclear, stop and clarify before implementing any item in the batch. Then apply fixes (blocking → simple → complex), test each fix individually, and verify no regressions across the combined changes.

- **Batch delegation branch (`implement` Subagent-Driven closeout)**:
  - If in `implement` with `execution_mode=Subagent-Driven` (not acme main, not user-directed inline) AND accepted substantive fixes >= 3 spanning >= 2 production files (a single production file plus its paired test file does NOT count): finish triage (fix / defer / reject) in main first, then dispatch ONE batched `routed-impl` subagent to apply and test them in order instead of chaining small main-session edits.
  - Otherwise (Inline mode, user-directed edit, single production file + paired test, <3 substantive fixes, or acme main): implement directly in main one item at a time.

## GitHub Thread Replies

Reply to inline GitHub review comments in their thread (`gh api repos/{owner}/{repo}/pulls/{pr}/comments/{id}/replies`), not as a top-level PR comment.
