#!/usr/bin/env python3
"""環境變數秘密檔（.env / .dev.env 等）讀取攔截 gate。

0. Threat model：
- 防誠實但健忘的 agent 在查看設定檔時直接呼叫 Read 讀取 .env / .dev.env / .env.local，
  或在 Bash 以 cat / head / 黑名單 sed / 無錨定 grep 印出整檔秘密（避免查看設定時將資料庫密碼或 API 金鑰明文印進對話）。
- 字串比對型 gate：不承諾完整語意，只認常見入口，認不出來就 fail closed。
- 不承諾區分「執行該指令」與「談論該指令的文字」：heredoc 內文、測試 payload、文件段落若含直接讀取
  .env 的指令字樣也會命中；遇到這種誤擋，內容改走 Write／Edit 落檔再執行。
- 不防同一 OS 使用者或刻意構造混淆路徑主動規避。

1. Surface 四分表與 Locked 面自身路徑：
| 類別 | 範圍 |
|---|---|
| Locked | ~/.claude/hooks/dotenv-read-gate.py、~/.claude/hooks/dotenv-read-gate.test.py、~/.claude/settings.json |
| Editable | 一般程式碼、設定範本檔（.env.example/.sample/.template/.dist/.schema/.defaults）、白名單 key 查詢指令 |
| Append-only | ~/.claude/logs/dotenv-read-audit.jsonl（僅記 deny 事件的時間、session、工具與路徑，不記秘密內容） |
| Human-controlled | ~/.claude/hooks/dotenv-read-gate.off（recovery sentinel）、.env 秘密檔本身 |

Locked 面三條自身路徑：
- bootstrap：尚未註冊 settings.json 前以 Write 建立本檔與測試檔，測試全綠後 Edit settings.json 掛載並 git commit。
- update：本 gate 僅攔受保護 .env* 路徑的 Read 與 Bash 讀取；對本檔、測試檔、settings.json 的 Read/Edit/Write
  與執行 `python3 ~/.claude/hooks/dotenv-read-gate.test.py` 均直接放行，留 git commit 稽核痕跡。
- recovery：建立 ~/.claude/hooks/dotenv-read-gate.off sentinel 檔（或設環境變數 DOTENV_READ_GATE_OFF=1）立即放行。

4. 繞行場景表：
1. 直接 Read .env / .dev.env / .env.local → Read 分支由 is_protected_dotenv_path 攔截。
2. 改用 Bash `cat .dev.env` 或黑名單 `sed -E 's/SECRET=.*/***/' .dev.env`（黑名單遮罩易漏）→ Bash 分支因不符合
   「只印 key 名」或「非敏感白名單 key 錨定 grep」而 fail-closed deny。
3. 在合法管線後串接 `; cat .env` 或夾帶 `-A 5` / `-v` 展開相鄰秘密行 → Bash 分支拆解所有子句並禁止上下文與反轉旗標。
4. 餵入損毀 JSON 或觸發執行期例外試圖讓 hook crash 放行 → 最外層 try/except 一律輸出 permissionDecision: "deny"（fail closed）。

Fixture：python3 ~/.claude/hooks/dotenv-read-gate.test.py
"""
from __future__ import annotations

import json
import os
import re
import sys

DEFAULT_SENTINEL = '.claude/hooks/dotenv-read-gate.off'
LOG_LIMIT = 512 * 1024

SAFE_SUFFIXES = (
  '.example', '.sample', '.template', '.dist', '.schema', '.defaults',
  '.md', '.txt', '.py', '.sh', '.js', '.ts', '.mjs', '.cjs',
  '.json', '.yaml', '.yml', '.toml', '.lock', '.test', '.spec',
)

SENSITIVE_KEY_FRAGMENTS = (
  'PASS', 'SECRET', 'KEY', 'TOKEN', 'CRED', 'AUTH', 'PRIV', 'PWD',
  'DSN', 'CONN', 'COOKIE', 'SALT', 'HASH', 'CERT', 'SIGN', 'BEARER',
  'DATABASE_URL', 'DB_URL', 'REDIS_URL', 'MONGO_URL', 'POSTGRES', 'MYSQL',
  'AMQP', 'BROKER', 'WEBHOOK', 'MNEMONIC', 'SEED',
)

METADATA_COMMANDS = frozenset({
  'test', '[', '[[', 'ls', 'stat', 'wc', 'file', 'rm', 'mv', 'cp', 'touch', 'chmod', 'ln',
})

GIT_SAFE_SUBCOMMANDS = frozenset({
  'status', 'ls-files', 'check-ignore', 'rm', 'mv', 'add', 'restore', 'checkout',
})
GIT_DIFF_METADATA_FLAGS = frozenset({
  '--name-only', '--name-status', '--stat', '--numstat', '--shortstat',
})
GIT_DIFF_METADATA_MODIFIERS = frozenset({
  '--cached', '--staged', '--no-index', '--merge-base', '--no-ext-diff',
  '--no-textconv', '--no-color', '--relative', '--compact-summary', '-z',
})
GIT_DIFF_METADATA_VALUE_OPTIONS = {
  '--diff-filter': r'[ACDMRTUXBacdmrtuxb]+',
  '--stat-width': r'[0-9]+',
  '--stat-name-width': r'[0-9]+',
  '--stat-graph-width': r'[0-9]+',
  '--stat-count': r'[0-9]+',
}


