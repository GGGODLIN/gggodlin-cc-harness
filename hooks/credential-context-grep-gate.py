#!/usr/bin/env python3
"""憑證設定檔「帶前後文搜尋」攔截 gate（Grep 工具、Bash 的 grep／rg 系列）。

0. Threat model：
- 防誠實但健忘的 agent 用前後文搜尋（Grep 的 -A/-B/-C/context、grep/rg 的 -A/-B/-C/--context/-NUM/--passthru）
  查憑證設定檔，讓相鄰的金鑰行跟著命中行進入 context。一次 retro 發現：顧問席以
  Grep path=<本機代理設定目錄> glob=*.{json,yaml,yml} context=4，把 providers.json 相鄰的第三方 API key 帶進模型，
  發生在 secret-output 欄位篩選規則生效之後，文字規則擋不住。
- 字串比對型 gate：不承諾完整語意，只認常見入口（Grep 工具；grep/egrep/fgrep/ggrep/rg/ag/ack/git grep；
  bash/sh/zsh -c、交給 shell 執行的 heredoc、$( ) 與反引號、xargs／find -exec 包住的搜尋）。認不出來時保守處理：
  路徑是變數或解析失敗而原文出現憑證檔名就擋。
- 不承諾區分「執行該指令」與「談論該指令的文字」：引號字串或測試 payload 含這類字樣仍可能命中，改走 Write／Edit 落檔。
- 只管「帶前後文且輸出內容」：只輸出計數或檔名（-c／-l／--count／files_with_matches）、不帶前後文的搜尋、
  整檔 Read／cat 都不在本 gate 範圍（.env 整檔讀取由 dotenv-read-gate 管）。
- 目錄會搜到哪些檔交給 `rg --files` 判斷（轉發 glob／iglob／type／hidden／ignore／max-depth 等選檔旗標）：
  Grep 工具照 rg 預設遵守 .gitignore、另加 --hidden（CC Grep 是否搜隱藏檔未實測，取保守）；grep -r 與 ag／ack
  用 --no-ignore --hidden；git grep 看 git ls-files。列舉逾時 1.5 秒以內沒看到憑證檔就放行。rg 不在 PATH 時退回
  3 層／5000 項的保守走訪（不套任何排除規則）。另有已知憑證位置清單定點檢查，不受列舉上限影響。
- 已知不防：python／node 等程式在 heredoc 或字串裡自己呼叫 grep、`git grep … <tree>` 搜歷史版本、
  巢狀 $( )、超過 1.5 秒仍列不到的大目錄、刻意構造混淆路徑；管線後區塊裡不帶路徑的 rg
  （`cat 憑證檔 | if …; then rg -C2 x; fi`）只在目前資料夾也搜得到憑證檔時才擋（v2 起如此，原則是只少擋不多擋）；
  區塊內 `exec 0< 檔` 改 stdin。

1. Surface 四分表與 Locked 面自身路徑：
| 類別 | 範圍 |
|---|---|
| Locked | ~/.claude/hooks/credential-context-grep-gate.py、同名 .test.py、~/.claude/settings.json 的註冊 |
| Editable | 一般程式碼與非憑證檔的前後文搜尋、憑證檔的欄位名查詢（jq 'keys'） |
| Append-only | ~/.claude/logs/credential-context-grep-audit.jsonl（只記 deny 的時間、session、工具與命中檔名，不記內容） |
| Human-controlled | ~/.claude/hooks/credential-context-grep-gate.off（recovery sentinel）、憑證設定檔本身 |

Locked 面三條自身路徑：
- bootstrap：先以 Write 建本檔與測試檔，測試全綠後 Edit settings.json 掛 matcher "Grep|Bash" 並 git commit。
- update：本 gate 只攔「前後文搜尋＋憑證檔」組合；Edit 本檔、測試檔、settings.json 與執行
  `python3 ~/.claude/hooks/credential-context-grep-gate.test.py` 都不會命中，留 git commit 稽核痕跡。
- recovery：建立 ~/.claude/hooks/credential-context-grep-gate.off（或設 CREDENTIAL_CONTEXT_GREP_GATE_OFF=1）立即放行。

4. 繞行場景表：
1. Grep 工具把 path 設成憑證檔所在目錄、glob 放寬或寫排除型 glob → rg --files 照同樣旗標列出會搜到的檔後 deny。
2. Bash `grep -C4 x dir/*.json`、`rg -C3 x dir`、`if …; then grep -C2 …; fi`、`timeout 10 rg -C2 …`、`git -C repo grep -C2 …`
   → 剝前綴、展開萬用字元與大括號後逐一檢查。
3. `cat f | grep -C2 x`、`grep -v '#' f | grep -C2 x`、`python3 -m json.tool f | grep -C2 x`、`grep -C2 x < f` → 追管線上游。
   管線後 if／while／for／case／{ 區塊裡不帶路徑的 rg 讀的也是管線：目前資料夾搜得到憑證檔且上游送進憑證檔才擋；
   `cmd | ( … )` 子殼與 grep -r 不在此列，仍照搜目前資料夾檢查（偏保守多擋）。
4. `2>/dev/null`、反斜線換行、行尾註解含撇號、`<<<` here-string → 前處理先正規化，不讓它們改變路徑判斷。
5. 餵損毀 JSON 或觸發例外 → 最外層 try/except 一律 deny（fail closed）。

Fixture：python3 ~/.claude/hooks/credential-context-grep-gate.test.py
"""
from __future__ import annotations

import glob as globmod
import json
import os
import re
import shlex
import subprocess
import sys

