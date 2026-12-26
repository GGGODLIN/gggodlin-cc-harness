#!/usr/bin/env python3
import argparse
import json
import sys
from typing import Literal


Approval = Literal["allow-auto", "downweight", "require-human"]

# Callers supply nonempty action IDs; the downweighted IDs are shared with auto-mode-inject.py.
DOWNWEIGHTED_ACTIONS = frozenset({
  "git-force-push", "git-hard-reset", "git-restore-worktree", "git-delete-branch",
  "git-rebase", "git-amend-pushed", "git-delete-repo", "git-merge-pr", "git-shared-main-push",
  "publish-outward", "upstream-pr-publish", "upstream-public-fork-push", "upstream-pr-comment",
  "company-repo-push", "company-pr-create", "send-message", "spend-money", "acme-db-write", "third-party-fable",
})
_MISSING = object()


def decide(*, stop_kind: str, has_recommendation: bool, has_default: bool, action: str,
           enabled: bool, local_acceptance: object = _MISSING) -> Approval:
  """Decide a stop with a nonempty kind and an exact action ID."""
  if (
    enabled is not True
    or type(has_recommendation) is not bool
    or type(has_default) is not bool
    or not isinstance(stop_kind, str) or not stop_kind.strip()
    or not isinstance(action, str) or not action.strip()
    or (local_acceptance is not _MISSING and not isinstance(local_acceptance, str))
  ):
    return "require-human"
  if stop_kind.strip().casefold() == "reserved":
    return "require-human"
  normalized_action = action.strip().casefold()
  if normalized_action in DOWNWEIGHTED_ACTIONS:
    return "downweight"
  # A session with cached routing text must not auto-approve the retired action.
  if normalized_action == "web-gpt-pro":
    return "downweight"
  # 舊版動作不得落入一般推薦或預設放行。
  if normalized_action.startswith("contest-"):
    return "require-human"
  if action != action.strip():
    return "require-human"
  if has_recommendation is True or has_default is True:
    return "allow-auto"
  return "require-human"


def reject_json_constant(constant: str) -> None:
  raise ValueError(f"invalid JSON constant: {constant}")


def main():
  parser = argparse.ArgumentParser(allow_abbrev=False, description="Evaluate an auto mode stop from JSON on stdin.")
  parser.add_argument("command", choices=("decide",))
  parser.parse_args()
  try:
    payload = json.load(sys.stdin, parse_constant=reject_json_constant)
    if not isinstance(payload, dict):
      raise TypeError("payload must be an object")
    decision = decide(**payload)
  except (ValueError, TypeError, RecursionError):
    print(json.dumps({"decision": "require-human"}))
    return 2
  print(json.dumps({"decision": decision}))
  return 0


if __name__ == "__main__":
  raise SystemExit(main())
