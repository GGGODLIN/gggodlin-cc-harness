#!/usr/bin/env python3

import os
import unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _pr_review_contract_loader import load_pr_review_command


ROOT = Path(os.environ.get("CLAUDE_ROOT_OVERRIDE") or Path(__file__).resolve().parents[2])
COMMAND_PATH = Path(os.environ.get("PR_REVIEW_COMMAND_PATH", ROOT / "commands/pr-review.md"))


class PrReviewChannelsContractTest(unittest.TestCase):
  @classmethod
  def setUpClass(cls):
    cls.command = load_pr_review_command(COMMAND_PATH)

  def section(self, start_marker, end_marker):
    start = self.command.index(start_marker)
    end = self.command.index(end_marker, start)
    return self.command[start:end]


  def test_migration_keeps_the_three_codex_executors_as_exceptions(self):
    codex = self.section("### Codex Review", "## Step 4: Cross-Axis Verification Pass")
    verification = self.section("## Step 4.2:", "## Step 4.3:")
    for section, marker in ((codex, "codex review"), (codex, "adversarial-review"), (verification, "task --fresh")):
      with self.subTest(marker=marker):
        self.assertIn(marker, section)

  def test_head_marker_and_exam_list_register_the_ninth_exam(self):
    head = self.command[:self.command.index("## Step 1: Parse Input")]
    self.assertIn("test_pr_review_channels_contract.py", head)
    self.assertGreaterEqual(head.count("test_pr_review_channels_contract.py"), 3)


  def test_retired_web_route_is_absent_from_the_command_and_loaded_references(self):
    for marker in ("web GPT Pro", "web-gpt", "[web-Pro]", "opencli"):
      with self.subTest(marker=marker):
        self.assertNotIn(marker, self.command)
    matrix = self.section("## Step 2.98: Review Selection Matrix", "## Step 3:")
    self.assertIn("只沿用現行矩陣中的 cell，已退役的席位略過並於報告註明", matrix)
    for marker in ("pr-review-gemini-", "gemini-web-dispatch.md", "--harness agy", "ULTRA_PRO_MODEL"):
      self.assertNotIn(marker, self.command)
    for marker in ("Codex 中性", "Codex 對抗"):
      with self.subTest(marker=marker):
        self.assertIn(marker, matrix)

  def test_head_contract_note_lists_the_ninth_exam(self):
    head = self.command[:self.command.index("## Step 1: Parse Input")]
    self.assertIn("test_pr_review_channels_contract.py", head)
    self.assertIn("`~/.claude/commands/tests/test_pr_review_*.py` 全部都要跑", head)


if __name__ == "__main__":
  unittest.main()
