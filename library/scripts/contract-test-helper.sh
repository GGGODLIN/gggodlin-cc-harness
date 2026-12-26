#!/usr/bin/env bash
# Public contract: one discovered command per stdout line; no matches exit 0 with empty stdout, discovery errors exit non-zero.
# Discovery is literal and advisory: it does not prove test quality or find filenames assembled from variables.
set -u

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
REPO_ROOT="${CONTRACT_TEST_REPO_ROOT:-$(cd "$SCRIPT_DIR/.." && pwd -P)}"
export CONTRACT_TEST_REPO_ROOT="$REPO_ROOT"
exec python3 - "$@" <<'PY'
import os
import re
import shlex
import stat
import sys
from pathlib import Path

MARKER = "本檔在契約測試底下"
HEADER_LINES = 25


def fail(message):
  print(message, file=sys.stderr)
  raise SystemExit(2)


SUPPORTED_SUFFIXES = (".test.sh", ".test.py", ".test.mjs", ".test.js")
TEAM_ROOT_PREFIX = ".claude-team-"
REPO_ROOT = Path(os.path.realpath(os.environ.get("CONTRACT_TEST_REPO_ROOT", os.getcwd())))
BASH_COMMANDS = {"bash", "/bin/bash", "/usr/bin/bash"}
PYTHON_COMMANDS = {"python3", "/usr/bin/python3"}
NODE_COMMANDS = {"node", "/usr/bin/node"}


def is_claude_root_name(name):
  return name == ".claude" or (name.startswith(TEAM_ROOT_PREFIX) and len(name) > len(TEAM_ROOT_PREFIX))


def resolve(path, base=None):
  value = os.path.expanduser(path)
  if not os.path.isabs(value):
    value = os.path.join(base or os.getcwd(), value)
  return Path(os.path.realpath(value))


def read_header(path):
  try:
    with path.open("r", encoding="utf-8", errors="replace") as source:
      lines = [source.readline() for _ in range(HEADER_LINES)]
  except OSError:
    return []
  return lines


def claude_worktree_root(path):
  parts = path.parts
  for index in range(len(parts) - 3, -1, -1):
    if parts[index] != ".claude" or parts[index + 1] != "worktrees":
      continue
    root = Path(*parts[:index + 3])
    relative = path.relative_to(root).parts
    if path.name == "SKILL.md" and len(relative) == 3 and relative[0] == "skills":
      return root
    if len(relative) == 2 and relative[0] == "commands" and path.suffix == ".md":
      return root
  return None


def git_worktree_root(path):
  expected = Path(os.path.realpath(str(REPO_ROOT / ".git" / "worktrees")))
  for parent in path.parents:
    marker = parent / ".git"
    try:
      if not marker.is_file():
        continue
      content = marker.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
      return None
    if not content.startswith("gitdir:"):
      return None
    target = content.split(":", 1)[1].strip()
    if not target:
      return None
    resolved = Path(os.path.realpath(os.path.join(str(parent), os.path.expanduser(target))))
    try:
      resolved.relative_to(expected)
    except ValueError:
      return None
    relative = path.relative_to(parent).parts
    if path.name == "SKILL.md" and len(relative) == 3 and relative[0] == "skills":
      return parent
    if len(relative) == 2 and relative[0] == "commands" and path.suffix == ".md":
      return parent
    return None
  return None


def claude_root(path):
  root = git_worktree_root(path)
  if root is not None:
    return root
  root = claude_worktree_root(path)
  if root is not None:
    return root
  parts = path.parts
  for index in range(len(parts) - 1, -1, -1):
    if is_claude_root_name(parts[index]):
      return Path(*parts[:index + 1])
  try:
    path.relative_to(REPO_ROOT)
  except ValueError:
    return None
  if path.name == "SKILL.md":
    for index in range(len(parts) - 1, -1, -1):
      if parts[index] == "skills" and index > 0:
        return Path(*parts[:index])
  if len(parts) > 1 and parts[-2] == "commands":
    return Path(*parts[:-2])
  return None


