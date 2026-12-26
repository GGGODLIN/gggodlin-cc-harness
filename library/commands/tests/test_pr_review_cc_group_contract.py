#!/usr/bin/env python3

import os
import unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _pr_review_contract_loader import load_pr_review_command


ROOT = Path(os.environ.get("CLAUDE_ROOT_OVERRIDE") or Path(__file__).resolve().parents[2])
COMMAND_PATH = Path(os.environ.get("PR_REVIEW_COMMAND_PATH", ROOT / "commands/pr-review.md"))


class PrReviewCcGroupContractTest(unittest.TestCase):
  @classmethod
  def setUpClass(cls):
    cls.command = load_pr_review_command(COMMAND_PATH)

  def section(self, start, end):
    left = self.command.index(start)
    right = self.command.index(end, left)
    return self.command[left:right]

  def test_step_25_creates_each_bound_target_worktree(self):
    step = self.section("## Step 2.5:", "## Step 2.52:")
    self.assertIn("多目標逐一建立 worktree", step)
    self.assertIn("$PREPARATION_PATH", step)
    self.assertIn("target.review_root", step)
    self.assertIn("target.head", step)
    self.assertIn("target.base_ref", step)
    self.assertIn("worktree add --detach", step)
    self.assertIn("單輸入才使用", step)

  def test_step_3_builds_one_cc_dispatch_per_selected_angle(self):
    step = self.section("## Step 3:", "### Codex Review")
    self.assertIn("pr-review-cc-group-flow.py plan", step)
    self.assertIn("每個 selected CC 視角恰一筆", step)
    self.assertIn("不按 target 或 repo 複製", step)
    self.assertIn("file ownership", step)
    self.assertIn("只派 selected", step)
    self.assertIn("context-aware primary", step)
    self.assertIn("security", step)
    self.assertIn("非 CC cell", step)

  def test_step_3_shared_prompt_asks_merge_order_for_multi_target(self):
    step = self.section("#### Shared prompt to primary and general domain CC reviewers", "#### Consolidating CC-side findings")
    self.assertIn("多目標合併順序（Step 2.05 準備的多目標才加；單輸入與範圍模式 `kind: range` 不加）", step)
    self.assertIn("對方 repo 現行已上線的版本（該 repo trunk 上的程式，不是對方 PR 的 head）", step)
    self.assertIn("先比對這個組合下的結果和這個目標合併前是否完全相同", step)
    self.assertIn("只因為某個還沒開的開關、還沒做的票才暫時碰不到，就寫成 finding", step)
    self.assertIn("`MERGE_ORDER: <目標> 單獨先合不影響 — <退路寫在哪>`", step)

  def test_step_45_shares_one_repair_round_with_new_interfaces(self):
    step = self.section("## Step 4.5:", "## Step 4.6:")
    self.assertIn("new_interface", step)
    self.assertIn("pr-review-cc-group-flow.py reduce", step)
    self.assertIn("MISSED", step)
    self.assertIn("共用同一輪", step)
    self.assertIn("不重置 repair 額度", step)
    self.assertIn("completed", step)
    self.assertIn("unverified", step)
    self.assertIn("不新增整合席", step)

  def test_command_preserves_single_target_path_and_registers_exam(self):
    step = self.section("## Step 2.5:", "## Step 2.52:")
    self.assertIn("單輸入沿用原流程", step)
    head = self.command[:self.command.index("## Step 1: Parse Input")]
    self.assertIn("test_pr_review_cc_group_contract.py", head)
    self.assertIn("`~/.claude/commands/tests/test_pr_review_*.py` 全部都要跑", head)

  def test_chunked_dispatch_respects_five_concurrent_subagent_wave_cap(self):
    step3 = self.section("## Step 3:", "### Codex Review")
    self.assertNotIn("Launch all selected reviews **simultaneously**", step3)
    self.assertIn("5 concurrent background Agent calls per wave", step3)
    self.assertIn("waves of ≤ 5 concurrent background Agent calls", step3)


if __name__ == "__main__":
  unittest.main()
