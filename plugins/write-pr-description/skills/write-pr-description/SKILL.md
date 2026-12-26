---
name: write-pr-description
description: Use when a pull request title or description needs drafting or revising — before running `gh pr create`, `gh pr edit --body`, or any other command that opens a PR or replaces its description on any provider, and when the user asks to "write the PR description", "draft PR text", or "revise the PR body for the latest commits". Returns prose only; the caller or provider adapter performs the write. Do not use for PR comments, reviews, approvals, merges, state changes, or read-only PR queries.
---

<!-- 本檔在契約測試底下：bash ~/.claude/skills/write-pr-description/scripts/tests/write-pr-description-contract.test.sh -->

# Write PR Description

Keep evidence-based prose separate from provider mutation so every adapter reuses the same draft without transferring write authority.

## Workflow

1. **Set the draft boundary.** Emit title/body prose only. Do not call provider APIs, run preview/apply commands, create approval artifacts, or publish a PR. Return the candidate to the invoking adapter (the sole writer and approval/read-back owner) or, before direct CLI writes like `gh pr create`, return the candidate to the caller, which performs that write under its own confirmation rules.

2. **Build the local evidence set.** Use the target branch supplied by the user or adapter as `<base>`; if unresolved, ask rather than guess.
   - Committed scope: `git log <base>..HEAD`, `git diff --stat <base>...HEAD`, and relevant committed diff.
   - Dirty tree: `git status --short`, `git diff --cached`, and `git diff`. Treat staged and unstaged work as uncommitted even if intended for this PR.
   - Repository PR template: preserve headings, order, prompts, and comments as structural authority.
   - Local issue/spec context: intent and rationale only, not proof of delivery.
   - Validation: actual validation receipts only (observed output, screenshot, or explicit not-run). Missing evidence means “no receipt available,” not “passed.”
   - Treat session investigation notes (detours, dead ends, tuning measurements) as background only, not body content. Every result claim must map to committed diff evidence or an actual receipt.

3. **Choose the draft shape.** Read [references/drafting-rules.md](references/drafting-rules.md) first.
   - Let the repository template outrank the default shape. Do not reorder its top-level headings or add a competing generic skeleton.
   - Without a template, default to `Summary` and `Validation`; add `Risk` only for meaningful failure modes. For external effects, destructive data changes, or a new persisted format, apply the recovery-boundary rules from drafting-rules.md in Risk or reviewer Focus.
   - Add a reviewer guide only when reading order is non-obvious, review focus needs an explicit invariant, or blast radius is wider than the diff size suggests. An authorization, permission, data-ownership, or migration change always needs the guide, however few files it touches. When included, use four compact slots grounded in real paths/symbols: `Start` for the first exact file/symbol, `Then` for the dependent implementation path, `Validate` for the exact test/evidence path when one exists, and `Focus` for the invariant or blast radius. Nest under the nearest template section if a new top-level heading would disrupt the template.
   - Add a change outline when the diff changes an API or data contract, key type, component tree, file responsibilities, or call/data flow; a change with no structural shift gets none, and the outline replaces the Summary bullets that would narrate that structure (keep Summary for intent and deliberate omissions). Place as `### Change outline` under Summary unless the template has a closer slot, with one short sentence before each matching view:
     - endpoint request/response or table columns → `diff` of the contract or columns
     - key type → type definition
     - behavior logic → short pseudocode
     - file responsibilities → shallow file tree (one comment per line)
     - React component structure → component tree with key hooks, state, and package boundaries
     - call or data flow → call tree

     Use `diff` for changed shapes and `text`/language block for new ones; drop unchanged branches; write `<`/`>` literally; use no Mermaid.
   - Done when drafting-rules.md has been read in this run, small changes have no ceremonial filler, any required reviewer guide has all four slots, and a structural change has its outline.

4. **Draft from facts.** Match local title history or use a short action-oriented title grounded in committed diff.
   - Phrase issue/spec goals as intent unless diff or receipts prove the outcome. Never turn “should,” “acceptance asks,” or a future rollout goal into a completed result.
   - Preserve validation commands and observed outcomes accurately enough to audit. Pair available before/after receipts per drafting-rules.md; name important unrun checks; do not convert unit, build, or typecheck receipts into UI, integration, rollout, or performance evidence.
   - Keep a small PR to a few useful bullets; summarize boundaries for large foundational PRs.
   - With a change outline, assign each fact to one place before writing: field/type inventories and call order belong to the views; intent, effects, conditions, and limitations belong to Summary. When revising, use the old body as a fact source rather than copying bullets. Check every Summary bullet against the views: drop sentences that only say a field exists/was added. A field name may still appear in a condition or effect; Split mixed sentences and retain the behavior. Keep the reviewer guide, rollout, recovery boundary, and validation receipts in their own sections. Continue to Step 5.

5. **Return the candidate.**

   ```markdown
   ## Title
   <title>

   ## Body
   <body using the repository template or the justified default>
   ```

   If the tree is dirty, append `## Draft basis (not part of PR body)` separating committed scope from excluded staged/unstaged paths.

## Note

Self-Verify is intentionally omitted: PR drafting is a frequent prose task, so an extra subagent on every use fails the low/medium-frequency gate; contract tests and bounded evals cover recurring pressure cases.
