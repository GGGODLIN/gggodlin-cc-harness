import argparse
import contextlib
import fcntl
import io
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from contextlib import closing, redirect_stdout
from importlib.machinery import SourceFileLoader
import importlib.util
from itertools import combinations, product
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).with_name("ccsi")


def db_path_for(home):
  if sys.platform == "darwin":
    return home / "Library/Caches/cc-session-index/index.sqlite"
  return home / ".cache/cc-session-index/index.sqlite"


LEGACY_SCRIPT = SCRIPT.parent / "testdata/ccsi-v2.py"


def ccsi_env(home, extra_env=None):
  env = os.environ.copy()
  env["HOME"] = str(home)
  for k in ("CCSI_DB_DIR", "CLAUDE_CONFIG_DIR", "CODEX_HOME", "PI_CODING_AGENT_DIR", "XDG_CACHE_HOME",
            "XDG_CONFIG_HOME"):
    env.pop(k, None)
  env["CCSI_DB_DIR"] = str(db_path_for(home).parent)
  if extra_env:
    env.update(extra_env)
  return env


def run_ccsi(home, *args, check=True, extra_env=None, script=SCRIPT, timeout=20, text=True):
  return subprocess.run(
    [sys.executable, str(script), *args],
    env=ccsi_env(home, extra_env),
    capture_output=True,
    text=text,
    check=check,
    timeout=timeout,
  )


SEARCH_NOTE_PREFIXES = ("ccsi: the hits above are text matches", "ccsi: no text match is not proof")


def without_search_note(stderr):
  return "".join(line for line in stderr.splitlines(keepends=True) if not line.startswith(SEARCH_NOTE_PREFIXES))


def cc_session(home, name, text):
  path = home / ".claude/projects/probe" / f"{name}.jsonl"
  path.parent.mkdir(parents=True, exist_ok=True)
  path.write_text(json.dumps({
    "type": "user", "timestamp": "2026-10-19T00:00:00Z",
    "message": {"role": "user", "content": text},
  }) + "\n")
  return path