DEFAULT_SENTINEL = '.claude/hooks/credential-context-grep-gate.off'
LOG_LIMIT = 512 * 1024
RG_LIST_TIMEOUT = 1.5
GLOB_EXPAND_CAP = 200
FALLBACK_MAX_DEPTH = 3
FALLBACK_MAX_ENTRIES = 5000
FALLBACK_SKIP_DIRS = frozenset({'.git', 'node_modules', '.venv', 'venv', '__pycache__', '.next', 'target', 'dist', 'build'})
SAFE_ENV_SUFFIXES = ('.example', '.sample', '.template', '.dist', '.schema', '.defaults')
BACKUP_SUFFIX_RE = re.compile(r'(?:\.(?:bak|orig|old|backup|save|swp)|~)+$')
# 目錄列舉命中落在這些資料夾時視為測試資料或 git 內部檔，不算（2026-12-04 回放：testdata 的 *-auth.json、.git/refs 的分支名）；
# 直接點名的檔案照擋。
EXEMPT_DIR_PARTS = frozenset({'.git', 'testdata', 'fixtures', '__fixtures__', 'test', 'tests', '__tests__', 'spec',
                              'mocks', '__mocks__', 'examples', 'example', 'samples'})
CONTROL_BIDI = r'[\x00-\x1f\x7f‪-‮⁦-⁩]'

PROTECTED_NAME_RE = re.compile(
  r'^(?:[^/]*providers\.json|(?:[^/]*[._-])?auth\.json|oauth\.json|logins\.json'
  r'|(?:[^/]*[._-])?credentials(?:\.(?:json|ya?ml|toml|ini|conf|cfg|xml|env|txt))?|\.git-credentials'
  r'|client_secret[^/]*\.json|(?:[^/]*[._-])?secrets?\.(?:json|ya?ml|toml|env)'
  r'|\.netrc|\.npmrc|\.pypirc|\.envrc|[^/]*\.pem|id_(?:rsa|ecdsa|ed25519|dsa))$'
)
# 已知憑證位置（相對 HOME）：搜尋根涵蓋這些檔時直接定點檢查，不靠目錄列舉。
KNOWN_RELATIVE = (
  '.magpie-machine/home/.config/magpie/providers.json', '.magpie-machine/home/.config/magpie/logins.json',
  '.magpie-machine/home/.config/magpie/plugin-auth.json', '.config/magpie/providers.json',
  '.config/magpie/logins.json', '.config/magpie/plugin-auth.json', '.codex/auth.json', '.aws/credentials',
  '.netrc', '.claude/.credentials.json', '.claude-alt/.credentials.json', '.config/gh/hosts.yml',
  '.cli-proxy-api/keys.env',
)
SEARCH_HEADS = frozenset({'grep', 'egrep', 'fgrep', 'ggrep', 'rg', 'ag', 'ack'})
SHELL_HEADS = frozenset({'bash', 'sh', 'zsh'})
SHELL_KEYWORDS = frozenset({'then', 'do', 'else', 'elif', 'if', 'while', 'until', '!', '{', '}', 'time', 'exec', 'sudo'})
BLOCK_CLOSERS = {'if': 'fi', 'while': 'done', 'until': 'done', 'for': 'done', 'select': 'done', 'case': 'esac', '{': '}'}
SEARCH_HINT_RE = re.compile(r'(?:^|[\s/;&|(`\'"{])(?:(?:e|f|g)?grep|rg|ag|ack)\b')
CONTEXT_HINT_RE = re.compile(
  r'(?:^|[\s\'"])-[A-Za-z.]*[ABC](?:\s*\d|\s*$|[\s\'"])|--(?:after-|before-)?context|--passthru|(?:^|[\s\'"])-\d+(?:[\s\'"]|$)'
)
ATTACHED_CONTEXT_RE = re.compile(
  r'(?:\b(?:e|f|g)?grep|\brg|\bag|\back)\b[^|;&\n]*?(?:\s-[A-Za-z.]*[ABC](?:\s*\d|\s)|--(?:after-|before-)?context|--passthru|\s-\d+(?=\s|$))'
)
NAME_HINT_RE = re.compile(
  r'providers\.json|auth\.json|logins\.json|credentials|client_secret|secrets?\.(?:json|ya?ml|toml|env)'
  r'|\.netrc|\.npmrc|\.pypirc|\.envrc|\.pem\b|id_(?:rsa|ecdsa|ed25519|dsa)|\.env\b|\.magpie|/\.config/magpie|hosts\.yml',
  re.IGNORECASE,
)
GLOB_CHARS_RE = re.compile(r'[*?\[{]')
# 會吃下一個 token 當值的旗標（值不是搜尋路徑）。
VALUE_FLAGS = frozenset({
  '-e', '-f', '-m', '-A', '-B', '-C', '-d', '-D', '-g', '-t', '-T', '-M', '-j', '-r', '-E',
  '--regexp', '--file', '--max-count', '--after-context', '--before-context', '--context',
  '--include', '--exclude', '--exclude-dir', '--label', '--glob', '--iglob', '--type', '--type-not',
  '--type-add', '--max-columns', '--threads', '--replace', '--sort', '--sortr', '--max-depth',
  '--encoding', '--engine', '--ignore-file', '--pre', '--pre-glob', '--directories', '--devices',
})
GREP_VALUE_FLAGS = VALUE_FLAGS - {'-r', '-E', '-t', '-T', '-g', '-M', '-j'}
RG_VALUE_FLAGS = VALUE_FLAGS - {'-D'}
GREP_QUIET_SHORT = frozenset('clLq')
RG_QUIET_SHORT = frozenset('clq')
QUIET_LONG = frozenset({
  '--count', '--count-matches', '--files-with-matches', '--files-without-match', '--files', '--quiet', '--silent',
})
READERS_ALL = frozenset({'cat', 'head', 'tail', 'tac', 'less', 'more', 'bat', 'nl', 'sort', 'uniq', 'cut', 'strings'})
READERS_AFTER_PROGRAM = frozenset({'sed', 'awk', 'gawk', 'jq', 'yq'})


