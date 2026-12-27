---
name: resolving-merge-conflicts
description: "Use when you need to resolve an in-progress git merge/rebase conflict. Do not use for ordinary code or test failures without unmerged Git paths."
upstream: mattpocock/skills
upstream-path: skills/engineering/resolving-merge-conflicts/SKILL.md
upstream-pinned: 6654f6b
upstream-status: orphaned
---

<!-- 本檔在契約測試底下：bash ~/.claude/skills/resolving-merge-conflicts/scripts/tests/resolving-merge-conflicts-contract.test.sh -->

# Resolving Merge Conflicts

Git、Python 3.11 以上。先執行 `python3 -c 'import tomllib'`，若缺少模組，請改用含 tomllib 的 Python 3.11 以上版本，否則無法建立合併複查材料。

Use only while Git reports unmerged paths.

1. **Start with a compact summary** of the merge/rebase and unresolved paths:
   ```bash
   python3 "${CLAUDE_SKILL_DIR}"/scripts/extract_conflict_context.py --repo .
   ```
   Keep the list of conflicted paths for step 7 (if lost after staging, recover with `git merge-tree --write-tree --name-only HEAD MERGE_HEAD` or `HEAD^1 HEAD^2`).

2. **Find primary sources** for each conflict (commit messages, PRs, issues/tickets) to understand both intents.

3. **Inspect one conflicted file at a time**:
   ```bash
   python3 "${CLAUDE_SKILL_DIR}"/scripts/extract_conflict_context.py --repo . --file <path>
   ```
   Read the full file only when the compact output is insufficient to preserve intent. For binary, rename, or submodule conflicts, a missing text preview is not sufficient: inspect index stages, modes/commits, and history.

4. **Resolve that file.** Preserve both intents; never invent new behavior; never `--abort`. If user-visible behaviors conflict (one side narrows, disables, or reverses the other), do not silently drop one side—record the trade-off for step 7. Stage that file alone (`git add -- <path>` or `git rm -- <path>`).

5. **Re-check unresolved conflicts after each file** until empty, repeating Steps 2–5:
   ```bash
   python3 "${CLAUDE_SKILL_DIR}"/scripts/extract_conflict_context.py --repo .
   git diff --name-only --diff-filter=U
   ```

6. Discover the project's automated checks (typecheck, tests, format), run them, fix merge breakages, and verify no conflict markers remain.

7. **Review every conflicted file for a side whose change disappeared.** Build the three-diff bundle (base to ours, base to theirs, base to the result) via `prepare_merge_review.py` (pick the matching mode; do not run both):
   ```bash
   # In-progress merge after staging resolved files (MERGE_HEAD present):
   python3 "${CLAUDE_SKILL_DIR}"/scripts/prepare_merge_review.py --repo . --staged --out /tmp/merge-review-bundle.txt
   # Already-committed merge or delegated worker handoff (HEAD^1 vs HEAD^2):
   python3 "${CLAUDE_SKILL_DIR}"/scripts/prepare_merge_review.py --repo . --commit HEAD --out /tmp/merge-review-bundle.txt
   ```
   (During rebase with `REBASE_HEAD`, compute `base=$(git merge-base HEAD REBASE_HEAD)` and emit `git diff "$base" HEAD -- <path>`, `git diff "$base" REBASE_HEAD -- <path>`, and `git diff --cached "$base" -- <path>` for each step-1 path.)

   Files with purely mechanical conflicts (translation dicts, lockfiles, changelog, version-only manifest) are checked by a script, not an agent: verify every key/entry either side added is present in the result, regenerate lockfiles from merged manifests, and keep dual-edited keys or `scripts`/`dependencies` changes in `REVIEW_FILES_COUNT`. When `REVIEW_FILES_COUNT > 0`, hand `BUNDLE_PATH` and `BUNDLE_TOTAL_LINES` to a fresh reviewer agent with no conversation context, reading continuously from line 1 through `BUNDLE_TOTAL_LINES` (start `limit: 800`; on size error retry same `offset` with smaller `limit` without skipping lines), requiring one of three verdicts per file:
- `PASS` — both sides' hunks are preserved, or replaced by a structural refactor keeping the same user-visible behavior on both sides.
- `MISSING` — hunk/parameter/call dropped accidentally (restore and re-run step 6).
- `DIVERGENCE` — user-visible behavior narrowed, disabled, or reversed; one side's comment or test proves that side's intent, not that the user chose it over the other.

   Reading `BUNDLE_PATH` in the resolving session never replaces the fresh reviewer (even for 1 short file). Whether main resolves directly or receives a commit from a delegated worker, main must obtain that fresh reviewer's per-file verdicts, fix every `MISSING` (re-run step 6), and surface every `DIVERGENCE` item to the user for a decision before done. Proceed to step 8 only after every conflicted path has a verdict, every `MISSING` is restored, and every `DIVERGENCE` has the user's explicit decision.

8. **Finish the merge/rebase.** Commit the merge (or continue rebasing, repeating per conflict stop).
