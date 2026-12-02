import json
import subprocess
import sys
import unittest
from pathlib import Path

# Hooks and the rest of this suite run under `python3 -I`, which drops the script directory from sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from decision import decide, gpt_pro_context_mode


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
PERSONAL = {
  "status": "ok", "workspaceId": "test-personal", "workspaceName": "Personal",
  "planType": "pro", "devspace": "available",
}


class ApprovalDecisionTests(unittest.TestCase):
  def evaluate(self, action, *, enabled=True, choice=STOP_CHOICES[0], preflight=None):
    return decide(stop_kind="authorization", action=action, enabled=enabled, preflight=preflight, **choice)

  def test_disabled_requires_human(self):
    cases = [(action, None) for action in (*LOCAL_ACTIONS, *HIGH_COST_ACTIONS, "unrecognized")]
    cases.extend((("web-gpt-pro", PERSONAL), ("web-gpt-pro", None)))
    for action, preflight in cases:
      for choice in STOP_CHOICES:
        with self.subTest(action=action, preflight=preflight, choice=choice):
          self.assertEqual(self.evaluate(action, enabled=False, choice=choice, preflight=preflight), "require-human")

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
    cases = [(action, STOP_CHOICES[2], None) for action in (*LOCAL_ACTIONS, "unrecognized")]
    cases.append(("web-gpt-pro", STOP_CHOICES[2], PERSONAL))
    cases.extend((action, choice, None) for action in ("", "   ", None, []) for choice in STOP_CHOICES)
    for action, choice, preflight in cases:
      with self.subTest(action=action, choice=choice):
        self.assertEqual(self.evaluate(action, choice=choice, preflight=preflight), "require-human")

  def test_high_cost_actions_are_downweighted(self):
    for action in HIGH_COST_ACTIONS:
      for choice in STOP_CHOICES:
        with self.subTest(action=action, choice=choice):
          self.assertEqual(self.evaluate(action, choice=choice), "downweight")

  def test_gpt_pro_workspace_and_context_mode(self):
    company_base = {
      **PERSONAL, "workspaceId": "test-company", "workspaceName": "acme, Inc.",
      "planType": "self_serve_business_prolite",
    }
    cases = [
      ("personal with DevSpace", PERSONAL, "allow-auto", "snapshot"),
      ("personal without DevSpace", {**PERSONAL, "devspace": "unavailable"}, "allow-auto", "materials"),
      ("personal with unknown DevSpace", {**PERSONAL, "devspace": "unknown"}, "allow-auto", "materials"),
      ("personal with connector-absent DevSpace", {**PERSONAL, "devspace": "connector-absent"}, "allow-auto", "materials"),
      ("personal Pro", {**PERSONAL, "workspaceName": "Other Personal"}, "allow-auto", "snapshot"),
      ("unverified Plus", {**PERSONAL, "planType": "plus"}, "downweight", None),
      ("unknown workspace", {**PERSONAL, "workspaceName": "unknown"}, "downweight", None),
    ]
    for plan in ("pro", "prolite", "promax", "Pro", "ProLite", "PROMAX", "  proMax  "):
      cases.append((f"tier1 {plan} available", {**PERSONAL, "planType": plan, "devspace": "available"}, "allow-auto", "snapshot"))
      cases.append((f"tier1 {plan} unavailable", {**PERSONAL, "planType": plan, "devspace": "unavailable"}, "allow-auto", "materials"))
      cases.append((f"tier1 {plan} connector-absent", {**PERSONAL, "planType": plan, "devspace": "connector-absent"}, "allow-auto", "materials"))
    for plan in ("self_serve_business_prolite", "SELF_SERVE_BUSINESS_PROLITE"):
      for devspace in ("available", "unavailable", "unknown", "connector-absent", None):
        cases.append((f"company {plan} devspace={devspace}", {**company_base, "planType": plan, "devspace": devspace}, "allow-auto", "materials"))
      company_no_devspace = {k: v for k, v in company_base.items() if k != "devspace"}
      cases.append((f"company {plan} missing devspace", {**company_no_devspace, "planType": plan}, "allow-auto", "materials"))
    for plan in ("plus", "free", "free_workspace", "guest", "team_pro", "enterprise_pro", "edu_plus",
                 "", "   ", "unlisted", "pro_custom", "business_prolite"):
      cases.append((f"non-pro {plan!r}", {**PERSONAL, "planType": plan}, "downweight", None))
    for label, preflight, decision, context_mode in cases:
      for choice in STOP_CHOICES[:2]:
        with self.subTest(workspace=label, choice=choice):
          self.assertEqual(self.evaluate("web-gpt-pro", choice=choice, preflight=preflight), decision)
          self.assertEqual(gpt_pro_context_mode(preflight), context_mode)

  def test_missing_null_timed_out_or_failed_preflight_is_downweighted(self):
    cases = [
      ("absent", None), ("non-object", []),
      ("timeout", {**PERSONAL, "status": "timeout"}),
      ("failed", {**PERSONAL, "status": "blocked"}),
      ("empty ID", {**PERSONAL, "workspaceId": " "}),
      ("malformed DevSpace status", {**PERSONAL, "devspace": []}),
    ]
    for field in ("status", "workspaceId", "workspaceName", "planType", "devspace"):
      cases.append((f"missing {field}", {key: value for key, value in PERSONAL.items() if key != field}))
      cases.append((f"null {field}", {**PERSONAL, field: None}))
    for label, preflight in cases:
      with self.subTest(preflight=label):
        self.assertEqual(self.evaluate("web-gpt-pro", preflight=preflight), "downweight")
        self.assertIsNone(gpt_pro_context_mode(preflight))

  def test_unlisted_devspace_strings_are_downweighted(self):
    for bad_devspace in ("available ", " unavailable", "garbage", "", "   "):
      preflight = {**PERSONAL, "devspace": bad_devspace}
      with self.subTest(devspace=bad_devspace):
        self.assertEqual(self.evaluate("web-gpt-pro", preflight=preflight), "downweight")
        self.assertIsNone(gpt_pro_context_mode(preflight))