CONTROL_BIDI = r'[\x00-\x1f\x7f‪-‮⁦-⁩]'
STDERR_REDIRECT = r'(?:^|\s)(?:(?:[12&]?>/dev/null)|2>&1)(?=\s|$)'
SAFE_TEXT_HEREDOC_OPENER = (
  r'^(?P<prefix>\s*[^<#|\r\n`]*\S)\s*(?<!\\)<<(?P<strip_tabs>-)?\s*\'(?P<delimiter>[^\'\r\n]+)\'(?P<suffix>\s*(?:>>?\s*[^\s;&|<>]+)?)\s*$'
)
SAFE_HEREDOC_CMD = (
  r'^\s*(?:'
  r'git\s+(?:-C\s+\S+\s+)?commit\b.*-F\s*-'
  r'|gh\s+(?:pr|issue)\s+(?:create|edit|comment)\b'
  r'|(?:cat|tee)\s*(?:-a\s+)?(?:>>?\s*(?P<dest>[^\s;&|<>]+))?\s*'
  r')$'
)
SAFE_STREAM_FILTER_HEADS = frozenset({
  'tr', 'sort', 'uniq', 'head', 'tail', 'wc', 'cut', 'paste', 'column',
  'grep', 'egrep', 'rg', 'awk', 'sed',
})
FIND_UNSAFE_FLAGS = frozenset({
  '-exec', '-execdir', '-ok', '-okdir', '-delete', '-fls', '-fprint', '-fprint0', '-fprintf',
})
GREP_SHORT_FLAGS = frozenset('EFGHILPachilnoqsvwx')
RG_SHORT_FLAGS = (GREP_SHORT_FLAGS - {'E'}) | {'S'}
GREP_LONG_FLAGS = frozenset({
  '--basic-regexp', '--extended-regexp', '--fixed-strings', '--perl-regexp',
  '--count', '--files-with-matches', '--files-without-match', '--quiet', '--silent',
  '--ignore-case', '--line-number', '--no-line-number', '--invert-match',
  '--with-filename', '--no-filename', '--only-matching', '--no-messages',
  '--text', '--word-regexp', '--line-regexp', '--line-buffered',
})
GREP_LONG_COUNTS = frozenset({'--after-context', '--before-context', '--context', '--max-count'})
GREP_FILE_FILTER_FLAGS = frozenset({'--include', '--exclude', '--exclude-dir', '--label'})
GREP_KEY_FLAGS = frozenset({
  '-E', '-G', '-H', '-I', '-P', '-e', '-h', '-i', '-m', '-n', '-o', '-s', '-w', '-x',
  '--basic-regexp', '--extended-regexp', '--perl-regexp', '--regexp', '--max-count',
  '--ignore-case', '--line-number', '--no-line-number', '--with-filename', '--no-filename',
  '--only-matching', '--no-messages', '--word-regexp', '--line-regexp', '--color=never',
})
GREP_COUNT_FLAGS = frozenset({
  '-c', '-l', '-q', '--count', '--files-with-matches', '--files-without-match', '--quiet', '--silent',
})
GREP_CONTEXT_FLAGS = frozenset({'-A', '-B', '-C', '--after-context', '--before-context', '--context'})
KEY_NAME_SEQUENCE = r'(?:[A-Za-z0-9_]|\[(?:A-Z|a-z|0-9|\[:(?:alpha|alnum):\]|[A-Za-z0-9_])+\][*+?]?)+'
KEY_NAME_PATTERN = re.compile(
  rf'\^(?:{KEY_NAME_SEQUENCE}|\({KEY_NAME_SEQUENCE}\)'
  r'|\([A-Za-z_][A-Za-z0-9_]*(?:\|[A-Za-z_][A-Za-z0-9_]*)+\))='
)
PLAIN_SHELL_VAR = re.compile(r'\$(?:[A-Za-z_][A-Za-z0-9_]*|\{[A-Za-z_][A-Za-z0-9_]*\})')


def recovery_sentinel():
  override = os.environ.get('DOTENV_READ_GATE_SENTINEL')
  home = os.environ.get('HOME')
  if override is None and home and os.path.isabs(home):
    default_path = os.path.join(home, DEFAULT_SENTINEL)
    if os.path.normpath(default_path) == default_path:
      return default_path
  from pathlib import Path

  return Path('~/' + DEFAULT_SENTINEL if override is None else override).expanduser()


