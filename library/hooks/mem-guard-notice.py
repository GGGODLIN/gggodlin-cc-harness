#!/usr/bin/python3 -I
"""PostToolUse / PostToolUseFailure / UserPromptSubmit: hand an agent the mem-guard notice about its own runaway program.

Advisory: never blocks, and any doubt means silence. Each agent (main and every subagent) sees a notice once,
because the env of a runaway names the session but not which subagent started it.
Does not promise that the agent obeys, nor that an agent which never calls another tool sees it.
Notices are written by mem-guard's guard.py, which has the tests next to it. Off switch: guard.py mode off
"""
import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(os.environ.get("MEM_GUARD_STATE") or os.path.expanduser("~/.local/state/mem-guard")) / "notices"


def main():
    if not ROOT.is_dir() or not any(ROOT.iterdir()):
        return
    payload = json.load(sys.stdin)
    session, agent = str(payload.get("session_id") or ""), str(payload.get("agent_id") or "main")
    if not re.fullmatch(r"[\w-]+", session) or not re.fullmatch(r"[\w-]+", agent):
        return
    texts = []
    for folder, seen_by, keep in ((ROOT / session, agent, 86400), (ROOT / "any", session + "." + agent, 1800)):
        for path in sorted(folder.glob("*.txt")):
            if time.time() - path.stat().st_mtime > keep:
                continue
            seen = path.with_suffix(".seen")
            seen.mkdir(exist_ok=True)
            try:
                (seen / seen_by).touch(exist_ok=False)
            except FileExistsError:
                continue
            texts.append(time.strftime("（%m-%d %H:%M 發生）\n", time.localtime(path.stat().st_mtime)) + path.read_text())
    if texts:
        event = payload.get("hook_event_name") or "PostToolUse"
        print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": "\n\n".join(texts)}}, ensure_ascii=False))


try:
    main()
except Exception:
    pass
