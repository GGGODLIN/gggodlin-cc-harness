#!/usr/bin/env python3

import os
import unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _pr_review_contract_loader import load_pr_review_command


COMMAND_PATH = Path(os.environ.get("PR_REVIEW_COMMAND_PATH", Path(__file__).resolve().parents[1] / "pr-review.md"))


class PrReviewFollowupContinuityContractTest(unittest.TestCase):
  @classmethod
  def setUpClass(cls):
    cls.command = load_pr_review_command(COMMAND_PATH)
    recall_start = cls.command.index("## Step 2.52: Load Prior Review Findings")
    recall_end = cls.command.index("## Step 2.55: Authored vs Inherited Provenance", recall_start)
    cls.recall = cls.command[recall_start:recall_end]
    dispatch_start = cls.command.index("## Step 3: Dispatch Dual Reviews")
    recheck_start = cls.command.index("## Step 4.7: Recheck Prior Review Findings", dispatch_start)
    cls.reviewer_path = cls.command[dispatch_start:recheck_start]
    report_start = cls.command.index("### Report Structure")
    report_end = cls.command.index("## Step 6: Output", report_start)
    cls.report = cls.command[report_start:report_end]
    cls.recheck = cls.command[recheck_start:report_start]

  def test_prior_report_recall_is_wired_after_review_worktree(self):
    step_25 = self.command.index("## Step 2.5: Sync review env")
    step_252 = self.command.index("## Step 2.52: Load Prior Review Findings")
    step_255 = self.command.index("## Step 2.55: Authored vs Inherited Provenance")
    self.assertLess(step_25, step_252)
    self.assertLess(step_252, step_255)
    self.assertIn("完成後接 Step 2.52", self.command[step_25:step_252])
    self.assertIn("完成後接 Step 2.55", self.recall)

  def test_prior_report_recall_binds_identity_and_actionable_findings(self):
    for marker in (
      'pr-${PR_ID}-review.audit.md',
      "**Report projection schema**: 1",
      "**Report projection schema**: 2",
      "schema 1 舊報告",
      "**Report generation**: <YYYY-MM-DDTHH:MM:SSZ>",
      "source_repo_uuid",
      "destination_repo_uuid",
      "input_binding: verified",
      "finding_uid",
      "action=auto-fix | ask-user",
      "缺少其中一項只讓該候選在 Step 4.7 預設 `STALE`",
      "PRIOR_REVIEW_FINDINGS",
      'merge-base --is-ancestor "$PRIOR_SOURCE_SHA" "$PR_HEAD"',
      "Prior review continuity: N-A",
    ):
      with self.subTest(marker=marker):
        self.assertIn(marker, self.recall)

  def test_single_pr_reads_a_locked_pair_and_passes_independent_target(self):
    target = 'PR_REVIEW_TARGET="$PR_URL $SOURCE_REPO_UUID $DESTINATION_REPO_UUID '
    helper = 'python3 ~/.claude/scripts/pr-review-report-projection.py '
    self.assertIn(target + '-" ' + helper + '--read-prior "$PRIOR_AUDIT_PATH"', self.recall)
    self.assertIn('暫不可用', self.recall)
    output = self.command.split('## Step 6: Output', 1)[1].split('### 正式報告', 1)[0]
    for marker in ('PR_REVIEW_OWNERS="$PERSONAL_OWNERS" ' + target + '$PERSONAL_PRIOR" ' + helper,
                   '任何一端未核實就不帶輪號', 'Report round', 'history skipped:'):
      self.assertIn(marker, output)
    closeout = self.command.split('## Step 10:', 1)[1].split('## Error Handling', 1)[0]
    self.assertIn('暫不可用', closeout)
    self.assertIn('不得改讀', closeout)

  def test_prior_findings_do_not_anchor_fresh_reviewers(self):
    self.assertIn("不得注入 Step 3／4 reviewer prompt", self.recall)
    self.assertNotIn("PRIOR_REVIEW_FINDINGS", self.reviewer_path)
    self.assertNotIn("上一輪 findings 對帳", self.reviewer_path)

  def test_main_rechecks_prior_findings_without_new_reviewer_dispatch(self):
    for marker in (
      "FIXED",
      "STILL_OPEN",
      "STALE",
      "目前 `$PR_HEAD`",
      "first-hand evidence",
      "不得派新的 reviewer",
      "0 actionable findings",
      "每個 prior finding_uid 恰好一列",
      "完成後接 Step 5",
    ):
      with self.subTest(marker=marker):
        self.assertIn(marker, self.recheck)

  def test_report_and_self_verify_keep_prior_finding_accounting(self):
    for marker in (
      "**Prior review continuity**:",
      "## 上一輪 findings 對帳",
      "| 前輪 finding_uid | 問題 | 狀態 | 本輪證據 |",
      "FIXED | STILL_OPEN | STALE",
      "STILL_OPEN",
    ):
      with self.subTest(marker=marker):
        self.assertIn(marker, self.report)
    self.assertIn("前輪 finding 對帳", self.command)
    self.assertIn("每個 prior actionable finding_uid", self.command)

  def test_post_report_leftovers_are_listed_and_recorded(self):
    start = self.command.index("## Step 9: 報告後的未結項目")
    end = self.command.index("## Step 10: `--closeout` 合併前對帳", start)
    step9 = self.command[start:end]
    for marker in (
      "還沒有去向的項目",
      "修／另開票／不修",
      "沒回答不算不修",
      "已修：<編號>；未動：<編號或『無』>",
      "pr-<number>-review.dispositions.md",
      "agent 自己的建議不寫成使用者決定",
      "/pr-review --closeout <PR>",
      "完成條件：",
    ):
      with self.subTest(marker=marker):
        self.assertIn(marker, step9)
    step7 = self.command[self.command.index("## Step 7: Cleanup worktree"):self.command.index("## Step 8:")]
    self.assertIn("一律照 Step 9 收尾", step7)
    step8 = self.command[self.command.index("## Step 8:"):start]
    self.assertIn("照 Step 9.1", step8)

  def test_closeout_mode_reuses_recheck_without_reviewers(self):
    start = self.command.index("## Step 10: `--closeout` 合併前對帳")
    end = self.command.index("## Error Handling", start)
    step10 = self.command[start:end]
    for marker in (
      "不派任何 reviewer",
      "Step 2.52",
      "照 Step 4.7 規則",
      "dispositions.md",
      "沒有處置紀錄",
      "跑 Step 7",
      "完成條件：",
    ):
      with self.subTest(marker=marker):
        self.assertIn(marker, step10)
    self.assertIn("`/pr-review --closeout <target>`", self.command)
    self.assertIn("改走 Step 10", self.command[self.command.index("## Step 1:"):self.command.index("## Step 2:")])


if __name__ == "__main__":
  unittest.main()