def sentinel_exists(sentinel):
  if sys.version_info >= (3, 13):
    return os.path.exists(sentinel)
  try:
    os.stat(sentinel)
  except (FileNotFoundError, ValueError):
    return False
  except OSError as error:
    from errno import EBADF, ELOOP, ENOTDIR

    # Match Python 3.9 Path.exists() POSIX suppression set.
    if error.errno in (EBADF, ELOOP, ENOTDIR):
      return False
    raise
  return True


def append_audit(session_id: str, tool_name: str, target: str) -> None:
  import stat
  import time
  from pathlib import Path

  audit_path = Path(
    os.environ.get(
      'DOTENV_READ_GATE_AUDIT',
      str(Path.home() / '.claude/logs/dotenv-read-audit.jsonl'),
    )
  ).expanduser()
  row = {
    'ts': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
    'session': re.sub(CONTROL_BIDI, '', str(session_id or ''))[:128],
    'tool': re.sub(CONTROL_BIDI, '', str(tool_name or ''))[:32],
    'outcome': 'deny',
    'target': re.sub(CONTROL_BIDI, '', str(target or ''))[:256],
  }
  try:
    audit_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    parent_info = audit_path.parent.lstat()
    if not stat.S_ISDIR(parent_info.st_mode) or parent_info.st_uid != os.getuid():
      return
    fd = os.open(
      audit_path,
      os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK,
      0o600,
    )
    with os.fdopen(fd, 'a', encoding='utf-8') as handle:
      info = os.fstat(handle.fileno())
      if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_nlink != 1
        or info.st_size > LOG_LIMIT
      ):
        return
      handle.write(json.dumps(row, ensure_ascii=False) + '\n')
  except OSError:
    return


def hook_deny(reason: str, session_id: str = '', tool_name: str = '', target: str = '') -> None:
  if tool_name or target:
    append_audit(session_id, tool_name, target)
  clean_reason = re.sub(CONTROL_BIDI, '', reason)
  print(json.dumps({
    'hookSpecificOutput': {
      'hookEventName': 'PreToolUse',
      'permissionDecision': 'deny',
      'permissionDecisionReason': clean_reason,
    }
  }, ensure_ascii=False))


def is_protected_dotenv_path(raw_path: str) -> bool:
  if not raw_path or not isinstance(raw_path, str):
    return False
  cleaned = re.sub(CONTROL_BIDI, '', raw_path).strip().strip('\'"`').rstrip('/')
  if not cleaned:
    return False
  base = os.path.basename(cleaned).lower()
  if '.env' not in base or base.endswith(SAFE_SUFFIXES):
    return False
  if base == '.env' or base.startswith('.env.'):
    return True
  if re.fullmatch(r'\.[a-z0-9_-]+\.env(?:\.[a-z0-9_-]+)?', base):
    return True
  if re.fullmatch(r'(?:dev|prod|production|staging|local|secret|secrets)\.env(?:\.[a-z0-9_-]+)?', base):
    return True
  return False


def strip_safe_text_heredoc(command: str) -> str:
  if '<<' not in command:
    return command
  lines = command.splitlines(keepends=True)
  out = lines.copy()
  opener = re.compile(SAFE_TEXT_HEREDOC_OPENER)
  idx = 0
  while idx < len(lines):
    m = opener.match(lines[idx].rstrip('\r\n'))
    if not m:
      idx += 1
      continue
    prefix = m.group('prefix')
    suffix = (m.group('suffix') or '').strip()
    last_clause = re.split(r'(?:&&|\|\||;)', prefix)[-1].strip()
    if '$(' in last_clause or '`' in last_clause or '|' in last_clause:
      idx += 1
      continue
    if '$(' in suffix or '`' in suffix or '|' in suffix:
      idx += 1
      continue
    cmd_m = re.match(SAFE_HEREDOC_CMD, last_clause)
    if not cmd_m:
      idx += 1
      continue
    dest = cmd_m.group('dest')
    if dest is None and suffix:
      suf_m = re.match(r'^>>?\s*([^\s;&|<>]+)$', suffix)
      dest = suf_m.group(1) if suf_m else None
    is_cat_or_tee = bool(re.match(r'^\s*(?:cat|tee)\b', last_clause))
    if is_cat_or_tee:
      if dest is None:
        idx += 1
        continue
      clean_dest = dest.strip('\'"')
      if is_protected_dotenv_path(clean_dest) or not clean_dest.lower().endswith(('.md', '.txt')):
        idx += 1
        continue
    elif suffix:
      idx += 1
      continue
    delimiter = m.group('delimiter')
    strip_tabs = bool(m.group('strip_tabs'))
    term_idx = None
    for cand_idx in range(idx + 1, len(lines)):
      cand = lines[cand_idx].rstrip('\r\n')
      if strip_tabs:
        cand = cand.lstrip('\t')
      if cand == delimiter:
        term_idx = cand_idx
        break
    if term_idx is None:
      return command
    for body_idx in range(idx + 1, term_idx):
      out[body_idx] = '\n' if out[body_idx].endswith(('\n', '\r')) else ''
    idx = term_idx + 1
  return ''.join(out)