def recovery_sentinel() -> str:
  override = os.environ.get('CREDENTIAL_CONTEXT_GREP_GATE_SENTINEL')
  return os.path.expanduser(override if override else '~/' + DEFAULT_SENTINEL)


def home_dir() -> str:
  return os.path.expanduser('~')


def known_files() -> set:
  home = home_dir()
  paths = {os.path.join(home, rel) for rel in KNOWN_RELATIVE}
  config_dir = os.environ.get('CLAUDE_CONFIG_DIR')
  if config_dir:
    paths.add(os.path.join(os.path.expanduser(config_dir), '.credentials.json'))
  out = set()
  for path in paths:
    if os.path.isfile(path):
      out.add(path)
      out.add(os.path.realpath(path))
  return out


def is_protected_name(path: str) -> bool:
  base = BACKUP_SUFFIX_RE.sub('', os.path.basename(path.rstrip('/')).lower())
  if not base:
    return False
  if base == '.env' or base.startswith('.env.') or base.endswith('.env'):
    return not base.endswith(SAFE_ENV_SUFFIXES)
  return bool(PROTECTED_NAME_RE.match(base))


def is_protected_path(path: str, known: set) -> bool:
  return is_protected_name(path) or path in known or os.path.realpath(path) in known


def expand_braces(pattern: str, limit: int = 64) -> list:
  out, todo = [], [pattern]
  while todo and len(out) + len(todo) <= limit:
    item = todo.pop()
    match = re.search(r'\{([^{}]*,[^{}]*)\}', item)
    if not match:
      out.append(item)
      continue
    for part in match.group(1).split(','):
      todo.append(item[:match.start()] + part + item[match.end():])
  return out + todo


VAR_RE = re.compile(r'\$\{([A-Za-z_][A-Za-z0-9_]*)\}|\$([A-Za-z_][A-Za-z0-9_]*)')


def substitute(raw: str, variables: dict) -> list:
  """把 $NAME／${NAME} 換成同一指令裡賦過的值（for 迴圈可有多個值）；解析不了的保留原樣。"""
  results = [raw]
  for _ in range(6):
    changed, nxt = False, []
    for text in results:
      match = None
      for candidate in VAR_RE.finditer(text):
        name = candidate.group(1) or candidate.group(2)
        if name == 'HOME' or name in variables:
          match = candidate
          break
      if not match:
        nxt.append(text)
        continue
      name = match.group(1) or match.group(2)
      values = [home_dir()] if name == 'HOME' else variables[name]
      changed = True
      for value in values[:20]:
        nxt.append(text[:match.start()] + value + text[match.end():])
    results = nxt[:GLOB_EXPAND_CAP]
    if not changed:
      break
  return results


def has_unresolved_var(text: str) -> bool:
  return '$' in text


def resolve(path: str, cwd: str) -> str:
  home = home_dir()
  path = path.replace('${HOME}', home).replace('$HOME', home)
  path = os.path.expanduser(path)
  if not os.path.isabs(path):
    path = os.path.join(cwd or os.getcwd(), path)
  return os.path.normpath(path)


def as_int(value) -> int:
  if isinstance(value, bool):
    return 0
  if isinstance(value, (int, float)):
    return int(value) if value == value and value > 0 else 0
  if isinstance(value, str):
    try:
      return max(0, int(float(value.strip())))
    except ValueError:
      return 0
  return 0


def rg_files(root, flags: list, max_depth=None, cwd=None):
  """回傳 rg --files 列出的路徑；rg 不存在回 None。逾時只看已列出的部分。
  root 照使用者寫法傳（None＝不給路徑、相對路徑保持相對），因為 rg 的路徑型 glob 相對於這個寫法比對。"""
  argv = ['rg', '--files', *flags]
  if max_depth is not None:
    argv += ['--max-depth', str(max_depth)]
  if root is not None:
    argv += ['--', root]
  env = {k: v for k, v in os.environ.items() if k != 'RIPGREP_CONFIG_PATH'}
  try:
    result = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            env=env, timeout=RG_LIST_TIMEOUT, check=False, cwd=cwd or None)
    output = result.stdout
  except FileNotFoundError:
    return None
  except subprocess.TimeoutExpired as exc:
    output = exc.stdout or b''
  except OSError:
    return None
  return output.decode('utf-8', 'replace').splitlines()


def fallback_walk(root: str) -> str:
  seen, frontier = 0, [(root, 0)]
  while frontier:
    current, depth = frontier.pop(0)
    try:
      iterator = os.scandir(current)
    except OSError:
      continue
    with iterator:
      for entry in iterator:
        seen += 1
        if seen > FALLBACK_MAX_ENTRIES:
          return ''
        try:
          if entry.is_dir(follow_symlinks=False):
            if depth + 1 < FALLBACK_MAX_DEPTH and entry.name not in FALLBACK_SKIP_DIRS:
              frontier.append((entry.path, depth + 1))
            continue
        except OSError:
          continue
        if is_protected_name(entry.name) and not in_exempt_dir(os.path.relpath(entry.path, root)):
          return entry.path
  return ''


