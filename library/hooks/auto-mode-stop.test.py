#!/usr/bin/env python3
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from uuid import uuid4


HOOK = Path(__file__).with_name("auto-mode-stop.py").resolve()
REPO = HOOK.parents[1]
MODE = REPO / "scripts" / "auto-mode" / "mode.py"
QUESTION = "這個臨時測試標記要保留嗎？"
PROMPT_TEXT = "真人輸入的臨時測試標記"
BLOCK = {"decision": "block", "reason": "自動模式開著，先對每個停點跑 decide；require-human 才留下來問"}


def assistant(*content, **fields):
  return {"type": "assistant", "message": {"role": "assistant", "content": list(content)}, **fields}


def text(content):
  return {"type": "text", "text": content}


def tool_use(command, name="Bash"):
  return {"type": "tool_use", "name": name, "input": {"command": command}}


class AutoModeStopTest(unittest.TestCase):
  def setUp(self):
    directory = tempfile.TemporaryDirectory(prefix="auto-mode-stop-test-")
    self.addCleanup(directory.cleanup)
    self.home = Path(directory.name)
    self.config = self.home / ".claude"
    self.audit = self.config / "logs" / "auto-mode-stop.jsonl"
    self.state = self.config / "hooks" / "state"
    self.session = str(uuid4())
    self.transcript = self.config / "projects" / "fixture" / f"{self.session}.jsonl"
    self.transcript.parent.mkdir(parents=True)
    self.env = {k: v for k, v in os.environ.items() if k not in {
      "CLAUDE_AGENT_ID", "CLAUDE_CODE_AGENT_ID", "PI_SUBTASK_JOB_ID", "CLAUDE_CODE_ENTRYPOINT",
      "CLAUDE_SESSION_ID", "AUTO_MODE_PI_MODULE",
    }}
    self.env.update(HOME=str(self.home), CLAUDE_CONFIG_DIR=str(self.config), HC_TERMINAL_ID="workspace/t05")
    self.set_mode("on")
    self.write_turn()

  def human(self, prompt=PROMPT_TEXT, **fields):
    return {"type": "user", "origin": {"kind": "human"}, "turnOrigin": "human", "promptSource": "typed",
            "promptId": str(uuid4()), "uuid": str(uuid4()), "sessionId": self.session,
            "message": {"role": "user", "content": prompt}, **fields}

  def write_rows(self, *rows):
    self.transcript.write_text("\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n", encoding="utf-8")

  def write_turn(self, *rows):
    human = self.human()
    self.turn_id = human["promptId"]
    self.write_rows(human, *rows)

  def set_mode(self, action, *, env=None):
    args = [sys.executable, "-IB", str(MODE), "--session", self.session]
    if action in ("on", "off"):
      args += ["--source", "button"]
    result = subprocess.run([*args, action], text=True, env=self.env if env is None else env,
                            capture_output=True, timeout=5, check=True)
    return json.loads(result.stdout)

  def stop(self, *, changes=None, omit=(), env=None, command=None, raw=None):
    payload = {"hook_event_name": "Stop", "session_id": self.session, "transcript_path": str(self.transcript),
               "last_assistant_message": QUESTION, "stop_hook_active": False}
    payload.update(changes or {})
    for name in omit:
      del payload[name]
    return subprocess.run(
      command or [sys.executable, "-IB", str(HOOK)], input=json.dumps(payload) if raw is None else raw,
      env=self.env if env is None else env, capture_output=True, text=True, timeout=6,
    )

  def assert_stop(self, result, expected=None):
    self.assertEqual((result.returncode, result.stderr), (0, ""))
    if expected is None:
      self.assertEqual(result.stdout, "")
    else:
      self.assertEqual(json.loads(result.stdout), expected)

  def audit_rows(self):
    return [json.loads(line) for line in self.audit.read_text(encoding="utf-8").splitlines()]

  def test_question_without_call_blocks_once_and_new_human_prompt_resets(self):
    self.assert_stop(self.stop(), BLOCK)
    self.assert_stop(self.stop(changes={"stop_hook_active": True, "last_assistant_message": "改問另一題？"}))
    self.assert_stop(self.stop())
    self.write_turn()
    self.assert_stop(self.stop(), BLOCK)
    self.assertEqual([row["reason"] for row in self.audit_rows()], [
      "question_without_decision", "already_blocked", "already_blocked", "question_without_decision",
    ])

  def test_concurrent_stops_share_one_block(self):
    with ThreadPoolExecutor(max_workers=2) as pool:
      results = sorted(pool.map(lambda _: self.stop(), range(2)), key=lambda result: result.stdout)
    self.assert_stop(results[0])
    self.assert_stop(results[1], BLOCK)

  def test_design_question_shapes_and_plain_closeout(self):
    for question in (QUESTION, "**Keep it?**", "### 待拍板\n- a. 保留\n- b. 移除",
                     "請回 **a**／**b**", "請回覆 `a` 或 `b`。", "資料已備齊，等你回覆。"):
      with self.subTest(question=question):
        self.write_turn(assistant(text("之前的進度說明？")))
        for closing in ("工作已交付。", "待拍板的議題已處理。", "工作已交付。\n```\n等你回覆？\n```",
                        "工作已交付。\n> 對方曾問：要保留嗎？"):
          self.assert_stop(self.stop(changes={"last_assistant_message": closing}))
        self.assert_stop(self.stop(changes={"last_assistant_message": question}), BLOCK)

  def test_final_transcript_text_is_fallback_when_stop_has_no_last_message(self):
    self.write_turn(assistant(text(QUESTION)), assistant(text("工作已交付。")))
    self.assert_stop(self.stop(omit=("last_assistant_message",)))
    self.write_turn(assistant(text("工作已交付。")), assistant(text(QUESTION)))
    self.assert_stop(self.stop(omit=("last_assistant_message",)), BLOCK)

  def test_decide_or_append_in_bash_allows_even_after_tool_result(self):
    tool_result = {"type": "user", "promptId": str(uuid4()), "sessionId": self.session,
                   "message": {"role": "user", "content": [{"type": "tool_result", "is_error": True}]}}
    cases = (("printf '%s' '{}' | python3 -IB ~/.claude/scripts/auto-mode/decision.py decide", "decision_called"),
             ('python3 -IB "$AUTO_DIR/records.py" append --task sample', "record_appended"))
    for command, reason in cases:
      with self.subTest(reason=reason):
        self.write_turn(assistant(tool_use(command)), tool_result)
        self.assert_stop(self.stop())
        self.assertEqual((self.audit_rows()[-1]["turn_id"], self.audit_rows()[-1]["reason"]), (self.turn_id, reason))
        self.write_turn(assistant(text(command)), tool_result)
        self.assert_stop(self.stop(), BLOCK)

  def test_review_spec_finalize_counts_as_decide_but_other_subcommands_do_not(self):
    script = "review-spec-dual-permit.py"
    for filename, action, reason, expected in (
      (script, "issue", "question_without_decision", BLOCK),
      (script, "finalize=other", "question_without_decision", BLOCK),
      (f"other+{script}", "finalize", "question_without_decision", BLOCK),
      (script, "finalize", "decision_called", None),
    ):
      with self.subTest(filename=filename, action=action):
        command = f'python3 ~/.claude/hooks/{filename} {action} --session "$CLAUDE_CODE_SESSION_ID"'
        self.write_turn(assistant(tool_use(command)))
        result = self.stop()
        row = self.audit_rows()[-1]
        self.assertEqual((row["turn_id"], row["reason"]), (self.turn_id, reason))
        self.assert_stop(result, expected)

  def test_only_same_turn_main_bash_tool_use_counts(self):
    decision = "python3 -IB /example/decision.py decide"
    self.write_rows(self.human(), assistant(tool_use(decision)), self.human([text(PROMPT_TEXT)]),
                    assistant(tool_use(decision, "Read")), assistant(tool_use(decision), isSidechain=True),
                    assistant(tool_use("python3 decision.py decide_else")))
    self.assert_stop(self.stop(), BLOCK)
    self.write_turn(assistant(tool_use(decision)))
    self.assert_stop(self.stop())

  def test_queued_and_suggested_prompts_start_new_human_turns_like_typed(self):
    decision = assistant(tool_use("python3 -IB ~/.claude/scripts/auto-mode/decision.py decide"))
    for source in ("typed", "queued", "suggestion_accepted"):
      with self.subTest(source=source):
        prompt = self.human(origin=None, promptSource=source)
        self.write_rows(self.human(), decision, prompt, assistant(text(QUESTION)))
        result = self.stop()
        row = self.audit_rows()[-1]
        self.assertEqual(row["reason"], "question_without_decision")
        self.assert_stop(result, BLOCK)
        self.assertEqual(row["turn_id"], prompt["promptId"])

  def test_notification_peer_and_meta_do_not_erase_same_turn_call(self):
    notices = (
      self.human("<task-notification>synthetic</task-notification>", origin={"kind": "task-notification"},
                 turnOrigin="task_notification", promptSource="system"),
      self.human("<teammate-message>synthetic</teammate-message>", origin={"kind": "peer"}, turnOrigin="peer"),
      self.human([text("injected")], isMeta=True),
      self.human("summary", isCompactSummary=True),
      self.human("unknown source", origin={"kind": "unknown"}, turnOrigin="unknown"),
    )
    command = assistant(tool_use("python3 -IB /example/decision.py decide"))
    self.write_turn(command, *notices)
    self.assert_stop(self.stop())
    self.assertEqual(self.audit_rows()[-1]["turn_id"], self.turn_id)
    self.write_turn(*notices)
    self.assert_stop(self.stop(), BLOCK)

  def test_off_corrupt_and_missing_state_are_silent(self):
    self.assertFalse(self.set_mode("off")["enabled"])
    self.assert_stop(self.stop())
    state, = (self.config / "logs" / "auto-mode" / "modes").glob("terminal-*.json")
    state.write_text("{broken", encoding="utf-8")
    self.assert_stop(self.stop())
    state.unlink()
    self.assert_stop(self.stop())
    self.assertEqual(list(self.audit.parent.glob(self.audit.name)), [])
    self.assertTrue(self.set_mode("on")["enabled"])
    self.assert_stop(self.stop(), BLOCK)
    self.assertEqual(self.audit_rows()[-1]["outcome"], "block")

  def test_mode_status_timeout_is_silent(self):
    delayed_module = self.home / "delayed_mode.py"
    delayed_module.write_text("from time import sleep\nsleep(30)\n", encoding="utf-8")
    self.assert_stop(self.stop(env=dict(self.env, AUTO_MODE_PI_MODULE=str(delayed_module))))
    self.assert_stop(self.stop(), BLOCK)

  def test_session_fallback_and_terminal_key_isolation(self):
    terminal_off = dict(self.env, HC_TERMINAL_ID="workspace/other")
    self.assert_stop(self.stop(env=terminal_off))
    fallback = {k: v for k, v in self.env.items() if k != "HC_TERMINAL_ID"}
    self.write_rows(self.human("/auto-on"), self.human())
    self.assert_stop(self.stop(env=fallback))
    state = self.set_mode("sync", env=fallback)
    self.assertEqual((state["key"], state["enabled"]), (f"session-{self.session}", True))
    self.assert_stop(self.stop(env=fallback), BLOCK)

  def test_bad_stop_payloads_and_transcripts_fail_open(self):
    self.assert_stop(self.stop(omit=("transcript_path",)))
    for value in (None, [], "", str(self.home / "missing.jsonl"), str(self.home)):
      with self.subTest(path=value):
        self.assert_stop(self.stop(changes={"transcript_path": value}))
    fifo = self.home / "transcript-fifo"
    os.mkfifo(fifo)
    self.assert_stop(self.stop(changes={"transcript_path": str(fifo)}))
    self.assert_stop(self.stop(changes={"last_assistant_message": []}))
    self.assert_stop(self.stop(raw="{"))
    with self.transcript.open("a", encoding="utf-8") as source:
      source.write("{bad transcript")
    self.assert_stop(self.stop())
    self.write_rows(self.human(sessionId=str(uuid4())))
    self.assert_stop(self.stop())
    self.write_turn()
    self.assert_stop(self.stop(), BLOCK)

  def test_child_and_sdk_origins_are_exempt_before_blocking(self):
    for changes in ({"agent_id": "subagent-1"}, {"isSidechain": True}, {"hook_event_name": "SubagentStop"},
                    {"turnOrigin": "sdk"}, {"promptSource": "sdk"}, {"origin": {"kind": "sdk"}}):
      with self.subTest(changes=changes):
        self.assert_stop(self.stop(changes=changes))
    for key, value in (("CLAUDE_AGENT_ID", "subagent-1"), ("CLAUDE_CODE_AGENT_ID", "subagent-1"),
                       ("PI_SUBTASK_JOB_ID", "pi-1"), ("CLAUDE_CODE_ENTRYPOINT", "sdk-cli")):
      with self.subTest(env=key):
        self.assert_stop(self.stop(env=dict(self.env, **{key: value})))
    child = self.transcript.parent / "subagents" / "agent-child.jsonl"
    child.parent.mkdir()
    shutil.copyfile(self.transcript, child)
    self.assert_stop(self.stop(changes={"transcript_path": str(child)}))
    self.write_rows(self.human(), self.human(origin=None, turnOrigin="sdk", promptSource="sdk"))
    self.assert_stop(self.stop())
    self.write_turn()
    self.assert_stop(self.stop(), BLOCK)

  def test_audit_is_countable_and_excludes_transcript_and_stop_text(self):
    self.assert_stop(self.stop(), BLOCK)
    self.assert_stop(self.stop(changes={"stop_hook_active": True}))
    rows = self.audit_rows()
    self.assertEqual(Counter(row["outcome"] for row in rows), {"block": 1, "allow": 1})
    self.assertEqual([(row["session_id"], row["turn_id"], row["reason"]) for row in rows], [
      (self.session, self.turn_id, "question_without_decision"), (self.session, self.turn_id, "already_blocked"),
    ])
    audited = self.audit.read_text(encoding="utf-8")
    source = self.transcript.read_text(encoding="utf-8") + QUESTION
    for original in (PROMPT_TEXT, QUESTION):
      escaped = json.dumps(original)[1:-1]
      self.assertIn(original, source)
      self.assertIn(escaped, json.dumps(source))
      self.assertNotIn(original, audited)
      self.assertNotIn(escaped, audited)
    for row in rows:
      self.assertEqual(set(row), {"session_id", "turn_id", "outcome", "reason"})

  def test_disabled_file_releases_the_same_would_block_input(self):
    self.state.mkdir(parents=True)
    sentinel = self.state / "auto-mode-stop.disabled"
    sentinel.write_text("disabled by operator\n", encoding="utf-8")
    self.assert_stop(self.stop())
    self.assertEqual(sentinel.read_text(encoding="utf-8"), "disabled by operator\n")
    sentinel.unlink()
    self.assert_stop(self.stop(), BLOCK)

  def test_audit_rejects_abnormal_targets_without_changing_stop_or_bystanders(self):
    bystander = self.home / "unrelated.txt"
    bystander.write_text("preserve me\n", encoding="utf-8")
    for target in ("directory", "symlink", "hardlink", "fifo", "regular"):
      with self.subTest(audit_target=target):
        self.write_turn()
        if target == "directory":
          self.audit.mkdir()
        elif target == "symlink":
          self.audit.symlink_to(bystander)
        elif target == "hardlink":
          os.link(bystander, self.audit)
        elif target == "fifo":
          os.mkfifo(self.audit)
        else:
          self.audit.write_text('{"outcome":"allow","reason":"existing"}\n', encoding="utf-8")
        before = self.audit.lstat()
        self.assert_stop(self.stop(), BLOCK)
        self.assert_stop(self.stop())
        after = self.audit.lstat()
        self.assertEqual(bystander.read_text(encoding="utf-8"), "preserve me\n")
        if target == "regular":
          self.assertEqual([row["reason"] for row in self.audit_rows()], [
            "existing", "question_without_decision", "already_blocked",
          ])
        else:
          self.assertEqual((after.st_ino, after.st_mode, after.st_size), (before.st_ino, before.st_mode, before.st_size))
        if target == "directory":
          self.audit.rmdir()
        else:
          self.audit.unlink()

  def test_unsafe_guard_targets_allow_without_writing_elsewhere(self):
    guard = self.state / "auto-mode-stop"
    bystander = self.home / "unrelated-guard"
    bystander.write_text("preserve me\n", encoding="utf-8")
    guard.parent.mkdir(parents=True)
    guard.symlink_to(bystander)
    self.assert_stop(self.stop())
    self.assertEqual(self.audit_rows()[-1]["reason"], "guard_unavailable")
    self.assertEqual(bystander.read_text(encoding="utf-8"), "preserve me\n")
    guard.unlink()
    guard.mkdir()
    marker = guard / f"{self.session}.{self.turn_id}"
    for target in ("symlink", "hardlink", "fifo"):
      with self.subTest(marker_target=target):
        if target == "symlink":
          marker.symlink_to(bystander)
        elif target == "hardlink":
          os.link(bystander, marker)
        else:
          os.mkfifo(marker)
        before = marker.lstat()
        self.assert_stop(self.stop())
        after = marker.lstat()
        self.assertEqual((after.st_ino, after.st_mode, after.st_size), (before.st_ino, before.st_mode, before.st_size))
        self.assertEqual(bystander.read_text(encoding="utf-8"), "preserve me\n")
        marker.unlink()
    self.assert_stop(self.stop(), BLOCK)
    self.assertTrue(stat.S_ISREG(marker.lstat().st_mode))

  def test_long_jsonl_row_preserves_same_turn_call(self):
    self.write_turn(assistant(tool_use("python3 decision.py decide")), assistant(text("x" * (3 * 64 * 1024))))
    self.assert_stop(self.stop())
    self.assertEqual(self.audit_rows()[-1]["reason"], "decision_called")
    self.write_turn(assistant(text("x" * (3 * 64 * 1024))))
    self.assert_stop(self.stop(), BLOCK)

  def test_registration_bootstrap_and_update_through_the_configured_entrypoint(self):
    settings = json.loads((REPO / "settings.json").read_text(encoding="utf-8"))
    entries = [(event, hook) for event, groups in settings["hooks"].items()
               for group in groups for hook in group["hooks"] if HOOK.name in hook.get("command", "")]
    self.assertEqual(entries, [("Stop", {"type": "command", "command": "python3 -IB ~/.claude/hooks/auto-mode-stop.py",
                                         "timeout": 5})])
    for file in (HOOK, MODE, HOOK.with_name("memory_reminder_common.py"), Path(__file__).resolve()):
      installed = self.config / file.relative_to(REPO)
      installed.parent.mkdir(parents=True, exist_ok=True)
      shutil.copyfile(file, installed)
    command = ["bash", "-c", entries[0][1]["command"]]
    self.assert_stop(self.stop(command=command), BLOCK)
    for name in (HOOK.name, "memory_reminder_common.py", Path(__file__).name):
      installed = self.config / "hooks" / name
      installed.write_text(installed.read_text(encoding="utf-8") + "\n# fixture update\n", encoding="utf-8")
    self.assert_stop(self.stop(command=command))
    self.write_turn()
    self.assert_stop(self.stop(command=command), BLOCK)


if __name__ == "__main__":
  suite = unittest.defaultTestLoader.loadTestsFromTestCase(AutoModeStopTest)
  result = unittest.TextTestRunner(verbosity=2).run(suite)
  if not result.wasSuccessful():
    sys.exit(1)
  print("AUTO_MODE_STOP_CONTRACT_OK")
