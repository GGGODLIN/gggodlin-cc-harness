#!/usr/bin/env python3

# Permit gate for the single C4 spec-compliance-reviewer dispatch. The permit binds the session,
# a random permit_id, an expiry and single use; the prepared Agent input is kept as stored text.
# Two dispatch forms pass: the stored input itself, or a short form whose prompt is
# `C4_DISPATCH permit=<permit_id>` with every other stored field unchanged. For the short form the
# gate hands the stored input to Claude Code as updatedInput, so the main session never retypes the
# ~45,000-character prompt (2026-11-26: a retyped copy changed a clause id and was rightly denied).
# Not promised: a permit only shows pr-review-c4.py prepared this dispatch, not that the review is
# right, and it does not extend to anything the reviewer is later asked to do.

import fcntl
import json
import os
import re
import stat
import sys
from datetime import datetime, timezone
from pathlib import Path


def decision(value, reason, updated_input=None):
  output = {
    "hookEventName": "PreToolUse",
    "permissionDecision": value,
    "permissionDecisionReason": f"[pr-review-c4-gate] {reason}",
  }
  if updated_input is not None:
    output["updatedInput"] = updated_input
  return {"hookSpecificOutput": output}


def deny(reason):
  print(json.dumps(decision("deny", reason)))
  return 0


def canonical_json(value):
  return json.dumps(
    value,
    ensure_ascii=False,
    sort_keys=True,
    separators=(",", ":"),
  )


def runtime_dir():
  root = Path(
    os.environ.get(
      "PR_REVIEW_C4_RUNTIME_DIR",
      f"/private/tmp/claude-pr-review-c4-{os.getuid()}",
    )
  )
  metadata = root.lstat()
  if (
    metadata.st_uid != os.getuid()
    or not stat.S_ISDIR(metadata.st_mode)
    or stat.S_ISLNK(metadata.st_mode)
    or stat.S_IMODE(metadata.st_mode) & 0o077
  ):
    raise OSError
  return root


def permit_path(root, session_id):
  if not isinstance(session_id, str) or re.fullmatch(r"[A-Za-z0-9._-]+", session_id) is None:
    raise ValueError
  return root / f"{session_id}.json"


DENY_NO_PERMIT = "C4 Agent input requires one matching unconsumed session permit."
DENY_CONSUMED = "C4 permit already consumed: the stored agent text was dispatched once; prepare a new dispatch to get a fresh permit."
DENY_EXPIRED = "C4 permit expired: prepare the dispatch again to get a fresh permit."
DENY_ALTERED = (
  "C4 Agent input was altered after preparation: it differs from the text stored "
  "with the session permit."
)
DENY_SHORT_MISMATCH = (
  "C4 short dispatch does not match the session permit: send `C4_DISPATCH permit=<permit_id>` "
  "as the prompt with description, subagent_type and model copied from the envelope and no other field."
)
SHORT_DISPATCH = re.compile(r"C4_DISPATCH permit=([0-9a-f]{32})")


def short_dispatch_input(state, tool_input):
  prompt = tool_input.get("prompt")
  match = SHORT_DISPATCH.fullmatch(prompt) if isinstance(prompt, str) else None
  if match is None:
    return None, False
  try:
    stored = json.loads(state["agent_text"])
  except (TypeError, ValueError):
    return None, True
  if (
    not isinstance(stored, dict)
    or match.group(1) != state["permit_id"]
    or set(tool_input) != set(stored)
    or any(tool_input[key] != stored[key] for key in stored if key != "prompt")
  ):
    return None, True
  return stored, True


def state_reason(state, session_id, tool_name, tool_input):
  required = {
    "version",
    "permit_id",
    "session_id",
    "issued_at",
    "expires_at",
    "consumed",
    "agent_text",
  }
  if not isinstance(state, dict) or set(state) != required:
    return DENY_NO_PERMIT, None
  if state["version"] != 1 or state["session_id"] != session_id:
    return DENY_NO_PERMIT, None
  if state["consumed"] is not False:
    return DENY_CONSUMED, None
  try:
    expires = datetime.fromisoformat(state["expires_at"].replace("Z", "+00:00"))
  except (AttributeError, TypeError, ValueError):
    return DENY_NO_PERMIT, None
  if expires <= datetime.now(timezone.utc):
    return DENY_EXPIRED, None
  if not isinstance(state["permit_id"], str) or re.fullmatch(r"[0-9a-f]{32}", state["permit_id"]) is None:
    return DENY_NO_PERMIT, None
  if not isinstance(state["agent_text"], str) or tool_name != "Agent":
    return DENY_NO_PERMIT, None
  if canonical_json(tool_input) == state["agent_text"]:
    return None, None
  stored, short_form = short_dispatch_input(state, tool_input)
  if stored is not None:
    return None, stored
  return (DENY_SHORT_MISMATCH if short_form else DENY_ALTERED), None


def consume(path, session_id, tool_name, tool_input):
  descriptor = os.open(path, os.O_RDWR | os.O_NOFOLLOW)
  try:
    metadata = os.fstat(descriptor)
    if (
      metadata.st_uid != os.getuid()
      or not stat.S_ISREG(metadata.st_mode)
      or stat.S_IMODE(metadata.st_mode) & 0o077
    ):
      raise OSError
    with os.fdopen(descriptor, "r+", encoding="utf-8") as handle:
      descriptor = -1
      fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
      try:
        state = json.load(handle)
      except json.JSONDecodeError as error:
        raise OSError from error
      reason, updated_input = state_reason(state, session_id, tool_name, tool_input)
      if reason is not None:
        return reason, None
      state["consumed"] = True
      handle.seek(0)
      json.dump(state, handle, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
      handle.write("\n")
      handle.truncate()
      handle.flush()
      os.fsync(handle.fileno())
    return None, updated_input
  finally:
    if descriptor >= 0:
      os.close(descriptor)


def main():
  try:
    payload = json.load(sys.stdin)
  except json.JSONDecodeError:
    return deny("Invalid hook input.")
  if not isinstance(payload, dict) or payload.get("tool_name") not in {"Agent", "Task"}:
    print("{}")
    return 0
  tool_input = payload.get("tool_input")
  if not isinstance(tool_input, dict) or tool_input.get("subagent_type") != "spec-compliance-reviewer":
    print("{}")
    return 0
  session_id = payload.get("session_id")
  tool_name = payload.get("tool_name")
  try:
    path = permit_path(runtime_dir(), session_id)
    reason, updated_input = consume(path, session_id, tool_name, tool_input)
  except (OSError, TypeError, ValueError):
    reason, updated_input = DENY_NO_PERMIT, None
  if reason is not None:
    return deny(reason)
  if updated_input is not None:
    print(json.dumps(
      decision("allow", "C4 short dispatch consumed its session permit; the stored input is substituted.", updated_input),
      ensure_ascii=False,
    ))
    return 0
  print(json.dumps(decision("allow", "C4 Agent input consumed its matching session permit.")))
  return 0


if __name__ == "__main__":
  raise SystemExit(main())
