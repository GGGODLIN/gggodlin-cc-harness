import json
import subprocess
import sys
import unittest
from pathlib import Path

# Hooks and the rest of this suite run under `python3 -I`, which drops the script directory from sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from decision import decide


STOP_CHOICES = (
  {"has_recommendation": True, "has_default": False},
  {"has_recommendation": False, "has_default": True},
  {"has_recommendation": False, "has_default": False},
)
LOCAL_ACTIONS = (
  "local-decision", "herdr-worker", "native-fable", "locked-file-commit", "codex-astra",
)
HIGH_COST_ACTIONS = (
  "git-force-push", "git-hard-reset", "git-restore-worktree", "git-delete-branch",
  "git-rebase", "git-amend-pushed", "git-delete-repo", "git-merge-pr", "git-shared-main-push",
  "publish-outward", "upstream-pr-publish", "upstream-public-fork-push", "upstream-pr-comment",
  "company-repo-push", "company-pr-create", "send-message", "acme-db-write", "third-party-fable",
)


class ApprovalDecisionTests(unittest.TestCase):
  def evaluate(self, action, *, enabled=True, choice=STOP_CHOICES[0]):
    return decide(stop_kind="authorization", action=action, enabled=enabled, **choice)

  def test_disabled_requires_human(self):
    for action in (*LOCAL_ACTIONS, *HIGH_COST_ACTIONS, "unrecognized"):
      for choice in STOP_CHOICES:
        with self.subTest(action=action, choice=choice):
          self.assertEqual(self.evaluate(action, enabled=False, choice=choice), "require-human")

  def test_recommendation_or_default_allows_auto(self):
    for action in (*LOCAL_ACTIONS, "unrecognized", "custom-stop-action"):
      for choice in STOP_CHOICES[:2]:
        with self.subTest(action=action, choice=choice):
          self.assertEqual(self.evaluate(action, choice=choice), "allow-auto")

  def test_both_choices_can_be_present(self):
    self.assertEqual(self.evaluate("local-decision", choice={"has_recommendation": True, "has_default": True}),
                     "allow-auto")

  def test_malformed_choice_cannot_be_overridden_by_a_valid_choice(self):
    for invalid in (0, 1, "true", None, [], {"provided": False}):
      for choice in ({"has_recommendation": invalid, "has_default": True},
                     {"has_recommendation": True, "has_default": invalid}):
        with self.subTest(choice=choice):
          self.assertEqual(self.evaluate("local-decision", choice=choice), "require-human")

  def test_blank_or_non_string_stop_kind_requires_human(self):
    for stop_kind in ("", " \t　", None, False, 1, [], {}):
      with self.subTest(stop_kind=stop_kind):
        self.assertEqual(decide(stop_kind=stop_kind, action="local-decision", enabled=True, **STOP_CHOICES[0]),
                         "require-human")

  def test_no_choice_or_blank_action_requires_human(self):
    cases = [(action, STOP_CHOICES[2]) for action in (*LOCAL_ACTIONS, "unrecognized")]
    cases.extend((action, choice) for action in ("", "   ", None, []) for choice in STOP_CHOICES)
    for action, choice in cases:
      with self.subTest(action=action, choice=choice):
        self.assertEqual(self.evaluate(action, choice=choice), "require-human")

  def test_high_cost_actions_are_downweighted(self):
    for action in HIGH_COST_ACTIONS:
      for choice in STOP_CHOICES:
        with self.subTest(action=action, choice=choice):
          self.assertEqual(self.evaluate(action, choice=choice), "downweight")

  def test_retired_action_cannot_use_generic_auto_approval(self):
    for action in ("web-gpt-pro", "WEB-GPT-PRO", " web-gpt-pro "):
      for choice in STOP_CHOICES[:2]:
        with self.subTest(action=action, choice=choice):
          self.assertEqual(self.evaluate(action, choice=choice), "downweight")