def extract_dotenv_tokens(text: str) -> list[str]:
  # Control and bidi characters can form a match when removed from a token.
  if text.isprintable() and '.env' not in text.lower():
    return []
  tokens = re.findall(r'[^\s;&|()<>`"\'=，。、；：！？（）「」『』【】〔〕《》—]+', text)
  cleaned_tokens = [tok.rstrip('.,:;!?') for tok in tokens]
  return [tok for tok in cleaned_tokens if tok and is_protected_dotenv_path(tok)]


def strip_benign_stderr_redirects(text: str) -> str:
  return re.sub(STDERR_REDIRECT, ' ', text).strip()


def split_top_level_pipes(clause: str) -> list[str] | None:
  parts: list[str] = []
  buf: list[str] = []
  quote: str | None = None
  escaped = False
  i = 0
  while i < len(clause):
    ch = clause[i]
    if escaped:
      buf.append(ch)
      escaped = False
      i += 1
      continue
    if ch == '\\' and quote != "'":
      buf.append(ch)
      escaped = True
      i += 1
      continue
    if quote is not None:
      if ch == quote:
        quote = None
      buf.append(ch)
      i += 1
      continue
    if ch in ("'", '"'):
      quote = ch
      buf.append(ch)
      i += 1
      continue
    if ch == '|':
      parts.append(''.join(buf).strip())
      buf = []
      i += 1
      continue
    buf.append(ch)
    i += 1
  if quote is not None or escaped:
    return None
  parts.append(''.join(buf).strip())
  return parts


def split_top_level_clauses(command: str) -> list[str] | None:
  clauses: list[str] = []
  buf: list[str] = []
  quote: str | None = None
  escaped = False
  word_start = True
  comments_supported = True
  i = 0
  while i < len(command):
    ch = command[i]
    if escaped:
      buf.append(ch)
      escaped = False
      if ch == '\n':
        comments_supported = False
      else:
        word_start = False
      i += 1
      continue
    if ch == '\\' and quote != "'":
      buf.append(ch)
      escaped = True
      i += 1
      continue
    if quote is not None:
      if ch == quote:
        quote = None
      elif quote == '"' and (ch == '`' or command.startswith(('$(', '${', '$['), i)):
        comments_supported = False
      buf.append(ch)
      i += 1
      continue
    if ch in ("'", '"'):
      quote = ch
      word_start = False
      buf.append(ch)
      i += 1
      continue
    if ch == '#' and word_start and comments_supported:
      i = command.find('\n', i)
      if i < 0:
        break
      continue
    pair = command[i : i + 2]
    # Contexts this scanner does not parse may give # a different meaning.
    if ch in '(`' or pair in ('<<', '${', '$[', "$'"):
      comments_supported = False
    if pair in ('>&', '&>', '<&', '|&'):
      buf.append(pair)
      word_start = True
      i += 2
      continue
    if pair in ('&&', '||') or ch in (';', '\n', '&'):
      seg = ''.join(buf).strip()
      if seg:
        clauses.append(seg)
      buf = []
      word_start = True
      i += 2 if pair in ('&&', '||') else 1
      continue
    buf.append(ch)
    word_start = ch in ' \t|<>'
    i += 1
  if quote is not None or escaped:
    return None
  tail = ''.join(buf).strip()
  if tail:
    clauses.append(tail)
  return clauses


def has_unquoted_shell_meta(text: str, allow_subshell: bool = False) -> bool:
  quote: str | None = None
  escaped = False
  i = 0
  n = len(text)
  while i < n:
    ch = text[i]
    if escaped:
      escaped = False
      i += 1
      continue
    if ch == '\\' and quote != "'":
      escaped = True
      i += 1
      continue
    if quote == "'":
      if ch == "'":
        quote = None
      i += 1
      continue
    if quote == '"':
      if ch == '"':
        quote = None
      elif ch == '`':
        return True
      elif not allow_subshell and ch == '$' and i + 1 < n and text[i + 1] == '(':
        return True
      i += 1
      continue
    if ch in ("'", '"'):
      quote = ch
      i += 1
      continue
    if ch in ('<', '>', '`'):
      return True
    if not allow_subshell and ch == '$' and i + 1 < n and text[i + 1] == '(':
      return True
    i += 1
  return quote is not None or escaped


