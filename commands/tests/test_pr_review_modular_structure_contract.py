#!/usr/bin/env python3
"""Contract test for pr-review.md progressive-disclosure modular structure."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _pr_review_contract_loader import (
    list_referenced_modules,
    load_pr_review_command,
    resolve_ref_dir,
)

ROOT = Path(os.environ.get("CLAUDE_ROOT_OVERRIDE", Path(__file__).resolve().parents[2]))
COMMAND_PATH = Path(os.environ.get("PR_REVIEW_COMMAND_PATH", ROOT / "commands/pr-review.md"))

EXPECTED_MODULES = [
    "multi-target-prep.md",
    "formal-spec-gate.md",
    "multi-target-finalize.md",
    "cc-dispatch.md",
    "codex-dispatch.md",
    "gemini-web-dispatch.md",
    "cross-axis-verification.md",
    "multi-target-group-report.md",
    "report-template.md",
]

MAIN_MAX_BYTES = 75_000


class PrReviewModularStructureContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.main_text = COMMAND_PATH.read_text(encoding="utf-8")
        cls.ref_dir = resolve_ref_dir(COMMAND_PATH)
        cls.referenced = list_referenced_modules(cls.main_text)

    def test_main_entry_stays_under_size_budget(self):
        sz = len(self.main_text.encode("utf-8"))
        self.assertLessEqual(
            sz,
            MAIN_MAX_BYTES,
            f"pr-review.md main entry bloated to {sz} B (budget {MAIN_MAX_BYTES} B)",
        )

    def test_referenced_modules_match_expected_order_without_duplicates(self):
        self.assertEqual(self.referenced, EXPECTED_MODULES)
        self.assertEqual(len(self.referenced), len(set(self.referenced)))

    def test_every_referenced_module_exists_and_no_orphan_files(self):
        self.assertTrue(self.ref_dir.is_dir(), f"Missing ref dir: {self.ref_dir}")
        on_disk = sorted(p.name for p in self.ref_dir.glob("*.md"))
        self.assertEqual(on_disk, sorted(EXPECTED_MODULES))
        for name in EXPECTED_MODULES:
            body = (self.ref_dir / name).read_text(encoding="utf-8").strip()
            self.assertGreater(len(body), 500, f"Module unexpectedly tiny/empty: {name}")

    def test_combined_expansion_succeeds_and_preserves_step_order(self):
        combined = load_pr_review_command(COMMAND_PATH)
        markers = [
            "## Step 1: Parse Input",
            "## Step 2: Fetch PR Data",
            "## Step 2.05:",
            "## Step 2.06:",
            "## Step 2.1:",
            "## Step 2.5:",
            "## Step 2.6:",
            "## Step 2.65:",
            "## Step 2.98:",
            "### 2.98.1",
            "## Step 3: Dispatch Dual Reviews",
            "### CC Review (Multi-Agent Routing)",
            "### Codex Review",
            "### Gemini Pro / Flash Review",
            "## Step 4: Cross-Axis Verification Pass",
            "### Step 4.1:",
            "### Step 4.2:",
            "## Step 4.3:",
            "## Step 4.5:",
            "## Step 4.8:",
            "## Step 4.9:",
            "## Step 5: Compile Comparison Report",
            "### Report Structure",
            "## Step 6: Output",
            "## Step 6.5:",
            "## Step 7: Cleanup",
            "## Step 8: Optional",
        ]
        prev = -1
        for m in markers:
            pos = combined.find(m)
            self.assertGreater(pos, prev, f"Marker out of order or missing: {m}")
            prev = pos

    def test_directives_placed_under_expected_main_sections(self):
        expected_anchors = [
            ("## Step 2: Fetch PR Data", "multi-target-prep.md"),
            ("## Step 2.5:", "formal-spec-gate.md"),
            ("## Step 2.98:", "multi-target-finalize.md"),
            ("### CC Review (Multi-Agent Routing)", "cc-dispatch.md"),
            ("## Step 3: Dispatch Dual Reviews", "codex-dispatch.md"),
            ("## Step 3: Dispatch Dual Reviews", "gemini-web-dispatch.md"),
            ("## Step 4: Cross-Axis Verification Pass", "cross-axis-verification.md"),
            ("## Step 4.7:", "multi-target-group-report.md"),
            ("## Step 5: Compile Comparison Report", "report-template.md"),
        ]
        prev_dir_pos = -1
        for section, mod in expected_anchors:
            sec_pos = self.main_text.find(section)
            dir_token = f"`Read ~/.claude/references/pr-review/{mod}`"
            dir_pos = self.main_text.find(dir_token)
            self.assertGreater(sec_pos, -1, f"Missing section: {section}")
            self.assertGreater(dir_pos, sec_pos, f"{mod} directive must appear after {section}")
            self.assertGreater(dir_pos, prev_dir_pos, f"{mod} directive out of order")
            prev_dir_pos = dir_pos

    def test_loader_negative_cases_and_fence_isolation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cmd_dir = root / "commands"
            ref_dir = root / "references" / "pr-review"
            cmd_dir.mkdir(parents=True)
            ref_dir.mkdir(parents=True)
            cmd = cmd_dir / "pr-review.md"

            with mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop("PR_REVIEW_REF_DIR", None)
                self.assertEqual(resolve_ref_dir(cmd), ref_dir.resolve())

                # 1. Missing referenced module fails closed
                cmd.write_text(
                    "# Test\n> **按需載入**：測試 → `Read ~/.claude/references/pr-review/missing.md`\n",
                    encoding="utf-8",
                )
                with self.assertRaises(AssertionError):
                    load_pr_review_command(cmd)

                # 2. Empty module fails closed
                (ref_dir / "empty.md").write_text("   \n", encoding="utf-8")
                cmd.write_text(
                    "# Test\n> **按需載入**：測試 → `Read ~/.claude/references/pr-review/empty.md`\n",
                    encoding="utf-8",
                )
                with self.assertRaises(AssertionError):
                    load_pr_review_command(cmd)

                # 3. Duplicate directive fails closed
                (ref_dir / "ok.md").write_text("hello body\n", encoding="utf-8")
                cmd.write_text(
                    "# Test\n"
                    "> **按需載入**：一 → `Read ~/.claude/references/pr-review/ok.md`\n"
                    "> **按需載入**：二 → `Read ~/.claude/references/pr-review/ok.md`\n",
                    encoding="utf-8",
                )
                with self.assertRaises(AssertionError):
                    load_pr_review_command(cmd)

                # 4. Directives inside fenced code blocks or HTML comments are ignored
                cmd.write_text(
                    "# Test\n"
                    "```markdown\n"
                    "> **按需載入**：範例 → `Read ~/.claude/references/pr-review/missing.md`\n"
                    "```\n"
                    "<!--\n"
                    "> **按需載入**：註解 → `Read ~/.claude/references/pr-review/missing.md`\n"
                    "-->\n"
                    "> **按需載入**：正文 → `Read ~/.claude/references/pr-review/ok.md`\n",
                    encoding="utf-8",
                )
                self.assertEqual(list_referenced_modules(cmd.read_text(encoding="utf-8")), ["ok.md"])
                expanded = load_pr_review_command(cmd)
                self.assertIn("hello body", expanded)


if __name__ == "__main__":
    unittest.main()
