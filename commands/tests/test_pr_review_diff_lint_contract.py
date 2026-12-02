#!/usr/bin/env python3
"""Contract for pr-review Step 2.975: the type-aware diff-lint axis is wired in, reported, and projected."""

import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _pr_review_contract_loader import load_pr_review_command


COMMAND_PATH = Path(os.environ.get("PR_REVIEW_COMMAND_PATH", Path(__file__).resolve().parents[1] / "pr-review.md"))
CLAUDE_ROOT = Path(os.environ.get("CLAUDE_ROOT_OVERRIDE", Path(__file__).resolve().parents[2]))
PROJECTION_PATH = CLAUDE_ROOT / "scripts" / "pr-review-report-projection.py"
SCRIPT_PATH = CLAUDE_ROOT / "scripts" / "diff-lint" / "diff-lint-new.mjs"
SECTION_TITLE = "型別新增違規機械掃描"


class PrReviewDiffLintContractTest(unittest.TestCase):
  @classmethod
  def setUpClass(cls):
    cls.command = load_pr_review_command(COMMAND_PATH)
    start = cls.command.index("## Step 2.975: Type-aware Diff-lint Axis")
    cls.step = cls.command[start:cls.command.index("## Step 2.98:", start)]

  def test_react_step_hands_off_to_diff_lint_on_every_path(self):
    react = self.command[self.command.index("## Step 2.97: React Mechanical Axis"):self.command.index("## Step 2.975:")]
    self.assertIn("Otherwise continue to Step 2.975", react)
    self.assertIn("直接接 Step 2.975", react)
    self.assertIn("完成後接 Step 2.975。", react)
    self.assertNotIn("Step 2.98", react)

  def test_step_runs_the_shared_script_against_the_verified_shas(self):
    self.assertIn('if PR_BASE=$(git -C "$REVIEW_ROOT" merge-base "$PR_DESTINATION_SHA" "$PR_HEAD"); then node ~/.claude/scripts/diff-lint/diff-lint-new.mjs --repo "$REVIEW_ROOT" --base "$PR_BASE" --head "$PR_HEAD"', self.step)
    self.assertIn("echo 'DIFF_LINT_RESULT: skipped reason=merge-base-unavailable'; fi | tee \"/tmp/diff-lint-axis-${PR_ID}.txt\"", self.step)
    command = self.step[self.step.index("```bash"):self.step.index("```", self.step.index("```bash") + 7)]
    self.assertNotIn("origin/$BASE_BRANCH", command)
    self.assertIn("660000", self.step)
    self.assertIn("--files <authored TS files>", self.step)
    self.assertIn("N-A（無 authored TypeScript 檔）", self.step)
    self.assertTrue(SCRIPT_PATH.is_file(), SCRIPT_PATH)

  def test_step_covers_trigger_skip_and_result_states(self):
    for text in ("N-A（無 TypeScript 檔）", "範圍模式（`kind: range`）與多目標不跑，也不寫這一行", "`DIFF_LINT_RESULT:`", "skipped reason=no-result", "改動檔內未引入新問題", "SKIPPED (0 files checked)", "SKIPPED (<r>)", "never blocks the review", "skipped_files=K", "unmatched_files=K", "not counted as new", "完成後接 Step 2.98。"):
      self.assertIn(text, self.step)

  def test_results_stay_out_of_model_prompts(self):
    self.assertIn("never injected into a model axis prompt", self.step)
    self.assertIn("not automatic Must Fix", self.step)

  def test_report_has_header_checklist_and_section(self):
    self.assertIn("**Type-aware diff-lint (2.975)**:", self.command)
    self.assertIn("只出現在單一 PR 報告", self.command)
    self.assertIn("單一 PR 報告 header 含 Type-aware diff-lint 狀態行", self.command)
    self.assertIn(f"## {SECTION_TITLE}", self.command)
    self.assertIn("不寫「改型別註記」", self.command)
    self.assertIn("`Type-aware diff-lint`（Step 2.975）", self.command)
    r9 = next(line for line in self.command.splitlines() if line.startswith("- **R9"))
    self.assertIn("Type-aware diff-lint", r9)

  def test_range_mode_index_lists_the_step(self):
    self.assertIn("2.95、2.97、2.975、Step 3 CC shared prompt", self.command)

  def test_projection_keeps_the_section_in_the_main_report(self):
    projection = PROJECTION_PATH.read_text()
    keep = projection[projection.index("KEEP_TITLES = ("):projection.index("STATE_PREFIXES = (")]
    self.assertIn(f'"{SECTION_TITLE}"', keep)


if __name__ == "__main__":
  unittest.main()
