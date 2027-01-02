#!/usr/bin/env python3
# 本檔在契約測試底下：python3 ~/.claude/hooks/worktree-remove-gate.test.py
"""
Threat model: an honest but forgetful session runs `git worktree remove` (often --force) on a worktree whose files
were never committed or never reached the main line, and the only copy is gone. 2026-12-05 one session removed seven
worker worktrees after its own comparison listed three files that still differed from main (found in a later retro). It is a drift guard, not an anti-evasion boundary.

Decision:
- For each target it can resolve, it compares with the same path on the main line (origin/HEAD, else local main, else
  master) every file that removal would lose: changed and untracked files, plus files changed by commits that no ref
  contains (a detached HEAD). Commits on a branch, tag or stash survive removal and are not counted. Identical content
  (a patch already applied on main) passes.
- If any of those files differ, it denies and names the save path: `git -C <worktree> stash push -u` for uncommitted
  work, `git -C <worktree> branch <name>` for detached commits; the same removal then passes. It never asks: on
  2026-12-09 an ask prompt stalled unattended sessions until a human answered, and saving loses nothing.
- `~`, $HOME and variables assigned a literal path earlier in the same command are expanded. A worktree created by
  `git worktree add` earlier in the same command is a throwaway and is not checked.
- A target it still cannot resolve (other variables, globs, command substitution, a relative path after `cd`) is
  denied; the reason tells the session to remove each worktree with an explicit absolute path.
- A git error while inspecting an existing target denies rather than allows.

Explicitly not promised:
- String matching on the Bash command recognises common entries only; it does not parse shell semantics.
  A segment that runs `git ... worktree remove` is checked even inside echo text; a quoted query that merely
  mentions it without a git word, and any argument of grep, rg or awk (without system()), is ignored.
- Not covered: `rm -rf` of a worktree directory, `git worktree prune`, removals inside heredoc scripts or other
  scripts, terminals outside Claude Code, and git-ignored files (build output, node_modules) inside the worktree.
- Commits kept only by a branch are allowed through; deleting that branch later (`git branch -D`) is not checked here.
- Recovery is the user removing this hook from ~/.claude/settings.json; there is deliberately no sentinel an agent
  could create to switch it off.
"""

import json
import os
import re
import shlex
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

STATE_DIR = Path(os.environ.get('WORKTREE_REMOVE_GATE_STATE_DIR', str(Path.home() / '.claude/state')))
LOG = STATE_DIR / 'worktree-remove-gate.log'
TRIGGER = re.compile(r'\bworktree\s+remove\b')
UNRESOLVED = re.compile(r'[$`*?\[\]{}~]')
GIT_TIMEOUT = 10
MAX_LISTED = 20
SEARCH_TOOLS = {'grep', 'egrep', 'fgrep', 'ggrep', 'rg', 'ugrep', 'awk', 'gawk'}
SEARCH_PREFIXES = {'command', 'builtin', 'time', 'do', 'then', 'else', 'if', 'elif', 'while', 'until', '!', '{'}
EXPLICIT = '請逐一用明確的絕對路徑執行 `git -C <repo> worktree remove <絕對路徑>`，讓 gate 能先核對內容。'


def emit(value, reason):
  print(json.dumps({'hookSpecificOutput': {
    'hookEventName': 'PreToolUse', 'permissionDecision': value,
    'permissionDecisionReason': f'[worktree-remove-gate] {reason}'}}, ensure_ascii=False))
  sys.exit(0)


def log(event, **fields):
  try:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    # A symlinked or special log target is skipped rather than followed: a FIFO with no reader would hang the hook.
    if LOG.is_symlink() or (LOG.exists() and not LOG.is_file()):
      return
    with LOG.open('a') as handle:
      handle.write(json.dumps({'at': datetime.now(timezone.utc).isoformat(timespec='seconds'), 'event': event, **fields},
                              ensure_ascii=False) + '\n')
  except OSError:
    pass


def git(cwd, *args):
  return subprocess.run(['git', '-C', str(cwd), *args], capture_output=True, timeout=GIT_TIMEOUT, check=True).stdout


HEREDOC_RE = re.compile(r"<<-?\s*(['\"]?)(\w+)\1[^\n]*\n.*?\n\s*\2\s*(?=\n|$)", re.S)
ASSIGN_RE = re.compile(r"(?:^|[\s;&|(])([A-Za-z_]\w*)=(\"[^\"$`]*\"|'[^']*'|[^\s;&|$`'\"()]+)(?=[\s;&|)]|$)")
VAR_RE = re.compile(r'\$\{([A-Za-z_]\w*)\}|\$([A-Za-z_]\w*)')
ADD_RE = re.compile(r'\bworktree\s+add\b([^\n;&|]*)')