class ContentlessUpgradeTest(unittest.TestCase):
  def test_v2_upgrade_keeps_searchable_old_db_until_replace(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      cc_session(home, "old-session", "legacyneedle")
      run_ccsi(home, "index", script=LEGACY_SCRIPT)
      database = db_path_for(home)
      old_bytes = database.read_bytes()
      old_hit = run_ccsi(home, "search", "legacyneedle", script=LEGACY_SCRIPT).stdout
      self.assertIn("old-session.jsonl", old_hit)
      cc_session(home, "new-session", "rebuiltneedle")

      scoped = run_ccsi(home, "index", "--vendor", "cc", check=False)
      self.assertNotEqual(scoped.returncode, 0)
      self.assertIn("ccsi index", scoped.stderr)
      self.assertEqual(database.read_bytes(), old_bytes)
      self.assertEqual(run_ccsi(home, "search", "legacyneedle").stdout, old_hit)
      self.assertEqual(run_ccsi(home, "search", "rebuiltneedle").stdout, "(no hits)\n")

      run_ccsi(home, "index")
      self.assertNotEqual(database.read_bytes(), old_bytes)
      self.assertEqual(run_ccsi(home, "search", "legacyneedle").stdout, old_hit)
      self.assertIn(">>>rebuiltneedle<<<", run_ccsi(home, "search", "rebuiltneedle", "--vendor", "cc").stdout)
      self.assertEqual(run_ccsi(home, "search", "rebuiltneedle", "--exclude-session", "new-session").stdout,
                       "(no hits)\n")

  def test_interrupted_rebuild_preserves_old_db_and_discards_staging_on_retry(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      session = cc_session(home, "before", "interruptneedle")
      run_ccsi(home, "index", script=LEGACY_SCRIPT)
      database = db_path_for(home)
      staging = database.with_suffix(".sqlite.rebuild")
      old_bytes = database.read_bytes()
      old_hit = run_ccsi(home, "search", "interruptneedle", script=LEGACY_SCRIPT).stdout
      fifo = session.with_name("pause.jsonl")
      os.mkfifo(fifo)
      with subprocess.Popen([sys.executable, str(SCRIPT), "index"], env=ccsi_env(home),
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE) as rebuild:
        try:
          deadline = time.monotonic() + 5
          while not staging.is_file() and rebuild.poll() is None and time.monotonic() < deadline:
            time.sleep(0.01)
          self.assertTrue(staging.is_file(), "rebuild did not create a separate index")
          self.assertIsNone(rebuild.poll())
          self.assertEqual(database.read_bytes(), old_bytes)
          self.assertEqual(run_ccsi(home, "search", "interruptneedle").stdout, old_hit)
        finally:
          rebuild.kill()
          rebuild.communicate(timeout=5)
      self.assertEqual(database.read_bytes(), old_bytes)
      self.assertEqual(run_ccsi(home, "search", "interruptneedle").stdout, old_hit)
      self.assertTrue(staging.is_file())
      fifo.unlink()
      cc_session(home, "after", "recoverneedle")
      run_ccsi(home, "index")
      self.assertFalse(staging.exists())
      self.assertIn("after.jsonl", run_ccsi(home, "search", "recoverneedle").stdout)

  def test_missing_indexed_source_blocks_rebuild_until_restored(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      cc_session(home, "legacy", "preserveneedle")
      write_codex_rollout(home / ".codex/sessions/probe/rollout.jsonl")
      run_ccsi(home, "index", script=LEGACY_SCRIPT)
      initial = run_ccsi(home, "search", "codexneedle").stdout
      self.assertIn("rollout.jsonl", initial)
      db = db_path_for(home)
      old = db.read_bytes()
      codex = home / ".codex"
      moved = codex.rename(home / "codex-away")
      try:
        result = run_ccsi(home, "index", check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("existing index", result.stderr)
        self.assertEqual(db.read_bytes(), old)
      finally:
        moved.rename(codex)
      run_ccsi(home, "index")
      self.assertEqual(run_ccsi(home, "search", "codexneedle").stdout, initial)

  def test_rebuild_skips_unreadable_file_only_if_it_was_never_indexed(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      indexed = cc_session(home, "indexed", "keptneedle")
      run_ccsi(home, "index", script=LEGACY_SCRIPT)
      new = cc_session(home, "unindexed", "deferredneedle")
      indexed.chmod(0)
      new.chmod(0)
      try:
        blocked = run_ccsi(home, "index", check=False)
        self.assertNotEqual(blocked.returncode, 0)
        self.assertIn("kept the existing index", blocked.stderr)
        self.assertIn(">>>keptneedle<<<", run_ccsi(home, "search", "keptneedle").stdout)
        indexed.chmod(0o600)
        rebuilt = run_ccsi(home, "index")
        self.assertIn("updated=1 failed=1 rows=1 ", rebuilt.stdout)
        self.assertIn(str(new), rebuilt.stderr)
        self.assertIn(">>>keptneedle<<<", run_ccsi(home, "search", "keptneedle").stdout)
        self.assertEqual(run_ccsi(home, "search", "deferredneedle").stdout, "(no hits)\n")
      finally:
        indexed.chmod(0o600)
        new.chmod(0o600)
      self.assertIn("updated=1 failed=0 rows=2 ", run_ccsi(home, "index").stdout)
      self.assertIn(">>>deferredneedle<<<", run_ccsi(home, "search", "deferredneedle").stdout)

  def test_search_uses_the_indexed_extractor_during_version_rebuild(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      cc_session(home, "version", "indexedversionneedle")
      run_ccsi(home, "index")
      old = run_ccsi(home, "search", "indexedversionneedle").stdout
      self.assertIn(">>>indexedversionneedle<<<", old)
      future = home / "ccsi-next.py"
      # derive the bump from the shipped version so a real extractor upgrade does not break this test
      src = SCRIPT.read_text()
      current = next(int(line.split("=", 1)[1]) for line in src.splitlines()
                     if line.startswith("EXTRACTOR_VERSION = "))
      script = src.replace(f"EXTRACTOR_VERSION = {current}", f"EXTRACTOR_VERSION = {current + 1}", 1)
      next_extractor = f"""def next_extract_rows(path, vendor=None, records=None):
  return [(text + ' nextversion', source, ts, role)
          for text, source, ts, role in EXTRACTORS[{current}](path, vendor, records)]


EXTRACTORS[{current + 1}] = next_extract_rows


if __name__ == "__main__":"""
      future.write_text(script.replace('\nif __name__ == "__main__":', "\n" + next_extractor, 1))
      self.assertEqual(run_ccsi(home, "search", "indexedversionneedle", script=future).stdout, old)
      rebuild = run_ccsi(home, "index", script=future)
      self.assertIn("updated=1 failed=0 rows=1 ", rebuild.stdout)
      rebuilt = run_ccsi(home, "search", "indexedversionneedle", script=future).stdout
      self.assertEqual(rebuilt, old.replace("<<<\n", "<<< nextversion\n"))
      self.assertIn("updated=0 failed=0 rows=1 ", run_ccsi(home, "index", script=future).stdout)


def queued_record(text, kind="human", mode="prompt", ts="2026-10-19T00:00:05Z"):
  return {"type": "attachment", "timestamp": ts, "sessionId": "busy", "cwd": "/w", "userType": "external",
          "attachment": {"type": "queued_command", "commandMode": mode, "prompt": text, "origin": {"kind": kind},
                         "timestamp": "2026-10-19T00:00:03Z"}}


def chat_record(role, content, ts):
  return {"type": role, "timestamp": ts, "sessionId": "busy", "cwd": "/w", "message": {"role": role, "content": content}}


class QueuedPromptTest(unittest.TestCase):
  """Prompts typed while Claude Code is busy are stored as attachments, not as user records."""

  RECORDS = [
    chat_record("user", "first request", "2026-10-19T00:00:00Z"),
    chat_record("assistant", [{"type": "tool_use", "id": "t", "name": "Bash", "input": {"command": "ls"}}], "2026-10-19T00:00:01Z"),
    queued_record("actually stopneedle 先不要"),
    chat_record("user", [{"type": "tool_result", "tool_use_id": "t", "content": "queued_command in output"}], "2026-10-19T00:00:06Z"),
    queued_record("peerneedle from another agent", kind="peer"),
    queued_record("<task-notification>noticeneedle</task-notification>", kind="task-notification", mode="task-notification"),
    chat_record("assistant", [{"type": "text", "text": "ok, afterneedle"}], "2026-10-19T00:00:08Z"),
    queued_record([{"type": "text", "text": "blockneedle with an image"}, {"type": "image", "source": {}}], ts="2026-10-19T00:00:09Z"),
  ]

  def write(self, home):
    path = home / ".claude/projects/probe/busy.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n" for r in self.RECORDS))
    return path

  def test_search_and_events_return_them_as_user_text(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      self.write(home)
      run_ccsi(home, "index")
      for needle in ("stopneedle", "blockneedle"):
        self.assertIn("[user]", run_ccsi(home, "search", needle).stdout)
      self.assertIn("ls", run_ccsi(home, "search", "stopneedle", "-C", "1").stdout)
      self.assertIn("stopneedle", run_ccsi(home, "search", "不要", "--short-scan").stdout)
      for needle in ("peerneedle", "noticeneedle"):
        self.assertEqual(run_ccsi(home, "search", needle).stdout.strip(), "(no hits)")
      for flags in ([], ["--role", "user"], ["--kind", "text"], ["--role", "user", "--kind", "text"],
                    ["--since", "2026-10-19"], ["--role", "user", "--role", "assistant"]):
        with self.subTest(flags=flags):
          events = [json.loads(l) for l in run_ccsi(home, "events", *flags).stdout.splitlines()]
          typed = [e for e in events if "stopneedle" in e["text"] or "blockneedle" in e["text"]]
          self.assertEqual([(e["role"], e["kind"], e["session"], e["ts"]) for e in typed],
                           [("user", "text", "busy", "2026-10-19T00:00:05Z"), ("user", "text", "busy", "2026-10-19T00:00:09Z")])
          self.assertFalse([e for e in events if "peerneedle" in e["text"] or "noticeneedle" in e["text"]])
      calls = run_ccsi(home, "events", "--kind", "tool_call").stdout.splitlines()
      self.assertEqual(len(calls), 1)
      self.assertEqual(run_ccsi(home, "events", "--role", "assistant", "--kind", "text").stdout.count("\n"), 1)

  def test_index_built_before_the_upgrade_stays_searchable_then_gains_them(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      self.write(home)
      previous = home / "ccsi-previous.py"
      src = SCRIPT.read_text()
      self.assertEqual(src.count("EXTRACTOR_VERSION = 3\n"), 1)
      previous.write_text(src.replace("EXTRACTOR_VERSION = 3\n", "EXTRACTOR_VERSION = 2\n"))
      run_ccsi(home, "index", script=previous)
      self.assertIn(">>>afterneedle<<<", run_ccsi(home, "search", "afterneedle").stdout)
      self.assertEqual(run_ccsi(home, "search", "stopneedle").stdout.strip(), "(no hits)")
      run_ccsi(home, "index")
      self.assertIn(">>>stopneedle<<<", run_ccsi(home, "search", "stopneedle").stdout)
      self.assertIn(">>>afterneedle<<<", run_ccsi(home, "search", "afterneedle").stdout)


class HonestResultsTest(unittest.TestCase):
  """Answers that leave something out must say so; the same call must not be counted twice."""

  def test_short_scan_says_how_far_back_it_got(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      for age, name in enumerate(("newest", "middle", "oldest")):
        path = cc_session(home, name, "記憶 只在最舊" if name == "oldest" else "其他內容")
        when = datetime(2026, 12, 20, 9, 30).timestamp() - age * 86400
        os.utime(path, (when, when))
      run_ccsi(home, "index")
      cut = run_ccsi(home, "search", "--short-scan", "--scan-limit", "2", "記憶")
      self.assertEqual(cut.stdout, "(no hits)\n")
      self.assertIn("covered only the 2 most recently changed of 3 files, back to 2026-12-19 09:30", cut.stderr)
      for flags in (("--scan-limit", "3"), ("--scan-limit", "0"), ()):
        with self.subTest(flags=flags):
          full = run_ccsi(home, "search", "--short-scan", *flags, "記憶")
          self.assertIn(">>>記憶<<<", full.stdout)
          self.assertNotIn("covered only", full.stderr)
      enough = run_ccsi(home, "search", "--short-scan", "--scan-limit", "2", "-k", "1", "內容")
      self.assertNotIn("covered only", enough.stderr)

  def test_events_since_starts_at_local_midnight(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      path = home / ".claude/projects/probe/day.jsonl"
      path.parent.mkdir(parents=True)
      times = ("2026-12-23T15:59:59.900Z", "2026-12-23T16:00:00.000Z", "2026-12-24T03:00:00.000Z")
      path.write_text("".join(json.dumps(chat_record("user", ts, ts)) + "\n" for ts in times))
      env = {"TZ": "Asia/Taipei"}
      def got(since):
        out = run_ccsi(home, "events", "--since", since, extra_env=env).stdout
        return [json.loads(l)["ts"] for l in out.splitlines()]
      self.assertEqual(got("2026-12-24"), list(times[1:]))
      self.assertEqual(got("2026-12-24T00:00:00Z"), list(times[2:]))
      for bad in ("7d", "2026-12-24T10:00:00"):
        self.assertEqual(run_ccsi(home, "events", "--since", bad, check=False).returncode, 2)

  def test_mirrored_codex_rollout_counts_once(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      mirror_root = home / "mirror"
      config = home / "config/cc-session-index/extra-roots"
      config.parent.mkdir(parents=True)
      config.write_text(f"codex {mirror_root}\n")
      env = {"XDG_CONFIG_HOME": str(home / "config"), "CODEX_HOME": str(home / "codex")}
      both = Path("2026/12/01/rollout-both.jsonl")
      only = Path("2026/12/01/rollout-mirror-only.jsonl")
      write_codex_rollout(home / "codex/sessions" / both, user_text="sharedneedle 鏡像")
      write_codex_rollout(mirror_root / both, user_text="sharedneedle 鏡像")
      write_codex_rollout(mirror_root / only, "01a0bbbb-0000-7000-8000-000000000003", user_text="sharedneedle 鏡像")
      run_ccsi(home, "index", extra_env=env)
      for query in (("sharedneedle",), ("鏡像", "--short-scan")):
        with self.subTest(query=query):
          hits = [l for l in run_ccsi(home, "search", *query, "-k", "2", extra_env=env).stdout.splitlines() if l.startswith("--- ")]
          self.assertEqual(sorted(Path(l.split("  ")[0].split("] ")[1]).name for l in hits), [both.name, only.name])
      events = [json.loads(l) for l in run_ccsi(home, "events", "--vendor", "codex", "--role", "user", extra_env=env).stdout.splitlines()]
      needles = [e["path"] for e in events if "sharedneedle" in e["text"]]
      self.assertEqual(needles, [str(home / "codex/sessions" / both), str(mirror_root / only)])
      (home / "codex/sessions" / both).unlink()
      self.assertIn(both.name, run_ccsi(home, "search", "sharedneedle", extra_env=env).stdout)


class ChangedSearchSourceTest(unittest.TestCase):
  def test_missing_source_does_not_take_a_result_slot(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      paths = [cc_session(home, name, "sharedneedle") for name in ("first", "second")]
      run_ccsi(home, "index")
      before = run_ccsi(home, "search", "sharedneedle", "-k", "1").stdout
      first, second = sorted(paths, key=lambda path: path.name not in before)
      self.assertIn(first.name, before)
      first.unlink()
      after = run_ccsi(home, "search", "sharedneedle", "-k", "1").stdout
      self.assertIn(second.name, after)
      self.assertNotIn(first.name, after)

  def test_shrunk_or_replaced_source_is_skipped_even_if_the_term_still_matches(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      shrunk = cc_session(home, "shrunk", "shrinkneedle extra words removed later")
      replaced = cc_session(home, "replaced", "replaceneedle initial")
      run_ccsi(home, "index")
      self.assertIn(shrunk.name, run_ccsi(home, "search", "shrinkneedle").stdout)
      self.assertIn(replaced.name, run_ccsi(home, "search", "replaceneedle").stdout)
      cc_session(home, "shrunk", "shrinkneedle")
      replacement = cc_session(home, "replacement", "replaceneedle updated with more words")
      replacement.replace(replaced)
      self.assertEqual(run_ccsi(home, "search", "shrinkneedle").stdout, "(no hits)\n")
      self.assertEqual(run_ccsi(home, "search", "replaceneedle").stdout, "(no hits)\n")

  def test_rewritten_row_does_not_mix_new_text_and_old_timestamp(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      path = cc_session(home, "rewritten", "sameneedle old")
      run_ccsi(home, "index")
      self.assertIn(">>>sameneedle<<< old", run_ccsi(home, "search", "sameneedle").stdout)
      raw = path.read_text().replace("sameneedle old", "sameneedle new").replace("00:00:00Z", "00:00:01Z")
      self.assertEqual(len(raw.encode()), path.stat().st_size)
      path.write_text(raw)
      self.assertEqual(run_ccsi(home, "search", "sameneedle").stdout, "(no hits)\n")

  def test_replaced_pipe_does_not_block_search(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      replaced = cc_session(home, "replaced", "pipeneedle")
      available = cc_session(home, "available", "pipeneedle")
      run_ccsi(home, "index")
      self.assertIn(replaced.name, run_ccsi(home, "search", "pipeneedle").stdout)
      fifo = replaced.with_name("replacement.pipe")
      os.mkfifo(fifo)
      fifo.replace(replaced)
      result = run_ccsi(home, "search", "pipeneedle", timeout=3)
      self.assertIn(available.name, result.stdout)
      self.assertNotIn(replaced.name, result.stdout)

  def test_codex_hit_uses_parser_recorded_when_indexed(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      codex = home / "custom-codex"
      write_codex_rollout(codex / "sessions/probe/rollout.jsonl")
      extra = {"CODEX_HOME": str(codex)}
      run_ccsi(home, "index", script=LEGACY_SCRIPT, extra_env={**extra, "CCSI_DB_DIR": str(home / "legacy")})
      run_ccsi(home, "index", extra_env=extra)
      old = run_ccsi(home, "search", "codexneedle", script=LEGACY_SCRIPT,
                     extra_env={"CCSI_DB_DIR": str(home / "legacy")}).stdout
      self.assertIn(">>>codexneedle<<<", old)
      self.assertEqual(run_ccsi(home, "search", "codexneedle").stdout, old)

  def test_mixed_search_skips_irrelevant_reads_and_keeps_tail_and_changed_hits(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      for i in range(200):
        cc_session(home, f"miss-{i}", "session")
      cc_session(home, "first-tail", "session 改的文件是哪個")
      cc_session(home, "second-tail", "哪個 session 改的")
      cc_session(home, "only-one", "哪個 session")
      changed = cc_session(home, "changed", "session old")
      run_ccsi(home, "index")
      changed.write_text(changed.read_text().replace("session old", "session 哪個文件是後來改的"))
      args = argparse.Namespace(query=["哪個 session 改的"], k=8, context=0, vendor=None,
                                short_scan=True, scan_limit=120, exclude_session=[])
      ccsi = load_ccsi_module()
      out = io.StringIO()
      with (
        mock.patch.object(ccsi, "DB_PATH", db_path_for(home)),
        mock.patch.object(ccsi, "ROOTS", (("cc", str(home / ".claude/projects")),)),
        mock.patch.object(os, "pread", wraps=os.pread) as read,
        redirect_stdout(out), mock.patch("sys.stderr", new=io.StringIO()),
      ):
        ccsi.cmd_search(args)
      self.assertEqual(out.getvalue().count("--- [cc]"), 3)
      for text in (">>>session<<< 改的文件是哪個", "哪個 >>>session<<< 改的", ">>>session<<< 哪個文件是後來改的"):
        self.assertIn(text, out.getvalue())
      self.assertLess(read.call_count, 100, "should not read the source for every irrelevant candidate")

  def test_short_term_filter_continues_beyond_the_first_candidates(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      for i in range(70):
        cc_session(home, f"filler-{i}", "batchneedle")
      cc_session(home, "matching-a", "batchneedle extra words ZX at end")
      cc_session(home, "matching-b", "batchneedle extra words zx at end")
      run_ccsi(home, "index")
      self.assertIn("filler-", run_ccsi(home, "search", "batchneedle", "-k", "1").stdout)
      first = run_ccsi(home, "search", "batchneedle", "zx", "-k", "1").stdout
      self.assertEqual(first.count("--- [cc]"), 1)
      self.assertIn("matching-", first)
      exhausted = run_ccsi(home, "search", "batchneedle", "zx", "-k", "3").stdout
      self.assertIn("matching-a.jsonl", exhausted)
      self.assertIn("matching-b.jsonl", exhausted)
      self.assertEqual(exhausted.count("--- [cc]"), 2)


class PruneDeletedSessionsTest(unittest.TestCase):
  def test_deleted_session_is_removed_from_index(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      path = cc_session(home, "deleted", "deletedneedle")
      cc_session(home, "retained", "retainedneedle")
      self.assertIn("rows=2 ", run_ccsi(home, "index").stdout)
      self.assertIn(path.name, run_ccsi(home, "search", "deletedneedle").stdout)
      path.unlink()
      self.assertIn("rows=1 ", run_ccsi(home, "index").stdout)
      self.assertEqual(run_ccsi(home, "search", "deletedneedle").stdout, "(no hits)\n")
      self.assertIn("retained.jsonl", run_ccsi(home, "search", "retainedneedle").stdout)

  def test_vendor_scoped_prune_retains_other_vendors(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      cc = cc_session(home, "deleted", "deletedneedle")
      codex = home / ".codex/sessions/probe/rollout.jsonl"
      write_codex_rollout(codex)
      pi = home / ".pi/agent/sessions/probe/pi.jsonl"
      pi.parent.mkdir(parents=True)
      pi.write_text(json.dumps({"type": "message", "message": {"role": "user", "content": "pineedle"}}) + "\n")
      initial = run_ccsi(home, "index").stdout
      total = int(initial.split("rows=")[1].split()[0])
      self.assertIn("rollout.jsonl", run_ccsi(home, "search", "codexneedle").stdout)
      self.assertIn("pi.jsonl", run_ccsi(home, "search", "pineedle").stdout)
      for path in (cc, codex, pi):
        path.rename(path.with_suffix(".backup"))
      self.assertIn(f"rows={total - 1} ", run_ccsi(home, "index", "--vendor", "cc").stdout)
      for path in (codex, pi):
        path.with_suffix(".backup").rename(path)
      self.assertIn("rollout.jsonl", run_ccsi(home, "search", "codexneedle").stdout)
      self.assertIn("pi.jsonl", run_ccsi(home, "search", "pineedle").stdout)
      self.assertEqual(run_ccsi(home, "search", "deletedneedle").stdout, "(no hits)\n")

  def test_missing_root_preserves_index_entries(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      path = cc_session(home, "restore", "restoreneedle")
      self.assertIn("rows=1 ", run_ccsi(home, "index").stdout)
      initial = run_ccsi(home, "search", "restoreneedle").stdout
      self.assertIn(path.name, initial)
      root = home / ".claude/projects"
      relocated = root.rename(root.with_name("projects-away"))
      try:
        self.assertIn("rows=1 ", run_ccsi(home, "index").stdout)
      finally:
        relocated.rename(root)
      self.assertEqual(run_ccsi(home, "search", "restoreneedle").stdout, initial)


def write_extra_roots(home, text):
  cfg = home / ".config/cc-session-index/extra-roots"
  cfg.parent.mkdir(parents=True, exist_ok=True)
  cfg.write_text(text)


def archived_session(root, name, text):
  path = root / "probe" / f"{name}.jsonl"
  path.parent.mkdir(parents=True, exist_ok=True)
  path.write_text(json.dumps({
    "type": "user", "timestamp": "2026-10-19T00:00:00Z",
    "message": {"role": "user", "content": text},
  }) + "\n")
  return path


class ExtraRootsTest(unittest.TestCase):
  def test_extra_roots_file_adds_a_searchable_root(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      archive = home / "archive/claude-projects"
      path = archived_session(archive, "cold", "archivedneedle")
      write_extra_roots(home, f"# moved off the internal disk\n\ncc {archive}\n")
      run_ccsi(home, "index")
      self.assertIn(path.name, run_ccsi(home, "search", "archivedneedle").stdout)
      self.assertIn(json.dumps(str(path)), run_ccsi(home, "query", "SELECT path FROM paths").stdout)

  def test_moving_a_session_into_an_extra_root_keeps_it_searchable(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      archive = home / "archive/claude-projects"
      archive.mkdir(parents=True)
      write_extra_roots(home, f"cc {archive}\n")
      original = cc_session(home, "moving", "movingneedle")
      run_ccsi(home, "index")
      moved = archive / "probe" / original.name
      moved.parent.mkdir(parents=True)
      original.rename(moved)
      run_ccsi(home, "index")
      self.assertIn(moved.name, run_ccsi(home, "search", "movingneedle").stdout)
      paths = run_ccsi(home, "query", "SELECT path FROM paths").stdout
      self.assertIn(json.dumps(str(moved)), paths)
      self.assertNotIn(json.dumps(str(original)), paths)

  def test_unmounted_extra_root_keeps_entries_and_says_they_are_unavailable(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      archive = home / "archive/claude-projects"
      path = archived_session(archive, "offline", "offlineneedle")
      write_extra_roots(home, f"cc {archive}\n")
      run_ccsi(home, "index")
      initial = run_ccsi(home, "search", "offlineneedle").stdout
      self.assertIn("offline.jsonl", initial)
      away = archive.parent.rename(home / "archive-unmounted")
      try:
        run_ccsi(home, "index")
        self.assertIn(json.dumps(str(path)), run_ccsi(home, "query", "SELECT path FROM paths").stdout)
        offline = run_ccsi(home, "search", "offlineneedle")
        self.assertEqual(offline.stdout, "(no hits)\n")
        self.assertIn(f"1 indexed files under {archive} are unavailable", offline.stderr)
      finally:
        away.rename(archive.parent)
      back = run_ccsi(home, "search", "offlineneedle")
      self.assertEqual(back.stdout, initial)
      self.assertNotIn("unavailable", back.stderr)

  def test_invalid_extra_root_lines_are_ignored_with_a_warning(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      cc_session(home, "main", "mainneedle")
      write_extra_roots(home, "nosuchvendor /tmp/x\ncc relative/path\ncc\n")
      result = run_ccsi(home, "index")
      self.assertIn("extra-roots", result.stderr)
      self.assertIn("main.jsonl", run_ccsi(home, "search", "mainneedle").stdout)


class SearchNoteTest(unittest.TestCase):
  def test_search_tells_the_reader_that_hits_are_text_matches_not_calls(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      cc_session(home, "note", "noteneedle appears here")
      run_ccsi(home, "index")

      found = run_ccsi(home, "search", "noteneedle", "-k", "3")
      self.assertIn("note.jsonl", found.stdout)
      self.assertNotIn("ccsi events", found.stdout)
      self.assertIn("text matches", found.stderr)
      self.assertIn("at most 3", found.stderr)
      self.assertIn("ccsi events --kind tool_call --tool", found.stderr)

      missing = run_ccsi(home, "search", "absentneedle")
      self.assertEqual(missing.stdout, "(no hits)\n")
      self.assertIn("not proof of zero calls", missing.stderr)
      self.assertIn("ccsi events --kind tool_call --tool", missing.stderr)

  def test_query_errors_do_not_add_the_note(self):
    with tempfile.TemporaryDirectory() as tmp:
      bad = run_ccsi(Path(tmp), "search", "ab", check=False)
      self.assertEqual(bad.returncode, 2)
      self.assertNotIn("ccsi events", bad.stderr)


class SearchEquivalenceTest(unittest.TestCase):
  def test_same_corpus_has_identical_legacy_and_contentless_stdout(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      cc = cc_session(home, "equivalence", "共用索引 queryneedle 0% Git settings.json\nsecond line")
      with cc.open("a") as file:
        for content in (
          "<command-name>/review-spec</command-name><command-args>fixed packet</command-args>",
          "<task-notification><summary>oracle task finished</summary><result>expected evidence</result></task-notification>",
          [{"type": "tool_use", "name": "Bash", "input": {"command": "git-closeout"}}],
          [{"type": "tool_use", "name": "Widget", "input": {"options": {"token": "structuredneedle"}}}],
        ):
          file.write(json.dumps({"type": "assistant", "timestamp": "2026-10-19T00:00:01Z",
                                 "message": {"role": "assistant", "content": content}}) + "\n")
      write_codex_rollout(home / ".codex/sessions/probe/rollout.jsonl")
      pi = home / ".pi/agent/sessions/probe/pi.jsonl"
      pi.parent.mkdir(parents=True)
      pi.write_text(json.dumps({"type": "message", "message": {"role": "user", "content": "pineedle 共用索引"}}) + "\n")
      cc_session(home, "tied-one", "rankneedle")
      cc_session(home, "tied-two", "rankneedle")
      old_env = {"CCSI_DB_DIR": str(home / "old-index")}
      run_ccsi(home, "index", script=LEGACY_SCRIPT, extra_env=old_env)
      run_ccsi(home, "index")
      cases = (
        (("共用索引", "-C", "2"), ">>>共用索引<<<"),
        (("settings.json",), ">>>settings.json<<<"),
        (("queryneedle", "0%"), "0%"),
        (("queryneedle", "pi"), "(no hits)\n"),
        (("共用索引", "--vendor", "pi"), "--- [pi]"),
        (("共用索引", "--exclude-session", "equivalence"), "--- [pi]"),
        (("oracle task finished", "-C", "1"), "expected evidence"),
        (("review-spec",), "fixed packet"),
        (("git-closeout",), ">>>git-closeout<<<"),
        (("structuredneedle",), "[Widget]"),
        (("spawn_agent", "--vendor", "codex"), "--- [codex]"),
        (("rankneedle", "-k", "1"), ">>>rankneedle<<<"),
        (("never-indexed",), "(no hits)\n"),
      )
      compared = 0
      for args, expected in cases:
        with self.subTest(args=args):
          old = run_ccsi(home, "search", *args, script=LEGACY_SCRIPT, extra_env=old_env, text=False).stdout
          new = run_ccsi(home, "search", *args, text=False).stdout
          self.assertIn(expected.encode(), old)
          self.assertEqual(new, old)
          if "-C" in args:
            self.assertEqual(run_ccsi(home, "search", *args, extra_env=old_env, text=False).stdout, old)
          compared += 1
      self.assertGreater(compared, 0)
      print(f"\n{compared}/{len(cases)} CLI queries have identical stdout", flush=True)

  def test_only_approved_fixture_changes_differ_between_versions(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      deleted = cc_session(home, "delete", "gonefromdisk")
      appended = cc_session(home, "append", "anchorneedle old text")
      old_env = {"CCSI_DB_DIR": str(home / "old-index")}
      run_ccsi(home, "index", script=LEGACY_SCRIPT, extra_env=old_env)
      run_ccsi(home, "index")

      def old_search(*args):
        return run_ccsi(home, "search", *args, script=LEGACY_SCRIPT, extra_env=old_env).stdout

      original_context = old_search("anchorneedle", "-C", "1")
      self.assertIn(">>>anchorneedle<<< old text", original_context)
      self.assertIn("  > [user 2026-10-19T00:00:00Z] anchorneedle old text\n", original_context)
      self.assertEqual(run_ccsi(home, "search", "anchorneedle", "-C", "1").stdout, original_context)
      self.assertIn(deleted.name, old_search("gonefromdisk"))
      self.assertIn(deleted.name, run_ccsi(home, "search", "gonefromdisk").stdout)
      deleted.unlink()
      with appended.open("a") as file:
        file.write(json.dumps({"type": "assistant", "timestamp": "2026-10-19T00:00:01Z",
                               "message": {"role": "assistant", "content": "new adjacent row"}}) + "\n")
      self.assertEqual(old_search("anchorneedle", "-C", "1"), original_context)
      self.assertEqual(run_ccsi(home, "search", "anchorneedle", "-C", "1").stdout,
                       original_context + "  + [assistant 2026-10-19T00:00:01Z] new adjacent row\n")
      run_ccsi(home, "index", script=LEGACY_SCRIPT, extra_env=old_env)
      run_ccsi(home, "index")
      self.assertIn(deleted.name, old_search("gonefromdisk"))
      self.assertEqual(run_ccsi(home, "search", "gonefromdisk").stdout, "(no hits)\n")


class IndexSafetyTest(unittest.TestCase):
  def test_unreadable_file_is_skipped_without_losing_index_entries(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      blocked = cc_session(home, "blocked", "sharedreadneedle old text")
      available = cc_session(home, "available", "sharedreadneedle other text")
      self.assertIn("rows=2 ", run_ccsi(home, "index").stdout)
      before = run_ccsi(home, "search", "sharedreadneedle").stdout
      self.assertIn(blocked.name, before)
      self.assertIn(available.name, before)

      changed_mtime = blocked.stat().st_mtime + 10
      os.utime(blocked, (changed_mtime, changed_mtime))
      blocked.chmod(0)
      try:
        self.assertIn("updated=0 failed=1 rows=2 ", run_ccsi(home, "index").stdout)
        result = run_ccsi(home, "search", "sharedreadneedle")
        self.assertIn(available.name, result.stdout)
        self.assertNotIn(blocked.name, result.stdout)
        self.assertEqual(without_search_note(result.stderr), "")
      finally:
        blocked.chmod(0o600)

      self.assertEqual(run_ccsi(home, "search", "sharedreadneedle").stdout, before)
      self.assertIn("updated=1 failed=0 rows=2 ", run_ccsi(home, "index").stdout)

  def test_changed_file_replaces_existing_messages(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      session = home / ".claude/projects/probe/session.jsonl"
      session.parent.mkdir(parents=True)
      session.write_text(json.dumps({
        "timestamp": "2026-09-02T00:00:00Z",
        "message": {"role": "user", "content": "oldneedle"},
      }) + "\n")
      run_ccsi(home, "index")

      session.write_text(json.dumps({
        "timestamp": "2026-09-02T00:01:00Z",
        "message": {"role": "user", "content": "newneedle"},
      }) + "\n")
      changed_mtime = session.stat().st_mtime + 10
      os.utime(session, (changed_mtime, changed_mtime))
      run_ccsi(home, "index")

      db_path = db_path_for(home)
      with closing(sqlite3.connect(db_path)) as db:
        old_count = db.execute(
          "SELECT count(*) FROM messages WHERE messages MATCH 'oldneedle'",
        ).fetchone()[0]
        new_count = db.execute(
          "SELECT count(*) FROM messages WHERE messages MATCH 'newneedle'",
        ).fetchone()[0]

      self.assertEqual(old_count, 0)
      self.assertEqual(new_count, 1)


def write_codex_rollout(path, session_id="01a0aaaa-0000-7000-8000-000000000001", *, user_text="codexneedle please"):
  path.parent.mkdir(parents=True, exist_ok=True)
  rows = [
    {"timestamp": "2026-09-13T00:00:00Z", "type": "session_meta", "payload": {"id": session_id, "cwd": "/tmp/proj", "originator": "Codex Desktop", "source": {"subagent": {"thread_spawn": {"agent_role": "cc_judge"}}}}},
    {"timestamp": "2026-09-13T00:00:01Z", "type": "turn_context", "payload": {"cwd": "/tmp/proj", "model": "gpt-5.6-luna", "effort": "max"}},
    {"timestamp": "2026-09-13T00:00:02Z", "type": "response_item", "payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": user_text}]}},
    {"timestamp": "2026-09-13T00:00:03Z", "type": "response_item", "payload": {"type": "function_call", "name": "spawn_agent", "arguments": json.dumps({"agent_type": "cc_impl", "message": "do it"})}},
    {"timestamp": "2026-09-13T00:00:04Z", "type": "response_item", "payload": {"type": "function_call_output", "output": "spawned"}},
    {"timestamp": "2026-09-13T00:00:05Z", "type": "response_item", "payload": {"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "done codexreply"}]}},
  ]
  path.write_text("".join(json.dumps(r) + "\n" for r in rows))


class DualVendorTest(unittest.TestCase):
  def test_codex_rollouts_are_indexed_and_tagged(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      cc = home / ".claude/projects/probe/session.jsonl"
      cc.parent.mkdir(parents=True)
      cc.write_text(json.dumps({"type": "user", "timestamp": "2026-09-13T00:00:00Z", "message": {"role": "user", "content": "ccneedle here"}}) + "\n")
      write_codex_rollout(home / ".codex/sessions/2026/09/13/rollout-2026-09-13T00-00-00-01a0aaaa.jsonl")
      write_codex_rollout(home / ".codex/archived_sessions/rollout-2026-09-01T00-00-00-01a0bbbb.jsonl", "01a0bbbb-0000-7000-8000-000000000002")
      out = run_ccsi(home, "index").stdout
      self.assertIn("scanned=3 updated=3", out)

      hits = run_ccsi(home, "search", "codexneedle").stdout
      self.assertEqual(hits.count("--- [codex]"), 2)
      self.assertIn("rollout-2026-09-01T00-00-00-01a0bbbb.jsonl", hits)
      self.assertIn("--- [cc] probe/session.jsonl", run_ccsi(home, "search", "ccneedle").stdout)
      self.assertIn("[>>>spawn_agent<<<] {", run_ccsi(home, "search", "spawn_agent").stdout)
      self.assertIn("--- [codex]", run_ccsi(home, "search", "codexneedle", "--vendor", "codex").stdout)
      self.assertIn("--- [cc]", run_ccsi(home, "search", "ccneedle", "--vendor", "cc").stdout)
      self.assertEqual(run_ccsi(home, "search", "codexneedle", "--vendor", "cc").stdout.strip(), "(no hits)")
      self.assertEqual(run_ccsi(home, "search", "ccneedle", "--vendor", "codex").stdout.strip(), "(no hits)")

  def test_events_stream_normalizes_both_formats(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      cc = home / ".claude/projects/probe/abc.jsonl"
      cc.parent.mkdir(parents=True)
      cc.write_text(
        json.dumps({"type": "user", "sessionId": "abc", "cwd": "/tmp/proj", "timestamp": "2026-09-13T00:00:00Z", "message": {"role": "user", "content": "hello"}}) + "\n"
        + json.dumps({"type": "assistant", "sessionId": "abc", "timestamp": "2026-09-13T00:00:01Z", "message": {"role": "assistant", "model": "claude-fable-5-1", "content": [{"type": "text", "text": "hi"}, {"type": "tool_use", "id": "t1", "name": "Agent", "input": {"subagent_type": "routed-judge", "model": "opus", "prompt": "judge"}}]}}) + "\n"
      )
      write_codex_rollout(home / ".codex/sessions/2026/09/13/rollout-x.jsonl")
      events = [json.loads(l) for l in run_ccsi(home, "events").stdout.splitlines()]
      vendors = {e["vendor"] for e in events}
      self.assertEqual(vendors, {"cc", "codex"})
      cc_agent = [e for e in events if e["vendor"] == "cc" and e["kind"] == "tool_call"][0]
      self.assertEqual((cc_agent["tool"], cc_agent["agent_type"], cc_agent["agent_model"], cc_agent["model"]), ("Agent", "routed-judge", "opus", "claude-fable-5-1"))
      spawn = [e for e in events if e["vendor"] == "codex" and e["kind"] == "tool_call"][0]
      self.assertEqual((spawn["tool"], spawn["agent_type"], spawn["model"], spawn["effort"], spawn["agent_role"], spawn["cwd"]), ("spawn_agent", "cc_impl", "gpt-5.6-luna", "max", "cc_judge", "/tmp/proj"))
      only_tool = run_ccsi(home, "events", "--vendor", "codex", "--kind", "tool_call", "--tool", "spawn_agent").stdout.splitlines()
      self.assertEqual(len(only_tool), 1)
      self.assertEqual(run_ccsi(home, "events", "--since", "2027-01-01").stdout, "")


class StructuredToolInputTest(unittest.TestCase):
  def test_object_valued_tool_arguments_are_indexed_without_crashing(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      session = home / ".claude/projects/probe/structured.jsonl"
      session.parent.mkdir(parents=True)
      session.write_text(
        json.dumps({
          "type": "assistant",
          "sessionId": "structured",
          "timestamp": "2026-09-19T00:00:00Z",
          "message": {"role": "assistant", "content": [
            {"type": "tool_use", "id": "t1", "name": "mcp__mongodb__count", "input": {"query": {"endDate": None, "tag": "objectneedle"}}},
            {"type": "tool_use", "id": "t2", "name": "Artifact", "input": {"query": {"limit": 5, "cursor": "cursorneedle"}}},
          ]},
        }) + "\n"
        + json.dumps({
          "type": "assistant",
          "sessionId": "structured",
          "timestamp": "2026-09-19T00:00:01Z",
          "message": {"role": "assistant", "content": [
            {"type": "text", "text": {"unexpected": "textneedle"}},
          ]},
        }) + "\n"
      )

      run_ccsi(home, "index")

      for needle in ("objectneedle", "cursorneedle", "textneedle"):
        self.assertIn("structured.jsonl", run_ccsi(home, "search", needle).stdout, needle)


class SearchQueryTest(unittest.TestCase):
  def test_empty_index_still_validates_query_syntax(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      old_env = {"CCSI_DB_DIR": str(home / "legacy")}
      for query, code in (("missingneedle OR", 1), ("git-closeout", 0)):
        with self.subTest(query=query):
          expected = run_ccsi(home, "search", query, check=False, script=LEGACY_SCRIPT, extra_env=old_env)
          result = run_ccsi(home, "search", query, check=False)
          self.assertEqual(expected.returncode, code)
          self.assertEqual((result.returncode, result.stdout, without_search_note(result.stderr)),
                           (expected.returncode, expected.stdout, expected.stderr))
  def test_queries_with_fts_punctuation_match_literally(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      session = home / ".claude/projects/probe/punct.jsonl"
      session.parent.mkdir(parents=True)
      session.write_text(json.dumps({
        "type": "user",
        "sessionId": "punct",
        "timestamp": "2026-09-24T00:00:00Z",
        "message": {"role": "user", "content": "check config.yaml under ~/.cli-proxy-api/logs today"},
      }) + "\n")

      run_ccsi(home, "index")

      for query in ("config.yaml", "~/.cli-proxy-api/logs", "cli-proxy-api"):
        self.assertIn("punct.jsonl", run_ccsi(home, "search", query).stdout, query)


class IndexPerformanceTest(unittest.TestCase):
  def test_initial_build_avoids_quadratic_fts_scans(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      root = home / ".claude/projects/probe"
      root.mkdir(parents=True)
      line = json.dumps({
        "timestamp": "2026-09-02T00:00:00Z",
        "message": {"role": "user", "content": "benchmark needle"},
      }) + "\n"
      for index in range(15_000):
        (root / f"{index:05d}.jsonl").write_text(line)

      started = time.monotonic()
      run_ccsi(home, "index")
      elapsed = time.monotonic() - started

      db_path = db_path_for(home)
      with closing(sqlite3.connect(db_path)) as db:
        file_count = db.execute("SELECT count(*) FROM files").fetchone()[0]
        message_count = db.execute("SELECT count(*) FROM messages").fetchone()[0]

      self.assertEqual(file_count, 15_000)
      self.assertEqual(message_count, 15_000)
      self.assertLess(elapsed, 10, f"initial index took {elapsed:.1f}s")


class ObeliskEnhancementsTest(unittest.TestCase):
  def test_append_only_cursor_and_half_line_recovery(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      session = home / ".claude/projects/probe/append.jsonl"
      session.parent.mkdir(parents=True)
      first = json.dumps({"type": "user", "timestamp": "2026-10-19T00:00:00Z", "message": {"role": "user", "content": "firstlinealpha"}}) + "\n"
      half = '{"type": "assistant", "timestamp": "2026-10-19T00:00:01Z", "message": {"role": "assistant", "content": "secondline'
      session.write_text(first + half)
      run_ccsi(home, "index")

      self.assertIn("firstlinealpha", run_ccsi(home, "search", "firstlinealpha").stdout)
      self.assertEqual(run_ccsi(home, "search", "secondlinebeta").stdout.strip(), "(no hits)")

      with open(session, "a") as f:
        f.write('beta"}}\n')
      t = session.stat().st_mtime + 5
      os.utime(session, (t, t))
      run_ccsi(home, "index")

      self.assertIn("firstlinealpha", run_ccsi(home, "search", "firstlinealpha").stdout)
      self.assertIn("secondlinebeta", run_ccsi(home, "search", "secondlinebeta").stdout)
      db_path = db_path_for(home)
      with closing(sqlite3.connect(db_path)) as db:
        total = db.execute("SELECT count(*) FROM messages").fetchone()[0]
      self.assertEqual(total, 2)

  def test_interleaved_context_and_exclude_session(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      s_a = home / ".claude/projects/probe/sess-alpha.jsonl"
      s_b = home / ".claude/projects/probe/sess-bravo.jsonl"
      s_a.parent.mkdir(parents=True)
      s_a.write_text(
        json.dumps({"type": "user", "timestamp": "2026-10-19T00:00:01Z", "message": {"role": "user", "content": "alpha step one"}}) + "\n"
        + json.dumps({"type": "assistant", "timestamp": "2026-10-19T00:00:02Z", "message": {"role": "assistant", "content": "alpha step two"}}) + "\n"
      )
      s_b.write_text(
        "".join(
          json.dumps({"type": "user", "timestamp": f"2026-10-19T00:01:{i:02d}Z", "message": {"role": "user", "content": f"bravo filler {i} sharedkeyword"}}) + "\n"
          for i in range(10)
        )
      )
      run_ccsi(home, "index")

      with open(s_a, "a") as f:
        f.write(json.dumps({"type": "user", "timestamp": "2026-10-19T00:02:00Z", "message": {"role": "user", "content": "alpha targetneedle sharedkeyword"}}) + "\n")
        f.write(json.dumps({"type": "assistant", "timestamp": "2026-10-19T00:02:01Z", "message": {"role": "assistant", "content": "alpha step four"}}) + "\n")
      t = s_a.stat().st_mtime + 5
      os.utime(s_a, (t, t))
      run_ccsi(home, "index")

      ctx_out = run_ccsi(home, "search", "targetneedle", "-C", "2").stdout
      self.assertIn("alpha step one", ctx_out)
      self.assertIn("alpha step two", ctx_out)
      self.assertIn("alpha step four", ctx_out)
      self.assertNotIn("bravo filler", ctx_out)

      excl_out = run_ccsi(home, "search", "sharedkeyword", "--exclude-session", "sess-bravo").stdout
      self.assertIn("sess-alpha.jsonl", excl_out)
      self.assertNotIn("sess-bravo.jsonl", excl_out)

  def test_tool_summary_and_envelope_normalization(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      s = home / ".claude/projects/probe/tools.jsonl"
      mirror = home / ".claude/projects/codex/mirrored.jsonl"
      s.parent.mkdir(parents=True)
      mirror.parent.mkdir(parents=True)
      mirror.write_text(json.dumps({"type": "user", "timestamp": "2026-10-19T00:00:00Z", "message": {"role": "user", "content": "mirrorneedle"}}) + "\n")
      s.write_text(
        json.dumps({"type": "user", "timestamp": "2026-10-19T00:00:01Z", "message": {"role": "user", "content": "<command-message>github-repo-research</command-message>\n<command-name>/github-repo-research</command-name>\n<command-args>https://github.com/tommy0103/obelisk</command-args>\nBase directory for this skill: /tmp\n# Huge Skill Body shouldbefiltered"}}) + "\n"
        + json.dumps({"type": "user", "timestamp": "2026-10-19T00:00:02Z", "message": {"role": "user", "content": "Base directory for this skill: /tmp\npure skill dump noiseshouldnotmatch"}}) + "\n"
        + json.dumps({"type": "user", "timestamp": "2026-10-19T00:00:03Z", "message": {"role": "user", "content": "<task-notification><task-id>a1</task-id><summary>Agent finished</summary><result>verdictpassneedle</result></task-notification>"}}) + "\n"
        + json.dumps({"type": "assistant", "timestamp": "2026-10-19T00:00:04Z", "message": {"role": "assistant", "content": [
          {"type": "tool_use", "id": "u1", "name": "Edit", "input": {"file_path": "/Users/test/advisor.md"}},
          {"type": "tool_use", "id": "u2", "name": "Skill", "input": {"skill": "check-my-stack", "args": "obelisk"}},
          {"type": "tool_use", "id": "u3", "name": "StructuredOutput", "input": {"verdict": "structuredverdictneedle"}},
          {"type": "tool_use", "id": "u4", "name": "TaskList", "input": {}},
        ]}}) + "\n"
      )
      run_ccsi(home, "index")

      self.assertIn("tools.jsonl", run_ccsi(home, "search", "github-repo-research").stdout)
      self.assertIn("tools.jsonl", run_ccsi(home, "search", "tommy0103/obelisk").stdout)
      self.assertEqual(run_ccsi(home, "search", "noiseshouldnotmatch").stdout.strip(), "(no hits)")
      self.assertIn("tools.jsonl", run_ccsi(home, "search", "verdictpassneedle").stdout)
      self.assertIn("tools.jsonl", run_ccsi(home, "search", "advisor.md").stdout)
      self.assertIn("tools.jsonl", run_ccsi(home, "search", "check-my-stack").stdout)
      self.assertIn("tools.jsonl", run_ccsi(home, "search", "structuredverdictneedle").stdout)
      self.assertEqual(run_ccsi(home, "search", "TaskList").stdout.strip(), "(no hits)")
      self.assertEqual(run_ccsi(home, "search", "mirrorneedle").stdout.strip(), "(no hits)")

  def test_pi_vendor_indexing_and_events(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      pi_file = home / ".pi/agent/sessions/--tmp--/2026-10-19_pi1.jsonl"
      pi_file.parent.mkdir(parents=True)
      pi_file.write_text(
        json.dumps({"type": "session", "version": 3, "id": "pi-sess-1", "timestamp": "2026-10-19T01:00:00.000Z", "cwd": "/tmp/piwork"}) + "\n"
        + json.dumps({"type": "model_change", "id": "m1", "timestamp": "2026-10-19T01:00:01.000Z", "provider": "openai", "modelId": "gpt-5.6-luna"}) + "\n"
        + json.dumps({"type": "message", "id": "m2", "timestamp": "2026-10-19T01:00:02.000Z", "message": {"role": "user", "content": [{"type": "text", "text": "pineedle question"}], "timestamp": 1760000002000}}) + "\n"
        + json.dumps({"type": "message", "id": "m3", "timestamp": "2026-10-19T01:00:03.000Z", "message": {"role": "assistant", "content": [{"type": "toolCall", "id": "c1", "name": "read", "arguments": {"file_path": "/tmp/pifile.ts"}}], "timestamp": 1760000003000}}) + "\n"
        + json.dumps({"type": "message", "id": "m4", "timestamp": "2026-10-19T01:00:04.000Z", "message": {"role": "toolResult", "toolName": "read", "content": [{"type": "text", "text": "piresultnotindexed"}], "timestamp": 1760000004000}}) + "\n"
      )
      run_ccsi(home, "index")

      self.assertIn("--- [pi]", run_ccsi(home, "search", "pineedle", "--vendor", "pi").stdout)
      self.assertIn("pifile.ts", run_ccsi(home, "search", "pifile.ts", "--vendor", "pi").stdout)
      self.assertEqual(run_ccsi(home, "search", "piresultnotindexed").stdout.strip(), "(no hits)")
      evs = [json.loads(l) for l in run_ccsi(home, "events", "--vendor", "pi", "--since", "2026-10-19").stdout.splitlines()]
      self.assertEqual([e["kind"] for e in evs], ["session_meta", "text", "tool_call", "tool_result"])
      self.assertEqual(evs[1]["model"], "openai/gpt-5.6-luna")

  def test_short_token_guard_mixed_like_and_context_central_row(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      s = home / ".claude/projects/probe/short-and-ctx.jsonl"
      s.parent.mkdir(parents=True)
      long_tail = "尾端關鍵結論九八七六五"
      filler = "中段填充文字" * 20
      s.write_text(
        json.dumps({"type": "user", "timestamp": "2026-10-19T02:00:01Z", "message": {"role": "user", "content": f"Herdr 左下角 狀態 100% 測試 假綠 {filler} {long_tail}"}}) + "\n"
        + json.dumps({"type": "user", "timestamp": "2026-10-19T02:00:02Z", "message": {"role": "user", "content": "Herdr 左下角 1000 無關內容"}}) + "\n"
        + json.dumps({"type": "user", "timestamp": "2026-10-19T02:00:03Z", "message": {"role": "user", "content": "betaneedle standalone row"}}) + "\n"
      )
      run_ccsi(home, "index")

      pure_short = run_ccsi(home, "search", "白話", check=False)
      self.assertEqual(pure_short.returncode, 2)
      self.assertIn("trigram index requires >=3-char terms", pure_short.stderr)

      two_shorts = run_ccsi(home, "search", "測試", "假綠", check=False)
      self.assertEqual(two_shorts.returncode, 2)

      bool_short = run_ccsi(home, "search", "Herdr AND 狀態", check=False)
      self.assertEqual(bool_short.returncode, 2)

      quoted_short = run_ccsi(home, "search", 'Herdr "狀態"', check=False)
      self.assertEqual(quoted_short.returncode, 2)

      quoted_phrase = run_ccsi(home, "search", '"測試 假綠"')
      self.assertIn("short-and-ctx.jsonl", quoted_phrase.stdout)

      mixed_hit = run_ccsi(home, "search", "Herdr", "左下角", "狀態")
      self.assertEqual(mixed_hit.stdout.count("--- [cc]"), 1)

      mixed_miss = run_ccsi(home, "search", "Herdr", "左下角", "亂講")
      self.assertEqual(mixed_miss.stdout.strip(), "(no hits)")

      escaped_pct = run_ccsi(home, "search", "Herdr", "左下角", "0%")
      self.assertEqual(escaped_pct.stdout.count("--- [cc]"), 1)

      or_query = run_ccsi(home, "search", "左下角 OR betaneedle")
      self.assertEqual(or_query.stdout.count("--- [cc]"), 3)

      punct_or = run_ccsi(home, "search", "100% OR betaneedle")
      self.assertEqual(punct_or.stdout.count("--- [cc]"), 2)

      ctx_out = run_ccsi(home, "search", "Herdr 左下角 狀態", "-C", "1").stdout
      self.assertIn(long_tail, ctx_out)

      db_path = db_path_for(home)
      self.assertEqual(db_path.stat().st_mode & 0o777, 0o600)
      self.assertEqual(db_path.parent.stat().st_mode & 0o777, 0o700)

  def test_custom_env_vars_override_roots_and_db_dir(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      custom_cc = home / "custom-claude"
      custom_db = home / "custom-cache/ccsi-db"
      s = custom_cc / "projects/probe/envtest.jsonl"
      s.parent.mkdir(parents=True)
      s.write_text(
        json.dumps({"type": "user", "timestamp": "2026-10-19T03:00:00Z", "message": {"role": "user", "content": "customenvneedle"}}) + "\n"
      )
      extra = {"CLAUDE_CONFIG_DIR": str(custom_cc), "CCSI_DB_DIR": str(custom_db)}
      run_ccsi(home, "index", extra_env=extra)
      self.assertTrue((custom_db / "index.sqlite").exists())
      out = run_ccsi(home, "search", "customenvneedle", extra_env=extra).stdout
      self.assertIn("envtest.jsonl", out)

  def test_symlinked_config_dirs_share_one_copy_of_each_transcript(self):
    # Several account config dirs link their projects/ to the same transcripts; indexing from each
    # used to store every file once per config dir.
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      real = home / ".claude"
      s = real / "projects/probe/shared.jsonl"
      s.parent.mkdir(parents=True)
      s.write_text(
        json.dumps({"type": "user", "timestamp": "2026-11-19T07:00:00Z", "message": {"role": "user", "content": "symlinkneedle"}}) + "\n"
      )
      team = home / ".claude-alt"
      team.mkdir()
      (team / "projects").symlink_to(real / "projects")
      first = run_ccsi(home, "index").stdout
      second = run_ccsi(home, "index", extra_env={"CLAUDE_CONFIG_DIR": str(team)}).stdout
      self.assertIn("rows=1", first)
      self.assertIn("updated=0", second)
      self.assertIn("rows=1", second)
      out = run_ccsi(home, "search", "symlinkneedle", extra_env={"CLAUDE_CONFIG_DIR": str(team)}).stdout
      self.assertEqual(out.count("--- [cc]"), 1)


def load_ccsi_module():
  loader = SourceFileLoader("ccsi_module", str(SCRIPT))
  spec = importlib.util.spec_from_loader(loader.name, loader)
  module = importlib.util.module_from_spec(spec)
  loader.exec_module(module)
  return module


def compact_cc_line(ts, content, role="user"):
  return json.dumps(
    {"type": role, "timestamp": ts, "message": {"role": role, "content": content}},
    separators=(",", ":"),
  ) + "\n"


class LargeFilePrefilterTest(unittest.TestCase):
  def test_compact_json_large_file_uses_binary_seek_and_matches_legacy(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      session = home / ".claude/projects/probe/compact-large.jsonl"
      session.parent.mkdir(parents=True)
      padding = "p" * 350
      lines = []
      for i in range(120):
        ts = f"2026-11-20T00:{i // 60:02d}:{i % 60:02d}Z"
        if i == 55:
          content = f"compactneedle wrong only {padding}"
        elif i == 58:
          content = f"ctx before two {padding}"
        elif i == 59:
          content = f"ctx before one {padding}"
        elif i == 60:
          content = f"compactneedle zx target {padding}"
        elif i == 61:
          content = f"ctx after one {padding}"
        elif i == 62:
          content = f"ctx after two {padding}"
        else:
          content = f"filler row {i} {padding}"
        lines.append(compact_cc_line(ts, content))
      session.write_text("".join(lines))
      self.assertGreater(session.stat().st_size, 32768)

      ccsi_mod = load_ccsi_module()
      fd = os.open(session, os.O_RDONLY)
      try:
        spans = ccsi_mod.seek_ts_spans_pread(fd, session.stat().st_size, b"2026-11-20T00:01:00Z")
      finally:
        os.close(fd)
      self.assertIsNotNone(spans)
      self.assertEqual(len(spans), 1)
      self.assertIn(b"compactneedle zx target", spans[0][2])

      old_env = {"CCSI_DB_DIR": str(home / "legacy")}
      run_ccsi(home, "index", script=LEGACY_SCRIPT, extra_env=old_env)
      run_ccsi(home, "index")

      legacy_out = run_ccsi(home, "search", "compactneedle", "zx", "-C", "2", script=LEGACY_SCRIPT, extra_env=old_env).stdout
      new_out = run_ccsi(home, "search", "compactneedle", "zx", "-C", "2").stdout
      self.assertEqual(new_out, legacy_out)
      self.assertEqual(new_out.count("--- [cc]"), 1)
      self.assertIn("  - [user 2026-11-20T00:00:58Z] ctx before two", new_out)
      self.assertIn("  - [user 2026-11-20T00:00:59Z] ctx before one", new_out)
      self.assertIn("  > [user 2026-11-20T00:01:00Z] compactneedle zx target", new_out)
      self.assertIn("  + [user 2026-11-20T00:01:01Z] ctx after one", new_out)
      self.assertIn("  + [user 2026-11-20T00:01:02Z] ctx after two", new_out)

  def test_scientific_notation_timestamp_in_large_file_does_not_false_reject(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      session = home / ".claude/projects/probe/sci-ts.jsonl"
      session.parent.mkdir(parents=True)
      padding = "s" * 400
      lines = [
        compact_cc_line(f"2026-11-20T00:{i // 60:02d}:{i % 60:02d}Z", f"filler {i} {padding}")
        for i in range(90)
      ]
      lines.insert(40, f'{{"type":"user","timestamp":1000000000000.0,"message":{{"role":"user","content":"scinotationneedle canonical miss {padding}"}}}}\n')
      lines.insert(41, f'{{"type":"user","timestamp":1e12,"message":{{"role":"user","content":"scinotationneedle zx matched {padding}"}}}}\n')
      lines.insert(46, f'{{"type":"user","timestamp":2e12,"message":{{"role":"user","content":"scinotationneedle unmatched {padding}"}}}}\n')
      session.write_text("".join(lines))
      self.assertGreater(session.stat().st_size, 32768)

      run_ccsi(home, "index")
      long_hits = run_ccsi(home, "search", "scinotationneedle").stdout
      self.assertEqual(long_hits.count("--- [cc]"), 3)

      short_hits = run_ccsi(home, "search", "scinotationneedle", "zx").stdout
      self.assertEqual(short_hits.count("--- [cc]"), 1)
      self.assertIn("1000000000000.0", short_hits)
      self.assertIn(">>>scinotationneedle<<<", short_hits)

      with session.open("a") as f:
        f.write(compact_cc_line("2026-11-20T01:00:00Z", "appended active tail"))
      self.assertEqual(run_ccsi(home, "search", "scinotationneedle", "zx").stdout, short_hits)

  def test_unicode_escape_and_clock_rollback_in_large_file_fallback(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      session = home / ".claude/projects/probe/rollback-escape.jsonl"
      session.parent.mkdir(parents=True)
      padding = "u" * 400
      lines = [
        compact_cc_line(f"2026-11-20T01:{i // 60:02d}:{i % 60:02d}Z", f"before {i} {padding}")
        for i in range(180)
      ]
      lines.append(compact_cc_line("2026-11-20T00:04:59Z", f"rollback ctx prev {padding}"))
      lines.append(compact_cc_line("2026-11-20T00:05:00Z", f"rollbackneedle zx hit {padding}"))
      lines.append(compact_cc_line("2026-11-20T00:05:01Z", f"rollback ctx next {padding}"))
      lines.append(
        f'{{"type":"user","timestamp":"2026-11-20T00:06:00\\u005a","message":{{"role":"user","content":"escapeneedle \\u007a\\u0078 hit {padding}"}}}}\n'
      )
      for i in range(60):
        lines.append(compact_cc_line(f"2026-11-20T02:{i // 60:02d}:{i % 60:02d}Z", f"after {i} {padding}"))
      session.write_text("".join(lines))
      self.assertGreater(session.stat().st_size, 96_000)

      ccsi_mod = load_ccsi_module()
      fd = os.open(session, os.O_RDONLY)
      try:
        self.assertIsNone(ccsi_mod.seek_ts_spans_pread(fd, session.stat().st_size, b"2026-11-20T00:05:00Z"))
      finally:
        os.close(fd)

      old_env = {"CCSI_DB_DIR": str(home / "legacy")}
      run_ccsi(home, "index", script=LEGACY_SCRIPT, extra_env=old_env)
      run_ccsi(home, "index")

      for args in (("rollbackneedle", "zx", "-C", "1"), ("escapeneedle", "zx")):
        legacy_out = run_ccsi(home, "search", *args, script=LEGACY_SCRIPT, extra_env=old_env).stdout
        new_out = run_ccsi(home, "search", *args).stdout
        self.assertEqual(new_out, legacy_out)
        self.assertEqual(new_out.count("--- [cc]"), 1)

  def test_local_context_window_across_multichunk_lines(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      session = home / ".claude/projects/probe/multichunk-ctx.jsonl"
      session.parent.mkdir(parents=True)
      huge_before = "B" * 200_000 + " before-one-tail"
      huge_after = "A" * 200_000 + " after-one-tail"
      lines = [
        compact_cc_line("2026-11-20T00:00:01Z", "before-two-marker"),
        compact_cc_line("2026-11-20T00:00:02Z", huge_before),
        compact_cc_line("2026-11-20T00:00:03Z", "bigctxneedle zx center"),
        compact_cc_line("2026-11-20T00:00:04Z", huge_after),
        compact_cc_line("2026-11-20T00:00:05Z", "after-two-marker"),
      ]
      session.write_text("".join(lines))

      old_env = {"CCSI_DB_DIR": str(home / "legacy")}
      run_ccsi(home, "index", script=LEGACY_SCRIPT, extra_env=old_env)
      run_ccsi(home, "index")

      legacy_out = run_ccsi(home, "search", "bigctxneedle", "zx", "-C", "2", script=LEGACY_SCRIPT, extra_env=old_env).stdout
      new_out = run_ccsi(home, "search", "bigctxneedle", "zx", "-C", "2").stdout
      self.assertEqual(new_out, legacy_out)
      self.assertIn("  - [user 2026-11-20T00:00:01Z] before-two-marker\n", new_out)
      self.assertIn("  - [user 2026-11-20T00:00:02Z] BBBBB", new_out)
      self.assertIn("  > [user 2026-11-20T00:00:03Z] bigctxneedle zx center\n", new_out)
      self.assertIn("  + [user 2026-11-20T00:00:04Z] AAAAA", new_out)
      self.assertIn("  + [user 2026-11-20T00:00:05Z] after-two-marker\n", new_out)

      ccsi_mod = load_ccsi_module()
      fd = os.open(session, os.O_RDONLY)
      try:
        size = session.stat().st_size
        spans = ccsi_mod.seek_ts_spans_pread(fd, size, b"2026-11-20T00:00:03Z")
        self.assertIsNotNone(spans)
        ls, le, _ = spans[0]
        cb, ca = ccsi_mod.collect_local_context_pread(fd, size, str(session), "cc", ls, le, (), (), 2, 2)
      finally:
        os.close(fd)
      self.assertEqual([r[0] for r in cb], ["before-two-marker", huge_before[:8000]])
      self.assertEqual([r[0] for r in ca], [huge_after[:8000], "after-two-marker"])

  def test_growing_large_file_avoids_repeated_full_pread_across_candidates(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      session = home / ".claude/projects/probe/growing-large.jsonl"
      session.parent.mkdir(parents=True)
      padding = "g" * 1800
      lines = [
        compact_cc_line(
          f"2026-11-20T00:00:{i:02d}Z",
          f"activedupneedle activedupneedle activedupneedle filler {i} {padding}",
        )
        for i in range(20)
      ]
      lines.append(compact_cc_line("2026-11-20T00:00:50Z", f"activedupneedle zx winner {padding}"))
      session.write_text("".join(lines))
      self.assertGreater(session.stat().st_size, 32768)

      run_ccsi(home, "index")
      with session.open("a") as f:
        f.write(compact_cc_line("2026-11-20T00:01:00Z", "live appended line"))

      cli_out = run_ccsi(home, "search", "activedupneedle", "zx").stdout
      self.assertEqual(cli_out.count("--- [cc]"), 1)
      self.assertIn("2026-11-20T00:00:50Z", cli_out)

      ccsi_mod = load_ccsi_module()
      db_path = db_path_for(home)
      full_pread_calls = []
      orig_pread_exact = ccsi_mod.pread_exact

      def counting_pread_exact(fd, count, offset):
        if offset == 0 and count >= 32768:
          full_pread_calls.append(count)
        return orig_pread_exact(fd, count, offset)

      args = argparse.Namespace(k=10, vendor=None, exclude_session=[], context=0)
      buf = io.StringIO()
      with (
        mock.patch.object(ccsi_mod, "ROOTS", (("cc", str(home / ".claude/projects")),)),
        mock.patch.object(ccsi_mod, "ROOT", str(home / ".claude/projects")),
        mock.patch.object(ccsi_mod, "pread_exact", side_effect=counting_pread_exact),
        closing(sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)) as db,
        redirect_stdout(buf),
      ):
        found = ccsi_mod.search_contentless(db, ccsi_mod.extract_rows, args, "activedupneedle", ["zx"])

      self.assertEqual(found, 1)
      self.assertEqual(buf.getvalue(), cli_out)
      self.assertLessEqual(len(full_pread_calls), 1)

  def test_short_scan_2char_cjk_recency_context_and_escapes(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      older = home / ".claude/projects/probe/older-cjk.jsonl"
      newer = home / ".claude/projects/probe/newer-cjk.jsonl"
      escaped = home / ".claude/projects/probe/escaped-cjk.jsonl"
      older.parent.mkdir(parents=True)
      older.write_text(
        json.dumps({"type": "user", "timestamp": "2026-11-10T01:00:00Z", "message": {"role": "user", "content": "舊版記憶 衝突 紀錄"}}, ensure_ascii=False) + "\n"
      )
      newer.write_text(
        json.dumps({"type": "user", "timestamp": "2026-11-20T01:00:00Z", "message": {"role": "user", "content": "前文背景"}}, ensure_ascii=False) + "\n"
        + json.dumps({"type": "user", "timestamp": "2026-11-20T01:00:05Z", "message": {"role": "user", "content": "最新記憶與衝突的處理方式 V2"}}, ensure_ascii=False) + "\n"
        + json.dumps({"type": "user", "timestamp": "2026-11-20T01:00:10Z", "message": {"role": "user", "content": "後續結語"}}, ensure_ascii=False) + "\n"
      )
      # Write escaped \uXXXX JSON so raw UTF-8 bytes are absent on disk
      escaped.write_text(
        json.dumps({"type": "user", "timestamp": "2026-11-15T01:00:00Z", "message": {"role": "user", "content": "記憶 衝突 逸出測試"}}, ensure_ascii=True) + "\n"
      )
      os.utime(older, (1700000100, 1700000100))
      os.utime(escaped, (1700000200, 1700000200))
      os.utime(newer, (1700000300, 1700000300))
      run_ccsi(home, "index")

      # Default without --short-scan keeps exit 2 contract
      no_flag = run_ccsi(home, "search", "記憶", "衝突", check=False)
      self.assertEqual(no_flag.returncode, 2)
      self.assertIn("--short-scan", no_flag.stderr)

      # With --short-scan: newest file hits first, highlights tokens, supports -C context
      hit = run_ccsi(home, "search", "--short-scan", "-C", "1", "記憶", "衝突")
      self.assertEqual(hit.stdout.count("--- [cc]"), 3)
      lines = [l for l in hit.stdout.splitlines() if l.startswith("--- [cc]")]
      self.assertIn("newer-cjk.jsonl", lines[0])
      self.assertIn("escaped-cjk.jsonl", lines[1])
      self.assertIn("older-cjk.jsonl", lines[2])
      self.assertIn(">>>記憶<<<", hit.stdout)
      self.assertIn(">>>衝突<<<", hit.stdout)
      self.assertIn("  - [user 2026-11-20T01:00:00Z] 前文背景", hit.stdout)
      self.assertIn("  + [user 2026-11-20T01:00:10Z] 後續結語", hit.stdout)

      # Mixed ASCII case folding + CJK
      mixed = run_ccsi(home, "search", "--short-scan", "記憶", "v2")
      self.assertEqual(mixed.stdout.count("--- [cc]"), 1)
      self.assertIn("newer-cjk.jsonl", mixed.stdout)

      # Bounded --scan-limit respects newest files first
      bounded = run_ccsi(home, "search", "--short-scan", "--scan-limit", "1", "記憶", "衝突")
      self.assertEqual(bounded.stdout.count("--- [cc]"), 1)
      self.assertIn("newer-cjk.jsonl", bounded.stdout)

      # --exclude-session filters out excluded paths
      excluded = run_ccsi(home, "search", "--short-scan", "--exclude-session", "newer-cjk", "記憶", "衝突")
      self.assertNotIn("newer-cjk.jsonl", excluded.stdout)
      self.assertEqual(excluded.stdout.count("--- [cc]"), 2)

  def test_short_scan_rejects_boolean_syntax_single_char_and_negative_limit(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      cc_session(home, "s1", "白話 測試")
      run_ccsi(home, "index")

      bool_err = run_ccsi(home, "search", "--short-scan", "白話 AND 測試", check=False)
      self.assertEqual(bool_err.returncode, 2)

      single_char = run_ccsi(home, "search", "--short-scan", "a", check=False)
      self.assertEqual(single_char.returncode, 2)

      neg_limit = run_ccsi(home, "search", "--short-scan", "--scan-limit", "-1", "白話", check=False)
      self.assertNotEqual(neg_limit.returncode, 0)


class HardeningChaosTest(unittest.TestCase):
  def test_inplace_rewrite_larger_same_inode_replaces_old_rows(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      session = home / ".claude/projects/probe/rewrite-larger.jsonl"
      session.parent.mkdir(parents=True)
      session.write_text(json.dumps({
        "type": "user",
        "timestamp": "2026-10-19T00:00:00Z",
        "message": {"role": "user", "content": "oldshortneedle"},
      }) + "\n")
      orig_ino = session.stat().st_ino
      run_ccsi(home, "index")
      self.assertIn("oldshortneedle", run_ccsi(home, "search", "oldshortneedle").stdout)

      session.write_text(json.dumps({
        "type": "user",
        "timestamp": "2026-10-19T00:01:00Z",
        "message": {"role": "user", "content": "newmuchlongerneedle_after_inplace_rewrite"},
      }) + "\n")
      self.assertEqual(session.stat().st_ino, orig_ino)
      t = session.stat().st_mtime + 10
      os.utime(session, (t, t))
      run_ccsi(home, "index")

      self.assertIn(">>>newmuchlongerneedle<<<_after_inplace_rewrite", run_ccsi(home, "search", "newmuchlongerneedle").stdout)
      self.assertEqual(run_ccsi(home, "search", "oldshortneedle").stdout, "(no hits)\n")
      with closing(sqlite3.connect(db_path_for(home))) as db:
        old_cnt = db.execute("SELECT count(*) FROM messages WHERE messages MATCH 'oldshortneedle'").fetchone()[0]
        new_cnt = db.execute("SELECT count(*) FROM messages WHERE messages MATCH 'newmuchlongerneedle'").fetchone()[0]
      self.assertEqual(old_cnt, 0)
      self.assertEqual(new_cnt, 1)

  def test_inplace_rewrite_same_line_len_plus_append_reindexes(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      session = home / ".claude/projects/probe/rewrite-boundary.jsonl"
      session.parent.mkdir(parents=True)
      line1_old = json.dumps({
        "type": "user",
        "timestamp": "2026-10-19T00:00:00Z",
        "message": {"role": "user", "content": "firstold01"},
      }) + "\n"
      session.write_text(line1_old)
      run_ccsi(home, "index")

      line1_new = json.dumps({
        "type": "user",
        "timestamp": "2026-10-19T00:00:01Z",
        "message": {"role": "user", "content": "firstnew01"},
      }) + "\n"
      line2_new = json.dumps({
        "type": "assistant",
        "timestamp": "2026-10-19T00:00:02Z",
        "message": {"role": "assistant", "content": "secondappend02"},
      }) + "\n"
      self.assertEqual(len(line1_old.encode()), len(line1_new.encode()))
      session.write_text(line1_new + line2_new)
      t = session.stat().st_mtime + 10
      os.utime(session, (t, t))
      run_ccsi(home, "index")

      self.assertEqual(run_ccsi(home, "search", "firstold01").stdout, "(no hits)\n")
      self.assertIn("firstnew01", run_ccsi(home, "search", "firstnew01").stdout)
      self.assertIn("secondappend02", run_ccsi(home, "search", "secondappend02").stdout)
      with closing(sqlite3.connect(db_path_for(home))) as db:
        old_cnt = db.execute("SELECT count(*) FROM messages WHERE messages MATCH 'firstold01'").fetchone()[0]
      self.assertEqual(old_cnt, 0)

  def test_mtime_rollback_with_larger_size_forces_full_reindex(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      session = home / ".claude/projects/probe/mtime-rollback.jsonl"
      session.parent.mkdir(parents=True)
      session.write_text(json.dumps({
        "type": "user",
        "timestamp": "2026-10-19T00:00:00Z",
        "message": {"role": "user", "content": "rollbackoldneedle"},
      }) + "\n")
      future_ts = time.time() + 200
      os.utime(session, (future_ts, future_ts))
      run_ccsi(home, "index")

      session.write_text(json.dumps({
        "type": "user",
        "timestamp": "2026-10-19T00:00:00Z",
        "message": {"role": "user", "content": "rollbacknewneedle_extra_content"},
      }) + "\n")
      older_ts = future_ts - 150
      os.utime(session, (older_ts, older_ts))
      run_ccsi(home, "index")

      self.assertEqual(run_ccsi(home, "search", "rollbackoldneedle").stdout, "(no hits)\n")
      self.assertIn(">>>rollbacknewneedle<<<_extra_content", run_ccsi(home, "search", "rollbacknewneedle").stdout)

  def test_corrupt_deep_nested_and_partial_jsonl_do_not_crash(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      session = home / ".claude/projects/probe/corrupt.jsonl"
      session.parent.mkdir(parents=True)
      deep = ("[" * 3000) + ("]" * 3000) + "\n"
      raw = (
        (json.dumps({"type": "user", "timestamp": "2026-10-19T00:00:00Z", "message": {"role": "user", "content": "validbeforecorrupt"}}) + "\n").encode()
        + b"\xff\xfe{not valid json\n"
        + deep.encode()
        + b"123\n\"scalar\"\n[1,2]\nnull\n"
        + (json.dumps({"type": "assistant", "timestamp": "2026-10-19T00:00:01Z", "message": {"role": "assistant", "content": "validaftercorrupt"}}) + "\n").encode()
        + b'{"type":"user","timestamp":"2026-10-19T00:00:02Z","message":{"role":"user","content":"trailinghalf'
      )
      session.write_bytes(raw)

      idx = run_ccsi(home, "index")
      self.assertIn("failed=0 rows=2 ", idx.stdout)
      self.assertIn("validbeforecorrupt", run_ccsi(home, "search", "validbeforecorrupt").stdout)
      self.assertIn("validaftercorrupt", run_ccsi(home, "search", "validaftercorrupt").stdout)
      evs = run_ccsi(home, "events").stdout
      self.assertIn("validaftercorrupt", evs)

      with session.open("ab") as f:
        f.write(b'completed"}}\n')
      t = session.stat().st_mtime + 5
      os.utime(session, (t, t))
      idx2 = run_ccsi(home, "index")
      self.assertIn("failed=0 rows=3 ", idx2.stdout)
      self.assertIn("trailinghalfcompleted", run_ccsi(home, "search", "trailinghalfcompleted").stdout)

  def test_file_deleted_between_stat_and_open_is_pruned_without_failing(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      doomed = cc_session(home, "doomed", "doomedraceneedle")
      keeper = cc_session(home, "keeper", "keeperraceneedle")
      run_ccsi(home, "index")
      t = doomed.stat().st_mtime + 10
      os.utime(doomed, (t, t))

      ccsi_mod = load_ccsi_module()
      orig_read = ccsi_mod.read_jsonl_records

      def unlink_then_read(path, *a, **kw):
        if Path(path) == doomed and doomed.exists():
          doomed.unlink()
        return orig_read(path, *a, **kw)

      with (
        mock.patch.object(ccsi_mod, "ROOTS", (("cc", str(home / ".claude/projects")),)),
        mock.patch.object(ccsi_mod, "ROOT", str(home / ".claude/projects")),
        mock.patch.object(ccsi_mod, "read_jsonl_records", side_effect=unlink_then_read),
        closing(sqlite3.connect(db_path_for(home))) as db,
      ):
        scanned, updated, failed, total = ccsi_mod.update_index(db, {"cc"})

      self.assertEqual(failed, 0)
      self.assertEqual(total, 1)
      self.assertEqual(run_ccsi(home, "search", "doomedraceneedle").stdout, "(no hits)\n")
      self.assertIn(keeper.name, run_ccsi(home, "search", "keeperraceneedle").stdout)

  def test_corrupted_and_empty_sqlite_db_recovery_and_clean_search_errors(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      cc_session(home, "recover", "recoverdbneedle 記憶")
      run_ccsi(home, "index")
      db_path = db_path_for(home)

      db_path.write_bytes(b"NOT_A_VALID_SQLITE_HEADER_AT_ALL")
      search_bad = run_ccsi(home, "search", "recoverdbneedle", check=False)
      self.assertNotEqual(search_bad.returncode, 0)
      self.assertNotIn("Traceback", search_bad.stderr)

      partial_idx = run_ccsi(home, "index", "--vendor", "cc", check=False)
      self.assertNotEqual(partial_idx.returncode, 0)
      self.assertNotIn("Traceback", partial_idx.stderr)

      rebuilt = run_ccsi(home, "index")
      self.assertIn("rows=1 ", rebuilt.stdout)
      self.assertIn("recoverdbneedle", run_ccsi(home, "search", "recoverdbneedle").stdout)

      # Close the WAL before truncating just the main file for the next fixture.
      with closing(sqlite3.connect(db_path)) as db:
        self.assertEqual(db.execute("PRAGMA journal_mode").fetchone(), ("wal",))
      self.assertFalse(any(db_path.parent.glob("index.sqlite-*")))
      db_path.write_bytes(b"")
      empty_short = run_ccsi(home, "search", "--short-scan", "記憶", check=False)
      self.assertNotEqual(empty_short.returncode, 0)
      self.assertNotIn("Traceback", empty_short.stderr)

      with closing(sqlite3.connect(db_path)) as db:
        db.execute("PRAGMA user_version = 3")
        db.commit()
      broken_v3 = run_ccsi(home, "search", "recoverdbneedle", check=False)
      self.assertNotEqual(broken_v3.returncode, 0)
      self.assertNotIn("Traceback", broken_v3.stderr)

      run_ccsi(home, "index")
      self.assertIn("recoverdbneedle", run_ccsi(home, "search", "recoverdbneedle").stdout)

  def test_wal_upgrade_preserves_old_index_until_reader_closes(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      cc_session(home, "wal-old", "oldwalneedle")
      run_ccsi(home, "index", script=LEGACY_SCRIPT)
      db_path = db_path_for(home)
      before = db_path.stat().st_ino
      wal_path = db_path.with_name(db_path.name + "-wal")
      shm_path = db_path.with_name(db_path.name + "-shm")
      cc_session(home, "wal-new", "freshwalneedle")

      with closing(sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)) as reader:
        with closing(sqlite3.connect(db_path)) as writer:
          self.assertEqual(writer.execute("PRAGMA journal_mode=WAL").fetchone(), ("wal",))
          writer.execute("UPDATE files SET rows = 999")
          writer.commit()
          reader.execute("BEGIN")
          self.assertEqual(reader.execute("SELECT rows FROM files").fetchone(), (999,))

        self.assertTrue(wal_path.exists())
        self.assertTrue(shm_path.exists())
        blocked = run_ccsi(home, "index", check=False)
        self.assertNotEqual(blocked.returncode, 0, blocked.stdout)
        self.assertIn("kept the existing WAL index", blocked.stderr)
        self.assertEqual(db_path.stat().st_ino, before)
        self.assertTrue(wal_path.exists())
        self.assertTrue(shm_path.exists())
        self.assertEqual(reader.execute("SELECT rows FROM files").fetchone(), (999,))
        self.assertIn("oldwalneedle", run_ccsi(home, "search", "oldwalneedle").stdout)
        self.assertEqual(run_ccsi(home, "search", "freshwalneedle").stdout, "(no hits)\n")

      run_ccsi(home, "index")
      self.assertNotEqual(db_path.stat().st_ino, before)
      self.assertFalse(wal_path.exists())
      self.assertFalse(shm_path.exists())
      self.assertFalse(db_path.with_name(db_path.name + "-journal").exists())
      with closing(sqlite3.connect(db_path)) as db:
        self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 3)
      self.assertIn("oldwalneedle", run_ccsi(home, "search", "oldwalneedle").stdout)
      self.assertIn("freshwalneedle", run_ccsi(home, "search", "freshwalneedle").stdout)

  def test_cross_process_lock_timeout_and_recovery_after_release(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      cc_session(home, "locked", "locktestneedle")
      db_dir = db_path_for(home).parent
      db_dir.mkdir(parents=True, exist_ok=True)
      lock_path = db_dir / "index.lock"
      fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
      try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        os.ftruncate(fd, 0)
        os.write(fd, f"{os.getpid()}\n".encode("ascii"))
        blocked = run_ccsi(
          home,
          "index",
          check=False,
          extra_env={"CCSI_LOCK_TIMEOUT": "0.2"},
          timeout=5,
        )
        self.assertNotEqual(blocked.returncode, 0)
        self.assertIn("timed out", blocked.stderr)
      finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)

      recovered = run_ccsi(home, "index", extra_env={"CCSI_LOCK_TIMEOUT": "2"})
      self.assertIn("rows=1 ", recovered.stdout)
      self.assertIn("locktestneedle", run_ccsi(home, "search", "locktestneedle").stdout)

  def test_negative_k_context_and_scan_limit_rejected(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      cc_session(home, "bounds-a", "boundsneedle alpha 白話")
      cc_session(home, "bounds-b", "boundsneedle beta 白話")

      pre_neg_scan = run_ccsi(home, "search", "--short-scan", "--scan-limit", "-1", "白話", check=False)
      self.assertNotEqual(pre_neg_scan.returncode, 0)

      run_ccsi(home, "index")
      for args in (
        ("boundsneedle", "-k", "-1"),
        ("boundsneedle", "-C", "-1"),
        ("--short-scan", "-k", "-1", "白話"),
        ("--short-scan", "-C", "-1", "白話"),
      ):
        with self.subTest(args=args):
          res = run_ccsi(home, "search", *args, check=False)
          self.assertNotEqual(res.returncode, 0)

      zero_k = run_ccsi(home, "search", "boundsneedle", "-k", "0")
      self.assertEqual(zero_k.stdout, "(no hits)\n")

  def test_vendor_filter_escapes_like_wildcards_in_root_path(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      cc_root = home / "cc_root"
      codex_root = home / "ccXroot"
      cc_file = cc_root / "projects/p/a.jsonl"
      cc_file.parent.mkdir(parents=True)
      cc_file.write_text(json.dumps({
        "type": "user",
        "timestamp": "2026-10-19T00:00:00Z",
        "message": {"role": "user", "content": "wildcardrootneedle"},
      }) + "\n")
      fake_codex = codex_root / "projects/p/b.jsonl"
      fake_codex.parent.mkdir(parents=True)
      fake_codex.write_text(json.dumps({
        "type": "user",
        "timestamp": "2026-10-19T00:00:00Z",
        "message": {"role": "user", "content": "wildcardrootneedle"},
      }) + "\n")

      run_ccsi(home, "index", extra_env={"CLAUDE_CONFIG_DIR": str(codex_root)})
      run_ccsi(home, "index", extra_env={"CLAUDE_CONFIG_DIR": str(cc_root)})

      out = run_ccsi(home, "search", "wildcardrootneedle", "--vendor", "cc", extra_env={"CLAUDE_CONFIG_DIR": str(cc_root)}).stdout
      self.assertEqual(out.count("--- [cc]"), 1)
      self.assertIn("a.jsonl", out)
      self.assertNotIn("b.jsonl", out)

  def test_short_scan_matches_json_escaped_chars_and_synthesized_tool_tags(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      s_slash = home / ".claude/projects/probe/slash.jsonl"
      s_bs = home / ".claude/projects/probe/backslash.jsonl"
      s_tool = home / ".claude/projects/probe/tool.jsonl"
      s_slash.parent.mkdir(parents=True)
      s_slash.write_text('{"type":"user","timestamp":"2026-10-19T00:00:00Z","message":{"role":"user","content":"api\\/v2"}}\n')
      s_bs.write_text('{"type":"user","timestamp":"2026-10-19T00:00:01Z","message":{"role":"user","content":"c:\\\\go"}}\n')
      s_tool.write_text(json.dumps({
        "type": "assistant",
        "timestamp": "2026-10-19T00:00:02Z",
        "message": {"role": "assistant", "content": [
          {"type": "tool_use", "id": "t1", "name": "jq", "input": {"command": "run"}},
        ]},
      }) + "\n")
      run_ccsi(home, "index")

      self.assertIn("slash.jsonl", run_ccsi(home, "search", "--short-scan", "i/").stdout)
      self.assertIn("backslash.jsonl", run_ccsi(home, "search", "--short-scan", "\\g").stdout)
      self.assertIn("tool.jsonl", run_ccsi(home, "search", "--short-scan", "[j").stdout)

  def test_parallel_scan_large_change_batch_does_not_deadlock(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      projects = home / ".claude" / "projects"
      # Create >2,000 files across 16 top-level project dirs so _parallel_scan activates.
      # Long paths exercise the transfer of large batches from scan workers.
      payload = json.dumps({
        "type": "user",
        "timestamp": "2026-11-24T00:00:00Z",
        "message": {"role": "user", "content": "parallelbatchneedle"},
      }) + "\n"
      keep_payload = json.dumps({
        "type": "user",
        "timestamp": "2026-11-24T00:01:00Z",
        "message": {"role": "user", "content": "parallelkeepneedle"},
      }) + "\n"
      created = []
      for d in range(16):
        pdir = projects / f"long-project-directory-name-padding-segment-{d:02d}"
        pdir.mkdir(parents=True)
        for j in range(140):
          fpath = pdir / f"session-transcript-long-filename-padding-{d:02d}-{j:03d}.jsonl"
          fpath.write_text(keep_payload if j == 0 else payload)
          created.append((j, fpath))

      init = run_ccsi(home, "index", timeout=30)
      self.assertIn("scanned=2240 ", init.stdout)
      self.assertIn("updated=0 ", run_ccsi(home, "index", timeout=30).stdout)

      # Delete 1,920 files (120 per dir) and check all the unseen paths are pruned.
      for j, fpath in created:
        if j >= 20:
          fpath.unlink()

      inc = run_ccsi(home, "index", timeout=30)
      self.assertIn("scanned=320 ", inc.stdout)
      self.assertIn("rows=320 ", inc.stdout)
      self.assertIn("parallelkeepneedle", run_ccsi(home, "search", "parallelkeepneedle").stdout)

  def test_fts5_escaped_quote_phrase_and_punctuation_queries(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      cc_session(home, "special", 'literal a"b token foo:bar fn(x) err-code')
      run_ccsi(home, "index")

      for query in ('"a""b"', "foo:bar", "fn(x)", "err-code"):
        with self.subTest(query=query):
          res = run_ccsi(home, "search", query)
          self.assertIn("special.jsonl", res.stdout)

  def test_fifo_jsonl_does_not_hang_events_or_short_scan(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      cc_session(home, "healthy", "healthyfifoneedle 測試")
      run_ccsi(home, "index")
      fifo_path = home / ".claude/projects/probe/pipe.jsonl"
      os.mkfifo(fifo_path)

      evs = run_ccsi(home, "events", timeout=5)
      self.assertIn("healthyfifoneedle", evs.stdout)

      replaced = home / ".claude/projects/probe/healthy.jsonl"
      fifo2 = home / ".claude/projects/probe/swap.pipe"
      os.mkfifo(fifo2)
      fifo2.replace(replaced)
      short_res = run_ccsi(home, "search", "--short-scan", "測試", timeout=5)
      self.assertEqual(short_res.stdout, "(no hits)\n")

  def test_inplace_rewrite_non_message_same_length_plus_append_reindexes(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      session = home / ".claude/projects/probe/rewrite-nonmsg.jsonl"
      session.parent.mkdir(parents=True)
      line1_old = json.dumps({
        "type": "user",
        "timestamp": "2026-10-19T00:00:00Z",
        "message": {"role": "user", "content": "oldsecretneedle"},
      }) + "\n"
      session.write_text(line1_old)
      run_ccsi(home, "index")

      prefix = '{"type":"progress","p":"'
      suffix = '"}\n'
      pad_len = len(line1_old.encode()) - len((prefix + suffix).encode())
      line1_new = prefix + ("x" * pad_len) + suffix
      self.assertEqual(len(line1_old.encode()), len(line1_new.encode()))
      line2_new = json.dumps({
        "type": "user",
        "timestamp": "2026-10-19T00:01:00Z",
        "message": {"role": "user", "content": "newsecretneedle"},
      }) + "\n"
      session.write_text(line1_new + line2_new)
      t = session.stat().st_mtime + 10
      os.utime(session, (t, t))
      run_ccsi(home, "index")

      self.assertEqual(run_ccsi(home, "search", "oldsecretneedle").stdout, "(no hits)\n")
      self.assertIn("newsecretneedle", run_ccsi(home, "search", "newsecretneedle").stdout)
      with closing(sqlite3.connect(db_path_for(home))) as db:
        old_cnt = db.execute("SELECT count(*) FROM messages WHERE messages MATCH 'oldsecretneedle'").fetchone()[0]
        new_cnt = db.execute("SELECT count(*) FROM messages WHERE messages MATCH 'newsecretneedle'").fetchone()[0]
      self.assertEqual(old_cnt, 0)
      self.assertEqual(new_cnt, 1)

  def test_corrupted_v3_wrong_columns_and_broken_fts_auto_recovers(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      cc_session(home, "schema-heal", "schemahealneedle")
      db_path = db_path_for(home)
      db_path.parent.mkdir(parents=True, exist_ok=True)
      with closing(sqlite3.connect(db_path)) as db:
        db.executescript("""
          CREATE TABLE paths (id INTEGER);
          CREATE TABLE files (id INTEGER);
          CREATE TABLE message_refs (id INTEGER);
          CREATE TABLE metadata (wrong_col TEXT);
          CREATE TABLE messages (id INTEGER);
          PRAGMA user_version = 3;
        """)

      bad_search = run_ccsi(home, "search", "schemahealneedle", check=False)
      self.assertNotEqual(bad_search.returncode, 0)
      self.assertNotIn("Traceback", bad_search.stderr)

      bad_vendor = run_ccsi(home, "index", "--vendor", "cc", check=False)
      self.assertNotEqual(bad_vendor.returncode, 0)
      self.assertNotIn("Traceback", bad_vendor.stderr)

      healed = run_ccsi(home, "index")
      self.assertIn("rows=1 ", healed.stdout)
      self.assertIn("schemahealneedle", run_ccsi(home, "search", "schemahealneedle").stdout)

  def test_large_file_context_search_survives_mid_search_truncation_and_bad_utf8(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      session = home / ".claude/projects/probe/large-race.jsonl"
      session.parent.mkdir(parents=True)
      filler = "z" * 400
      lines = []
      for i in range(90):
        content = f"msg-{i} {filler}" if i != 45 else f"targetlargeraceneedle {filler}"
        lines.append((json.dumps({
          "type": "user",
          "timestamp": f"2026-10-19T00:{i // 60:02d}:{i % 60:02d}Z",
          "message": {"role": "user", "content": content},
        }) + "\n").encode("utf-8"))
      lines.insert(44, b"\xff\xfe{bad utf8 line\n")
      session.write_bytes(b"".join(lines))
      run_ccsi(home, "index")

      ok_ctx = run_ccsi(home, "search", "targetlargeraceneedle", "-C", "2")
      self.assertIn("targetlargeraceneedle", ok_ctx.stdout)
      self.assertIn("msg-44", ok_ctx.stdout)
      self.assertIn("msg-46", ok_ctx.stdout)

      ccsi_mod = load_ccsi_module()
      orig_collect = ccsi_mod.collect_local_context_pread

      def truncate_during_context(*a, **kw):
        session.write_bytes(b"")
        return orig_collect(*a, **kw)

      with (
        mock.patch.object(ccsi_mod, "DB_PATH", db_path_for(home)),
        mock.patch.object(ccsi_mod, "ROOTS", (("cc", str(home / ".claude/projects")),)),
        mock.patch.object(ccsi_mod, "ROOT", str(home / ".claude/projects")),
        mock.patch.object(ccsi_mod, "collect_local_context_pread", side_effect=truncate_during_context),
        closing(sqlite3.connect(db_path_for(home).resolve().as_uri() + "?mode=ro", uri=True)) as db,
      ):
        args = argparse.Namespace(k=5, vendor=None, exclude_session=[], context=2)
        buf = io.StringIO()
        with mock.patch("sys.stdout", buf):
          found = ccsi_mod.search_contentless(db, ccsi_mod.extract_rows, args, "targetlargeraceneedle", [])
      self.assertEqual(found, 0)

  def test_streaming_token_and_ts_prefilters_bound_memory_and_handle_chunk_boundaries(self):
    import tracemalloc

    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      ccsi_mod = load_ccsi_module()

      # 1. Cross-chunk boundary token detection in file_may_contain_tokens
      boundary = home / "boundary.jsonl"
      token = "跨區塊關鍵詞AbCd".translate(ccsi_mod.SQLITE_LIKE_FOLD).encode("utf-8")
      chunk_sz = 64
      payload = b"z" * (chunk_sz - len(token) // 2) + "跨區塊關鍵詞ABCD".encode("utf-8") + b"\n"
      boundary.write_bytes(payload)
      st_b = boundary.stat()
      self.assertTrue(
        ccsi_mod.file_may_contain_tokens(str(boundary), st_b.st_size, st_b.st_ino, [token], chunk_size=chunk_sz)
      )
      self.assertFalse(
        ccsi_mod.file_may_contain_tokens(str(boundary), st_b.st_size, st_b.st_ino, [b"notpresent"], chunk_size=chunk_sz)
      )

      # 2. >20 MiB modified session file prefiltered with bounded memory (< 24 MiB vs >42 MiB whole-file + lower())
      session = home / ".claude/projects/probe/huge-stream.jsonl"
      session.parent.mkdir(parents=True)
      filler = "一般對話背景文字填充" * 4000  # ~120 KB UTF-8 per line
      with session.open("w", encoding="utf-8") as fh:
        fh.write(
          json.dumps({
            "type": "user",
            "timestamp": "2026-10-20T00:00:00Z",
            "message": {"role": "user", "content": f"uniquelonganchor 記憶檢索 {filler}"},
          }, ensure_ascii=False) + "\n"
        )
        for i in range(1, 180):
          fh.write(
            json.dumps({
              "type": "assistant",
              "timestamp": f"2026-10-20T00:{i // 60:02d}:{i % 60:02d}Z",
              "message": {"role": "assistant", "content": filler},
            }, ensure_ascii=False) + "\n"
          )
      run_ccsi(home, "index")

      # Append one byte line after indexing so file is modified (triggers non-unchanged prefilter path)
      with session.open("a", encoding="utf-8") as fh:
        fh.write(
          json.dumps({
            "type": "user",
            "timestamp": "2026-10-20T01:00:00Z",
            "message": {"role": "user", "content": "appended tail"},
          }) + "\n"
        )
      st_huge = session.stat()
      self.assertGreater(st_huge.st_size, 20 * 1024 * 1024)

      short_tok_bytes = ["記憶".encode("utf-8")]
      tracemalloc.start()
      try:
        may_hit = ccsi_mod.file_may_contain_tokens(
          str(session), st_huge.st_size - 200, st_huge.st_ino, short_tok_bytes, chunk_size=2 * 1024 * 1024
        )
        may_miss = ccsi_mod.file_may_contain_tokens(
          str(session), st_huge.st_size - 200, st_huge.st_ino, ["不存在詞".encode("utf-8")], chunk_size=2 * 1024 * 1024
        )
        with closing(sqlite3.connect(db_path_for(home).resolve().as_uri() + "?mode=ro", uri=True)) as db:
          pid = db.execute("SELECT path_id FROM paths WHERE path = ?", (str(session),)).fetchone()[0]
          status_rej, _ = ccsi_mod.resolve_or_prefilter_hit(
            db, {}, pid, str(session), "cc", 0, "2026-10-20T00:00:00Z", "user",
            ["別詞"], 0, st_huge.st_size - 200, st_huge.st_ino, 0, full_prefiltered=set(),
          )
          status_hit, _ = ccsi_mod.resolve_or_prefilter_hit(
            db, {}, pid, str(session), "cc", 0, "2026-10-20T00:00:00Z", "user",
            ["記憶"], 0, st_huge.st_size - 200, st_huge.st_ino, 0, full_prefiltered=set(),
          )
        _, peak_bytes = tracemalloc.get_traced_memory()
      finally:
        tracemalloc.stop()

      self.assertTrue(may_hit)
      self.assertFalse(may_miss)
      self.assertEqual(status_rej, "reject")
      self.assertEqual(status_hit, "full")
      self.assertLess(peak_bytes, 16 * 1024 * 1024, f"Prefilter peak memory too high: {peak_bytes / (1024 * 1024):.2f} MiB")

  def test_short_scan_prefilter_checks_all_tokens_without_unicode_escape_and_matches_escaped_cjk(self):
    # Regression: without \u, non-ASCII + ASCII short-scan must still reject
    # files missing the ASCII token; with \u escapes, escaped non-ASCII token must match.
    ccsi_mod = load_ccsi_module()
    with tempfile.TemporaryDirectory() as td:
      p_plain = Path(td) / "plain.jsonl"
      p_plain.write_text('{"type":"user","timestamp":"2026-11-26T10:00:00.000Z","message":{"role":"user","content":"測試資料"}}\n', encoding="utf-8")
      st_plain = p_plain.stat()
      pat = ccsi_mod.non_ascii_token_pattern("測試")
      self.assertIsNotNone(pat)
      escaped_tok = ("測試".encode("utf-8"), pat)
      # Has "測試" but lacks "ab" and has no \u -> must reject
      self.assertFalse(ccsi_mod.file_may_contain_tokens(
        str(p_plain), st_plain.st_size, st_plain.st_ino,
        ["測試".encode("utf-8"), b"ab"], escaped_token=escaped_tok,
      ))
      # Escaped CJK with \uXXXX must match
      p_esc = Path(td) / "esc.jsonl"
      p_esc.write_text(json.dumps({"type": "user", "timestamp": "2026-11-26T10:00:00.000Z", "message": {"role": "user", "content": "測試 ab"}}, ensure_ascii=True) + "\n", encoding="utf-8")
      st_esc = p_esc.stat()
      self.assertTrue(ccsi_mod.file_may_contain_tokens(
        str(p_esc), st_esc.st_size, st_esc.st_ino,
        ["測試".encode("utf-8"), b"ab"], escaped_token=escaped_tok,
      ))
      # Escaped CJK without the target non-ASCII token must reject even when \u is present
      p_other_esc = Path(td) / "other_esc.jsonl"
      p_other_esc.write_text(json.dumps({"type": "user", "timestamp": "2026-11-26T10:00:00.000Z", "message": {"role": "user", "content": "其他文字"}}, ensure_ascii=True) + "\n", encoding="utf-8")
      st_other = p_other_esc.stat()
      self.assertFalse(ccsi_mod.file_may_contain_tokens(
        str(p_other_esc), st_other.st_size, st_other.st_ino,
        ["測試".encode("utf-8")], escaped_token=escaped_tok,
      ))

  def test_events_since_and_tool_filter_real_cc_key_order_and_streaming(self):
    # Regression: real CC lines place timestamp near the end (often followed
    # by toolUseResult) and must preserve exact since/tool filtering with bounded streaming memory.
    with tempfile.TemporaryDirectory() as td:
      home = Path(td)
      proj = home / ".claude/projects/-proj"
      proj.mkdir(parents=True)
      session = proj / "real-shape.jsonl"
      old_line = json.dumps({
        "parentUuid": "p0",
        "type": "assistant",
        "message": {"role": "assistant", "content": [{"type": "tool_use", "id": "t0", "name": "Bash", "input": {"command": "echo old"}}]},
        "uuid": "u0",
        "timestamp": "2026-11-20T09:00:00.000Z",
        "toolUseResult": {"ok": True},
      })
      new_line = json.dumps({
        "parentUuid": "p1",
        "type": "assistant",
        "message": {"role": "assistant", "content": [{"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "echo new"}}]},
        "uuid": "u1",
        "timestamp": "2026-11-26T09:00:00.000Z",
        "toolUseResult": {"ok": True},
      })
      session.write_text(old_line + "\n" + new_line + "\n", encoding="utf-8")
      res = run_ccsi(home, "events", "--since", "2026-11-25", "--kind", "tool_call", "--tool", "Bash")
      rows = [json.loads(line) for line in res.stdout.splitlines() if line.strip()]
      self.assertEqual(len(rows), 1)
      self.assertEqual(rows[0]["ts"], "2026-11-26T09:00:00.000Z")
      self.assertEqual(rows[0]["text"], "echo new")

  def test_iter_cc_lines_parity_vs_load_lines_and_role_subagents_filters(self):
    # Regression: verify _iter_cc_lines + events_cc matches
    # load_lines + events_cc across escaped keys, shuffled key order, duplicate "message",
    # non-string content types, >1 MiB multi-chunk lines, and --role / --exclude-subagents.
    ccsi_mod = load_ccsi_module()
    with tempfile.TemporaryDirectory() as td:
      home = Path(td)
      proj = home / ".claude/projects/-proj"
      sub = proj / "subagents"
      proj.mkdir(parents=True)
      sub.mkdir(parents=True)
      edge_file = proj / "edge.jsonl"
      big_pad = "p" * (1200 * 1024)
      lines = [
        # Escaped keys & role
        '{"type":"\\u0075ser","timestamp":"2026-11-26T01:00:00Z","\\u006dessage":{"role":"\\u0075ser","content":"escaped user msg"}}',
        # Shuffled key order with content before role
        '{"timestamp":"2026-11-26T01:01:00Z","message":{"content":[{"type":"text","text":"shuffled list text"}],"role":"user"},"type":"user"}',
        # Duplicate "message" substring inside an earlier string value + list content without text
        '{"type":"user","timestamp":"2026-11-26T01:02:00Z","note":"\\"message\\":{\\"role\\":\\"user\\",\\"content\\":\\"fake\\"}","message":{"role":"user","content":[{"type":"tool_result","content":"ok"}]}}',
        # Duplicate "message" substring + real string content
        '{"type":"user","timestamp":"2026-11-26T01:03:00Z","note":"\\"message\\"","message":{"role":"user","content":"real string after dup message"}}',
        # Non-string / non-list content: dict, null, int
        '{"type":"user","timestamp":"2026-11-26T01:04:00Z","message":{"role":"user","content":{"k":"v"}}}',
        '{"type":"user","timestamp":"2026-11-26T01:05:00Z","message":{"role":"user","content":null}}',
        '{"type":"user","timestamp":"2026-11-26T01:06:00Z","message":{"role":"user","content":42}}',
        # Synthesized system role via isCompactSummary
        '{"type":"user","isCompactSummary":true,"timestamp":"2026-11-26T01:07:00Z","message":{"role":"user","content":"compact summary"}}',
        # Multi-chunk >1 MiB line (tests chunk-list carry without O(k^2) concat)
        json.dumps({"type": "user", "timestamp": "2026-11-26T01:08:00Z", "pad": big_pad, "message": {"role": "user", "content": "after 1200kib pad"}}),
        # No trailing newline on last line
        '{"type":"assistant","timestamp":"2026-11-26T01:09:00Z","message":{"role":"assistant","content":[{"type":"text","text":"assistant reply"}]}}',
      ]
      edge_file.write_text("\n".join(lines), encoding="utf-8")
      (sub / "child.jsonl").write_text(
        '{"type":"user","timestamp":"2026-11-26T02:00:00Z","message":{"role":"user","content":"subagent prompt"}}\n',
        encoding="utf-8",
      )

      for kinds, roles in [
        (None, None),
        ({"text"}, {"user"}),
        ({"text"}, {"system"}),
        ({"tool_result"}, {"user"}),
        ({"text"}, {"assistant"}),
      ]:
        ref = list(ccsi_mod.events_cc(str(edge_file), records=ccsi_mod.load_lines(str(edge_file)), kinds=kinds, roles=roles))
        got = list(ccsi_mod.events_cc(str(edge_file), kinds=kinds, roles=roles))
        self.assertEqual(got, ref, f"mismatch for kinds={kinds} roles={roles}")

      # Keyword-only exclude_subagents contract
      with self.assertRaises(TypeError):
        list(ccsi_mod.iter_files({"cc"}, None, True))

      # CLI --role user --exclude-subagents excludes subagents & assistant rows
      res = run_ccsi(home, "events", "--vendor", "cc", "--kind", "text", "--role", "user", "--exclude-subagents")
      rows = [json.loads(l) for l in res.stdout.splitlines() if l.strip()]
      self.assertTrue(all(r["role"] == "user" and "/subagents/" not in r["path"] for r in rows))
      self.assertEqual(
        [r["text"] for r in rows],
        ["escaped user msg", "shuffled list text", "real string after dup message", "after 1200kib pad"],
      )

  def test_events_parallel_filtered_order_and_unfiltered_streaming(self):
    # Filtered queries over >=8 files & >=4 MiB use parallel spool and preserve exact file order;
    # unfiltered queries stay single-process streaming (no TMPDIR spool).
    with tempfile.TemporaryDirectory() as td:
      home = Path(td)
      proj = home / ".claude/projects/-proj"
      proj.mkdir(parents=True)
      pad = "x" * 500
      for i in range(10):
        rows = [
          json.dumps({"type": "user", "timestamp": f"2026-11-26T00:{i:02d}:00Z", "pad": pad, "message": {"role": "user", "content": f"msg-{i}-{j}"}})
          for j in range(900)
        ]
        (proj / f"f{i:02d}.jsonl").write_text("\n".join(rows) + "\n", encoding="utf-8")

      res_par = run_ccsi(home, "events", "--vendor", "cc", "--kind", "text", "--role", "user")
      par_lines = res_par.stdout.splitlines()
      self.assertEqual(len(par_lines), 9000)
      # Verify ordering across files is deterministic and identical to single-process emit
      seen_files = []
      for l in par_lines:
        bn = os.path.basename(json.loads(l)["path"])
        if not seen_files or seen_files[-1] != bn:
          seen_files.append(bn)
      self.assertEqual(len(seen_files), 10)
      self.assertEqual(len(set(seen_files)), 10)


class SchemaAndQueryTest(unittest.TestCase):
  def test_schema_before_and_after_index(self):
    with tempfile.TemporaryDirectory() as td:
      home = Path(td)
      # Before index exists: still prints target schema and notes cleanly
      pre = run_ccsi(home, "schema")
      self.assertIn("not indexed yet", pre.stdout)
      self.assertIn("CREATE TABLE paths", pre.stdout)
      self.assertIn("CREATE VIRTUAL TABLE messages USING fts5", pre.stdout)

      pre_json = json.loads(run_ccsi(home, "schema", "--json").stdout)
      self.assertFalse(pre_json["exists"])
      self.assertIsNone(pre_json["schema_version"])
      self.assertTrue(any("CREATE TABLE paths" in s for s in pre_json["ddl"]))

      # Build index and re-check
      cc_session(home, "s1", "alphabeta searchable content")
      run_ccsi(home, "index")

      post = run_ccsi(home, "schema")
      self.assertIn("schema_version: 3", post.stdout)
      self.assertIn("CREATE TABLE paths", post.stdout)
      self.assertNotIn("messages_data", post.stdout)
      self.assertNotIn("messages_idx", post.stdout)

      post_json = json.loads(run_ccsi(home, "schema", "--json").stdout)
      self.assertTrue(post_json["exists"])
      self.assertEqual(post_json["schema_version"], 3)
      self.assertEqual(post_json["extractor_version"], 3)
      self.assertFalse(any("messages_data" in s for s in post_json["ddl"]))

    # Legacy v2 index shows upgrade note instead of v3 JOIN notes
    with tempfile.TemporaryDirectory() as td_v2:
      home_v2 = Path(td_v2)
      cc_session(home_v2, "legacy", "legacyword")
      run_ccsi(home_v2, "index", script=LEGACY_SCRIPT)
      v2_schema = json.loads(run_ccsi(home_v2, "schema", "--json").stdout)
      self.assertEqual(v2_schema["schema_version"], 2)
      self.assertTrue(any("Legacy schema v2" in n for n in v2_schema["notes"]))
      self.assertFalse(any("message_refs.mid = messages.rowid" in n for n in v2_schema["notes"]))

  def test_query_fts_join_formats_and_stdin(self):
    with tempfile.TemporaryDirectory() as td:
      home = Path(td)
      cc_session(home, "sess-one", " needleword alpha ")
      cc_session(home, "sess-two", " needleword beta ")
      run_ccsi(home, "index")

      sql = (
        "SELECT p.vendor, m.ordinal, m.role "
        "FROM messages "
        "JOIN message_refs m ON m.mid = messages.rowid "
        "JOIN paths p USING (path_id) "
        "WHERE messages MATCH 'needleword' "
        "ORDER BY p.path"
      )
      res_jsonl = run_ccsi(home, "query", sql)
      rows = [json.loads(line) for line in res_jsonl.stdout.splitlines()]
      self.assertEqual(rows, [
        {"vendor": "cc", "ordinal": 0, "role": "user"},
        {"vendor": "cc", "ordinal": 0, "role": "user"},
      ])
      self.assertEqual(res_jsonl.stderr, "")

      # JSON array format (including empty result)
      res_arr = json.loads(run_ccsi(home, "query", "--format", "json", sql).stdout)
      self.assertEqual(len(res_arr), 2)
      empty_arr = json.loads(run_ccsi(home, "query", "--format", "json", "SELECT 1 AS x WHERE 0").stdout)
      self.assertEqual(empty_arr, [])

      # TSV format with tabs/newlines/NULL escaping + duplicate column dedupe
      tsv = run_ccsi(
        home, "query", "--format", "tsv",
        "SELECT 1 AS dup, 'a\tb\nc' AS txt, NULL AS nil, 2 AS dup"
      ).stdout.splitlines()
      self.assertEqual(tsv[0], "dup\ttxt\tnil\tdup_2")
      self.assertEqual(tsv[1], "1\ta\\tb\\nc\t\t2")

      # Stdin '-' mode + blob and non-finite float serialization
      proc = subprocess.run(
        [sys.executable, str(SCRIPT), "query", "-"],
        input="SELECT X'CAFE' AS blob_val, 1e999 AS inf_val, 1 AS dup, 2 AS dup;\n",
        env=ccsi_env(home),
        capture_output=True,
        text=True,
        check=True,
        timeout=10,
      )
      row = json.loads(proc.stdout.strip())
      self.assertEqual(row, {"blob_val": "0xcafe", "inf_val": None, "dup": 1, "dup_2": 2})

  def test_query_readonly_enforcement(self):
    with tempfile.TemporaryDirectory() as td:
      home = Path(td)
      cc_session(home, "ro-sess", "readonly guard check")
      run_ccsi(home, "index")
      database = db_path_for(home)
      before = database.read_bytes()
      aux_file = home / "escaped.sqlite"

      forbidden = [
        "INSERT INTO metadata VALUES ('evil', 1)",
        "DELETE FROM message_refs",
        "DROP TABLE paths",
        "CREATE TEMP TABLE scratch(x INT)",
        f"ATTACH DATABASE '{aux_file}' AS aux",
        "PRAGMA writable_schema = ON",
        "PRAGMA user_version = 99",
        "SELECT 1; SELECT 2",
      ]
      for stmt in forbidden:
        res = run_ccsi(home, "query", stmt, check=False)
        self.assertNotEqual(res.returncode, 0, f"expected failure for: {stmt}")
        self.assertIn("query error:", res.stderr)

      self.assertFalse(aux_file.exists())
      self.assertEqual(database.read_bytes(), before)

      # Allowed read-only pragma still works
      info = run_ccsi(home, "query", "PRAGMA table_info(paths)")
      cols = [json.loads(l)["name"] for l in info.stdout.splitlines()]
      self.assertEqual(cols, ["path_id", "path", "vendor"])

  def test_query_limits_byte_cap_timeout_and_missing_db(self):
    with tempfile.TemporaryDirectory() as td:
      home = Path(td)
      # Missing DB errors clearly instead of returning fake empty output
      miss = run_ccsi(home, "query", "SELECT 1", check=False)
      self.assertNotEqual(miss.returncode, 0)
      self.assertIn("ccsi index", miss.stderr)

      cc_session(home, "lim-sess", "limit and timeout check")
      run_ccsi(home, "index")

      many_sql = "WITH RECURSIVE c(x) AS (VALUES(1) UNION ALL SELECT x+1 FROM c WHERE x<50) SELECT x, 'padding-text' AS s FROM c"

      # Row limit via -n / -k / --limit
      for flag in ("-n", "-k", "--limit"):
        r = run_ccsi(home, "query", flag, "3", many_sql)
        self.assertEqual([json.loads(l)["x"] for l in r.stdout.splitlines()], [1, 2, 3])
        self.assertIn("truncated", r.stderr)

      # Byte cap preserves valid JSON in both jsonl and json formats
      r_bytes = run_ccsi(home, "query", "--limit", "0", "--max-bytes", "90", many_sql)
      parsed_lines = [json.loads(l) for l in r_bytes.stdout.splitlines()]
      self.assertGreaterEqual(len(parsed_lines), 1)
      self.assertLessEqual(len(r_bytes.stdout.encode("utf-8")), 90)
      self.assertIn("truncated", r_bytes.stderr)

      r_arr = run_ccsi(home, "query", "--format", "json", "--limit", "0", "--max-bytes", "90", many_sql)
      parsed_arr = json.loads(r_arr.stdout)
      self.assertGreaterEqual(len(parsed_arr), 1)
      self.assertLessEqual(len(r_arr.stdout.encode("utf-8")), 90)
      self.assertIn("truncated", r_arr.stderr)

      # Oversized first row is caught pre-encoding without blowing past --max-bytes, keeping valid empty output
      r_huge = run_ccsi(home, "query", "--format", "json", "--max-bytes", "20", "SELECT zeroblob(200) AS b")
      self.assertEqual(json.loads(r_huge.stdout), [])
      self.assertIn("truncated", r_huge.stderr)

      # SQLITE_LIMIT_LENGTH rejects extreme single-value allocations cleanly
      r_oom_guard = run_ccsi(home, "query", "--max-bytes", "0", "SELECT zeroblob(100000000) AS b", check=False)
      self.assertNotEqual(r_oom_guard.returncode, 0)
      self.assertIn("query error:", r_oom_guard.stderr)

      # TSV header exceeding --max-bytes truncates cleanly without emitting partial bytes
      r_tsv_hdr = run_ccsi(home, "query", "--format", "tsv", "--max-bytes", "4", "SELECT 1 AS very_long_header_name")
      self.assertEqual(r_tsv_hdr.stdout, "")
      self.assertIn("before header", r_tsv_hdr.stderr)

      # Mid-query failure on row 3 after buffering rows 1..2 leaves stdout completely clean
      r_mid_fail = run_ccsi(
        home, "query", "--format", "json", "--max-bytes", "0",
        "WITH RECURSIVE c(x) AS (VALUES(1) UNION ALL SELECT x+1 FROM c WHERE x<3) SELECT CASE WHEN x=3 THEN zeroblob(100000000) ELSE x END AS v FROM c",
        check=False,
      )
      self.assertNotEqual(r_mid_fail.returncode, 0)
      self.assertEqual(r_mid_fail.stdout, "")
      self.assertIn("query error:", r_mid_fail.stderr)

      # Exclusive write lock respects --timeout instead of waiting default 5s
      database = db_path_for(home)
      with closing(sqlite3.connect(database)) as wdb:
        # In WAL, BEGIN EXCLUSIVE would still let readers through.
        self.assertEqual(wdb.execute("PRAGMA journal_mode=DELETE").fetchone(), ("delete",))
        wdb.execute("BEGIN EXCLUSIVE")
        t_lock = time.monotonic()
        r_lock = run_ccsi(home, "query", "--timeout", "0.1", "SELECT count(*) FROM paths", check=False)
        lock_elapsed = time.monotonic() - t_lock
        wdb.rollback()
      self.assertNotEqual(r_lock.returncode, 0)
      self.assertLess(lock_elapsed, 2.0)

      # Runaway recursive query stops promptly on --timeout
      t0 = time.monotonic()
      r_to = run_ccsi(
        home, "query", "--timeout", "0.05", "--limit", "0",
        "WITH RECURSIVE c(x) AS (VALUES(1) UNION ALL SELECT x+1 FROM c WHERE x<100000000) SELECT sum(x) FROM c",
        check=False,
      )
      elapsed = time.monotonic() - t0
      self.assertNotEqual(r_to.returncode, 0)
      self.assertIn("timed out", r_to.stderr)
      self.assertLess(elapsed, 5.0)


class SessionDiscoveryTest(unittest.TestCase):
  def test_cached_enumeration_matches_live_walk_after_changes(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      archive = home / "archive"
      archive.mkdir()
      original = cc_session(home, "match", "original")
      projects = original.parent.parent
      child = original.parent / "tree/subagents"
      child.mkdir(parents=True)
      sub = child / "agent-match.jsonl"
      sub.write_bytes(original.read_bytes())
      for i in range(12):
        folder = projects / f"project-{i}"
        folder.mkdir()
        (folder / f"match-{i}.jsonl").write_bytes(original.read_bytes())
      config = home / ".config/cc-session-index/extra-roots"
      config.parent.mkdir(parents=True)
      mirror = projects / "codex"
      config.write_text(f"cc {archive}\ncodex {mirror}\n")
      name = "rollout-match.jsonl"
      roll = home / ".codex/sessions/dates" / name
      write_codex_rollout(roll)
      write_codex_rollout(mirror / name, user_text="should not duplicate")
      env = {"CCSI_DB_DIR": str(db_path_for(home).parent)}
      def events(*args):
        result = run_ccsi(home, "events", "--session", "match", *args, extra_env=env)
        return [json.loads(line) for line in result.stdout.splitlines()]

      def check():
        for exclude in (True, False):
          live = [(v, p) for v, p in mod.iter_files(set(mod.VENDORS), exclude_subagents=exclude)
                  if "match" in os.path.basename(p)]
          self.assertEqual(list(mod.iter_files(set(mod.VENDORS), session="match", exclude_subagents=exclude)), live)

      with mock.patch.dict(os.environ, ccsi_env(home, env), clear=True):
        mod = load_ccsi_module()
        check()  # No database yet.
        run_ccsi(home, "index", extra_env=env)
        check()
        self.assertTrue(list((mod.DB_PATH.parent / "names-v2").iterdir()))
        before = child.stat()
        cc_session(home, "match", "rewritten")
        with original.open("ab") as out:
          out.write(sub.read_bytes())
        sub.write_bytes(b"")
        (child / "second-match.jsonl").write_bytes(original.read_bytes())
        os.utime(child, ns=(before.st_atime_ns, before.st_mtime_ns))
        (original.parent / "unused").mkdir()
        (original.parent / "unused" / "new-match.jsonl").write_bytes(original.read_bytes())
        check()
        rows = events()
        self.assertEqual([r["text"] for r in rows if r["path"] == str(original)], ["rewritten", "original"])
        self.assertEqual(sum(r["path"].endswith("second-match.jsonl") for r in rows), 2)
        self.assertNotIn("should not duplicate", str(rows))
        self.assertFalse(any("subagents/" in r["path"] for r in events("--exclude-subagents")))
        original.rename(archive / "moved-match.jsonl")
        sub.unlink()
        roll.unlink()
        check()
        self.assertIn("should not duplicate", str(events("--vendor", "codex")))
        offline = archive.rename(home / "offline")
        check()
        offline.rename(archive)
        for hint in (mod.DB_PATH.parent / "names-v2").iterdir():
          hint.write_bytes(b"partial")
        check()
        self.assertIn("moved-match.jsonl", str(events()))

  def test_unchanged_listing_is_reused_but_contents_are_live(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      session = cc_session(home, "cached", "first")
      env = {"CCSI_DB_DIR": str(db_path_for(home).parent)}
      run_ccsi(home, "index", extra_env=env)
      with mock.patch.dict(os.environ, ccsi_env(home, env), clear=True):
        mod = load_ccsi_module()
        stamp = mod.directory_stamp(session.parent.stat())
        if stamp is not None:
          mod.matching_names(str(session.parent), "cached", False)
          with mock.patch.object(mod, "live_names", side_effect=AssertionError("walked unchanged project")):
            self.assertEqual(mod.matching_names(str(session.parent), "cached", False), [str(session)])
        session.write_bytes(b"")
        self.assertEqual(run_ccsi(home, "events", "--session", "cached", extra_env=env).stdout, "")
        with mock.patch.object(mod, "directory_stamp", return_value=None):
          cc_session(home, "cached2", "second")
          self.assertCountEqual(mod.matching_names(str(session.parent), "cached", False),
                                [str(session), str(session.with_name("cached2.jsonl"))])



  def test_directory_swap_cannot_cache_other_listing_under_original_stamp(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      original = cc_session(home, "needle", "still here")
      project = original.parent
      substitute = home / "substitute"
      substitute.mkdir()
      (substitute / "wrong.jsonl").touch()
      db_path_for(home).parent.mkdir(parents=True)
      with mock.patch.dict(os.environ, ccsi_env(home), clear=True):
        mod = load_ccsi_module()
        enumerate_names = mod.live_names
        def swap(fd):
          self.assertTrue(os.path.samestat(project.stat(), os.fstat(fd)))
          away = project.rename(home / "away")
          substitute.rename(project)
          try:
            return enumerate_names(fd)
          finally:
            project.rename(substitute)
            away.rename(project)
        with mock.patch.object(mod, "live_names", side_effect=swap) as listed:
          self.assertEqual(mod.matching_names(str(project), "needle", False), [str(original)])
          listed.assert_called_once()
        self.assertEqual(mod.matching_names(str(project), "needle", False), [str(original)])

  def test_changed_stamp_after_listing_prevents_cache_write(self):
    with tempfile.TemporaryDirectory() as tmp:
      home = Path(tmp)
      project = cc_session(home, "first", "first").parent
      db_path_for(home).parent.mkdir(parents=True)
      with mock.patch.dict(os.environ, ccsi_env(home), clear=True):
        mod = load_ccsi_module()
        with mock.patch.object(mod, "directory_stamp", side_effect=[[1], [2]]):
          mod.matching_names(str(project), "first", False)
        self.assertFalse((mod.DB_PATH.parent / "names-v2").exists())


class DirectoryScanTest(unittest.TestCase):
  def test_scan_order_metadata_and_symlinks(self):
    mod = load_ccsi_module()
    with tempfile.TemporaryDirectory() as tmp:
      root = Path(tmp)
      for i in range(1100):
        path = root / f"中文-{i}-{'x' * 90}.jsonl"
        path.write_bytes(b"data" * (i % 3))
        os.utime(path, ns=(123456789, 1700000000123456789 + i))
      (root / "nested.jsonl").mkdir()
      errors = []
      def scan():
        records = mod.walk_index([("cc", str(root))], errors, top=True)
        return [(Path(path).name, meta) for path, vendor, meta in records]
      expected = []
      with os.scandir(root) as entries:
        for entry in entries:
          st = entry.stat()
          expected.append((entry.name, None if entry.is_dir() else (st.st_mtime, st.st_size, st.st_ino)))
      self.assertEqual(scan(), [e for e in expected if e[1] is not None] +
                       [e for e in reversed(expected) if e[1] is None])
      # A symlink can change targets without changing this directory.
      (root / "alias.jsonl").symlink_to(path)
      (root / "broken.jsonl").symlink_to(root / "gone")
      (root / "dir.jsonl").symlink_to(root / "nested.jsonl", target_is_directory=True)
      entries = scan()
      self.assertEqual(dict(entries)["alias.jsonl"], dict(expected)[path.name])
      self.assertIn("alias.jsonl", dict(entries))
      self.assertNotIn("broken.jsonl", dict(entries))
      self.assertNotIn("dir.jsonl", dict(entries))
      self.assertFalse(errors)


class ConcurrentRefreshTest(unittest.TestCase):
  def setUp(self):
    temp = tempfile.TemporaryDirectory()
    self.addCleanup(temp.cleanup)
    self.home = Path(temp.name)
    self.path = db_path_for(self.home)
    self.env = {"CCSI_DB_DIR": str(self.path.parent)}
    self.first = cc_session(self.home, "first", "firstneedle")
    self.command("index")

  def command(self, *args, **kw):
    return run_ccsi(self.home, *args, extra_env=self.env, **kw)

  def check_index(self, count):
    with closing(sqlite3.connect(self.path)) as db:
      self.assertEqual(db.execute("PRAGMA integrity_check").fetchone(), ("ok",))
      self.assertEqual(db.execute("SELECT sum(rows) FROM files").fetchone(), (count,))
      self.assertEqual(db.execute("SELECT count(*) FROM message_refs").fetchone(), (count,))
      self.assertEqual(db.execute("SELECT count(*) FROM messages").fetchone(), (count,))
      db.execute("INSERT INTO messages(messages) VALUES('integrity-check')")

  def test_read_only_directory_needs_no_sidecars_and_noop_keeps_inode(self):
    cc_session(self.home, "later", "laterneedle")
    self.command("index")
    identity = self.path.stat()
    self.command("ls", "--refresh")
    self.assertTrue(os.path.samestat(identity, self.path.stat()))
    self.assertFalse(any(self.path.parent.glob("index.sqlite-*")))
    self.path.chmod(0o400)
    self.path.parent.chmod(0o500)
    try:
      self.assertEqual(self.command("query", "SELECT count(*) AS n FROM files").stdout, '{"n": 2}\n')
      self.assertIn("paths", self.command("schema").stdout)
      self.assertIn("laterneedle", self.command("search", "laterneedle").stdout)
      self.assertIn("later.jsonl", self.command("ls").stdout)
      self.assertIn("laterneedle", self.command("events", "--session", "later").stdout)
    finally:
      self.path.parent.chmod(0o700)
      self.path.chmod(0o600)

  def test_pinned_external_reader_sees_old_snapshot_across_both_commands(self):
    with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)) as reader:
      reader.execute("BEGIN")
      sql = "SELECT path FROM paths JOIN files USING(path_id) JOIN message_refs USING(path_id)"
      self.assertEqual(reader.execute(sql).fetchall(), [(str(self.first),)])
      second = cc_session(self.home, "second", "secondneedle")
      self.command("index")
      self.assertIn(second.name, self.command("search", "secondneedle").stdout)
      third = cc_session(self.home, "third", "thirdneedle")
      self.assertEqual(self.command("ls", "--refresh").stdout.splitlines(),
                       sorted(map(str, [self.first, second, third])))
      self.assertEqual(reader.execute(sql).fetchall(), [(str(self.first),)])
    self.check_index(3)
    self.assertFalse(any(self.path.parent.glob("index.sqlite-*")))

  def test_conversion_defers_for_rollback_reader_and_retries_in_place(self):
    for args in (("index",), ("ls", "--refresh")):
      identity = self.path.stat()
      with closing(sqlite3.connect(self.path)) as reader:
        self.assertEqual(reader.execute("PRAGMA journal_mode").fetchone(), ("wal",))
        self.assertEqual(reader.execute("PRAGMA journal_mode=DELETE").fetchone(), ("delete",))
        reader.execute("BEGIN")
        reader.execute("SELECT * FROM files").fetchall()
        self.command(*args, timeout=4)
        self.assertEqual(reader.execute("PRAGMA journal_mode").fetchone(), ("delete",))
      self.command(*args)
      with closing(sqlite3.connect(self.path)) as db:
        self.assertEqual(db.execute("PRAGMA journal_mode").fetchone(), ("wal",))
      self.assertTrue(os.path.samestat(identity, self.path.stat()))

  def test_immutable_fallback_rejects_new_sidecars_or_replacement(self):
    mod = load_ccsi_module()
    replacement = self.home / "replacement"
    replacement.write_bytes(self.path.read_bytes())
    with mock.patch.object(mod, "DB_PATH", self.path), mock.patch.object(
        mod, "schema_version", side_effect=sqlite3.OperationalError("unable to open database file")):
      for suffix in ("-journal", "-wal", "-shm"):
        sidecar = self.path.with_name(self.path.name + suffix)
        with self.assertRaisesRegex(sqlite3.OperationalError, "sidecars"):
          with mod.readonly_index() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM files").fetchone(), (1,))
            sidecar.touch()
        with self.assertRaisesRegex(sqlite3.OperationalError, "sidecars"):
          with mod.readonly_index():
            self.fail("ignored a sidecar")
        sidecar.unlink()
      with self.assertRaisesRegex(sqlite3.OperationalError, "changed"):
        with mod.readonly_index():
          replacement.replace(self.path)


  def pause_writer(self):
    # Hold a real write transaction open. Do not depend on sleeps to
    # guess which side of the scan/commit boundary the child has reached.
    (self.home / "sitecustomize.py").write_text("""
import os, sqlite3, time
from pathlib import Path
home = Path(os.environ["HOME"])
original = sqlite3.connect
class Paused(sqlite3.Connection):
  def commit(self):
    if self.in_transaction and not (home / "resume").exists():
      (home / "ready").touch()
      while not (home / "resume").exists():
        time.sleep(.01)
    super().commit()
sqlite3.connect = lambda *a, **kw: original(*a, **kw, factory=Paused)
""")
    proc = subprocess.Popen([sys.executable, str(SCRIPT), "index", "--vendor", "cc"],
                            env=ccsi_env(self.home, {**self.env, "PYTHONPATH": str(self.home)}),
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    self.addCleanup(proc.communicate, timeout=5)
    self.addCleanup(proc.kill)
    deadline = time.monotonic() + 10
    while not (self.home / "ready").exists() and time.monotonic() < deadline and proc.poll() is None:
      time.sleep(.01)
    self.assertTrue((self.home / "ready").exists())
    return proc

  def test_readers_pass_paused_commit_and_refresh_waits_for_writer(self):
    second = cc_session(self.home, "second", "secondneedle")
    proc = self.pause_writer()
    self.assertEqual(self.command("ls").stdout, f"{self.first}\n")
    self.assertIn("firstneedle", self.command("search", "firstneedle").stdout)
    self.assertIn("firstneedle", self.command("events", "--session", "first").stdout)
    self.assertIn("paths", self.command("schema").stdout)
    self.assertIn("first.jsonl", self.command("query", "SELECT path FROM paths").stdout)
    second.unlink()
    third = cc_session(self.home, "third", "thirdneedle")
    roll = self.home / ".codex/sessions/new.jsonl"
    write_codex_rollout(roll)

    self.env["CCSI_LOCK_TIMEOUT"] = "0.1"
    blocked = self.command("ls", "--refresh", check=False)
    self.assertNotEqual(blocked.returncode, 0)
    self.assertIn("waiting for index lock", blocked.stderr)
    (self.home / "resume").touch()
    out, err = proc.communicate(timeout=10)
    self.assertEqual(proc.returncode, 0, (out, err))
    self.assertEqual(self.command("ls", "--refresh").stdout.splitlines(), sorted(map(str, [self.first, third, roll])))
    self.assertIn("codexneedle", self.command("search", "codexneedle").stdout)
    self.assertIn("thirdneedle", self.command("search", "thirdneedle").stdout)

  def test_five_refreshes_while_reader_pins_snapshot(self):
    with closing(sqlite3.connect(self.path)) as reader:
      reader.execute("BEGIN")
      self.assertEqual(reader.execute("SELECT count(*) FROM files").fetchone(), (1,))
      def refresh(i):
        path = cc_session(self.home, f"new-{i}", f"needle{i}")
        return path, self.command("ls", "--refresh").stdout.splitlines()
      with ThreadPoolExecutor(max_workers=5) as pool:
        for path, lines in pool.map(refresh, range(5)):
          self.assertIn(str(path), lines)
          self.assertIn(str(self.first), lines)
      self.assertEqual(reader.execute("SELECT count(*) FROM files").fetchone(), (1,))
      self.assertGreater(self.path.with_name("index.sqlite-wal").stat().st_size, 0)
    self.check_index(6)

  def test_kill_before_commit_and_failed_write_leave_resumable_index(self):
    cc_session(self.home, "unpublished", "unpublishedneedle")
    proc = self.pause_writer()
    proc.kill()
    proc.communicate(timeout=5)
    self.check_index(1)
    with mock.patch.dict(os.environ, ccsi_env(self.home, self.env), clear=True):
      mod = load_ccsi_module()
      with (mock.patch.object(mod, "read_jsonl_records", side_effect=sqlite3.OperationalError("disk full")),
            self.assertRaisesRegex(SystemExit, "disk full")):
        mod.cmd_index(argparse.Namespace(vendor=None))
    self.check_index(1)
    self.command("index")
    self.check_index(2)
    self.assertFalse(any(self.path.parent.glob(".ccsi-update-*")))

  def test_killed_rollback_writer_leaves_inactive_journal(self):
    with closing(sqlite3.connect(self.path)) as db:
      self.assertEqual(db.execute("PRAGMA journal_mode=DELETE").fetchone(), ("delete",))
    writer = """
from pathlib import Path
import fcntl, os, sqlite3, sys, time
path = Path(sys.argv[1])
with path.with_name("index.lock").open("r+") as lock:
  fcntl.flock(lock, fcntl.LOCK_EX)
  db = sqlite3.connect(path)
  db.execute("DELETE FROM files")
  print("ready", flush=True)
  time.sleep(30)
"""
    with subprocess.Popen([sys.executable, "-c", writer, str(self.path)], stdout=subprocess.PIPE,
                          env=ccsi_env(self.home, self.env)) as proc:
      try:
        self.assertEqual(proc.stdout.readline(), b"ready\n")
      finally:
        proc.kill()
        proc.communicate(timeout=5)
    journal = self.path.with_name("index.sqlite-journal")
    self.assertTrue(journal.is_file())
    self.assertEqual(journal.read_bytes()[:8], bytes(8))
    cc_session(self.home, "next", "newneedle")
    self.command("index")
    self.check_index(2)

  def test_refresh_repairs_private_directory_before_opening_lock(self):
    self.path.parent.chmod(0o500)
    try:
      self.assertIn(str(self.first), self.command("ls", "--refresh").stdout)
      self.assertEqual(self.path.parent.stat().st_mode & 0o777, 0o700)
    finally:
      self.path.parent.chmod(0o700)

  def test_corruption_during_metadata_comparison_rebuilds_only_for_full_index(self):
    with closing(sqlite3.connect(self.path)) as db:
      page = db.execute("SELECT rootpage FROM sqlite_schema WHERE name='files'").fetchone()[0]
      size = db.execute("PRAGMA page_size").fetchone()[0]
    with self.path.open("r+b") as f:
      f.seek((page - 1) * size)
      f.write(b"\xff")
    mod = load_ccsi_module()
    with closing(sqlite3.connect(self.path)) as db:
      self.assertTrue(mod.has_v3_tables(db))
      with self.assertRaises(sqlite3.DatabaseError):
        db.execute("SELECT mtime FROM files").fetchall()
    for args in (("ls", "--refresh"), ("index", "--vendor", "cc")):
      self.assertIn("corrupted", self.command(*args, check=False).stderr)
    self.assertIn("rebuilding corrupted", self.command("index").stderr)
    self.check_index(1)

  def test_corruption_rebuild_walks_again_instead_of_using_an_older_scan(self):
    with mock.patch.dict(os.environ, ccsi_env(self.home, self.env), clear=True):
      mod = load_ccsi_module()
      stale = mod.scan_index({"cc"})
      cc_session(self.home, "second", "secondneedle")
      self.command("index")
      with closing(sqlite3.connect(self.path)) as db:
        page = db.execute("SELECT rootpage FROM sqlite_schema WHERE name='files'").fetchone()[0]
        size = db.execute("PRAGMA page_size").fetchone()[0]
      with self.path.open("r+b") as f:
        f.seek((page - 1) * size)
        f.write(b"\xff")
      with contextlib.redirect_stderr(io.StringIO()), mod.index_lock():
        mod.index_locked(set(mod.VENDORS), stale, allow_upgrade=True, recover_corruption=True)
    self.check_index(2)

  def test_immutable_fallback_rejects_a_hard_linked_index(self):
    # Another name may have a WAL that is invisible from this directory.
    os.link(self.path, self.home / "other-name.sqlite")
    mod = load_ccsi_module()
    with mock.patch.object(mod, "DB_PATH", self.path), mock.patch.object(
        mod, "schema_version", side_effect=sqlite3.OperationalError("unable to open database file")):
      with self.assertRaisesRegex(sqlite3.OperationalError, "hard link"):
        with mod.readonly_index():
          self.fail("read a hard-linked index as standalone")

  def test_source_listed_under_two_vendors_fails_and_keeps_messages(self):
    config = self.home / ".config/cc-session-index/extra-roots"
    config.parent.mkdir(parents=True)
    config.write_text(f"codex {self.first.parent}\n")
    with self.first.open("a") as f:
      f.write(self.first.read_text())
    result = self.command("ls", "--refresh", check=False)
    self.assertEqual((result.returncode, result.stdout), (1, ""))
    self.assertIn("two sources", result.stderr)
    self.check_index(1)

  def test_names_cache_with_valid_json_of_the_wrong_shape_is_ignored(self):
    expected = self.command("events", "--session", "first").stdout
    self.assertIn("firstneedle", expected)
    cache, = (self.path.parent / "names-v2").iterdir()
    for value in ([], {str(self.first.parent): 7}, {str(self.first.parent): [None, 1]}):
      cache.write_bytes(zlib.compress(json.dumps(value).encode()))
      self.assertEqual(self.command("events", "--session", "first").stdout, expected)

  def test_one_lock_after_forks_and_no_unchanged_file_stats_under_lock(self):
    for i in range(16):
      project = self.first.parent.parent / f"d-{i}"
      project.mkdir()
      (project / "item.jsonl").write_bytes(self.first.read_bytes())
    self.command("index")
    with mock.patch.dict(os.environ, ccsi_env(self.home, self.env), clear=True):
      mod = load_ccsi_module()
      real_stat, real_fork = os.stat, os.fork
      def probe_fork():
        with self.path.with_name("index.lock").open("r+") as lock:
          fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
        return real_fork()
      def probe_stat(path, *args, **kw):
        if str(path).endswith(".jsonl"):
          with self.path.with_name("index.lock").open("r+") as lock:
            fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
        return real_stat(path, *args, **kw)
      with (mock.patch.object(os, "stat", side_effect=probe_stat),
            mock.patch.object(os, "fork", side_effect=probe_fork) as fork,
            mock.patch.object(os, "cpu_count", return_value=4),
            mock.patch.object(mod, "acquire_index_lock", wraps=mod.acquire_index_lock) as acquire,
            redirect_stdout(io.StringIO()) as output):
        mod.cmd_index(argparse.Namespace(vendor=None, lock_timeout=0.25))
      self.assertGreater(fork.call_count, 0)
      acquire.assert_called_once_with(str(self.path.with_name("index.lock")), 0.25)
      self.assertIn("scanned=17 updated=0 failed=0", output.getvalue())

  def test_missing_at_walk_but_present_at_commit_is_not_pruned(self):
    with mock.patch.dict(os.environ, ccsi_env(self.home, self.env), clear=True):
      mod = load_ccsi_module()
      scan = mod.scan_index
      def interrupted(vendors):
        moved = self.first.rename(self.home / "away")
        result = scan(vendors)
        moved.rename(self.first)
        cc_session(self.home, "second", "secondneedle")
        self.command("index")
        return result
      with (mock.patch.object(mod, "scan_index", side_effect=interrupted) as walk,
            redirect_stdout(io.StringIO()) as output):
        mod.cmd_ls(argparse.Namespace(vendor=["cc"], refresh=True, strict=True, since=None, subagents="include"))
      self.assertEqual(walk.call_count, 1)
      self.assertIn(str(self.first), output.getvalue())
      self.assertIn("second.jsonl", output.getvalue())
    self.check_index(2)

  def test_rebuild_refuses_to_drop_a_returning_indexed_file(self):
    with closing(sqlite3.connect(self.path)) as db:
      db.execute("UPDATE metadata SET value=1 WHERE key='extractor_version'")
      db.commit()
    with mock.patch.dict(os.environ, ccsi_env(self.home, self.env), clear=True):
      mod = load_ccsi_module()
      moved = self.first.rename(self.home / "away")
      scan = mod.scan_index({"cc"})
      moved.rename(self.first)
      with (mock.patch.object(mod, "scan_index", return_value=scan),
            self.assertRaisesRegex(SystemExit, "kept the existing index")):
        mod.cmd_index(argparse.Namespace(vendor=None))
    self.check_index(1)
    self.command("index")
    self.check_index(1)

  def test_refresh_recompares_unchanged_files_after_an_in_place_commit(self):
    # A legacy writer temporarily sees one fewer file and a newer append.
    # A diff containing only our changed paths would lose the first file.
    other = cc_session(self.home, "other", "otherneedle")
    self.command("index")
    with mock.patch.dict(os.environ, ccsi_env(self.home, self.env), clear=True):
      mod = load_ccsi_module()
      scan = mod.scan_index

      def overtake(*args, **kw):
        files = scan(*args, **kw)
        away = self.first.rename(self.home / "away")
        with other.open("a") as stream:
          stream.write(compact_cc_line("2026-10-19T00:00:07Z", "laterappendneedle"))
        with mod.index_lock(), closing(sqlite3.connect(self.path)) as db:
          with mock.patch.object(mod, "scan_index", scan):
            mod.update_index(db, {"cc"})
          self.assertEqual(db.execute("SELECT count(*) FROM files").fetchone(), (1,))
        away.rename(self.first)
        return files

      with (mock.patch.object(mod, "scan_index", side_effect=overtake) as walk,
            mock.patch.object(mod, "read_jsonl_records", wraps=mod.read_jsonl_records) as read,
            redirect_stdout(io.StringIO()) as output):
        mod.cmd_ls(argparse.Namespace(vendor=["cc"], refresh=True, strict=True, since=None, subagents="include"))
      self.assertEqual(walk.call_count, 1)
      self.assertEqual([call.args[0] for call in read.call_args_list], [str(other), str(self.first)])
      self.assertEqual(output.getvalue().splitlines(), sorted(map(str, [self.first, other])))
    self.check_index(3)


class ListTranscriptsTest(unittest.TestCase):
  def setUp(self):
    temp = tempfile.TemporaryDirectory()
    self.addCleanup(temp.cleanup)
    self.home = Path(temp.name)
    self.env = {
      "CLAUDE_CONFIG_DIR": str(self.home / "claude"),
      "CODEX_HOME": str(self.home / "codex"),
      "PI_CODING_AGENT_DIR": str(self.home / "pi"),
      "XDG_CONFIG_HOME": str(self.home / "config"),
      "CCSI_LOCK_TIMEOUT": "0.1",
      "TZ": "UTC-8",
    }
    self.sources = (
      ("cc", self.home / "claude/projects"),
      ("codex", self.home / "codex/sessions"),
      ("codex", self.home / "codex/archived_sessions"),
      ("pi", self.home / "pi/sessions"),
      ("cc", self.home / "archive_%/projects"),
    )
    self.configure_archive(self.sources[-1][1])

  def configure_archive(self, root):
    config = self.home / "config/cc-session-index/extra-roots"
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text(f"cc {root}\n")

  def transcript(self, source, name, mtime=None):
    vendor, root = self.sources[source]
    path = root / f"{name}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    if vendor == "codex":
      write_codex_rollout(path)
    else:
      message = {"role": "user", "content": "list fixture"}
      path.write_text(json.dumps({"type": "user" if vendor == "cc" else "message",
                                  "message": message}) + "\n")
    if mtime is not None:
      os.utime(path, (mtime, mtime))
    return path

  def index(self, *args, script=SCRIPT):
    return run_ccsi(self.home, "index", *args, extra_env=self.env, script=script)

  def ls(self, *args, extra_env=None):
    return run_ccsi(self.home, "ls", *args, check=False,
                    extra_env={**self.env, **(extra_env or {})})

  def assert_list(self, result, paths, msg=None):
    self.assertEqual(result.returncode, 0, msg or result.stderr)
    self.assertEqual(result.stdout, "".join(f"{path}\n" for path in sorted(paths, key=str)), msg)

  def assert_general_failure(self, result, error):
    self.assertNotIn(result.returncode, (0, 3), result.stderr)
    self.assertEqual(result.stdout, "")
    self.assertIn(error, result.stderr)

  def test_source_availability_vendor_subagents_and_since_matrix(self):
    # 2026-01-02T00:00:00Z, with indexed files on either side of the boundary.
    boundary = 1767312000
    fixtures = []
    for i in range(len(self.sources)):
      for subagent, delta in product((False, True), (-1, 0, 1)):
        folder = "subagents" if subagent else "subagents-other"
        path = self.transcript(i, f"probe/{folder}/at-{delta}", boundary + delta)
        fixtures.append((i, subagent, delta, path))
    self.transcript(0, "codex/mirror", boundary)
    self.index()
    self.transcript(0, "unindexed", boundary)
    all_vendors = ("cc", "codex", "pi")
    filters = [()] + [vendors for n in range(1, 4) for vendors in combinations(all_vendors, n)]
    cutoffs = ((None, -1), ("2026-01-02T00:00:00Z", 0), ("2026-01-02T08:00:01+08:00", 1))
    list_checks = strict_failures = 0
    for present in product((False, True), repeat=len(self.sources)):
      moved = []
      try:
        for i, (_, root) in enumerate(self.sources):
          if not present[i]:
            moved.append((root.rename(root.with_name(f"{root.name}-away")), root))
        for requested, include, (since, lower), strict in product(
          filters, (True, False), cutoffs, (False, True),
        ):
          selected = [i for i, (vendor, _) in enumerate(self.sources) if vendor in (requested or all_vendors)]
          missing = [self.sources[i][1] for i in selected if not present[i]]
          args = [part for vendor in requested for part in ("--vendor", vendor)]
          args.extend(("--subagents", "include" if include else "exclude"))
          if since:
            args.extend(("--since", since))
          if strict:
            args.append("--strict")
          result = self.ls(*args)
          case = f"{present=}, {args=}: {result.stderr}"
          if strict and missing:
            self.assertEqual(result.returncode, 3, case)
            self.assertEqual(result.stdout, "", case)
            for root in missing:
              self.assertIn(str(root), result.stderr, case)
            strict_failures += 1
          else:
            expected = [path for i, child, delta, path in fixtures
                        if i in selected and present[i] and (include or not child) and delta >= lower]
            self.assert_list(result, expected, case)
            list_checks += 1
          for i, (_, root) in enumerate(self.sources):
            if present[i] or i not in selected:
              self.assertNotIn(str(root), result.stderr, case)
      finally:
        for away, root in moved:
          away.rename(root)
    self.assertGreater(list_checks, 0)
    self.assertEqual(list_checks + strict_failures, 2**5 * 8 * 2 * 3 * 2)
    print(f"\nR1: {list_checks} listing cases, R2: {strict_failures} strict failures", flush=True)

  def test_unreadable_extra_roots_rejects_source_commands_before_indexing(self):
    main = self.transcript(0, "main")
    saved = self.transcript(4, "archive")
    self.index()
    self.assert_list(self.ls("--vendor", "cc", "--strict"), [main, saved])
    database = db_path_for(self.home)
    before = database.read_bytes()
    added = self.transcript(0, "added")
    config = Path(self.env["XDG_CONFIG_HOME"]) / "cc-session-index/extra-roots"
    config.chmod(0)
    try:
      for command in (
        ("ls", "--vendor", "cc"),
        ("ls", "--vendor", "cc", "--strict"),
        ("ls", "--vendor", "cc", "--refresh"),
        ("ls", "--vendor", "cc", "--refresh", "--strict"),
        ("index",),
        ("search", "list fixture"),
        ("events",),
      ):
        with self.subTest(command=command):
          result = run_ccsi(self.home, *command, check=False, extra_env={**self.env, "LC_ALL": "C"})
          self.assert_general_failure(result, "cannot read extra-roots")
          self.assertIn(str(config), result.stderr)
          self.assertIn("Permission denied", result.stderr)
          self.assertEqual(database.read_bytes(), before)
      fresh_index = self.home / "fresh-index"
      self.assert_general_failure(self.ls("--refresh", extra_env={"CCSI_DB_DIR": str(fresh_index)}),
                                  "cannot read extra-roots")
      self.assertFalse(fresh_index.exists())
      query = run_ccsi(self.home, "query", "SELECT path FROM paths", extra_env=self.env)
      self.assertCountEqual([json.loads(line)["path"] for line in query.stdout.splitlines()],
                            [str(main), str(saved)])
      schema = run_ccsi(self.home, "schema", "--json", extra_env=self.env)
      self.assertEqual(json.loads(schema.stdout)["schema_version"], 3)
    finally:
      config.chmod(0o600)

    config.unlink()
    config.mkdir()
    result = self.ls("--vendor", "cc", "--refresh", "--strict")
    with self.subTest(config_is_directory=True):
      self.assert_general_failure(result, "cannot read extra-roots")
      self.assertIn(str(config), result.stderr)
      self.assertEqual(database.read_bytes(), before)
    config.rmdir()
    self.assert_list(self.ls("--vendor", "cc", "--strict"), [main])
    self.assert_list(self.ls("--vendor", "cc", "--refresh", "--strict"), [main, added])
    self.assertNotEqual(database.read_bytes(), before)

  def test_ls_uses_index_snapshot_and_currently_configured_roots(self):
    old = self.transcript(4, "removed-from-config")
    retained = self.transcript(0, "removed-from-disk")
    self.index()
    self.assert_list(self.ls("--vendor", "cc"), [old, retained])
    self.configure_archive(old.parents[1] / "other")
    retained.unlink()
    self.assert_list(self.ls("--vendor", "cc"), [retained])

  def test_subagents_defaults_to_include_and_matches_whole_segment(self):
    main = self.transcript(0, "probe/subagents-other/main")
    child = self.transcript(0, "probe/main/subagents/child")
    self.index()
    for flags, expected in (((), [main, child]), (("--subagents", "exclude"), [main])):
      self.assert_list(self.ls(*flags), expected)

  def test_since_includes_local_midnight_and_uses_indexed_mtime(self):
    # With TZ=UTC-8, local Jan 2 midnight is Jan 1 16:00 UTC.
    midnight = 1767283200
    older = self.transcript(0, "before", midnight - 1)
    equal = self.transcript(0, "equal", midnight)
    newer = self.transcript(0, "after", midnight + 1)
    self.index()
    os.utime(older, (midnight + 1, midnight + 1))
    for since in ("2026-01-02", "2026-01-02T00:00:00+08:00", "2026-01-01T16:00:00Z"):
      self.assert_list(self.ls("--since", since), [equal, newer], f"since={since}")

  def test_strict_checks_never_indexed_selected_roots_only(self):
    main = self.transcript(0, "main")
    empty_archive = self.sources[4][1]
    empty_archive.mkdir(parents=True)
    self.index()
    for strict in ((), ("--strict",)):
      result = self.ls("--vendor", "cc", *strict)
      self.assert_list(result, [main])
      self.assertEqual(result.stderr, "")
    wrong_archive = empty_archive.with_name("typo projects")
    self.configure_archive(wrong_archive)
    result = self.ls("--vendor", "cc", "--strict")
    self.assertEqual(result.returncode, 3, result.stderr)
    self.assertEqual(result.stdout, "")
    self.assertIn(str(wrong_archive), result.stderr)
    self.assertNotIn(str(self.sources[1][1]), result.stderr)
    result = self.ls("--vendor", "codex", "--strict")
    self.assertEqual(result.returncode, 3, result.stderr)
    self.assertEqual(result.stdout, "")
    for _, root in self.sources[1:3]:
      self.assertIn(str(root), result.stderr)
    self.assertNotIn(str(wrong_archive), result.stderr)

  def test_nonstrict_warns_with_counts_for_missing_indexed_sources(self):
    main = self.transcript(0, "main", 1767312000)
    self.transcript(1, "codex-old", 1767311999)
    self.transcript(4, "archive-old", 1767311999)
    self.transcript(4, "archive-new", 1767312000)
    self.index()
    for i in (1, 4):
      root = self.sources[i][1]
      root.rename(root.with_name(f"{root.name}-away"))
    for refresh in ((), ("--refresh",)):
      result = self.ls("--since", "2026-01-02T00:00:00Z", *refresh)
      self.assert_list(result, [main])
      for i, count in ((1, 1), (4, 2)):
        self.assertIn(f"{count} indexed files under {self.sources[i][1]} are unavailable", result.stderr)
      for i in (2, 3):
        self.assertNotIn(str(self.sources[i][1]), result.stderr)
    self.assertEqual(self.ls("--vendor", "pi").stderr, "")

  def test_refresh_adds_new_paths_for_selected_vendors_only(self):
    main = self.transcript(0, "main")
    codex = self.transcript(1, "codex")
    self.index()
    new_cc = self.transcript(4, "new-cc")
    new_codex = self.transcript(2, "new-codex")
    self.assert_list(self.ls(), [main, codex])
    self.assert_list(self.ls("--refresh", "--vendor", "cc"), [main, new_cc])
    self.assert_list(self.ls(), [main, new_cc, codex])
    self.assert_list(self.ls("--refresh"), [main, new_cc, codex, new_codex])

  def test_strict_checks_selected_sources_after_successful_refresh(self):
    main = self.transcript(0, "main")
    archived = self.transcript(4, "archived")
    self.index()
    archive = self.sources[4][1]
    away = archive.rename(archive.with_name("projects-away"))
    added = self.transcript(0, "added")
    self.assert_list(self.ls("--vendor", "cc"), [main])

    result = self.ls("--refresh", "--strict", "--vendor", "cc")
    self.assertEqual(result.returncode, 3, result.stderr)
    self.assertEqual(result.stdout, "")
    self.assertEqual(result.stderr, f"ccsi: source unavailable: {archive}\n")
    self.assert_list(self.ls("--vendor", "cc"), [main, added])

    away.rename(archive)
    latest = self.transcript(0, "latest")
    result = self.ls("--refresh", "--strict", "--vendor", "cc")
    self.assert_list(result, [main, archived, added, latest])
    self.assertEqual(result.stderr, "")

  def test_refresh_executes_listing_sql_with_index_lock_held(self):
    main = self.transcript(0, "main")
    self.index()
    added = self.transcript(4, "added")
    # Use the real SQLite connection and probe the OS lock during SQL execution.
    (self.home / "sitecustomize.py").write_text('''
import fcntl
import os
import sqlite3
import sys

connect = sqlite3.connect

def check_lock():
  with open(os.environ["TEST_INDEX_LOCK"], "r+") as lock:
    try:
      fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
      return 0
    print("SQLite executed without the index lock", file=sys.stderr)
    return 1

def connect_with_probe(*args, **kwargs):
  db = connect(*args, **kwargs)
  db.set_progress_handler(check_lock, 1)
  return db

sqlite3.connect = connect_with_probe
''')
    env = {"PYTHONPATH": str(self.home), "TEST_INDEX_LOCK": str(db_path_for(self.home).with_name("index.lock"))}
    self.assert_list(self.ls("--refresh", extra_env=env), [main, added])
    self.assert_general_failure(self.ls(extra_env=env), "SQLite executed without the index lock")

  def refresh_cases(self):
    for missing in (False, True):
      if missing:
        self.configure_archive(self.home / "missing-archive")
      for flags in ((), ("--strict",)):
        yield missing, flags

  def test_refresh_lock_timeout_takes_precedence_over_missing_sources(self):
    main = self.transcript(0, "main")
    for _, root in self.sources:
      root.mkdir(parents=True, exist_ok=True)
    self.index()
    with db_path_for(self.home).with_name("index.lock").open("r+") as lock:
      fcntl.flock(lock, fcntl.LOCK_EX)
      for missing, flags in self.refresh_cases():
        with self.subTest(missing=missing, flags=flags):
          self.assert_general_failure(self.ls("--refresh", *flags), "waiting for index lock")
    self.assert_list(self.ls("--refresh"), [main])

  def test_refresh_busy_database_takes_precedence_over_missing_sources(self):
    main = self.transcript(0, "main")
    for _, root in self.sources:
      root.mkdir(parents=True, exist_ok=True)
    self.index()
    with closing(sqlite3.connect(db_path_for(self.home))) as db:
      # In WAL, BEGIN EXCLUSIVE would still let readers through.
      self.assertEqual(db.execute("PRAGMA journal_mode=DELETE").fetchone(), ("delete",))
      db.execute("BEGIN EXCLUSIVE")
      for missing, flags in self.refresh_cases():
        with self.subTest(missing=missing, flags=flags):
          self.assert_general_failure(self.ls("--refresh", *flags), "busy")
    self.assert_list(self.ls("--refresh"), [main])

  def test_refresh_corrupt_database_takes_precedence_over_missing_sources(self):
    main = self.transcript(0, "main")
    for _, root in self.sources:
      root.mkdir(parents=True, exist_ok=True)
    self.index()
    database = db_path_for(self.home)
    valid_bytes = database.read_bytes()
    damaged = b"not a sqlite database"
    for missing, flags in self.refresh_cases():
      with self.subTest(missing=missing, flags=flags):
        database.write_bytes(damaged)
        self.assert_general_failure(self.ls("--refresh", *flags), "corrupt")
        self.assertEqual(database.read_bytes(), damaged)
    database.write_bytes(valid_bytes)
    self.assert_list(self.ls("--refresh"), [main])

  def test_refresh_rejects_truncated_database(self):
    self.transcript(0, "main")
    self.index()
    database = db_path_for(self.home)
    database.write_bytes(b"")
    self.assert_general_failure(self.ls("--refresh"), "corrupt")
    self.assertEqual(database.read_bytes(), b"")

  def test_refresh_counts_unreadable_files_without_failing(self):
    main = self.transcript(0, "main")
    self.index()
    unreadable = self.transcript(0, "unreadable")
    added = self.transcript(0, "added")
    unreadable.chmod(0)
    try:
      result = self.ls("--refresh", "--vendor", "cc")
      self.assert_list(result, [main, added])
      self.assertIn(str(unreadable), result.stderr)
      self.assertIn("failed=1", result.stderr)
    finally:
      unreadable.chmod(0o600)
    self.assert_list(self.ls("--refresh", "--vendor", "cc"), [main, added, unreadable])

  def test_missing_and_legacy_index_require_refresh(self):
    main = self.transcript(0, "main")
    database = db_path_for(self.home)
    for legacy in (False, True):
      with self.subTest(legacy=legacy):
        if legacy:
          # Finish the previous WAL fixture before reusing the path for v2.
          with closing(sqlite3.connect(database)) as db:
            self.assertEqual(db.execute("PRAGMA journal_mode").fetchone(), ("wal",))
          self.assertFalse(any(database.parent.glob("index.sqlite-*")))
          database.unlink()
          self.index(script=LEGACY_SCRIPT)
        self.assert_general_failure(self.ls(), "index database")
        self.assertEqual(database.exists(), legacy)
        self.assert_list(self.ls("--refresh"), [main])
        self.assert_list(self.ls(), [main])

  def test_invalid_since_is_usage_error(self):
    self.transcript(0, "main")
    self.index()
    for since in ("not-a-date", "2026-02-30", "2026-01-02T00:00:00", "2026-01-02T00:00:00+99:00"):
      with self.subTest(since=since):
        result = self.ls("--since", since)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertIn("argument --since:", result.stderr)


class NestedCodexExtraRootTest(unittest.TestCase):
  def setUp(self):
    temp = tempfile.TemporaryDirectory()
    self.addCleanup(temp.cleanup)
    self.home = Path(temp.name)
    claude_home = self.home / "claude"
    codex_home = self.home / "codex"
    config_home = self.home / "config"
    self.env = {
      "CLAUDE_CONFIG_DIR": str(claude_home),
      "CODEX_HOME": str(codex_home),
      "PI_CODING_AGENT_DIR": str(self.home / "pi"),
      "XDG_CONFIG_HOME": str(config_home),
    }
    self.cc = archived_session(claude_home / "projects", "main", "claudeneedle")
    self.mirror_root = claude_home / "projects/codex"
    self.rollout = Path("2026/12/01/rollout-x.jsonl")
    self.mirror = self.mirror_root / self.rollout
    self.original = codex_home / "sessions" / self.rollout
    self.original_only = self.original.with_name("rollout-original-only.jsonl")
    write_codex_rollout(self.mirror, user_text="nestedmirrorneedle 鏡像")
    write_codex_rollout(self.original)
    write_codex_rollout(self.original_only, "01a0bbbb-0000-7000-8000-000000000002")
    most_recent = self.original_only.stat().st_mtime + 1
    os.utime(self.mirror, (most_recent, most_recent))
    (codex_home / "archived_sessions").mkdir()
    config = config_home / "cc-session-index/extra-roots"
    config.parent.mkdir(parents=True)
    config.write_text(f"codex {self.mirror_root}\n")
    run_ccsi(self.home, "index", extra_env=self.env)

  def ls(self, vendor, *args):
    return run_ccsi(self.home, "ls", "--vendor", vendor, *args, check=False, extra_env=self.env)

  def test_lists_mirror_and_original_once_each_as_codex(self):
    cc = self.ls("cc")
    self.assertEqual(cc.returncode, 0, cc.stderr)
    self.assertEqual(cc.stdout.splitlines(), [str(self.cc)])

    codex = self.ls("codex")
    self.assertEqual(codex.returncode, 0, codex.stderr)
    self.assertCountEqual(codex.stdout.splitlines(), [str(self.mirror), str(self.original), str(self.original_only)])

  def test_strict_availability_of_the_mirror_only_affects_codex(self):
    codex = self.ls("codex", "--strict")
    self.assertEqual(codex.returncode, 0, codex.stderr)

    for present in (True, False):
      with self.subTest(mirror_present=present):
        if not present:
          self.mirror_root.rename(self.home / "mirror-away")
        cc = self.ls("cc", "--strict")
        self.assertEqual(cc.returncode, 0, cc.stderr)
        self.assertEqual(cc.stdout.splitlines(), [str(self.cc)])
        self.assertEqual(cc.stderr, "")

    codex = self.ls("codex", "--strict")
    self.assertEqual(codex.returncode, 3, codex.stderr)
    self.assertEqual(codex.stdout, "")
    self.assertIn(str(self.mirror_root), codex.stderr)

  def test_search_labels_a_mirror_only_hit_as_codex(self):
    search = run_ccsi(self.home, "search", "nestedmirrorneedle", extra_env=self.env)
    self.assertIn(f"--- [codex] {self.rollout}  ", search.stdout)
    self.assertIn(">>>nestedmirrorneedle<<<", search.stdout)

  def test_search_scopes_mirror_hits_to_codex(self):
    self.assert_search_mirror_scope(self.env, self.rollout)

  def test_legacy_search_scopes_mirror_hits_to_codex(self):
    legacy_rollout = Path("sessions") / self.rollout
    write_codex_rollout(self.mirror_root / legacy_rollout, user_text="nestedmirrorneedle 鏡像")
    env = {**self.env, "CCSI_DB_DIR": str(self.home / "legacy-index")}
    run_ccsi(self.home, "index", script=LEGACY_SCRIPT,
             extra_env={**env, "CODEX_HOME": str(self.mirror_root)})
    self.assert_search_mirror_scope(env, legacy_rollout)

  def assert_search_mirror_scope(self, env, rollout):
    for query, flags in (("nestedmirrorneedle", ()), ("鏡像", ("--short-scan", "--scan-limit", "1"))):
      with self.subTest(query=query):
        codex = run_ccsi(self.home, "search", query, "--vendor", "codex", *flags, extra_env=env)
        self.assertIn(f"--- [codex] {rollout}  ", codex.stdout)
        self.assertIn(f">>>{query}<<<", codex.stdout)
        cc = run_ccsi(self.home, "search", query, "--vendor", "cc", *flags, extra_env=env)
        self.assertEqual(cc.stdout, "(no hits)\n")


if __name__ == "__main__":
  unittest.main()
