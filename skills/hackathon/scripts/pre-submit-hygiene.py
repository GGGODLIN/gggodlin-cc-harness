#!/usr/bin/env python3
"""Read-only pre-submission hygiene check for public hackathon repositories."""

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

HOME_PATH_RE = re.compile(r"(?:/Users/|/home/)[A-Za-z0-9._-]+")
SECRET_PATTERNS = [
    ("openrouter_key", re.compile(r"sk-or-v1-[A-Za-z0-9]{16,}")),
    ("openai_key", re.compile(r"sk-(?:proj|live)-[A-Za-z0-9_-]{16,}")),
    ("github_token", re.compile(r"(?:ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})")),
    ("aws_access_key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("private_key_pem", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
    ("public_debug_token_env", re.compile(r"NEXT_PUBLIC_[A-Z0-9_]*DEBUG_TOKEN")),
]
RELATIVE_PORTAL_LINK_RE = re.compile(
    r"!?\[[^\]]*\]\(\s*(?!(?:https?:|mailto:|#))([^)\s]+)"
)


def run_git(repo: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        text=True,
        capture_output=True,
        check=False,
    )


def iter_tracked_files(repo: Path) -> list[Path]:
    res = run_git(repo, ["ls-files", "-z"])
    if res.returncode != 0:
        return []
    return [repo / p for p in res.stdout.split("\0") if p]


def is_probably_binary(data: bytes) -> bool:
    return b"\x00" in data[:4096]


def discover_submission_files(repo: Path, explicit: list[str]) -> list[Path]:
    found: list[Path] = []
    for raw in explicit:
        p = Path(raw)
        found.append(p if p.is_absolute() else (repo / p))
    for sub in ("devpost", "writeup", "proposal"):
        d = repo / sub
        if d.is_dir():
            found.extend(sorted(d.glob("*.md")))
    dedup: list[Path] = []
    seen: set[Path] = set()
    for p in found:
        rp = p.resolve()
        if rp not in seen and rp.is_file():
            seen.add(rp)
            dedup.append(p)
    return dedup


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify public repo hygiene and portal link integrity before hackathon submission."
    )
    parser.add_argument("--repo", default=".", help="Path to target git repository (default: .)")
    parser.add_argument(
        "--submission",
        action="append",
        default=[],
        help="Additional external portal Markdown file to check for relative links (repeatable)",
    )
    args = parser.parse_args()

    repo = Path(args.repo).resolve()
    if not (repo / ".git").exists():
        print(f"FAIL [GIT_REPO] {repo} is not a git repository root")
        return 2

    failures = 0

    def report(ok: bool, check: str, detail: str) -> None:
        nonlocal failures
        status = "PASS" if ok else "FAIL"
        if not ok:
            failures += 1
        print(f"{status} [{check}] {detail}")

    # 1. License file
    licenses = [n for n in ("LICENSE", "LICENSE.md", "LICENSE.txt") if (repo / n).is_file()]
    report(bool(licenses), "LICENSE_PRESENT", ", ".join(licenses) if licenses else "missing root LICENSE file")

    # 2. Tracked .scratch files
    scratch_res = run_git(repo, ["ls-files", ".scratch"])
    scratch_files = [l for l in scratch_res.stdout.splitlines() if l.strip()]
    report(
        len(scratch_files) == 0,
        "NO_TRACKED_SCRATCH",
        "0 tracked .scratch files" if not scratch_files else f"{len(scratch_files)} tracked (.scratch must stay gitignored)",
    )

    # 3 & 4. Local paths and secret-shaped literals in tracked files (never echo matched values)
    tracked = iter_tracked_files(repo)
    home_hits: list[str] = []
    secret_hits: list[str] = []
    for path in tracked:
        if not path.is_file():
            continue
        try:
            raw = path.read_bytes()
        except OSError:
            continue
        if is_probably_binary(raw):
            continue
        text = raw.decode("utf-8", errors="replace")
        rel = path.relative_to(repo)
        for lineno, line in enumerate(text.splitlines(), 1):
            if HOME_PATH_RE.search(line):
                home_hits.append(f"{rel}:{lineno}")
            for label, pat in SECRET_PATTERNS:
                if pat.search(line):
                    secret_hits.append(f"{rel}:{lineno} ({label})")

    report(
        len(home_hits) == 0,
        "NO_LOCAL_HOME_PATHS",
        f"scanned {len(tracked)} tracked files" if not home_hits else f"found in {', '.join(home_hits[:8])}",
    )
    report(
        len(secret_hits) == 0,
        "NO_SECRET_LITERALS",
        f"scanned {len(tracked)} tracked files" if not secret_hits else f"found at {', '.join(secret_hits[:8])}",
    )

    # 5. External portal Markdown relative link check
    sub_files = discover_submission_files(repo, args.submission)
    rel_link_hits: list[str] = []
    for sub in sub_files:
        text = sub.read_text(encoding="utf-8", errors="replace")
        in_fence = False
        label_path = sub.relative_to(repo) if sub.resolve().is_relative_to(repo) else sub
        for lineno, line in enumerate(text.splitlines(), 1):
            if line.lstrip().startswith("```"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            for m in RELATIVE_PORTAL_LINK_RE.finditer(line):
                target = m.group(1)
                rel_link_hits.append(f"{label_path}:{lineno} -> {target}")
    report(
        len(rel_link_hits) == 0,
        "PORTAL_LINKS_ABSOLUTE",
        f"checked {len(sub_files)} portal writeup file(s)" if not rel_link_hits else f"relative URLs will 404 on portal: {', '.join(rel_link_hits[:6])}",
    )

    # 6. Working tree cleanliness & remote sync
    status_res = run_git(repo, ["status", "--porcelain"])
    dirty_lines = [l for l in status_res.stdout.splitlines() if l.strip()]
    head_res = run_git(repo, ["rev-parse", "HEAD"])
    up_res = run_git(repo, ["rev-parse", "@{u}"])
    if up_res.returncode == 0:
        synced = (not dirty_lines) and (head_res.stdout.strip() == up_res.stdout.strip())
        sync_detail = (
            f"clean and synced at {head_res.stdout.strip()[:7]}"
            if synced
            else f"dirty={len(dirty_lines)}, HEAD={head_res.stdout.strip()[:7]} vs upstream={up_res.stdout.strip()[:7]}"
        )
        report(synced, "GIT_CLEAN_AND_PUSHED", sync_detail)
    else:
        report(len(dirty_lines) == 0, "GIT_CLEAN_LOCAL", "clean (no upstream configured)" if not dirty_lines else f"dirty={len(dirty_lines)}")

    print(f"SUMMARY: {'PASS' if failures == 0 else f'FAIL ({failures} check(s) failed)'}")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    os.chmod(__file__, 0o755) if False else None
    sys.exit(main())