def _parse_grep_args(tokens: list[str], start_idx: int) -> tuple[list[str], list[str], set[str]] | None:
  """回傳 (patterns, file_targets, flags)，只辨識參數數量已知的選項。"""
  ripgrep = os.path.basename(tokens[start_idx - 1]) == 'rg'
  short_flags = RG_SHORT_FLAGS if ripgrep else GREP_SHORT_FLAGS
  patterns: list[str] = []
  positionals: list[str] = []
  flags: set[str] = set()
  args = iter(tokens[start_idx:])
  for tok in args:
    if tok == '--':
      positionals.extend(args)
      break
    if not tok.startswith('-') or tok == '-':
      positionals.append(tok)
      continue
    # grep 實作可能在第一個運算元就停止解析選項。
    if positionals:
      return None
    if tok.startswith('--'):
      flag, sep, value = tok.partition('=')
      if flag == '--color' or (flag == '--colour' and not ripgrep):
        if not sep and not ripgrep:
          flags.add(flag)
          continue
        choices = ('always', 'auto', 'never', 'ansi') if ripgrep else ('always', 'auto', 'never')
        when = value if sep else next(args, None)
        if when not in choices:
          return None
        flags.add(f'--color={when}')
        continue
      flags.add(flag)
      if not sep and (flag in GREP_LONG_FLAGS or (ripgrep and flag == '--smart-case')):
        continue
      if flag == '--binary-files' and not ripgrep:
        if (value if sep else next(args, None)) not in ('binary', 'text', 'without-match'):
          return None
        continue
      if flag == '--regexp' or flag in GREP_LONG_COUNTS or (flag in GREP_FILE_FILTER_FLAGS and not ripgrep):
        value = value if sep else next(args, None)
        if value is None or (flag in GREP_LONG_COUNTS and not re.fullmatch(r'[0-9]+', value)):
          return None
        if flag == '--regexp':
          patterns.append(value)
        continue
      return None
    for end, option in enumerate(tok[1:], start=2):
      flags.add(f'-{option}')
      if option in 'eABCm':
        value = tok[end:] or next(args, None)
        if value is None or (option != 'e' and not re.fullmatch(r'[0-9]+', value)):
          return None
        if option == 'e':
          patterns.append(value)
        break
      if option not in short_flags:
        return None
  if patterns:
    return patterns, positionals, flags
  if positionals:
    return positionals[:1], positionals[1:], flags
  return None


def _is_stdin_only_sed(tokens: list[str], start_idx: int) -> bool:
  has_script_flag = False
  positionals: list[str] = []
  after_dd = False
  idx = start_idx
  while idx < len(tokens):
    tok = tokens[idx]
    if after_dd:
      positionals.append(tok)
      idx += 1
      continue
    if tok == '--':
      after_dd = True
      idx += 1
      continue
    if tok in ('-f', '--file', '-i', '--in-place'):
      return False
    if tok in ('-e', '--expression'):
      has_script_flag = True
      idx += 2
      continue
    if tok.startswith('--'):
      if tok.startswith(('--file=', '--in-place')):
        return False
      if tok.startswith('--expression='):
        has_script_flag = True
      idx += 1
      continue
    if tok.startswith('-') and len(tok) > 1:
      flags = tok[1:]
      if any(ch in flags for ch in ('f', 'i')):
        return False
      if 'e' in flags:
        has_script_flag = True
        if flags.endswith('e'):
          idx += 2
          continue
      idx += 1
      continue
    positionals.append(tok)
    idx += 1
  if has_script_flag:
    return len(positionals) == 0
  return len(positionals) == 1


def is_safe_stream_filter(stage: str) -> bool:
  import shlex

  clean = strip_benign_stderr_redirects(stage)
  if not clean or has_unquoted_shell_meta(clean):
    return False
  try:
    tokens = shlex.split(clean)
  except ValueError:
    return False
  if not tokens:
    return False
  idx = 0
  if tokens[idx] == 'command':
    idx += 1
  if idx >= len(tokens):
    return False
  head = os.path.basename(tokens[idx])
  if head not in SAFE_STREAM_FILTER_HEADS:
    return False
  if not extract_dotenv_tokens(clean):
    return True
  # 下游若提及 .env 字樣，只放行「保證純讀 stdin、無輸入檔案參數」的 grep/egrep/rg/sed
  if head in ('grep', 'egrep', 'rg'):
    parsed = _parse_grep_args(tokens, idx + 1)
    return parsed is not None and not parsed[1]
  if head == 'sed':
    return _is_stdin_only_sed(tokens, idx + 1)
  return False


def is_key_stripper_stage(stage: str) -> bool:
  clean = strip_benign_stderr_redirects(stage)
  if re.match(
    r'^cut\s+(?:-[s]\s+)?(?:-d\s*(?:=|\'=\'|"=")|-d=)\s*(?:-[s]\s+)?-f\s*1$',
    clean,
  ):
    return True
  if re.match(r'^awk\s+-F\s*(?:=|\'=\'|"=")\s+\'\{print\s+\$1\}\'$', clean):
    return True
  if re.match(r'^sed\s+(?:-E\s+)?\'s/=\.\*//\'$', clean):
    return True
  return False


