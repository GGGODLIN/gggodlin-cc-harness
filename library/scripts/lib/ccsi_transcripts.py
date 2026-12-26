"""Find transcript paths through ccsi without scanning conversation roots.

Install ccsi first (see cc-session-index/README.md), or point CCSI_BIN at it.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path


class CcsiError(RuntimeError):
    def __init__(self, returncode: int, stderr: str):
        self.returncode = returncode
        self.stderr = stderr
        super().__init__(f"ccsi ls exited {returncode}: {stderr.rstrip()}")


class TranscriptSourcesUnavailable(CcsiError):
    """A source relevant to the query is unavailable (ccsi exit 3)."""

    @property
    def skip_message(self) -> str:
        prefix = "ccsi: source unavailable: "
        sources = [line for line in self.stderr.splitlines() if line.startswith(prefix) and len(line) > len(prefix)]
        return "對話來源暫時無法讀取，本次跳過" + ("（" + "；".join(sources) + "）" if sources else "")


def _run_ls(vendors, since, subagents, *, refresh, strict):
    argv = [os.environ.get("CCSI_BIN") or "ccsi", "ls"]
    if refresh:
        argv.append("--refresh")
    if strict:
        argv.append("--strict")
    for vendor in vendors:
        argv.extend(("--vendor", vendor))
    if since is not None:
        argv.extend(("--since", since))
    if subagents is not None:
        argv.extend(("--subagents", subagents))

    result = subprocess.run(argv, capture_output=True, check=False)
    stderr = os.fsdecode(result.stderr)
    if result.returncode:
        error = TranscriptSourcesUnavailable if result.returncode == 3 else CcsiError
        raise error(result.returncode, stderr)
    if not strict and stderr:
        sys.stderr.write(stderr)
    return result.stdout


def list_transcripts(
    vendors: Iterable[str] = (),
    since: str | None = None,
    subagents: str | None = None,
    *,
    strict: bool = True,
) -> list[str]:
    """Refresh the index and list absolute paths. Only closeout provenance uses strict=False."""
    stdout = _run_ls(vendors, since, subagents, refresh=True, strict=strict)
    return [line for line in os.fsdecode(stdout).split("\n") if line]


def check_transcript_sources(
    vendors: Iterable[str] = (), since: str | None = None, subagents: str | None = None,
) -> None:
    """Before publishing, recheck source availability with the same query and no refresh."""
    _run_ls(vendors, since, subagents, refresh=False, strict=True)


def dedupe_codex_rollouts(paths):
    """Keep one path per Codex rollout basename; leave Claude paths untouched."""
    mirror = Path.home() / ".claude/projects/codex"
    mirror_roots = (mirror, mirror.resolve())

    def priority(path):
        # The original can have events not yet copied by rsync. A vanished original cannot win.
        return path.is_file(), not any(path.is_relative_to(root) for root in mirror_roots)

    result = []
    positions = {}
    for path in paths:
        candidate = Path(path)
        name = candidate.name
        if name.startswith("rollout-") and name.endswith(".jsonl"):
            if name in positions:
                position = positions[name]
                if priority(candidate) > priority(Path(result[position])):
                    result[position] = path
                continue
            positions[name] = len(result)
        result.append(path)
    return result


if __name__ == "__main__":
    paths = os.fsdecode(sys.stdin.buffer.read()).split("\n")
    sys.stdout.buffer.writelines(os.fsencode(path) + b"\n" for path in dedupe_codex_rollouts(filter(None, paths)))
