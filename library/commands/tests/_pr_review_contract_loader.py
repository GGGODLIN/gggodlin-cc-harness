#!/usr/bin/env python3
"""Shared contract-test loader for modularized commands/pr-review.md.

Expands explicit `Read ~/.claude/references/pr-review/<slug>.md` module directives
in place while asserting every referenced module file exists and is non-empty.
Falls back cleanly to single-file content when no module directives are present.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

MODULE_DIRECTIVE_RE = re.compile(
    r"^>\s*\*\*按需載入\*\*：[^\n]*`Read\s+~/\.claude/references/pr-review/([a-z0-9-]+\.md)`[^\n]*$"
)


def resolve_ref_dir(command_path: Path) -> Path:
    env_dir = os.environ.get("PR_REVIEW_REF_DIR")
    if env_dir:
        return Path(env_dir)
    # Default: sibling ../references/pr-review bound to the tested command root
    return command_path.resolve().parents[1] / "references" / "pr-review"


def _iter_active_lines(main_text: str):
    """Yield (line_index, line, is_active) skipping fenced code blocks and HTML comments."""
    in_fence = False
    fence_char = ""
    fence_len = 0
    in_html_comment = False

    for idx, line in enumerate(main_text.splitlines()):
        stripped = line.lstrip()
        if not in_html_comment:
            m_fence = re.match(r"^(`{3,}|~{3,})", stripped)
            if m_fence:
                tok = m_fence.group(1)
                if not in_fence:
                    in_fence, fence_char, fence_len = True, tok[0], len(tok)
                    yield idx, line, False
                    continue
                if tok[0] == fence_char and len(tok) >= fence_len and stripped[len(tok):].strip() == "":
                    in_fence = False
                    yield idx, line, False
                    continue
        if in_fence:
            yield idx, line, False
            continue
        if in_html_comment:
            if "-->" in line:
                in_html_comment = False
            yield idx, line, False
            continue
        if stripped.startswith("<!--"):
            if "-->" not in line[line.find("<!--") + 4:]:
                in_html_comment = True
            yield idx, line, False
            continue
        yield idx, line, True


def list_referenced_modules(main_text: str) -> list[str]:
    mods: list[str] = []
    for _, line, active in _iter_active_lines(main_text):
        if not active:
            continue
        m = MODULE_DIRECTIVE_RE.match(line)
        if m:
            mods.append(m.group(1))
    return mods


def load_pr_review_command(command_path: Path | str) -> str:
    cmd_path = Path(command_path)
    main_text = cmd_path.read_text(encoding="utf-8")
    modules = list_referenced_modules(main_text)
    if not modules:
        return main_text

    ref_dir = resolve_ref_dir(cmd_path)
    seen: set[str] = set()
    out_lines: list[str] = []

    for _, line, active in _iter_active_lines(main_text):
        m = MODULE_DIRECTIVE_RE.match(line) if active else None
        if not m:
            out_lines.append(line)
            continue
        name = m.group(1)
        if name in seen:
            raise AssertionError(f"Duplicate pr-review module directive: {name}")
        seen.add(name)
        mod_path = ref_dir / name
        if not mod_path.is_file():
            raise AssertionError(
                f"Missing pr-review module referenced by {cmd_path}: {mod_path}"
            )
        body = mod_path.read_text(encoding="utf-8").strip()
        if not body:
            raise AssertionError(f"Empty pr-review module: {mod_path}")
        out_lines.append(line + "\n\n" + body)

    return "\n".join(out_lines) + ("\n" if main_text.endswith("\n") else "")