def is_safe_key_list_pipeline(clause: str) -> bool:
  import shlex

  clean_clause = strip_benign_stderr_redirects(clause)
  if any(ch in clean_clause for ch in ('`', '$(', '<', '>')):
    return False
  parts = split_top_level_pipes(clean_clause)
  if not parts or any(not p for p in parts):
    return False
  try:
    tokens = shlex.split(parts[0])
  except ValueError:
    return False
  idx = 1 if tokens and tokens[0] == 'command' else 0
  if idx >= len(tokens):
    return False
  head = os.path.basename(tokens[idx])
  if head not in ('grep', 'egrep', 'rg'):
    return False
  parsed = _parse_grep_args(tokens, idx + 1)
  if parsed is None:
    return False
  patterns, targets, flags = parsed
  # 純 $NAME／${NAME} 視同字面路徑：值含空白或以 - 開頭屬刻意構造（檔頭第 10 行），且 key-only 管線只印名字。
  # 其他展開（${x:-…}、$@、$1）、萬用字元與大括號展開可能變成多個檔或執行指令，仍拒絕。
  if any(any(ch in PLAIN_SHELL_VAR.sub('', target) for ch in '${*?[') for target in targets):
    return False
  counts_or_files_only = flags & GREP_COUNT_FLAGS or (head != 'rg' and '-L' in flags)
  if counts_or_files_only and not flags & GREP_CONTEXT_FLAGS:
    return all(is_safe_stream_filter(st) for st in parts[1:])
  if not flags <= GREP_KEY_FLAGS or not all(KEY_NAME_PATTERN.fullmatch(p) for p in patterns):
    return False
  if flags & {'-o', '--only-matching'}:
    return all(is_safe_stream_filter(st) for st in parts[1:])
  return len(parts) >= 2 and is_key_stripper_stage(parts[1]) and all(
    is_safe_stream_filter(st) for st in parts[2:]
  )


def is_safe_allowlist_grep(clause: str) -> bool:
  if '`' in clause or '$(' in clause or '<' in clause:
    return False
  if re.search(r'(?:^|\s)-(?:[A-Za-z]*[vABC][A-Za-z]*|-invert-match|-context|-after-context|-before-context)(?:\s|$)', clause):
    return False
  m = re.match(
    r'^(?:command\s+)?(?:grep|egrep|rg)\s+(?:-[EhIin]+\s+)*[\'"]\^\(?([A-Za-z0-9_|]+)\)?=[\'"]\s+([^\s|;&<>`]+)\s*$',
    clause.strip(),
  )
  if not m:
    return False
  keys = [k for k in m.group(1).split('|') if k]
  if not keys:
    return False
  for k in keys:
    if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', k):
      return False
    upper_k = k.upper()
    if any(frag in upper_k for frag in SENSITIVE_KEY_FRAGMENTS):
      return False
  return True


def is_safe_jq_json_clause(clause: str) -> bool:
  import shlex

  clean_clause = strip_benign_stderr_redirects(clause)
  if has_unquoted_shell_meta(clean_clause):
    return False
  parts = split_top_level_pipes(clean_clause)
  if not parts or any(not p for p in parts):
    return False
  try:
    tokens = shlex.split(parts[0])
  except ValueError:
    return False
  idx = 0
  if idx < len(tokens) and tokens[idx] == 'command':
    idx += 1
  if idx >= len(tokens) or os.path.basename(tokens[idx]) != 'jq':
    return False
  idx += 1
  positionals: list[str] = []
  after_dd = False
  while idx < len(tokens):
    tok = tokens[idx]
    if after_dd:
      positionals.append(tok)
      idx += 1
      continue
    if tok == '--':
      after_dd = True
      idx += 1
      continue
    if tok in ('-f', '--from-file', '--rawfile', '--slurpfile', '-R', '--raw-input'):
      return False
    if tok in ('--arg', '--argjson'):
      idx += 3
      continue
    if tok in ('--indent',):
      idx += 2
      continue
    if tok.startswith('-'):
      if not tok.startswith('--') and any(ch in tok[1:] for ch in ('f', 'R')):
        return False
      idx += 1
      continue
    positionals.append(tok)
    idx += 1
  if len(positionals) < 2:
    return False
  input_files = positionals[1:]
  if not all(
    not is_protected_dotenv_path(f) and f.lower().endswith(('.json', '.jsonl'))
    for f in input_files
  ):
    return False
  return all(is_safe_stream_filter(st) for st in parts[1:])


def is_safe_grep_non_dotenv_targets(clause: str) -> bool:
  import shlex

  clean_clause = strip_benign_stderr_redirects(clause)
  if has_unquoted_shell_meta(clean_clause):
    return False
  parts = split_top_level_pipes(clean_clause)
  if not parts or any(not p for p in parts):
    return False
  try:
    tokens = shlex.split(parts[0])
  except ValueError:
    return False
  idx = 0
  while idx < len(tokens) and (tokens[idx] == 'command' or re.match(r'^[A-Za-z_][A-Za-z0-9_]*=', tokens[idx])):
    idx += 1
  if idx >= len(tokens):
    return False
  head = os.path.basename(tokens[idx])
  if head not in ('grep', 'egrep', 'rg'):
    return False
  parsed = _parse_grep_args(tokens, idx + 1)
  if parsed is None or not parsed[1]:
    return False
  _, targets, _ = parsed
  for target in targets:
    if any(ch in target for ch in ('$', '*', '?', '[')):
      return False
    if is_protected_dotenv_path(target):
      return False
    base = os.path.basename(target.rstrip('/')).lower()
    if not base.endswith(SAFE_SUFFIXES):
      return False
  return all(is_safe_stream_filter(st) for st in parts[1:])