class ApprovalDecisionCliTests(unittest.TestCase):
  RETIRED_CONTEST_ACTIONS = (
    "contest-public-repo-push",
    "contest-free-deploy",
    "contest-submit",
    "contest-demo-video-upload",
    "contest-daily-limited-upload",
  )
  RECOMMENDED_STOP = {"stop_kind": "authorization", "enabled": True, **STOP_CHOICES[0]}

  def assert_cli_decision(self, payload, expected, *, returncode=0):
    result = subprocess.run(
      [sys.executable, "-IB", str(Path(__file__).with_name("decision.py")), "decide"],
      input=payload if isinstance(payload, str) else json.dumps(payload),
      capture_output=True, text=True, timeout=10,
    )
    self.assertEqual(result.returncode, returncode, result.stderr or result.stdout)
    self.assertEqual(json.loads(result.stdout), {"decision": expected})

  def test_retired_contest_publish_requires_human_even_after_acceptance(self):
    for choice in STOP_CHOICES[:2]:
      with self.subTest(choice=choice):
        self.assert_cli_decision({
          **self.RECOMMENDED_STOP, "action": "contest-publish", "local_acceptance": "passed", **choice,
        }, "require-human")

  def test_contest_publish_requires_local_acceptance(self):
    for acceptance in ({}, {"local_acceptance": "failed"}):
      with self.subTest(acceptance=acceptance):
        self.assert_cli_decision({
          **self.RECOMMENDED_STOP, "action": "contest-publish", **acceptance,
        }, "require-human")

  def test_contest_publish_requires_recommendation_or_default(self):
    self.assert_cli_decision({
      **self.RECOMMENDED_STOP, "action": "contest-publish", "local_acceptance": "passed", **STOP_CHOICES[2],
    }, "require-human")

  def test_retired_or_custom_contest_variants_cannot_bypass_acceptance(self):
    for action in (*self.RETIRED_CONTEST_ACTIONS, "contest-custom"):
      for acceptance in ({}, {"local_acceptance": "passed"}):
        with self.subTest(action=action, acceptance=acceptance):
          self.assert_cli_decision({
            **self.RECOMMENDED_STOP, "action": action, **acceptance,
          }, "require-human")

  def test_contest_context_does_not_allow_other_outward_publishing(self):
    payload = {**self.RECOMMENDED_STOP, "local_acceptance": "passed"}
    self.assert_cli_decision({**payload, "action": "contest-publish"}, "require-human")
    self.assert_cli_decision({**payload, "action": "publish-outward"}, "downweight")

  def test_spending_money_is_downweighted_despite_recommendation(self):
    payload = {**self.RECOMMENDED_STOP, "local_acceptance": "passed"}
    self.assert_cli_decision({**payload, "action": "contest-publish"}, "require-human")
    self.assert_cli_decision({**payload, "action": "spend-money"}, "downweight")

  def test_retired_preflight_payload_cannot_authorize(self):
    payload = {**self.RECOMMENDED_STOP, "action": "web-gpt-pro"}
    self.assert_cli_decision(payload, "downweight")
    self.assert_cli_decision({**payload, "preflight": {"status": "ok"}}, "require-human", returncode=2)

  def test_reserved_stop_takes_precedence(self):
    for action, context, expected in (
      ("local-decision", {}, "allow-auto"),
      ("git-force-push", {}, "downweight"),
      ("web-gpt-pro", {}, "downweight"),
      ("contest-publish", {"local_acceptance": "passed"}, "require-human"),
    ):
      with self.subTest(action=action):
        payload = {**self.RECOMMENDED_STOP, "action": action, **context}
        self.assert_cli_decision(payload, expected)
        self.assert_cli_decision({**payload, "stop_kind": "reserved"}, "require-human")

  def test_disabled_requires_human_for_contest_publish_and_reserved(self):
    self.assert_cli_decision({
      **self.RECOMMENDED_STOP, "enabled": False, "action": "contest-publish", "local_acceptance": "passed",
    }, "require-human")
    self.assert_cli_decision({
      **self.RECOMMENDED_STOP, "enabled": False, "action": "local-decision", "stop_kind": "reserved",
    }, "require-human")

  def test_malformed_input_requires_human(self):
    payload = {
      **self.RECOMMENDED_STOP, "action": "contest-publish", "local_acceptance": "passed",
    }
    self.assert_cli_decision(payload, "require-human")
    payload["action"] = "local-decision"
    self.assert_cli_decision(payload, "allow-auto")
    self.assert_cli_decision(json.dumps(payload)[:-1], "require-human", returncode=2)
    self.assert_cli_decision({**payload, "remaining_daily_submissions": 1}, "require-human", returncode=2)
    for field in self.RECOMMENDED_STOP.keys() | {"action"}:
      with self.subTest(missing=field):
        self.assert_cli_decision({k: v for k, v in payload.items() if k != field}, "require-human", returncode=2)
    for field, invalid_values in (
      ("enabled", (1,)), ("stop_kind", ([],)), ("action", ({},)),
      ("has_recommendation", ("true",)), ("has_default", (0,)),
      ("local_acceptance", (True, None, [])),
    ):
      for value in invalid_values:
        with self.subTest(field=field, value=value):
          self.assert_cli_decision({**payload, field: value}, "require-human")

  def test_noncanonical_contest_publish_does_not_fall_through(self):
    for variant in ("CONTEST-PUBLISH", " contest-publish "):
      with self.subTest(action=variant):
        self.assert_cli_decision({
          **self.RECOMMENDED_STOP, "action": variant, "local_acceptance": "passed",
        }, "require-human")


if __name__ == "__main__":
  unittest.main(verbosity=2)