def supported_test_file(path, root):
  if root is None or path.name == "":
    return False
  try:
    metadata = path.lstat()
  except OSError:
    return False
  if path.is_symlink() or not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink != 1:
    return False
  canonical = Path(os.path.realpath(str(path)))
  try:
    relative = canonical.relative_to(root).parts
  except ValueError:
    return False
  directory_allowed = (
    len(relative) >= 3 and relative[:2] == ("commands", "tests")
  ) or (
    len(relative) >= 2 and relative[0] == "evals"
  ) or (
    len(relative) >= 5 and relative[0] == "skills" and relative[2:4] == ("scripts", "tests")
  ) or (
    len(relative) >= 4 and relative[0] == "skills" and relative[2] == "evals"
  )
  if not directory_allowed:
    return False
  if path.name.endswith(SUPPORTED_SUFFIXES):
    return True
  if len(relative) >= 3 and relative[:2] == ("commands", "tests"):
    return path.name.startswith("test_") and path.name.endswith(".py")
  if len(relative) >= 5 and relative[0] == "skills" and relative[2:4] == ("scripts", "tests"):
    return path.name.startswith("test_") and path.name.endswith(".py")
  return len(relative) >= 4 and relative[0] == "skills" and relative[2] == "evals" and path.name == "eval.yaml"


def resolve_test(value, root):
  expanded = os.path.expanduser(value)
  if not os.path.isabs(expanded):
    expanded = os.path.join(str(root), expanded)
  lexical = Path(os.path.abspath(os.path.normpath(expanded)))
  if not supported_test_file(lexical, root):
    return None
  return Path(os.path.realpath(str(lexical)))


def format_command(command, path, node_test=False):
  suffix = " --test" if node_test else ""
  return f"{command}{suffix} {shlex.quote(str(path))}"


def parse_command(value, root):
  try:
    lexer = shlex.shlex(value, posix=True, punctuation_chars=";&|<>")
    lexer.whitespace_split = True
    tokens = list(lexer)
  except (ValueError, TypeError):
    return []
  if not tokens:
    return []
  segments = []
  current = []
  for token in tokens:
    if token == "&&":
      if not current:
        return []
      segments.append(current)
      current = []
    elif token in {"&", ";", "|", "||", ">", ">>", "<", "<<", "(", ")"}:
      return []
    else:
      current.append(token)
  if not current:
    return []
  segments.append(current)
  commands = []
  for segment in segments:
    command = segment[0]
    test_value = ""
    node_test = False
    if command in BASH_COMMANDS and len(segment) == 2 and segment[1].endswith(".test.sh"):
      test_value = segment[1]
      command = "bash"
    elif command in PYTHON_COMMANDS and len(segment) == 2 and (
      segment[1].endswith(".test.py")
      or (Path(segment[1]).name.startswith("test_") and segment[1].endswith(".py"))
    ):
      test_value = segment[1]
      command = "python3"
    elif command in NODE_COMMANDS and len(segment) == 2 and segment[1].endswith((".test.mjs", ".test.js")):
      test_value = segment[1]
      command = "node"
    elif command in NODE_COMMANDS and len(segment) == 3 and segment[1] == "--test" and segment[2].endswith((".test.mjs", ".test.js")):
      test_value = segment[2]
      command = "node"
      node_test = True
    else:
      return []
    path = resolve_test(test_value, root)
    if path is None:
      return []
    if path.name.startswith("test_") and path.suffix == ".py":
      try:
        rel = path.relative_to(Path(os.path.realpath(str(root)))).parts
      except ValueError:
        return []
      if not (len(rel) >= 3 and rel[:2] == ("commands", "tests")):
        return []
    commands.append(format_command(command, path, node_test))
  return commands


def marker_commands(path, root):
  commands = []
  for line in read_header(path):
    if MARKER not in line:
      continue
    value = line.split(MARKER, 1)[1]
    value = value.lstrip(" :：\t")
    value = re.sub(r"\s*(?:-->|。).*$", "", value).strip()
    value = re.split(r"\s*[；;]\s*(?:另有|also|另)\b", value, maxsplit=1)[0].strip()
    if value:
      commands.extend(parse_command(value, root))
  return commands