def expand(word, variables):
  # Only literal assignments seen earlier in the same command and HOME are substituted; anything else stays unresolved.
  if word.startswith('~/') or word == '~':
    word = str(Path.home()) + word[1:]
  return VAR_RE.sub(lambda m: variables.get(m.group(1) or m.group(2), m.group(0)), word)


def parse_removals(command, cwd):
  """Return (targets, problems): resolved target Paths and reasons a removal could not be resolved."""
  # A heredoc body is a script's own text; worktree removals inside scripts are out of scope (see header).
  command = HEREDOC_RE.sub('<<HEREDOC', command)
  variables = {'HOME': str(Path.home())}
  for name, value in ASSIGN_RE.findall(command):
    variables[name] = expand(value.strip('"\''), variables)
  # Throwaway worktrees created by `git worktree add` earlier in the same command are not checked.
  created = set()
  for match in ADD_RE.finditer(command):
    try:
      created.update(word for word in shlex.split(match.group(1)) if not word.startswith('-'))
    except ValueError:
      pass
  targets, problems = [], []
  collect(command, cwd, variables, created, targets, problems, depth=0)
  return targets, problems


def segments(command):
  # Split on ; && || | and newlines outside quotes, so a quoted search pattern or trap body stays one word.
  lexer = shlex.shlex(command.replace('\n', ' ; '), posix=True, punctuation_chars=';&|')
  lexer.whitespace_split = True
  current = []
  for token in lexer:
    if token and set(token) <= set(';&|'):
      yield current
      current = []
    else:
      current.append(token)
  yield current


def is_search(words):
  """True when the segment runs a text search, whose quoted arguments are patterns rather than commands."""
  rest = iter(words)
  for word in rest:
    # `n=$(LC_ALL=C grep ...` arrives as separate words; drop the assignment and the opening of the substitution.
    word = re.sub(r'^(?:[A-Za-z_]\w*=)?["\']?\$?\(+', '', word)
    if not word or word in SEARCH_PREFIXES or re.match(r'^[A-Za-z_]\w*=', word):
      continue
    if word == 'xargs':
      word = next((w for w in rest if not w.startswith('-') and w != 'command'), '')
    # awk can run commands through system(), so such a program keeps being parsed.
    return os.path.basename(word) in SEARCH_TOOLS and not any('system(' in w for w in words)
  return False


def collect(command, cwd, variables, created, targets, problems, depth):
  try:
    parsed = list(segments(command))
  except ValueError:
    if re.search(r'\bgit\b[^\n]*\bworktree\s+remove\b', command):
      problems.append('引號不成對，無法讀出目標')
    return
  saw_cd = False
  for words in parsed:
    if words and words[0].lstrip('(') == 'cd':
      saw_cd = True
    if not any(TRIGGER.search(word) for word in words) and 'remove' not in words:
      continue
    # A quoted word that is itself a command (trap '...', bash -c '...') is parsed again; a search tool's arguments
    # are not: `grep 'a|git worktree remove|b'` read as a removal blocked twelve searches in 2026-12.
    for word in () if is_search(words) else words:
      if depth < 2 and TRIGGER.search(word) and re.search(r'\bgit\b', word):
        collect(word, cwd, variables, created, targets, problems, depth + 1)
    # Only an actual `git ... worktree remove` invocation counts; a query string that mentions it is text.
    if 'git' not in words or 'worktree' not in words[words.index('git'):]:
      continue
    base = Path(cwd)
    index = words.index('git') + 1
    while index < len(words) and words[index] != 'worktree':
      if words[index] == '-C' and index + 1 < len(words):
        repo = expand(words[index + 1], variables)
        if UNRESOLVED.search(repo):
          problems.append(f'repo 路徑含變數或萬用字元：{words[index + 1]}')
          break
        base = Path(repo) if os.path.isabs(repo) else base / repo
        index += 2
        continue
      index += 1
    else:
      if index + 1 >= len(words) or words[index + 1] != 'remove':
        continue
      paths = [word for word in words[index + 2:] if not word.startswith('-') and not re.match(r'^\d?>', word)]
      if not paths:
        problems.append('沒有指定要移除的工作樹')
        continue
      for raw in paths:
        if raw in created:
          continue
        resolved = expand(raw, variables)
        if UNRESOLVED.search(resolved) or '$(' in raw:
          problems.append(f'目標含變數、萬用字元或指令替換：{raw}')
        elif not os.path.isabs(resolved) and saw_cd:
          problems.append(f'目標是 cd 之後的相對路徑：{raw}')
        else:
          targets.append(Path(resolved) if os.path.isabs(resolved) else base / resolved)
  return targets, problems