def in_exempt_dir(path: str) -> bool:
  return any(part in EXEMPT_DIR_PARTS for part in path.split('/')[:-1])


def dir_hit(root: str, flags: list, max_depth, known: set, rg_root='<abs>', rg_cwd=None) -> str:
  """這次目錄搜尋會讀到的第一個憑證檔；找不到回空字串。root 是絕對路徑；rg_root／rg_cwd 照使用者寫法給 rg --files。"""
  real_root = os.path.realpath(root)
  for target in sorted(known):
    if not target.startswith(real_root.rstrip('/') + os.sep):
      continue
    depth = len(os.path.relpath(target, real_root).split(os.sep))
    if max_depth is not None and depth > max_depth:
      continue
    listed = rg_files(os.path.dirname(target), flags, 1)
    if listed is None or target in {os.path.realpath(p) for p in listed}:
      return target
  listed = rg_files(root if rg_root == '<abs>' else rg_root, flags, max_depth, rg_cwd)
  if listed is None:
    return fallback_walk(root)
  for line in listed:
    full = os.path.normpath(os.path.join(rg_cwd or root, line))
    if full in known or line in known:
      return line
    if is_protected_name(line) and not in_exempt_dir(os.path.relpath(full, root)):
      return line
  return ''


def check_grep_tool(tool_input: dict, cwd: str, known: set) -> str:
  if str(tool_input.get('output_mode') or 'files_with_matches') != 'content':
    return ''
  if max(as_int(tool_input.get(key)) for key in ('-A', '-B', '-C', 'context')) <= 0:
    return ''
  target = resolve(str(tool_input.get('path') or '.'), cwd)
  if os.path.isfile(target):
    return target if is_protected_path(target, known) else ''
  if not os.path.isdir(target):
    return ''
  flags = ['--hidden']
  glob = str(tool_input.get('glob') or '').strip()
  for pattern in (re.split(r'[\s,]+(?![^{]*\})', glob) if glob else []):
    if pattern:
      flags += ['-g', pattern]
  if tool_input.get('type'):
    flags += ['-t', str(tool_input['type'])]
  return dir_hit(target, flags, None, known)


# ---- Bash 前處理 ----

def preprocess(command: str):
  """回傳 (清理後的指令, [交給 shell 執行的 heredoc 主體])：剝掉引號外的註解與 heredoc 主體。"""
  text = command.replace('\\\n', ' ')
  out, bodies = [], []
  quote = None
  lines = text.split('\n')
  index = 0
  while index < len(lines):
    line = lines[index]
    index += 1
    kept, pending, i = [], [], 0
    while i < len(line):
      ch = line[i]
      if quote:
        kept.append(ch)
        if ch == '\\' and quote == '"' and i + 1 < len(line):
          kept.append(line[i + 1])
          i += 2
          continue
        if ch == quote:
          quote = None
        i += 1
        continue
      if ch in '\'"':
        quote = ch
        kept.append(ch)
        i += 1
        continue
      if ch == '\\' and i + 1 < len(line):
        kept.append(line[i:i + 2])
        i += 2
        continue
      if ch == '#' and (i == 0 or line[i - 1] in ' \t;&|('):
        break
      if line.startswith('<<', i) and not line.startswith('<<<', i) and (i == 0 or line[i - 1] != '<'):
        match = re.match(r'<<(-?)\s*([\'"]?)([A-Za-z_][A-Za-z0-9_]*)\2', line[i:])
        if match:
          prefix = re.split(r'[;&|(]', ''.join(kept))[-1].split()
          words = [w for w in prefix if not re.match(r'^[A-Za-z_][A-Za-z0-9_]*=', w)]
          runs_shell = bool(words) and os.path.basename(words[0]) in SHELL_HEADS and '-c' not in words
          pending.append((match.group(3), match.group(1) == '-', runs_shell))
          kept.append(line[i:i + match.end()])
          i += match.end()
          continue
      kept.append(ch)
      i += 1
    out.append(''.join(kept))
    for delimiter, strip_tabs, runs_shell in pending:
      body = []
      while index < len(lines):
        candidate = lines[index]
        index += 1
        if (candidate.lstrip('\t') if strip_tabs else candidate).rstrip() == delimiter:
          break
        body.append(candidate)
      if runs_shell:
        bodies.append('\n'.join(body))
  return '\n'.join(out), bodies


def substitutions(text: str) -> list:
  return re.findall(r'\$\(([^()]*)\)', text) + re.findall(r'`([^`]*)`', text)


def normalize_redirects(text: str) -> str:
  # fd 數字緊貼 > 時是重導向（2>/dev/null），不是搜尋參數；`2 >f` 有空白時的 2 照舊當參數。
  text = re.sub(r'(?<![^\s;&|(])\d+(?=>)', '', text)
  return re.sub(r'>&\s*\d+', ' ', text)


def split_segments(command: str) -> list:
  """回傳 [(tokens, 前一個運算子)]；換行也是分隔，`<` 重導向保留為獨立 token。"""
  lexer = shlex.shlex(command, posix=True, punctuation_chars=';&|()<>\n')
  lexer.whitespace = ' \t\r'
  lexer.whitespace_split = True
  lexer.commenters = ''
  segments, current, op = [], [], None
  for token in lexer:
    if token and set(token) <= set(';&|()\n'):
      if current:
        segments.append((current, op))
      current, op = [], token
    else:
      current.append(token)
  if current:
    segments.append((current, op))
  return segments


