#!/usr/bin/env python3
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).with_name("daily-local-pending-write.py")
DATE = "2026-11-26"
# 比這輪 retro 看到的截斷（truncated 38707 chars）還長，確認腳本讀的是完整結果檔而不是通知。
LONG_BODY = "# 報告\n" + ("長段落含中文與 `code` 與 ⚠️ 警告。\n" * 2500)


class PendingWriteTest(unittest.TestCase):
  def setUp(self):
    self.tmp = tempfile.TemporaryDirectory()
    self.out = Path(self.tmp.name) / "out"
    self.out.mkdir()
    self.result_file = Path(self.tmp.name) / "task.output"

  def tearDown(self):
    self.tmp.cleanup()

  def item(self, key, body=LONG_BODY, path=None, deferred=""):
    return {"key": key, "source_path": f"/src/{key}.sh", "report_path": path or str(self.out / f"{DATE}-{key}.md"),
            "summary": "s", "report_markdown": body, "deferred_writeback": deferred}

  def run_script(self, pending, attempted=None, wrap=True, extra=(), index=None, date=DATE, raw=None):
    keys = [p.get("key") if isinstance(p, dict) else None for p in pending]
    result = {"date": DATE, "attempted": attempted if attempted is not None else [k for k in keys if isinstance(k, str)],
              "pending_index": index if index is not None else [{"key": k} for k in keys], "pending_reports": pending}
    data = {"summary": "wf", "result": result} if wrap else result
    self.result_file.write_text(raw if raw is not None else json.dumps(data, ensure_ascii=False), encoding="utf-8")
    proc = subprocess.run([sys.executable, "-I", str(SCRIPT), "--result", str(self.result_file), "--date", date,
                           "--out-dir", str(self.out), *extra], capture_output=True, text=True)
    return proc.returncode, json.loads(proc.stdout)

  def test_long_report_is_written_from_full_result_and_read_back(self):
    code, out = self.run_script([self.item("memory"), self.item("rules-size", deferred="cutoff=1")])
    self.assertEqual(code, 0)
    self.assertTrue(out["ok"])
    self.assertEqual((self.out / f"{DATE}-memory.md").read_text(encoding="utf-8"), LONG_BODY)
    self.assertGreater(out["reports"][0]["chars"], 38707)
    self.assertEqual([r["deferred_writeback"] for r in out["reports"]], [False, True])
    # 收據只有短欄位，不把正文印回 context。
    self.assertLess(len(json.dumps(out, ensure_ascii=False)), 1000)

  def test_raw_workflow_return_is_accepted(self):
    code, out = self.run_script([self.item("memory")], wrap=False)
    self.assertEqual(code, 0)
    self.assertTrue(out["ok"])

  def test_retro_2026_12_11_full_task_output_envelope(self):
    # A retro run: an ad-hoc read of this envelope hit KeyError 'pending_reports' because
    # the reports sit under "result"; the script itself must keep reading that real shape.
    pending = [self.item("memory"), self.item("wiki-candidates")]
    result = {"date": DATE, "attempted": ["memory", "wiki-candidates"],
              "pending_index": [{"key": "memory"}, {"key": "wiki-candidates"}], "pending_reports": pending}
    envelope = {"summary": "wf", "agentCount": 9, "logs": ["started"], "result": result,
                "workflowProgress": [], "totalTokens": 1, "totalToolCalls": 1}
    code, out = self.run_script(pending, raw=json.dumps(envelope, ensure_ascii=False))
    self.assertEqual(code, 0)
    self.assertTrue(out["ok"])
    self.assertEqual(out["count"], 2)
    self.assertNotIn("pending_reports", envelope)

  def test_other_date_path_is_refused_and_nothing_written(self):
    bad = self.item("memory", path=str(self.out / "2026-11-25-memory.md"))
    code, out = self.run_script([bad])
    self.assertEqual(code, 2)
    self.assertIn("this date's path", out["reports"][0]["error"])
    self.assertEqual(list(self.out.iterdir()), [])

  def test_key_not_attempted_is_refused(self):
    code, out = self.run_script([self.item("memory")], attempted=["rules-size"])
    self.assertEqual(code, 2)
    self.assertIn("not attempted", out["reports"][0]["error"])

  def test_empty_body_is_refused_and_other_reports_still_written(self):
    code, out = self.run_script([self.item("memory", body="   "), self.item("rules-size")])
    self.assertEqual(code, 2)
    self.assertFalse(out["ok"])
    self.assertIn("empty", out["reports"][0]["error"])
    self.assertTrue(out["reports"][1]["written"])

  def test_symlink_target_is_refused_and_link_target_untouched(self):
    target = Path(self.tmp.name) / "elsewhere.md"
    target.write_text("keep", encoding="utf-8")
    os.symlink(target, self.out / f"{DATE}-memory.md")
    code, out = self.run_script([self.item("memory")])
    self.assertEqual(code, 2)
    self.assertIn("symlink", out["reports"][0]["error"])
    self.assertEqual(target.read_text(encoding="utf-8"), "keep")

  def test_existing_old_file_is_replaced_not_counted_as_success(self):
    old = self.out / f"{DATE}-memory.md"
    old.write_text("舊報告", encoding="utf-8")
    code, out = self.run_script([self.item("memory")])
    self.assertEqual(code, 0)
    self.assertEqual(old.read_text(encoding="utf-8"), LONG_BODY)

  def test_dry_run_writes_nothing(self):
    code, out = self.run_script([self.item("memory")], extra=("--dry-run",))
    self.assertEqual(code, 0)
    self.assertTrue(out["reports"][0]["dry_run"])
    self.assertEqual(list(self.out.iterdir()), [])

  def test_date_with_path_parts_is_refused_before_anything_is_read(self):
    code, out = self.run_script([self.item("memory")], date="../escape")
    self.assertEqual(code, 2)
    self.assertIn("YYYY-MM-DD", out["error"])
    self.assertFalse((Path(self.tmp.name) / "escape-memory.md").exists())

  def test_key_with_trailing_newline_is_refused(self):
    code, out = self.run_script([self.item("memory\n", path=str(self.out / f"{DATE}-memory\n.md"))], attempted=["memory"])
    self.assertEqual(code, 2)
    self.assertIn("invalid key", out["reports"][0]["error"])

  def test_attempted_as_string_is_refused(self):
    code, out = self.run_script([self.item("m")], attempted="memory")
    self.assertEqual(code, 2)
    self.assertIn("attempted", out["error"])

  def test_non_text_body_fails_that_item_and_continues(self):
    code, out = self.run_script([self.item("memory", body=42), self.item("rules-size")])
    self.assertEqual(code, 2)
    self.assertIn("not text", out["reports"][0]["error"])
    self.assertTrue(out["reports"][1]["written"])

  def test_lone_surrogate_body_fails_that_item_and_continues(self):
    raw = json.dumps({"result": {"date": DATE, "attempted": ["memory", "rules-size"],
                                 "pending_index": [{"key": "memory"}, {"key": "rules-size"}],
                                 "pending_reports": [self.item("memory", body="x"), self.item("rules-size")]}},
                     ensure_ascii=True).replace('"report_markdown": "x"', '"report_markdown": "x\\ud800"', 1)
    code, out = self.run_script([], raw=raw)
    self.assertEqual(code, 2)
    self.assertIn("UTF-8", out["reports"][0]["error"])
    self.assertTrue(out["reports"][1]["written"])

  def test_duplicate_key_writes_first_only_and_fails(self):
    code, out = self.run_script([self.item("memory", body="一"), self.item("memory", body="二")])
    self.assertEqual(code, 2)
    self.assertTrue(out["reports"][0]["written"])
    self.assertIn("duplicate", out["reports"][1]["error"])
    self.assertEqual((self.out / f"{DATE}-memory.md").read_text(encoding="utf-8"), "一")

  def test_index_that_disagrees_with_reports_is_refused(self):
    code, out = self.run_script([self.item("memory")], index=[{"key": "memory"}, {"key": "rules-size"}])
    self.assertEqual(code, 2)
    self.assertIn("pending_index", out["error"])
    self.assertEqual(list(self.out.iterdir()), [])

  def test_crlf_body_is_kept_byte_for_byte(self):
    body = "第一行\r\n第二行\r\n"
    code, out = self.run_script([self.item("memory", body=body)])
    self.assertEqual(code, 0)
    self.assertEqual((self.out / f"{DATE}-memory.md").read_bytes(), body.encode("utf-8"))

  def test_date_mismatch_is_refused(self):
    self.result_file.write_text(json.dumps({"result": {"date": "2026-11-25", "pending_reports": []}}), encoding="utf-8")
    proc = subprocess.run([sys.executable, "-I", str(SCRIPT), "--result", str(self.result_file), "--date", DATE,
                           "--out-dir", str(self.out)], capture_output=True, text=True)
    self.assertEqual(proc.returncode, 2)
    self.assertIn("differs", json.loads(proc.stdout)["error"])


if __name__ == "__main__":
  unittest.main()
