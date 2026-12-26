import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOK = Path(__file__).with_name("auto-mode-inject.py")
MODE = HOOK.parents[1] / "scripts" / "auto-mode" / "mode.py"
sys.path.insert(0, str(MODE.parent))
from decision import DOWNWEIGHTED_ACTIONS  # noqa: E402
SESSION = "11111111-1111-4111-8111-111111111111"
EVENT = "22222222-2222-4222-8222-222222222222"


class InjectionTests(unittest.TestCase):
  def setUp(self):
    tmp = tempfile.TemporaryDirectory()
    self.addCleanup(tmp.cleanup)
    self.home = Path(tmp.name).resolve()
    self.env = {"HOME": str(self.home), "PATH": os.defpath, "CLAUDE_CODE_ENTRYPOINT": "cli"}
    self.root = self.home / ".claude"
    transcript = self.root / "projects" / "fixture" / f"{SESSION}.jsonl"
    transcript.parent.mkdir(parents=True)
    self.payload = {
      "hook_event_name": "UserPromptSubmit", "session_id": SESSION,
      "transcript_path": str(transcript), "prompt": "接著處理下一個停點",
    }

  def set_mode(self, enabled):
    command = "on" if enabled else "off"
    if "HC_TERMINAL_ID" in self.env:
      args = [command, "--source", "button"]
    else:
      row = {
        "type": "user", "sessionId": SESSION, "uuid": EVENT,
        "origin": {"kind": "human"}, "turnOrigin": "human", "promptSource": "typed",
        "message": {"role": "user", "content": f"/auto-{command}"},
      }
      Path(self.payload["transcript_path"]).write_text(json.dumps(row) + "\n", encoding="utf-8")
      args = ["sync"]
    result = subprocess.run(
      [sys.executable, "-IB", str(MODE), *args, "--session", SESSION],
      env=self.env, text=True, capture_output=True, timeout=5, check=True,
    )
    self.assertIs(json.loads(result.stdout)["enabled"], enabled)

  def submit(self, *, metadata=None, env=None):
    result = subprocess.run(
      [sys.executable, "-IB", str(HOOK)], input=json.dumps({**self.payload, **(metadata or {})}),
      env={**self.env, **(env or {})}, text=True, capture_output=True, timeout=5,
    )
    self.assertEqual(result.returncode, 0, result.stderr)
    self.assertEqual(result.stderr, "")
    if not result.stdout:
      return ""
    output = json.loads(result.stdout)["hookSpecificOutput"]
    self.assertEqual(output["hookEventName"], "UserPromptSubmit")
    context = output["additionalContext"]
    self.assertTrue(context, "注入封包必須包含規則文字")
    return context

  def test_injects_while_on_and_is_silent_while_off(self):
    self.assertEqual(self.submit(), "")
    self.set_mode(True)
    context = self.submit()
    self.assertNotEqual(context, "")
    for text in (
        "自動模式已開啟", "decision.py decide", "選單標示的推薦", "既有的『沒回覆就走 X』預設",
        "兩者皆無就照一般模式問", "壓低清單優先", "留本機分支", "Codex Astra",
        "GPT 顧問使用 `advisor-codex`",
        "records.py append", "同回合批次", "結案前", "records.py closeout",
        "呼叫 review-spec Tier 3 finalize 時帶 --task <本任務 task>", "壓低在前", "records.py stats",
        *DOWNWEIGHTED_ACTIONS,
    ):
      self.assertIn(text, context)
    for retired in ("網頁 GPT Pro", "web-gpt-pro", "context_mode", "工作區特檢"):
      self.assertNotIn(retired, context)
    self.env["HC_TERMINAL_ID"] = "fixture-terminal"
    self.set_mode(True)
    self.assertEqual(self.submit(), context)
    self.set_mode(False)
    self.assertEqual(self.submit(), "")

  def test_injected_decide_example_runs_on_stdin(self):
    self.set_mode(True)
    context = self.submit()
    command = re.search(
      r"^python3 -IB ~/\.claude/scripts/auto-mode/decision\.py decide <<< '([^'\n]+)'$",
      context, re.MULTILINE,
    )
    self.assertIsNotNone(command, "注入文字缺少可複製的一行 decide 範例")
    example_json = command.group(1)
    example = json.loads(example_json)
    # 範例會被照抄；帶比賽前提欄位等於替對外送件預填「驗收已過」。
    self.assertNotEqual(example["action"], "contest-publish")
    self.assertNotIn("contest-publish", context)
    self.assertNotIn("local_acceptance", context)
    self.assertNotIn("local_acceptance", example)
    self.assertNotIn("remaining_daily_submissions", context)
    self.assertNotIn("contest-demo-video-upload", context)
    result = subprocess.run(
      [sys.executable, "-IB", str(MODE.with_name("decision.py")), "decide"],
      input=example_json + "\n", env=self.env, text=True, capture_output=True, timeout=5,
    )
    self.assertEqual(result.returncode, 0, result.stderr)
    self.assertEqual(json.loads(result.stdout), {"decision": "allow-auto"})

  def test_injected_rule_covers_recommendations_and_human_approvals(self):
    self.set_mode(True)
    context = self.submit()
    for topic, fragments in (
        ("推薦", ("能推薦就標「推薦」", "只有偏好或取捨無從判斷時才省略")),
        ("同則先做再問", ("同一則訊息中，先照推薦處理可自決的題並寫紀錄", "只問仍需真人回覆的題")),
        ("放行後寫回", ("使用者放行被壓低的動作後，立即用", "寫回（執行前或同時）",
                   "records.py review --id <該筆 ID> --reply changed --changed-value '<核准的動作>'")),
        ("寄信與上游 PR", ("寄信照舊壓低", "同批一次列出所有草稿、寄件帳號與收件人",
                        "使用者確認一次後整批寄出",
                        "上游 PR 依 ~/.claude/rules/common/git-workflow.md「上游貢獻首次公開前先審再問」")),
        ("保留停點", ("批次實驗挑補丁訪談", "retro 第 5 步主項", '"stop_kind": "reserved"',
                    "照一般模式一題一題問")),
        ("對外發布", ("對外發布用 publish-outward",)),
        ("真錢包", ("spend-money（壓低）涵蓋花錢與任何動用真錢包的操作（簽名、轉帳、儲值、主網部署、付費方案），"
                  "即使不扣款也適用。",)),
    ):
      with self.subTest(topic=topic):
        for fragment in fragments:
          self.assertIn(fragment, context)

  def test_override_only_for_recommendation_or_default_not_downweighted(self):
    self.set_mode(True)
    context = self.submit()
    self.assertIn("只限依推薦或預設處理且未壓低的停點", context)
    for text in ("照推薦不算授權", "沉默不授權", "需使用者明選", "其他停點照舊", "ADR 0012"):
      self.assertIn(text, context)

  def test_corrupt_or_unreadable_state_is_silent(self):
    self.set_mode(True)
    context = self.submit()
    self.assertNotEqual(context, "")
    self.assertIn("自動模式已開啟", context)
    state = self.root / "logs" / "auto-mode" / "modes" / f"session-{SESSION}.json"
    valid_state = state.read_text(encoding="utf-8")
    for corrupt in ('{"enabled":true,', '{"enabled":"true","applied_events":[]}'):
      with self.subTest(corrupt=corrupt):
        state.write_text(corrupt, encoding="utf-8")
        self.assertEqual(self.submit(), "")
    state.write_text(valid_state, encoding="utf-8")
    state.chmod(0o644)
    self.assertEqual(self.submit(), "")
    state.chmod(0o600)
    self.assertEqual(self.submit(), context)

  def test_main_session_notification_turns_inject_while_on(self):
    self.set_mode(True)
    context = self.submit()
    self.assertIn("自動模式已開啟", context)
    for metadata in (
        {"promptSource": "task-notification"},
        {"origin": {"kind": "task-notification"}, "turnOrigin": "task-notification",
         "isMeta": True, "prompt": "<task-notification>fixture</task-notification>"},
        {"promptSource": "system", "prompt": "[SYSTEM NOTIFICATION fixture]"},
    ):
      with self.subTest(metadata=metadata):
        self.assertEqual(self.submit(metadata=metadata), context)

  def test_subagent_and_sdk_turns_do_not_inject(self):
    self.env["HC_TERMINAL_ID"] = "fixture-terminal"
    self.set_mode(True)
    self.assertIn("自動模式已開啟", self.submit(metadata={"agent_type": "custom-main"}))
    notification = {"promptSource": "task-notification"}
    for env in (
        {"CLAUDE_AGENT_ID": "fixture-child"}, {"CLAUDE_CODE_AGENT_ID": "fixture-child"},
        {"PI_SUBTASK_JOB_ID": "fixture-job"}, {"CLAUDE_CODE_ENTRYPOINT": "sdk-cli"},
    ):
      with self.subTest(env=env):
        self.assertEqual(self.submit(env=env), "")
        self.assertEqual(self.submit(metadata=notification, env=env), "")
    for metadata in (
        {"agent_id": "fixture-child"}, {"isSidechain": True},
        {"transcript_path": str(self.root / "projects" / "fixture" / "subagents" / "agent-child.jsonl")},
        {"origin": {"kind": "sdk"}}, {"turnOrigin": "sdk"}, {"promptSource": "sdk"},
    ):
      with self.subTest(metadata=metadata):
        self.assertEqual(self.submit(metadata=metadata), "")
        self.assertEqual(self.submit(metadata={**notification, **metadata}), "")


if __name__ == "__main__":
  suite = unittest.defaultTestLoader.loadTestsFromTestCase(InjectionTests)
  result = unittest.TextTestRunner(verbosity=2).run(suite)
  if not result.wasSuccessful():
    sys.exit(1)
  print("AUTO_MODE_INJECTION_CONTRACT_OK")