def is_pipe(op) -> bool:
  return bool(op) and op.replace('\n', '') in ('|', '|&')


def ends_pipeline(op) -> bool:
  return bool(op) and not is_pipe(op) and op.replace('\n', '') not in ('(', ')', ';;')


def piped_block_sources(segments: list) -> dict:
  """{區塊內的段落 index: 把資料送進區塊的那段 index}：只收「緊接在 | 之後開始、且收尾沒有 < 重導向」的 if／while／for／case／{ 區塊。

  `;` 會清掉 in_pipe，所以 `cmd | if …; then rg -C2 x; fi` 裡的 rg 原本被當成搜目前資料夾（retro 重播時的誤擋）。
  區塊收尾帶 `< file` 時 stdin 換成那個檔，不算管線，照舊檢查；找不到收尾的區塊也不算。
  巢狀區塊沿用外層的來源；兩趟線性掃描，長指令不會平方成長。
  """
  closers, stack = {}, []
  for index, (tokens, _op) in enumerate(segments):
    word = tokens[0] if tokens else ''
    if stack and word == stack[-1][0]:
      closers[stack.pop()[1]] = (index, any(t.startswith('<') for t in tokens))
    elif word in BLOCK_CLOSERS:
      stack.append((BLOCK_CLOSERS[word], index))
  sources, active = {}, []
  for index, (_tokens, op) in enumerate(segments):
    while active and active[-1][0] == index:
      active.pop()
    if active and active[-1][1] is not None:
      sources[index] = active[-1][1]
    if index in closers:
      end, redirected = closers[index]
      up = index if index > 0 and is_pipe(op) else (active[-1][1] if active else None)
      active.append((end, None if redirected else up))
  return sources


def strip_prefix(tokens: list) -> list:
  i = 0
  while i < len(tokens):
    tok = tokens[i]
    if re.match(r'^[A-Za-z_][A-Za-z0-9_]*=', tok) or tok in SHELL_KEYWORDS:
      i += 1
    elif tok in ('command', 'env'):
      i += 1
      while i < len(tokens) and tokens[i].startswith('-'):
        i += 1
    elif tok == 'nice':
      i += 1
      if i < len(tokens) and tokens[i] == '-n':
        i += 2
      elif i < len(tokens) and re.match(r'^-\d+$', tokens[i]):
        i += 1
    elif tok == 'timeout':
      i += 1
      while i < len(tokens) and tokens[i].startswith('-'):
        i += 2 if tokens[i] in ('-k', '-s') else 1
      i += 1  # duration
    else:
      break
  return tokens[i:]


def parse_search(tokens: list, cwd: str):
  """把一段指令解析成搜尋描述；不是搜尋指令回 None。"""
  tokens = strip_prefix(tokens)
  if not tokens:
    return None
  head = os.path.basename(tokens[0])
  rest = tokens[1:]
  if head == 'git':
    i = 0
    while i < len(rest) and rest[i].startswith('-'):
      if rest[i] == '-C' and i + 1 < len(rest):
        cwd = resolve(rest[i + 1], cwd)
        i += 2
      elif rest[i] in ('-c', '--git-dir', '--work-tree', '--namespace'):
        i += 2
      else:
        i += 1
    if rest[i:i + 1] != ['grep']:
      return None
    tool, rest = 'git-grep', rest[i + 1:]
  elif head in SEARCH_HEADS:
    tool = {'rg': 'rg', 'ag': 'agack', 'ack': 'agack'}.get(head, 'grep')
  else:
    return None
  value_flags = RG_VALUE_FLAGS if tool == 'rg' else GREP_VALUE_FLAGS
  quiet_short = RG_QUIET_SHORT if tool == 'rg' else GREP_QUIET_SHORT
  info = {'tool': tool, 'cwd': cwd, 'context': 0, 'paths': [], 'stdin_file': '', 'quiet': False, 'invert': False,
          'recursive': tool in ('rg', 'agack', 'git-grep'), 'flags': [], 'max_depth': None, 'untracked': False}
  flags = info['flags']
  positional, explicit_pattern = [], False
  i = 0
  while i < len(rest):
    tok = rest[i]
    nxt = rest[i + 1] if i + 1 < len(rest) else ''
    if tok == '<':
      info['stdin_file'] = nxt
      i += 2
      continue
    if tok.startswith('>') or tok.startswith('&>'):
      i += 1 if tok.rstrip('>&') else 2
      continue
    if tok == '--':
      positional.extend(rest[i + 1:])
      break
    if tok.startswith('--'):
      name, _, inline = tok.partition('=')
      takes = name in value_flags
      value = inline if '=' in tok else (nxt if takes else '')
      if name in ('--context', '--after-context', '--before-context'):
        info['context'] = max(info['context'], as_int(value) or (2 if tool == 'agack' else 0))
      elif name == '--passthru':
        info['context'] = max(info['context'], 1)
      elif name in ('--glob', '--iglob'):
        flags += [name, value]
      elif name == '--include':
        flags += ['-g', value]
      elif name == '--exclude':
        flags += ['-g', '!' + value]
      elif name == '--exclude-dir':
        flags += ['-g', '!' + value.rstrip('/')]
      elif name in ('--type', '--type-not'):
        flags += [name, value]
      elif name == '--max-depth':
        info['max_depth'] = as_int(value) if str(value).strip().isdigit() else None
      elif name in ('--regexp', '--file'):
        explicit_pattern = True
      elif name in ('--recursive', '--dereference-recursive'):
        info['recursive'] = True
      elif name == '--directories':
        info['recursive'] = value == 'recurse' or (info['recursive'] and value != 'skip')
      elif name in ('--no-ignore', '--no-ignore-vcs', '--no-ignore-dot', '--no-ignore-parent', '--hidden', '--follow',
                    '--unrestricted'):
        flags.append('--no-ignore' if name == '--unrestricted' else name)
      elif name in ('--untracked', '--no-index'):
        info['untracked'] = True
      elif name in QUIET_LONG:
        info['quiet'] = True
      elif name == '--invert-match':
        info['invert'] = True
      i += 1 if ('=' in tok or not takes) else 2
      continue
    if re.match(r'^-\d+$', tok):
      info['context'] = max(info['context'], int(tok[1:]))
      i += 1
      continue
    if tok.startswith('-') and len(tok) > 1:
      letters = tok[1:]
      j, consumed_next = 0, False
      while j < len(letters):
        ch = letters[j]
        flag = '-' + ch
        if ch in 'rR' and tool not in ('rg',):
          info['recursive'] = True
        if ch in quiet_short:
          info['quiet'] = True
        if ch == 'v':
          info['invert'] = True
        if tool == 'rg' and ch == 'u':
          flags.append('--no-ignore' if '--no-ignore' not in flags else '--hidden')
        if tool == 'rg' and ch == '.':
          flags.append('--hidden')
        if tool == 'rg' and ch == 'L':
          flags.append('--follow')
        if flag in value_flags:
          value = letters[j + 1:] or nxt
          consumed_next = not letters[j + 1:]
          if ch in 'ABC':
            if tool == 'agack' and not str(value).isdigit():
              value, consumed_next = '2', False
            info['context'] = max(info['context'], as_int(value))
          elif ch == 'g' and tool == 'rg':
            flags += ['-g', value]
          elif ch in 'tT' and tool == 'rg':
            flags += ['-' + ch, value]
          elif ch == 'd' and tool == 'rg':
            info['max_depth'] = int(value) if str(value).isdigit() else None
          elif ch == 'd' and tool != 'rg':
            info['recursive'] = value == 'recurse' or (info['recursive'] and value != 'skip')
          elif ch in 'ef':
            explicit_pattern = True
          break
        j += 1
      i += 2 if consumed_next else 1
      continue
    positional.append(tok)
    i += 1
  info['paths'] = positional if explicit_pattern else positional[1:]
  if tool in ('grep', 'agack'):
    flags[:0] = ['--no-ignore', '--hidden']
  if tool == 'git-grep':
    flags[:0] = ['--hidden'] + (['--no-ignore'] if '--no-index' in rest else [])
  return info