def candidate_directories(root):
  directories = []
  skills = root / "skills"
  if skills.is_dir():
    for skill in sorted(skills.iterdir(), key=lambda item: str(item)):
      if not skill.is_dir():
        continue
      for suffix in ("scripts/tests", "evals"):
        directory = skill / suffix
        if directory.is_dir():
          directories.append(directory)
  for directory in (root / "evals", root / "commands/tests"):
    if directory.is_dir():
      directories.append(directory)
  return directories


def files_under(directory):
  try:
    entries = sorted(directory.rglob("*"), key=lambda item: str(item))
  except OSError:
    return []
  return [entry for entry in entries if entry.is_file()]


def grep_matches(path, root):
  try:
    relative = path.relative_to(root).as_posix()
  except ValueError:
    return []
  needles = [relative.encode("utf-8"), str(path).encode("utf-8")]
  if path.name != "SKILL.md":
    needles.append(path.name.encode("utf-8"))
  else:
    needles.append(f"{path.parent.name}/SKILL.md".encode("utf-8"))
  matches = []
  for directory in candidate_directories(root):
    for candidate in files_under(directory):
      if not supported_test_file(candidate, root):
        continue
      try:
        data = candidate.read_bytes()
      except OSError:
        continue
      if any(needle in data for needle in needles):
        matches.append(candidate)
  return matches


def command_for(path, root=None):
  value = shlex.quote(str(path))
  name = path.name
  if name.endswith(".test.sh"):
    return f"bash {value}"
  if name.endswith(".test.py"):
    return f"python3 {value}"
  if name.endswith(".test.mjs") or name.endswith(".test.js"):
    return f"node {value}"
  if root is not None and name.startswith("test_") and name.endswith(".py"):
    try:
      relative = path.relative_to(root).parts
    except ValueError:
      return ""
    if len(relative) >= 3 and relative[:2] == ("commands", "tests"):
      return f"python3 {value}"
  return ""


def skill_dir(path, root):
  if root is None or path.name != "SKILL.md":
    return None
  try:
    relative = path.relative_to(root).parts
  except ValueError:
    return None
  if len(relative) != 3 or relative[0] != "skills":
    return None
  return path.parent


def pytest_command(scripts):
  value = shlex.quote(str(scripts))
  return f"cd {value} && PYTHONPATH={value} uv run --no-project --with pytest --with pyyaml --python 3.11 pytest tests/ -q"


def skill_up_command(directory):
  return (
    f"cd {shlex.quote(str(directory))} && ~/.local/bin/skill-up run evals/eval.yaml"
    f" --output-dir ~/.claude/logs/skill-up/eval-runs"
  )


def own_skill_entries(path, root):
  directory = skill_dir(path, root)
  if directory is None:
    return []
  entries = []
  for relative in ("scripts/tests", "evals"):
    candidate = directory / relative
    if not candidate.is_dir():
      continue
    files = files_under(candidate)
    relevant = [item for item in files if supported_test_file(item, root)]
    entries.extend(command_for(item) for item in relevant if command_for(item))
    if relative == "scripts/tests":
      if any(item.name.startswith("test_") and item.name.endswith(".py") for item in relevant):
        entries.append(pytest_command(directory / "scripts"))
    elif any(item.name == "eval.yaml" for item in relevant):
      entries.append(skill_up_command(directory))
  return entries


def main():
  if len(sys.argv) != 2 or not sys.argv[1]:
    fail("usage: contract-test-helper.sh <file-path>")
  path = resolve(sys.argv[1])
  root = claude_root(path)
  if root is None:
    return
  entries = marker_commands(path, root)
  entries.extend(command_for(item, root) for item in grep_matches(path, root))
  entries.extend(own_skill_entries(path, root))
  seen = set()
  for entry in entries:
    if entry in seen:
      continue
    seen.add(entry)
    print(entry)


main()
PY