def main_ref(tree):
  for args in (('symbolic-ref', '-q', '--short', 'refs/remotes/origin/HEAD'),):
    try:
      ref = git(tree, *args).decode().strip()
      if ref:
        return ref
    except subprocess.CalledProcessError:
      pass
  for name in ('main', 'master'):
    try:
      git(tree, 'rev-parse', '--verify', '-q', f'refs/heads/{name}')
      return name
    except subprocess.CalledProcessError:
      continue
  return None


def status_paths(tree):
  out = git(tree, 'status', '--porcelain', '-z', '--untracked-files=all').decode('utf-8', 'surrogateescape')
  entries = out.split('\0')
  paths, index = [], 0
  while index < len(entries):
    entry = entries[index]
    index += 1
    if len(entry) < 4:
      continue
    paths.append(entry[3:])
    if entry[0] in 'RC':
      index += 1  # the rename source follows as its own field; the destination is what the worktree holds
  return paths


def kept_by_a_ref(tree):
  return bool(git(tree, 'for-each-ref', '--contains', 'HEAD', '--count=1', '--format=%(refname)').strip())


def differing_files(tree, ref, candidates):
  differ = []
  for rel in sorted(candidates):
    local = tree / rel
    current = local.read_bytes() if local.is_file() and not local.is_symlink() else (
      os.readlink(local).encode() if local.is_symlink() else None)
    try:
      on_main = git(tree, 'show', f'{ref}:{rel}')
    except subprocess.CalledProcessError:
      on_main = None
    if current != on_main:
      differ.append(rel)
  return differ


def unsaved_files(tree, ref):
  """Return (uncommitted, committed): files removal would lose that differ from the main line."""
  uncommitted = differing_files(tree, ref, set(status_paths(tree)))
  committed = []
  if not kept_by_a_ref(tree):
    merge_base = git(tree, 'merge-base', ref, 'HEAD').decode().strip()
    changed = {p for p in git(tree, 'diff', '--name-only', '-z', merge_base, 'HEAD').decode().split('\0') if p}
    committed = differing_files(tree, ref, changed - set(uncommitted))
  return uncommitted, committed


def main():
  raw = sys.stdin.read()
  try:
    payload = json.loads(raw)
  except ValueError:
    if TRIGGER.search(raw):
      emit('deny', '讀不到 hook 輸入，無法核對要移除的工作樹。' + EXPLICIT)
    return
  if not isinstance(payload, dict) or payload.get('tool_name') != 'Bash':
    return
  command = (payload.get('tool_input') or {}).get('command') or ''
  if not isinstance(command, str) or not TRIGGER.search(command):
    return
  cwd = payload.get('cwd') or os.getcwd()
  targets, problems = parse_removals(command, cwd)
  if problems:
    log('deny', problems=problems)
    emit('deny', '無法確定要移除哪個工作樹（' + '；'.join(problems) + '）。' + EXPLICIT)
  findings, errors = [], []
  for target in targets:
    if not target.exists():
      continue
    try:
      ref = main_ref(target)
      if ref is None:
        errors.append(f'{target}：找不到主線分支（origin/HEAD、main、master）')
        continue
      uncommitted, committed = unsaved_files(target, ref)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as error:
      errors.append(f'{target}：核對失敗（{type(error).__name__}）')
      continue
    differ = uncommitted + committed
    if differ:
      shown = differ[:MAX_LISTED]
      more = f' 等共 {len(differ)} 檔' if len(differ) > MAX_LISTED else ''
      steps = ([f'未 commit 的改動跑 `git -C {target} stash push -u -m "before worktree remove"`（之後在主 repo `git stash list` 找回）']
               if uncommitted else [])
      steps += ([f'沒有分支保留的 commit 跑 `git -C {target} branch <名稱>`'] if committed else [])
      findings.append((f'{target}（{len(differ)} 個檔）',
                       f'{target}（對照 {ref}）：' + '、'.join(shown) + more + '。保存方式：' + '；'.join(steps)))
  if findings or errors:
    log('deny', findings=[detail for _, detail in findings], errors=errors)
    headline = ('⚠️ 先保存再刪工作樹，裡面有沒保存的改動：' + '、'.join(head for head, _ in findings) if findings
                else '⚠️ 無法核對工作樹裡有沒有沒保存的改動，這次不刪')
    detail = '；'.join([detail for _, detail in findings] + errors)
    emit('deny', f'{headline}\n{detail}。保存後再執行同一條刪除指令即可；核對失敗時先查原因，不要改用 rm -rf 或 prune 繞過。')
  log('allow', targets=[str(t) for t in targets])


if __name__ == '__main__':
  main()