def expand_path(raw: str, cwd: str, variables: dict):
  """回傳 (候選絕對路徑, 是否有解析不了的變數, 原寫法是否相對路徑)；先代換變數，再展開大括號與萬用字元。"""
  candidates, unresolved, relative = [], False, True
  for text in substitute(raw, variables):
    if has_unresolved_var(text):
      unresolved = True
      continue
    relative = relative and not os.path.isabs(os.path.expanduser(text))
    for pattern in (expand_braces(text) if '{' in text else [text]):
      if GLOB_CHARS_RE.search(pattern.replace('{', '').replace('}', '')):
        candidates.extend(sorted(globmod.glob(resolve(pattern, cwd)))[:GLOB_EXPAND_CAP])
      else:
        candidates.append(resolve(pattern, cwd))
  return candidates[:GLOB_EXPAND_CAP], unresolved, relative


def path_hit(raw: str, info: dict, known: set, segment_text: str, variables: dict) -> str:
  cwd = info['cwd']
  candidates, unresolved, relative = expand_path(raw, cwd, variables)
  for target in candidates:
    if os.path.isdir(target):
      if info['recursive']:
        rg_root = os.path.relpath(target, cwd) if relative else target
        hit = dir_hit(target, info['flags'], info['max_depth'], known, rg_root=rg_root, rg_cwd=cwd)
        if hit:
          return hit
    elif is_protected_path(target, known):
      return target
  if unresolved and NAME_HINT_RE.search(segment_text):
    return raw
  return ''


def git_tracked_hit(cwd: str, pathspecs: list, known: set) -> str:
  try:
    result = subprocess.run(['git', '-C', cwd, 'ls-files', '-z', '--', *pathspecs], stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=3, check=False)
  except (OSError, subprocess.SubprocessError):
    return ''
  if result.returncode != 0:
    return ''
  for name in result.stdout.decode('utf-8', 'replace').split('\0'):
    if name and is_protected_path(os.path.join(cwd, name), known):
      return os.path.join(cwd, name)
  return ''


def upstream_hit(segments: list, index: int, cwd: str, known: set, variables: dict) -> str:
  """沿 | 往前找把憑證檔內容送進來的指令：讀檔指令的檔案參數、搜尋指令的路徑、或任何實際存在的憑證檔參數。"""
  k = index
  while k > 0 and is_pipe(segments[k][1]):
    k -= 1
    tokens = strip_prefix(segments[k][0])
    if not tokens:
      continue
    segment_text = ' '.join(tokens)
    if '<' in tokens:
      pos = tokens.index('<')
      if pos + 1 < len(tokens):
        for target in expand_path(tokens[pos + 1], cwd, variables)[0]:
          if is_protected_path(target, known):
            return target
    info = parse_search(tokens, cwd)
    if info:
      # 一般搜尋只送命中行下來，下游的前後文挑不到檔案裡相鄰的金鑰行；反向比對、自帶前後文或 passthru 才等於送整份內容。
      if info['invert'] or info['context'] > 0:
        for raw in info['paths']:
          hit = path_hit(raw, info, known, segment_text, variables)
          if hit:
            return hit
      continue
    head = os.path.basename(tokens[0])
    args = [t for t in tokens[1:] if not t.startswith('-')]
    if head in READERS_AFTER_PROGRAM:
      args = args[1:]
    reader = head in READERS_ALL or head in READERS_AFTER_PROGRAM
    for arg in args:
      targets, unresolved, _ = expand_path(arg, cwd, variables)
      for target in targets:
        if (reader or os.path.isfile(target)) and is_protected_path(target, known):
          return target
      if reader and unresolved and NAME_HINT_RE.search(segment_text):
        return arg
  return ''