def is_safe_echo_clause(clause: str) -> bool:
  import shlex

  clean_clause = strip_benign_stderr_redirects(clause)
  if has_unquoted_shell_meta(clean_clause, allow_subshell=True):
    return False
  parts = split_top_level_pipes(clean_clause)
  if not parts or any(not p for p in parts):
    return False
  first = parts[0]
  try:
    tokens = shlex.split(first)
  except ValueError:
    return False
  idx = 0
  while idx < len(tokens) and (tokens[idx] == 'command' or re.match(r'^[A-Za-z_][A-Za-z0-9_]*=', tokens[idx])):
    idx += 1
  if idx >= len(tokens):
    return False
  head = os.path.basename(tokens[idx])
  if head not in ('echo', 'printf'):
    return False
  if '$(' in first:
    inners: list[str] = []
    pos = 0
    while True:
      start = first.find('$(', pos)
      if start == -1:
        break
      depth = 1
      j = start + 2
      quote: str | None = None
      escaped = False
      while j < len(first) and depth > 0:
        ch = first[j]
        if escaped:
          escaped = False
          j += 1
          continue
        if ch == '\\' and quote != "'":
          escaped = True
          j += 1
          continue
        if quote is not None:
          if ch == quote:
            quote = None
          j += 1
          continue
        if ch in ("'", '"'):
          quote = ch
        elif ch == '(':
          depth += 1
        elif ch == ')':
          depth -= 1
        j += 1
      if depth != 0:
        return False
      inner = first[start + 2 : j - 1].strip()
      if not inner or '$(' in inner or '`' in inner:
        return False
      inners.append(inner)
      pos = j
    for inner in inners:
      if not extract_dotenv_tokens(inner):
        continue
      sub_clauses = split_top_level_clauses(inner)
      if not sub_clauses:
        return False
      for sub in sub_clauses:
        if not extract_dotenv_tokens(sub):
          continue
        if not (
          is_safe_metadata_clause(sub)
          or is_safe_key_list_pipeline(sub)
          or is_safe_allowlist_grep(sub)
          or is_safe_jq_json_clause(sub)
          or is_safe_grep_non_dotenv_targets(sub)
        ):
          return False
  return all(is_safe_stream_filter(st) for st in parts[1:])


def _is_metadata_only_git_diff(args: list[str]) -> bool:
  has_metadata_mode = False
  options = iter(args)
  for tok in options:
    if tok == '--':
      break
    if tok in GIT_DIFF_METADATA_FLAGS or re.fullmatch(r'--stat=\d+(?:,\d+){0,2}', tok):
      has_metadata_mode = True
      continue
    flag, sep, value = tok.partition('=')
    if flag in GIT_DIFF_METADATA_VALUE_OPTIONS:
      if not re.fullmatch(GIT_DIFF_METADATA_VALUE_OPTIONS[flag], value if sep else next(options, '')):
        return False
      continue
    if tok in GIT_DIFF_METADATA_MODIFIERS or re.fullmatch(r'--relative=[A-Za-z0-9_./-]*', tok):
      continue
    if tok.startswith('-') or any(ch in tok for ch in '${*?['):
      return False
  return has_metadata_mode


def is_safe_metadata_clause(clause: str) -> bool:
  import shlex

  clean_clause = strip_benign_stderr_redirects(clause)
  if has_unquoted_shell_meta(clean_clause):
    return False
  parts = split_top_level_pipes(clean_clause)
  if not parts or any(not p for p in parts):
    return False
  first = parts[0]
  downstream = parts[1:]
  if downstream and not all(is_safe_stream_filter(st) for st in downstream):
    return False
  try:
    tokens = shlex.split(first)
  except ValueError:
    return False
  if not tokens:
    return not downstream
  idx = 0
  while idx < len(tokens) and (tokens[idx] == 'command' or re.match(r'^[A-Za-z_][A-Za-z0-9_]*=', tokens[idx])):
    idx += 1
  if idx >= len(tokens):
    return False
  head = os.path.basename(tokens[idx])
  rest = tokens[idx + 1:]
  if head in METADATA_COMMANDS:
    if downstream and head not in ('ls', 'stat', 'wc', 'file'):
      return False
    return True
  if head == 'find':
    if any(tok in FIND_UNSAFE_FLAGS for tok in rest):
      return False
    return True
  if head == 'cmp' and not downstream:
    return any(flag in rest for flag in ('-s', '--silent', '--quiet'))
  if head == 'git':
    if any(token != 'command' for token in tokens[:idx]):
      return False
    safe_diff_prefix = idx <= 1
    sub_idx = 0
    while sub_idx < len(rest) and rest[sub_idx].startswith('-'):
      flag = rest[sub_idx]
      if flag == '--config-env' or flag.startswith(('-c', '--config-env=')):
        return False
      if flag in ('-C', '--git-dir', '--work-tree'):
        sub_idx += 2
        continue
      if flag not in ('--no-pager', '-P', '--no-optional-locks') and not flag.startswith(('--git-dir=', '--work-tree=')):
        safe_diff_prefix = False
      sub_idx += 1
    if sub_idx >= len(rest):
      return False
    sub = rest[sub_idx]
    if sub in GIT_SAFE_SUBCOMMANDS:
      return True
    if sub == 'diff' and safe_diff_prefix:
      return _is_metadata_only_git_diff(rest[sub_idx + 1:])
  return False