class ApprovalDecisionCliTests(unittest.TestCase):
  CONTEST_ACTION_CONTEXTS = (
    ("contest-public-repo-push", {}),
    ("contest-free-deploy", {}),
    ("contest-submit", {}),
    ("contest-demo-video-upload", {}),
    ("contest-daily-limited-upload", {"remaining_daily_submissions": 2}),
  )
  RECOMMENDED_STOP = {"stop_kind": "authorization", "enabled": True, **STOP_CHOICES[0]}

  def assert_cli_decision(self, payload, expected, *, returncode=0, context_mode=None):
    result = subprocess.run(
      [sys.executable, "-IB", str(Path(__file__).with_name("decision.py")), "decide"],
      input=payload if isinstance(payload, str) else json.dumps(payload),
      capture_output=True, text=True, timeout=10,
    )
    self.assertEqual(result.returncode, returncode, result.stderr or result.stdout)
    self.assertEqual(json.loads(result.stdout), {"decision": expected, "context_mode": context_mode})

  def test_contest_actions_allow_recommendation_or_default_after_acceptance(self):
    for action, context in self.CONTEST_ACTION_CONTEXTS:
      for choice in STOP_CHOICES[:2]:
        with self.subTest(action=action, choice=choice):
          self.assert_cli_decision({
            **self.RECOMMENDED_STOP, "action": action, "local_acceptance": "passed", **context, **choice,
          }, "allow-auto")

  def test_contest_actions_require_local_acceptance(self):
    for action, context in self.CONTEST_ACTION_CONTEXTS:
      for acceptance in ({}, {"local_acceptance": "failed"}):
        with self.subTest(action=action, acceptance=acceptance):
          self.assert_cli_decision({
            **self.RECOMMENDED_STOP, "action": action, **context, **acceptance,
          }, "require-human")

  def test_contest_actions_require_recommendation_or_default(self):
    for action, context in self.CONTEST_ACTION_CONTEXTS:
      with self.subTest(action=action):
        self.assert_cli_decision({
          **self.RECOMMENDED_STOP, "action": action, "local_acceptance": "passed", **context, **STOP_CHOICES[2],
        }, "require-human")

  def test_daily_limited_upload_preserves_last_slot(self):
    payload = {**self.RECOMMENDED_STOP, "action": "contest-daily-limited-upload", "local_acceptance": "passed"}
    self.assert_cli_decision(payload, "downweight")
    for remaining, expected in ((0, "downweight"), (1, "downweight"), (2, "allow-auto"), (3, "allow-auto")):
      with self.subTest(remaining=remaining):
        self.assert_cli_decision({**payload, "remaining_daily_submissions": remaining}, expected)
    self.assert_cli_decision({**payload, "remaining_daily_submissions": 1, **STOP_CHOICES[2]}, "downweight")
    self.assert_cli_decision({**payload, "local_acceptance": "failed"}, "require-human")

  def test_contest_context_does_not_allow_other_outward_publishing(self):
    payload = {**self.RECOMMENDED_STOP, "local_acceptance": "passed", "remaining_daily_submissions": 2}
    self.assert_cli_decision({**payload, "action": "contest-submit"}, "allow-auto")
    self.assert_cli_decision({**payload, "action": "publish-outward"}, "downweight")

  def test_spending_money_is_downweighted_despite_recommendation(self):
    payload = {**self.RECOMMENDED_STOP, "local_acceptance": "passed"}
    self.assert_cli_decision({**payload, "action": "contest-free-deploy"}, "allow-auto")
    self.assert_cli_decision({**payload, "action": "spend-money"}, "downweight")

  def test_web_gpt_pro_cli_plans_and_company_fallback(self):
    for preflight, expected_decision, expected_mode in (
      ({**PERSONAL, "planType": "prolite", "devspace": "available"}, "allow-auto", "snapshot"),
      ({**PERSONAL, "planType": "ProMax", "devspace": "unavailable"}, "allow-auto", "materials"),
      ({**PERSONAL, "workspaceId": "test-company", "workspaceName": "acme, Inc.",
        "planType": "self_serve_business_prolite", "devspace": "connector-absent"}, "allow-auto", "materials"),
      ({**PERSONAL, "planType": "team_pro", "devspace": "available"}, "downweight", None),
    ):
      with self.subTest(plan=preflight["planType"], devspace=preflight["devspace"]):
        self.assert_cli_decision(
          {**self.RECOMMENDED_STOP, "action": "web-gpt-pro", "preflight": preflight},
          expected_decision,
          context_mode=expected_mode,
        )

  def test_reserved_stop_takes_precedence(self):
    for action, context, expected, context_mode in (
      ("local-decision", {}, "allow-auto", None),
      ("git-force-push", {}, "downweight", None),
      ("web-gpt-pro", {"preflight": PERSONAL}, "allow-auto", "snapshot"),
    ):
      with self.subTest(action=action):
        payload = {**self.RECOMMENDED_STOP, "action": action, **context}
        self.assert_cli_decision(payload, expected, context_mode=context_mode)
        self.assert_cli_decision({**payload, "stop_kind": "reserved"}, "require-human")

  def test_disabled_requires_human_for_contest_actions_and_reserved(self):
    for action, context in self.CONTEST_ACTION_CONTEXTS:
      with self.subTest(action=action):
        self.assert_cli_decision({
          **self.RECOMMENDED_STOP, "enabled": False, "action": action, "local_acceptance": "passed", **context,
        }, "require-human")
    self.assert_cli_decision({
      **self.RECOMMENDED_STOP, "enabled": False, "action": "local-decision", "stop_kind": "reserved",
    }, "require-human")

  def test_malformed_input_requires_human(self):
    payload = {
      **self.RECOMMENDED_STOP, "action": "contest-daily-limited-upload", "local_acceptance": "passed",
      "remaining_daily_submissions": 2,
    }
    self.assert_cli_decision(payload, "allow-auto")
    self.assert_cli_decision(json.dumps(payload)[:-1], "require-human", returncode=2)
    for field in self.RECOMMENDED_STOP.keys() | {"action"}:
      with self.subTest(missing=field):
        self.assert_cli_decision({k: v for k, v in payload.items() if k != field}, "require-human", returncode=2)
    for field, invalid_values in (
      ("enabled", (1,)), ("stop_kind", ([],)), ("action", ({},)),
      ("has_recommendation", ("true",)), ("has_default", (0,)),
      ("local_acceptance", (True, None, [])),
      ("remaining_daily_submissions", (True, "2", 2.0, -1, None)),
    ):
      for value in invalid_values:
        with self.subTest(field=field, value=value):
          self.assert_cli_decision({**payload, field: value}, "require-human")

  def test_noncanonical_contest_actions_do_not_fall_through(self):
    for action, context in self.CONTEST_ACTION_CONTEXTS:
      for variant in (action.upper(), f" {action} "):
        with self.subTest(action=variant):
          self.assert_cli_decision({
            **self.RECOMMENDED_STOP, "action": variant, "local_acceptance": "passed", **context,
          }, "require-human")


if __name__ == "__main__":
  unittest.main(verbosity=2)