def wrapped_search_hit(tokens: list, pipeline_tokens: list, cwd: str, known: set, variables: dict) -> str:
  """xargs／find -exec 包住帶前後文的搜尋：整條管線指到憑證檔或含憑證檔的目錄就擋。"""
  for pos, tok in enumerate(tokens):
    if os.path.basename(tok) == 'xargs' or tok in ('-exec', '-execdir'):
      k = pos + 1
      while os.path.basename(tok) == 'xargs' and k < len(tokens) and tokens[k].startswith('-'):
        k += 2 if tokens[k] in ('-I', '-n', '-P', '-L', '-d', '-s', '-E', '-a') else 1
      inner = parse_search(tokens[k:], cwd)
      if inner and inner['context'] > 0 and not inner['quiet']:
        for raw in pipeline_tokens:
          if raw.startswith('-') or raw in ('{}', '+', ';'):
            continue
          for target in expand_path(raw, cwd, variables)[0]:
            if os.path.isfile(target) and is_protected_path(target, known):
              return target
            if os.path.isdir(target):
              hit = dir_hit(target, ['--no-ignore', '--hidden'], None, known)
              if hit:
                return hit
        if NAME_HINT_RE.search(' '.join(pipeline_tokens)):
          return 'wrapped-search'
  return ''


def check_bash(command: str, cwd: str, known: set, depth: int = 0) -> str:
  if depth > 3 or not SEARCH_HINT_RE.search(command) or not CONTEXT_HINT_RE.search(command):
    return ''
  text, shell_bodies = preprocess(command)
  for body in shell_bodies:
    hit = check_bash(body, cwd, known, depth + 1)
    if hit:
      return hit
  for inner in substitutions(text):
    hit = check_bash(inner, cwd, known, depth + 1)
    if hit:
      return hit
  text = normalize_redirects(text)
  try:
    segments = split_segments(text)
  except ValueError:
    return unparsed_hit(text, cwd, known)
  piped = piped_block_sources(segments)
  current, in_pipe, pipeline_tokens, variables = cwd, False, [], {}
  cwd_at = {}
  for index, (tokens, op) in enumerate(segments):
    cwd_at[index] = current
    if ends_pipeline(op) or not op:
      in_pipe, pipeline_tokens = False, []
    in_pipe = in_pipe or is_pipe(op)
    pipeline_tokens = pipeline_tokens + list(tokens)
    if tokens and all(re.match(r'^[A-Za-z_][A-Za-z0-9_]*=', t) for t in tokens):
      for tok in tokens:
        name, _, value = tok.partition('=')
        variables[name] = substitute(value, variables)
      continue
    body = strip_prefix(tokens)
    if not body:
      continue
    head = os.path.basename(body[0])
    if head == 'for' and len(body) >= 3 and body[2] == 'in':
      values = []
      for word in body[3:]:
        values.extend(substitute(word, variables))
      variables[body[1]] = values[:GLOB_EXPAND_CAP]
      continue
    if head == 'cd':
      args = [a for a in body[1:] if a not in ('--', '-P', '-L')]
      if len(args) == 1 and args[0] != '-':
        targets, unresolved, _ = expand_path(args[0], current, variables)
        if len(targets) == 1 and not unresolved and os.path.isdir(targets[0]):
          current = targets[0]
      continue
    if head in SHELL_HEADS:
      for pos, tok in enumerate(body[1:-1], 1):
        if tok == '-c' or (tok.startswith('-') and not tok.startswith('--') and 'c' in tok[1:]):
          hit = check_bash(body[pos + 1], current, known, depth + 1)
          if hit:
            return hit
          break
      continue
    segment_text = ' '.join(body)
    hit = wrapped_search_hit(body, pipeline_tokens, current, known, variables)
    if hit:
      return hit
    info = parse_search(tokens, current)
    if not info or info['context'] <= 0 or info['quiet']:
      continue
    if info['stdin_file']:
      for target in expand_path(info['stdin_file'], info['cwd'], variables)[0]:
        if is_protected_path(target, known):
          return info['stdin_file']
      continue
    if info['tool'] == 'git-grep' and not info['untracked']:
      hit = git_tracked_hit(info['cwd'], info['paths'], known)
      if hit:
        return hit
      continue
    if not info['paths']:
      if index > 0 and is_pipe(op):
        hit = upstream_hit(segments, index, current, known, variables)
        if hit:
          return hit
        continue
      if in_pipe:
        continue  # 管線裡（例如 case 分支）的搜尋讀的是 stdin
      if info['tool'] == 'rg' and index in piped:
        # rg 沒給路徑、stdin 是管線時讀管線不搜資料夾。原則是「只少擋不多擋」：
        # 只在 v2 本來就擋（目前資料夾搜得到憑證檔）且管線上游真的送進憑證檔時才擋；grep -r 等不在這裡放寬。
        if info['recursive'] and dir_hit(info['cwd'], info['flags'], info['max_depth'], known, rg_root=None, rg_cwd=info['cwd']):
          hit = upstream_hit(segments, piped[index], cwd_at[piped[index]], known, variables)
          if hit:
            return hit
        continue
      if info['recursive']:
        hit = dir_hit(info['cwd'], info['flags'], info['max_depth'], known, rg_root=None, rg_cwd=info['cwd'])
        if hit:
          return hit
      continue
    for raw in info['paths']:
      hit = path_hit(raw, info, known, segment_text, variables)
      if hit:
        return hit
  return ''