def check_bash_command(command: str) -> str | None:
  cleaned = strip_safe_text_heredoc(command)
  dotenv_hits = extract_dotenv_tokens(cleaned)
  if not dotenv_hits:
    return None
  clauses = split_top_level_clauses(cleaned)
  if not clauses:
    return dotenv_hits[0]
  for clause in clauses:
    clause_hits = extract_dotenv_tokens(clause)
    if not clause_hits:
      continue
    if (
      is_safe_metadata_clause(clause)
      or is_safe_echo_clause(clause)
      or is_safe_key_list_pipeline(clause)
      or is_safe_allowlist_grep(clause)
      or is_safe_jq_json_clause(clause)
      or is_safe_grep_non_dotenv_targets(clause)
    ):
      continue
    return clause_hits[0]
  return None


def main() -> int:
  sentinel = recovery_sentinel()
  try:
    if os.environ.get('DOTENV_READ_GATE_OFF') == '1' or sentinel_exists(sentinel):
      return 0
    raw = sys.stdin.read()
    if not raw or not raw.strip():
      hook_deny('❌ [dotenv-read-gate] 收到空 payload，安全型 gate 預設拒絕（fail closed）。')
      return 0
    payload = json.loads(raw)
    if not isinstance(payload, dict):
      hook_deny('❌ [dotenv-read-gate] payload 格式非 JSON object，安全型 gate 預設拒絕（fail closed）。')
      return 0
    session_id = str(payload.get('session_id') or '')
    tool_name = payload.get('tool_name', '')
    tool_input = payload.get('tool_input')
    if not isinstance(tool_input, dict):
      hook_deny('❌ [dotenv-read-gate] tool_input 缺失或格式錯誤，安全型 gate 預設拒絕（fail closed）。', session_id, str(tool_name), 'invalid_tool_input')
      return 0

    if tool_name == 'Read':
      file_path = str(tool_input.get('file_path') or '')
      if is_protected_dotenv_path(file_path):
        hook_deny(
          f'❌ [dotenv-read-gate] 禁止直接用 Read 讀取環境變數秘密檔（{file_path}），避免整檔秘密印進 context。'
          f'替代路徑：(1) 只列欄位名：command grep -E "^[A-Za-z_][A-Za-z0-9_]*=" "{file_path}" | cut -d= -f1；'
          f'(2) 只讀非敏感白名單 key：command grep -E "^(PORT|NODE_ENV|API_URL|HOST)=" "{file_path}"。'
          f'若為文件／測試內容誤攔，請改走 Write／Edit 落檔再執行，或由使用者建立 ~/.claude/hooks/dotenv-read-gate.off 暫停。',
          session_id,
          'Read',
          file_path,
        )
      return 0

    if tool_name == 'Bash':
      command = str(tool_input.get('command') or '')
      blocked_target = check_bash_command(command)
      if blocked_target:
        hook_deny(
          f'❌ [dotenv-read-gate] 禁止在 Bash 直接傾印或以黑名單遮罩讀取環境變數秘密檔（{blocked_target}）。'
          f'替代路徑：(1) 只列欄位名（後可接 | tr/grep/sort/wc）：command grep -E "^[A-Za-z_][A-Za-z0-9_]*=" "{blocked_target}" | cut -d= -f1；'
          f'(2) 只讀非敏感白名單 key（禁含 PASS/SECRET/KEY/TOKEN）：command grep -E "^(PORT|NODE_ENV|API_URL|HOST)=" "{blocked_target}"。'
          f'若為 heredoc／文件／測試 payload 談論該指令被誤攔，請改走 Write／Edit 落檔再執行，或由使用者建立 ~/.claude/hooks/dotenv-read-gate.off 暫停。',
          session_id,
          'Bash',
          blocked_target,
        )
      return 0

    return 0
  except Exception as exc:
    hook_deny(f'❌ [dotenv-read-gate] 內部判定例外（{type(exc).__name__}），安全型 gate 預設拒絕（fail closed）。')
    return 0


if __name__ == '__main__':
  sys.exit(main())