def unparsed_hit(text: str, cwd: str, known: set) -> str:
  if not ATTACHED_CONTEXT_RE.search(text):
    return ''
  if NAME_HINT_RE.search(text):
    return 'unparsed-command'
  for tok in re.findall(r'[^\s\'";&|()<>]+', text)[:40]:
    if '/' not in tok and not tok.startswith('.'):
      continue
    target = resolve(tok, cwd)
    if os.path.isfile(target) and is_protected_path(target, known):
      return target
    if os.path.isdir(target):
      hit = dir_hit(target, ['--no-ignore', '--hidden'], None, known)
      if hit:
        return hit
  return ''


def append_audit(session_id: str, tool_name: str, target: str) -> None:
  import stat
  import time

  audit_path = os.path.expanduser(os.environ.get(
    'CREDENTIAL_CONTEXT_GREP_GATE_AUDIT', '~/.claude/logs/credential-context-grep-audit.jsonl'))
  row = {
    'ts': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
    'session': re.sub(CONTROL_BIDI, '', str(session_id or ''))[:128],
    'tool': re.sub(CONTROL_BIDI, '', str(tool_name or ''))[:32],
    'outcome': 'deny',
    'target': os.path.basename(re.sub(CONTROL_BIDI, '', str(target or '')))[:128],
  }
  try:
    parent = os.path.dirname(audit_path)
    os.makedirs(parent, mode=0o700, exist_ok=True)
    info = os.lstat(parent)
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
      return
    fd = os.open(audit_path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    with os.fdopen(fd, 'a', encoding='utf-8') as handle:
      info = os.fstat(handle.fileno())
      if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1 or info.st_size > LOG_LIMIT:
        return
      handle.write(json.dumps(row, ensure_ascii=False) + '\n')
  except OSError:
    return


def deny(reason: str, session_id: str = '', tool_name: str = '', target: str = '') -> None:
  if tool_name or target:
    append_audit(session_id, tool_name, target)
  print(json.dumps({'hookSpecificOutput': {
    'hookEventName': 'PreToolUse',
    'permissionDecision': 'deny',
    'permissionDecisionReason': re.sub(CONTROL_BIDI, '', reason),
  }}, ensure_ascii=False))


GUIDANCE = (
  '❌ [credential-context-grep-gate] 憑證設定檔不能用帶前後文的搜尋：前後文會把相鄰的金鑰行一起帶進 context。'
  '替代路徑：(1) 先拿掉前後文、改 output_mode=files_with_matches 或 -l 定位檔案；'
  "(2) 只印欄位名或必要欄位：jq 'keys' <檔> 、jq '.<區塊>[] | {name, base_url}' <檔>（select 之後一定要接欄位挑選，"
  '不要印整個物件）；定位後也不要改用 Read 或 sed -n 讀相鄰行；'
  '(3) 搜尋範圍排除憑證檔（glob 只收需要的檔名）；目錄搜尋改用 rg（預設略過 .gitignore 的檔）或加 --exclude 排除命中檔。'
  '若為文件／測試內容誤攔，改走 Write／Edit 落檔再執行，或由使用者建立 ~/.claude/hooks/credential-context-grep-gate.off 暫停。'
)


def main() -> int:
  try:
    if os.environ.get('CREDENTIAL_CONTEXT_GREP_GATE_OFF') == '1' or os.path.exists(recovery_sentinel()):
      return 0
    raw = sys.stdin.read()
    payload = json.loads(raw) if raw and raw.strip() else None
    if not isinstance(payload, dict):
      deny('❌ [credential-context-grep-gate] payload 不是 JSON object，安全型 gate 預設拒絕（fail closed）。')
      return 0
    tool_name = str(payload.get('tool_name') or '')
    if tool_name not in ('Grep', 'Bash'):
      return 0
    tool_input = payload.get('tool_input')
    session_id = str(payload.get('session_id') or '')
    cwd = str(payload.get('cwd') or os.getcwd())
    if not isinstance(tool_input, dict):
      deny('❌ [credential-context-grep-gate] tool_input 缺失或格式錯誤，安全型 gate 預設拒絕（fail closed）。', session_id, tool_name, 'invalid_tool_input')
      return 0
    if tool_name == 'Grep':
      hit = check_grep_tool(tool_input, cwd, known_files())
    else:
      command = str(tool_input.get('command') or '')
      hit = check_bash(command, cwd, known_files()) if SEARCH_HINT_RE.search(command) and CONTEXT_HINT_RE.search(command) else ''
    if hit:
      deny(f'{GUIDANCE} 命中：{os.path.basename(hit)}', session_id, tool_name, hit)
    return 0
  except Exception as exc:
    deny(f'❌ [credential-context-grep-gate] 內部判定例外（{type(exc).__name__}），安全型 gate 預設拒絕（fail closed）。')
    return 0


if __name__ == '__main__':
  sys.exit(main())
