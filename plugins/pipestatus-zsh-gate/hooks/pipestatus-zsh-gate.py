#!/usr/bin/env python3
# 防漂移型提示 gate：
# 1. 字串比對 $PIPESTATUS（外層 shell 非 bash 時 deny）；
# 2. 掃描單引號 `python3 -c '...'`（含可忠實還原的單雙引號／`'\''`／Python 字串內簡單變數拼接，亦支援 `-W` 警告旗標）內含 `\"` 的腳本並以 `ast.parse` 驗證語法（外層雙引號內、能確定內層實際收到的字串時另做還原版；原文與還原版都解析失敗才 deny），若因反斜線跳脫雙引號觸發 SyntaxError 則 deny；
# 3. 掃描常見測試／型別檢查／lint／格式化／建置／相依安裝與具名驗收命令（含 prettier／eslint／stylelint／biome、pnpm exec、含 `--prefix`/`--dir`/`--cwd`/`-C` 旗標的 npm/pnpm/yarn/bun test|install|ci、外包一層 `bash <wrapper.sh>` 的測試命令、Node 測試與 `*e2e*.[cm]js`／`tdd-policy.mjs`／`check_ui.mjs`、直接執行的 Python 測試檔、`session-retro.py validate`、`openspec validate`、`test-*.sh`、`pack-clean-archive.sh`、`playwright test`、以變數指向的 `$PY -m pytest|unittest`、react-doctor、herdr-app check；前綴 `time` 或包在 `{ … }` 內亦同）直接 `| tail`／`| head`／`| grep`（含 command 前綴）且未設 pipefail 或 PIPESTATUS 的吞錯寫法並 deny；
# 4. 掃描測試／型別檢查／建置／具名驗收命令後段以分號直接接輸出指令或 eslint／prettier，讓後段狀態覆蓋前段退出碼的寫法並 deny（`else` 分支內亦同）；換行分隔只在測試失敗後仍會往下執行時算（該行已接 `||`、`&&` 或續行就不算）；第一句是 `set -e` 且測試段沒有 `||` 時放行。
# 5. 掃描測試命令（不含 lint／格式化／建置／打包腳本）直接接 `|| true`（或 `|| :`）把失敗改成成功的寫法並 deny；管線末端接 `|| true` 仍由第 3 條處理。
# 只豁免可辨認的獨立查用法／查版本旗標（`|| true` 只豁免查版本），以及明確由 cat、tee、Python、Node 消費的 quoted heredoc 內文；寫出檔案後段出現任何 shell 執行入口，或 heredoc 包在群組／子 shell／命令替換內時，照常掃描。抓取與發布類命令（git push、curl）的退出碼契約另計。
# 第 6 條（缺 GNU timeout 時擋裸 `timeout N cmd`）只另豁免一種：`timeout` 落在 `sed`（或 /usr/bin/sed、/bin/sed）呼叫的引號參數內，且該雙引號段在它之前沒有未跳脫的 `$(` 或反引號；整段指令含 `<<`、引號跨行、同段重新定義 sed（alias／函式）或指令字不是裸 sed 時照舊 deny。本機 sed 為 BSD 版（無 GNU `e` 旗標）；若日後 PATH 換成 GNU sed，`…/e` 旗標會執行替換結果，本豁免不檢查。heredoc 寫出後交給 bash 執行的腳本內文，舊版就會整段略過，本次不補（封頂只減不加）。
# 明文不保證防止刻意規避或完整解析 shell；寫出的檔案交給 Python／Node 執行時，不追蹤它內部再呼叫 shell。查用法豁免以真實工具收到 --help／-h 只印用法為前提，自製腳本收到旗標仍跑測試則不保證。遇到不明的 heredoc 語法則沿用原判定，仍可能攔到範例文字，也保留舊版已放行的寫法（含部分交給 shell 的 heredoc）。範例資料也可用 Write/Edit 落檔。
# Surface table: Locked = 本 gate 與測試檔；Editable = 待檢 Bash 指令；Append-only = 審計 JSONL；Human-controlled = settings.json hooks 註冊。
# Locked lifecycle: bootstrap 由 settings.json 掛載；update 直接編輯本檔並跑 pipestatus-zsh-gate.test.py；recovery 從 settings.json 移除或改用落檔執行。
import ast
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import sys
import time

PIPESTATUS_USE = re.compile(r'\$(?:\{PIPESTATUS(?:\[[^\]]+\])?\}|PIPESTATUS\b)')
BASH_PREFIX = re.compile(
  r'^\s*(?:[A-Za-z_][A-Za-z0-9_]*=\S+\s+)*(?:command\s+)?(?:/[^\s]*/)?bash\s+(?:-[A-Za-z]*c\b|<<)'
)
_PYTHON_FLAGS = r'(?:(?:-[IubBdEJsSOqVv]+|-W\s*(?:default|error|ignore|always|module|once|all)[^\s;|&]*)\s+)*'
PYTHON_C_START = re.compile(
  r'(?:^|[;&|()\s"])(?:/[^\s;()|&"]*/)?python(?:3(?:\.\d+)?)?\s+' + _PYTHON_FLAGS + r'-c\s+(?=\')'
)
# 值的三種寫法互斥（未加引號的值不能以引號開頭）：重疊時一長串 VAR=… 會讓失敗的比對指數回溯，拖住每次 Bash 呼叫。
_ENV_VALUE = r'(?:\"[^\"]*\"|\'[^\']*\'|[^\s\"\']\S*)'
_ENV_PREFIX = (
  r'(?:env\s+(?:[A-Za-z_][A-Za-z0-9_]*=' + _ENV_VALUE + r'\s+)*|(?:[A-Za-z_][A-Za-z0-9_]*=' + _ENV_VALUE + r'\s+)+)?'
)
_LAUNCHER_PREFIX = (
  r'(?:(?:uv|poetry|pipenv)\s+run\s+|(?:npx|pnpm|yarn|bunx)\s+(?:--no-install\s+|--yes\s+|-[sSy]\s+|--silent\s+)*(?:exec\s+)?|(?:[^\s;|&\n]*/)?(?:bash|sh)\s+(?:[^\s;|&\n]*/)?[^\s;|&\n]+\.sh\s+)?'
)
_PKG_FLAGS = r'(?:(?:-[sS]|--silent)\s+|(?:--prefix|--dir|--cwd|-C)(?:=|\s+)[^\s;|&]+\s+)*'
_COMMON_RUNNERS = (
  r'|(?:[^\s;|&\n]*/)?python(?:3(?:\.\d+)?)?\s+' + _PYTHON_FLAGS + r'-m\s+(?:pytest|unittest)\b'
  r'|(?:[^\s;|&\n]*/)?node\s+(?:(?!(?:-e|-p|--eval|--print)\b)-[A-Za-z0-9_-]+(?:=[^\s;|&]+)?\s+)*(?:--test\b|--check\b|[\"\']?(?:[^\s;|&\n\"\']*/)?(?:test|tdd-policy|check_ui|[^\s;|&/\"\']+\.(?:test|spec)|(?:[^\s;|&/\"\']*[-_.]e2e|e2e)[^\s;|&/\"\']*)\.[cm]?js(?=$|[\s;|&\"\']))'
  r'|(?:bun|npm|pnpm|yarn|cargo|go)\s+' + _PKG_FLAGS + r'(?:run\s+)?(?:-[sS]\s+|--silent\s+)*(?:test(?::[^\s;|&]+)?|typecheck|lint|check|build)\b'
  r'|(?:[^\s;|&\n]*/)?claude\s+plugin\s+(?:test|validate)\b'
  r'|(?:[^\s;|&\n]*/)?openspec\s+validate\b'
  r'|(?:[^\s;|&\n]*/)?python(?:3(?:\.\d+)?)?\s+' + _PYTHON_FLAGS + r'(?:[\"\']?(?:[^\s;|&\n\"\']*/)?(?:test_[^\s;|&/\"\']*|[^\s;|&/\"\']*[._-]test)\.py(?=$|[\s;|&\"\'])|[\"\']?(?:[^\s;|&\n\"\']*/)?session-retro\.py[\"\']?\s+validate\b)'
  r'|(?:[^\s;|&\n]*/)?react-doctor(?:@[^\s;|&\n]+)?'
  r'|(?:[^\s;|&\n]*/)?herdr-app\s+check\b'
)
_SH_TEST_FILE = r'|(?:[^\s;|&\n]*/)?(?:bash|sh)\s+[^\n;|&\s]*\.(?:test|spec)\.sh\b'
# 共用於「接 tail」與「`|| true`」兩條測試規則：只收看得出在跑測試的入口，`playwright install`、`$PY build.py`、`test_x.sh` 不算。
_SH_TEST_FILE_WIDE = (
  r'|(?:[^\s;|&\n]*/)?(?:bash|sh)\s+[\"\']?(?:[^\n;|&\s\"\']*/)?(?:[^\n;|&\s/\"\']*\.(?:test|spec)|test-[^\n;|&\s/\"\']*)\.sh\b'
)
# 只進 `_PIPE_RUNNERS`（接 tail/head/grep），不進 `_TEST_ONLY_RUNNERS`（`|| true`）。
_PACK_SCRIPT_PIPE = (
  r'|(?:[^\s;|&\n]*/)?(?:bash|sh)\s+[\"\']?(?:[^\n;|&\s\"\']*/)?pack-clean-archive\.sh(?=$|[\s;|&\"\'])'
  r'|(?:bun|npm|pnpm|yarn)\s+' + _PKG_FLAGS + r'(?:install|ci)\b'
)
_VAR_PYTHON_TEST = r'|\"?\$\{?[A-Za-z_][A-Za-z0-9_]*\}?\"?\s+' + _PYTHON_FLAGS + r'-m\s+(?:pytest|unittest)\b'
_PLAYWRIGHT_TEST = r'|(?:[^\s;|&\n]*/)?playwright\s+test\b'
_PIPE_RUNNERS = (
  r'(?:[^\s;|&\n]*/)?(?:pytest|py\.test|vitest|jest|tsc|prettier|eslint|stylelint|biome)\b'
  + _COMMON_RUNNERS + _SH_TEST_FILE_WIDE + _PACK_SCRIPT_PIPE + _PLAYWRIGHT_TEST + _VAR_PYTHON_TEST
)
# 只收真的在跑測試的入口：`prettier --write || true`、`npm run build || true` 這類刻意容錯的非測試步驟不擋。
_TEST_ONLY_RUNNERS = (
  r'(?:[^\s;|&\n]*/)?(?:pytest|py\.test|vitest|jest)\b'
  r'|(?:[^\s;|&\n]*/)?python(?:3(?:\.\d+)?)?\s+' + _PYTHON_FLAGS + r'-m\s+(?:pytest|unittest)\b'
  r'|(?:[^\s;|&\n]*/)?node\s+(?:[^\n;|&\s]+\s+)*(?:--test\b|(?:[^\s;|&\n]*/)?(?:test|[^\s;|&/]+\.(?:test|spec))\.[cm]?js\b)'
  r'|(?:bun|npm|pnpm|yarn|cargo|go)\s+' + _PKG_FLAGS + r'(?:run\s+)?(?:-[sS]\s+|--silent\s+)*test(?::[^\s;|&]+)?\b'
  r'|(?:[^\s;|&\n]*/)?claude\s+plugin\s+test\b'
  r'|(?:[^\s;|&\n]*/)?python(?:3(?:\.\d+)?)?\s+' + _PYTHON_FLAGS + r'(?:[^\s;|&\n]*/)?(?:test_[^\s;|&/]*|[^\s;|&/]*[._-]test)\.py\b'
  + _SH_TEST_FILE_WIDE + _PLAYWRIGHT_TEST + _VAR_PYTHON_TEST
)
# `time` 前綴與 `{ … }` 群組只是包一層，測試退出碼照樣會被後段吞掉。
_TEST_START = r'(?:^|[;&(){\n]|&&|\|\|)\s*(?:time\s+(?:-p\s+)?)?' + _ENV_PREFIX + _LAUNCHER_PREFIX
# 中段 `|` 後的空白只交給 `[^;&|\n]` 吃，不讓 `|[ \t]*` 也能吃：兩條路都能吃同一段空白時，一長串 `| cat` 會指數回溯。
TEST_PIPE_SWALLOW = re.compile(
  _TEST_START + r'(?P<runner>' + _PIPE_RUNNERS + r')'
  r'(?P<tail>(?:[^;&|\n]|(?<=>)&|\|(?!\|)(?![ \t]*(?:command\s+)?(?:[^\s;|&\n]*/)?(?:tail|head|grep)\b))*)\|(?!\|)[ \t]*(?:command\s+)?(?:[^\s;|&\n]*/)?(?P<sink>tail|head|grep)\b'
)
# 只認 `|| true` 直接接在測試本身：中間隔了 pipe（例如先 grep 篩失敗再容錯）是使用者選擇保留的診斷寫法。
TEST_OR_TRUE = re.compile(
  r'(?:^|[;&(){\n]|&&|\|\|)\s*(?:else\s+)?(?:time\s+(?:-p\s+)?)?' + _ENV_PREFIX + _LAUNCHER_PREFIX +
  r'(?P<runner>' + _TEST_ONLY_RUNNERS + r')'
  r'(?P<tail>(?:[^;&|\n]|(?<=>)&)*)\|\|\s*(?P<fallback>true|:)(?=[\s;)&|]|$)'
)
# runner 後面只有版本旗標（可接重導向）才算查版本；旗標出現在測試名稱、腳本參數或其他位置都不算。
VERSION_QUERY_TAIL = re.compile(r'^[ \t]+(?:--version|-V)(?:[ \t]+\d?>&?[ \t]*[^\s;|&]+)*[ \t]*\|\|[ \t]*$')
# 直接執行的測試檔（`python3 tests/x.py --version`）會把旗標交給測試腳本，照樣跑測試，不豁免。
SCRIPT_FILE_RUNNER = re.compile(r'\.(?:py|sh|js|mjs|cjs|ts)["\']?$')
USAGE_QUERY_TAIL = re.compile(
  r'[ \t]+(?:--help|-h|--version|-V)(?:[ \t]+[0-9]*>[ \t]*(?:&[0-9]+|[\w./-]+))*[ \t]*'
)
# 套件 script 和 shell wrapper 可能把參數原樣交給測試程式。
PACKAGE_SCRIPT_RUNNER = re.compile(r'(?:bun|npm|pnpm|yarn|cargo|go)\s')
SHELL_SCRIPT_WRAPPER = re.compile(r'(?:^|[\s;&({])(?:[^\s;|&]*/)?(?:bash|sh)\s+[^\s;|&]+\.sh\s')
TEST_TRAILING_MASK = re.compile(
  r'(?:^|[;&()\n]|&&|\|\|)\s*(?:else\s+)?' + _ENV_PREFIX + _LAUNCHER_PREFIX +
  r'(?P<runner>'
  r'(?:[^\s;|&\n]*/)?(?:pytest|py\.test|vitest|jest|tsc|prettier)\b' + _COMMON_RUNNERS + _SH_TEST_FILE +
  r')'
  r'(?P<tail>[^\n;]*)(?P<sep>[;\n])\s*(?P<mask>(?:(?:npx|pnpm|yarn|bunx)\s+(?:exec\s+)?)?(?:/[^\s;|&\n]*/)?(?:ls|echo|printf|true|pwd|date|cat|eslint|prettier)\b[^\n;]*)(?:[;\n]|\s*$)'
)
LEADING_COMMENTS = re.compile(r'^(?:[ \t]*(?:#[^\n]*)?\n)+')
TRAILING_COMMENT = re.compile(r'\s#.*$')
PIPEFAIL_GUARD = re.compile(r'\b(?:set\s+-[A-Za-z]*o\s+pipefail|PIPESTATUS|pipestatus)\b')
# 只認第一句就是 `set -e`（或 -eu、-euo pipefail、-o errexit）：放在後面或包在子 shell 裡，生效範圍就看不出來。
TOP_LEVEL_ERREXIT = re.compile(
  r'^\s*set\s+(?:-[A-Za-z]*e[A-Za-z]*|-o\s+errexit)(?:\s+(?:-[A-Za-z]+|[A-Za-z]+))*\s*(?:;|&&|\n)'
)
# 管線中段的 `| timeout …` 一樣會在本機報 127；ssh 遠端字串內的 timeout 看不出來，屬已知誤擋邊角。
BARE_TIMEOUT_PREFIX = re.compile(
  r'(?:^|[;&()\n|]|&&|\|\|)\s*' + _ENV_PREFIX +
  r'(?P<cmd>timeout\s+(?:-[A-Za-z0-9-]+\s+)*\d+(?:\.\d+)?[smhd]?\s+\S+)'
)
SAFE_QUOTED_HEREDOC = re.compile(
  r'^(?P<prefix>\s*[^<#\r\n]*\S)\s*(?<!\\)<<(?P<strip_tabs>-)?\s*'
  r'(?P<quote>[\'\"])(?P<delimiter>[^\'\"\r\n]+)(?P=quote)\s*$'
)
_HEREDOC_WORD = r'''(?:[^\s"'`;&|<>()\\]|'[^']*'|"(?:[^"\\`()]|\\.)*")+'''
_HEREDOC_OUTPUT = r'[0-9]*>>?[ \t]*' + _HEREDOC_WORD
DATA_HEREDOC_OPENER = re.compile(
  r'[ \t]*(?:command[ \t]+)?(?:/[\w./-]+/)?(?P<consumer>cat|tee|python(?:3(?:\.\d+)?)?|node)'
  r'(?P<args>(?:[ \t]+(?:' + _HEREDOC_OUTPUT + r'|' + _HEREDOC_WORD + r'))*)'
  r'[ \t]+<<(?P<strip_tabs>-)?[ \t]*(?P<quote>[\'\"])(?P<delimiter>[A-Za-z0-9_]+)(?P=quote)'
  r'(?P<suffix>(?:[ \t]+(?:' + _HEREDOC_OUTPUT + r'|' + _HEREDOC_WORD + r'))*)[ \t]*'
)
STDIN_PROGRAM_ARGS = re.compile(r'(?:[ \t]+-[A-Za-z]+)*[ \t]+-')
HEREDOC_ARGUMENT = re.compile(r'(?P<output>[0-9]*>>?[ \t]*)?(?P<word>' + _HEREDOC_WORD + r')')
HEREDOC_METADATA_COMMAND = re.compile(
  r'^[ \t]*(?:chmod|(?:/[\w./-]+/)?(?:bash|sh|zsh)[ \t]+-n)'
  r'(?:[ \t]+' + _HEREDOC_WORD + r')+[ \t]*(?=$|[;&|])'
)
HEREDOC_VAR_BRACES = re.compile(r'\$\{([A-Za-z_][A-Za-z0-9_]*)\}')
# 變數、cd 後的相對路徑都能指回寫出的檔案，字面比對追不到；後段只要出現任何 shell 執行入口就不豁免。
HEREDOC_FOLLOWUP_EXEC = re.compile(
  r'(?<![\w.-])(?:bash|sh|zsh|dash|ksh|fish|source|eval|exec)(?![\w./-])'
  r'|(?<![\w.-])-exec(?:dir)?(?![\w.-])'
  r'|(?:^|[;&|(){}])[ \t]*\.[ \t]+\S'
)
_PATH_COMMAND = r'[ \t]*(?:[A-Za-z_][A-Za-z0-9_]*=\S*[ \t]+)*(?:\$|~|/|\.{1,2}/|[\w.-]+/)'
HEREDOC_PATH_COMMAND = re.compile(r'(?:[;&|(){}]|\b(?:then|do|else)\b)' + _PATH_COMMAND)
HEREDOC_LINE_START_PATH_COMMAND = re.compile(r'^' + _PATH_COMMAND)
# 續行只有接在分隔符之後才回到指令位置；接在參數後面的路徑只是參數。
COMMAND_POSITION_CONTINUATION = re.compile(r'(?:&&|\|\||[;|({]|\b(?:then|do|else))[ \t]*$')
# 同一段指令重新定義消費端名稱時，heredoc 實際交給誰看不出來。
CONSUMER_REDEFINED = re.compile(
  r'(?:^|[;&|\s])(?:function[ \t]+(?:cat|tee|python(?:3(?:\.\d+)?)?|node|command)\b'
  r'|(?:cat|tee|python(?:3(?:\.\d+)?)?|node|command)[ \t]*\(\)'
  r'|alias[ \t]+(?:cat|tee|python(?:3(?:\.\d+)?)?|node|command)=)',
  re.M,
)
QUOTED_SEGMENT = re.compile(r"'[^']*'|\"(?:[^\"\\]|\\.)*\"")
BRACE_GROUP_OPEN = re.compile(r'(?:^|[\s;&|(])\{(?=\s|$)')
BRACE_GROUP_CLOSE = re.compile(r'(?:^|[\s;&|])\}')


def structure_depth_delta(line):
  code = QUOTED_SEGMENT.sub('', line)
  return (code.count('(') + len(BRACE_GROUP_OPEN.findall(code))
          - code.count(')') - len(BRACE_GROUP_CLOSE.findall(code)))


def strip_legacy_heredoc(command):
  if command.count('<<') != 1:
    return command
  lines = command.splitlines(keepends=True)
  for opener_index, line in enumerate(lines):
    match = SAFE_QUOTED_HEREDOC.match(line.rstrip('\r\n'))
    if not match:
      continue
    delimiter = match.group('delimiter')
    strip_tabs = bool(match.group('strip_tabs'))
    for terminator_index in range(opener_index + 1, len(lines)):
      candidate = lines[terminator_index].rstrip('\r\n')
      if strip_tabs:
        candidate = candidate.lstrip('\t')
      if candidate != delimiter:
        continue
      output = lines.copy()
      for body_index in range(opener_index + 1, terminator_index):
        output[body_index] = '\n' if output[body_index].endswith(('\n', '\r')) else ''
      return ''.join(output)
    return command
  return command


def heredoc_output_reused(opener, following):
  targets = []
  for argument in HEREDOC_ARGUMENT.finditer(opener['args'] + opener['suffix']):
    word = HEREDOC_VAR_BRACES.sub(r'$\1', shlex.split(argument['word'])[0])
    if word and (argument['output'] or (opener['consumer'] == 'tee' and not word.startswith('-'))):
      target = re.escape(word.removeprefix('./'))
      targets.append(r'(?<![\w./-])(?:\./)?' + target + r'(?![\w./-])')
      # 寫進 PATH 目錄後可只用檔名執行。
      basename = word.rstrip('/').rsplit('/', 1)[-1]
      if basename and '$' not in basename and basename != word:
        targets.append(r'(?<![\w./-])' + re.escape(basename) + r'(?![\w./-])')
  if not targets:
    return False
  reference = re.compile('|'.join(targets))
  command_position = True
  for line in following:
    if line.lstrip().startswith('#'):
      continue
    # 寫完立刻執行產物時仍需掃描內文，chmod 和純語法驗證不執行產物。
    executable = HEREDOC_VAR_BRACES.sub(r'$\1', HEREDOC_METADATA_COMMAND.sub('', line).replace('"', '').replace("'", ''))
    if HEREDOC_FOLLOWUP_EXEC.search(executable) or HEREDOC_PATH_COMMAND.search(executable):
      return True
    if command_position and HEREDOC_LINE_START_PATH_COMMAND.match(executable):
      return True
    body = line.rstrip()
    command_position = not body.endswith('\\') or bool(COMMAND_POSITION_CONTINUATION.search(body.removesuffix('\\')))
    if reference.search(executable):
      return True
  return False


def strip_data_heredocs(command):
  if '<<' not in command or CONSUMER_REDEFINED.search(command):
    return command
  lines = command.split('\n')
  spans = []
  index = 0
  continued = False
  depth = 0
  while index < len(lines):
    line = lines[index]
    index += 1
    if line.lstrip().startswith('#'):
      continue
    if '<<' not in line:
      # 跨行引號內可能有另一層 shell。看不出外層命令的範圍時，保留原文。
      if '`' in line:
        break
      if '"' in line or "'" in line:
        try:
          shlex.split(line.removesuffix('\\'), comments=True)
        except ValueError:
          break
      depth += structure_depth_delta(line)
      if depth < 0:
        break
      continued = line.endswith('\\')
      continue
    match = DATA_HEREDOC_OPENER.fullmatch(line)
    # 遇到其他 heredoc 就停止，避免把 shell 內文中的 cat 認成外層資料。
    # 包在群組、子 shell 或命令替換裡時，輸出可能流進 bash 或 eval，不豁免。
    if continued or depth > 0 or match is None:
      break
    if match['consumer'] not in ('cat', 'tee') and not STDIN_PROGRAM_ARGS.fullmatch(match['args']):
      break
    delimiter = match['delimiter']
    strip_tabs = match['strip_tabs'] is not None
    for end in range(index, len(lines)):
      candidate = lines[end].lstrip('\t') if strip_tabs else lines[end]
      if candidate == delimiter:
        spans.append((match, index, end))
        index = end + 1
        break
    else:
      break
  # 後面 cat/tee 的內文是要寫出的資料；真正執行產物的指令仍留在後段，照樣檢查。
  # Python／Node 的內文是程式，可能呼叫 shell 執行前面寫出的檔案，保留檢查。
  commands_only = lines.copy()
  for match, start, end in spans:
    if match['consumer'] in ('cat', 'tee'):
      commands_only[start:end] = [''] * (end - start)
  for match, start, end in spans:
    if not heredoc_output_reused(match, commands_only[end + 1:]):
      lines[start:end] = [''] * (end - start)
  return '\n'.join(lines)


def read_payload():
  try:
    payload = json.load(sys.stdin)
  except json.JSONDecodeError:
    return None
  return payload if isinstance(payload, dict) else None


def outer_shell():
  return os.environ.get('SHELL', '')


def outer_shell_is_bash(shell):
  return os.path.basename(shell.strip()) == 'bash'


def append_audit(command, session, shell, reason='outer-zsh-pipestatus'):
  path = Path(os.environ.get('PIPESTATUS_GATE_AUDIT', os.path.expanduser('~/.claude/logs/pipestatus-zsh-gate-audit.jsonl')))
  row = {
    'ts': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
    'session': session,
    'action': 'deny',
    'reason': reason,
    'shell': shell,
  }
  try:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a') as handle:
      handle.write(json.dumps(row, ensure_ascii=False) + '\n')
  except OSError as error:
    print(f'[pipestatus-zsh-gate] audit write failed: {error}', file=sys.stderr)


def _in_outer_double_quotes(command, pos):
  # 檢查從該行開頭到 pos 之間是否處於未閉合的外層雙引號內（如 `bash -c "python3 -c '...'"`）；
  # 處於外層雙引號時，遇到 `"` 視為外層結尾而非拼接段，避免跨分號誤吞後續指令。
  line_start = command.rfind('\n', 0, pos) + 1
  in_double = False
  in_single = False
  i = line_start
  while i < pos:
    ch = command[i]
    if in_single:
      if ch == "'":
        in_single = False
    elif in_double:
      if ch == '\\' and i + 1 < pos:
        i += 2
        continue
      if ch == '"':
        in_double = False
    else:
      if ch == '\\' and i + 1 < pos:
        i += 2
        continue
      if ch == "'":
        in_single = True
      elif ch == '"':
        in_double = True
    i += 1
  return in_double


def _in_python_string_quote(prefix):
  # 粗判已累積的 Python 程式碼末尾是否正落在未閉合的單/雙引號字串內（只在引號內才允許用佔位字 `X` 代替動態 shell 變數）。
  quote = None
  i = 0
  n = len(prefix)
  while i < n:
    ch = prefix[i]
    if quote is None:
      if ch == '#':
        nl = prefix.find('\n', i + 1)
        if nl < 0:
          break
        i = nl + 1
        continue
      if ch in ("'", '"'):
        if prefix[i:i + 3] == ch * 3:
          quote = ch * 3
          i += 3
          continue
        quote = ch
    else:
      if ch == '\\' and i + 1 < n:
        i += 2
        continue
      if len(quote) == 3 and prefix[i:i + 3] == quote:
        quote = None
        i += 3
        continue
      if len(quote) == 1 and ch == quote:
        quote = None
    i += 1
  return quote is not None


def _decode_posix_double_quoted(raw):
  # 不含未跳脫 `$` 與反引號的純字面雙引號片段：按 POSIX 雙引號規則還原 `\"`、`\\`、`\$`、`` \` ``。
  out = []
  i = 0
  n = len(raw)
  has_dynamic = False
  while i < n:
    ch = raw[i]
    if ch == '\\' and i + 1 < n and raw[i + 1] in ('"', '\\', '$', '`', '\n'):
      if raw[i + 1] != '\n':
        out.append(raw[i + 1])
      i += 2
      continue
    if ch in ('$', '`'):
      has_dynamic = True
    out.append(ch)
    i += 1
  return ''.join(out), has_dynamic


def extract_python_c_single_quoted_scripts(command):
  return [raw for raw, _decoded in _python_c_scripts(command)]


def _python_c_scripts(command):
  # 單調前進掃描單引號 `-c '...'` 及緊鄰的可還原拼接段（`'\''`、純字面 `"..."`、以及 Python 字串引號內的簡單 `$VAR`/`${VAR}`）；
  # 外層已被雙引號包住時遇 `"` 即停，遇無法忠實還原的動態展開則放棄語法誤殺判定。
  # 回傳 (原文, 外層雙引號還原後的版本或 None)；還原版只用來放行，不會讓原文本來放行的指令被擋。
  scripts = []
  n = len(command)
  cursor = 0
  while cursor < n:
    match = PYTHON_C_START.search(command, cursor)
    if not match:
      break
    i = match.end()
    in_outer_double = _in_outer_double_quotes(command, match.end())
    parts = []
    closed = False
    unfaithful = False
    while i < n:
      ch = command[i]
      if ch == "'":
        end = command.find("'", i + 1)
        if end < 0:
          closed = False
          break
        parts.append(command[i + 1:end])
        i = end + 1
        closed = True
      elif ch == '\\' and i + 1 < n and command[i + 1] == "'" and parts:
        parts.append("'")
        i += 2
      elif ch == '$' and parts:
        j = i + 1
        if j < n and command[j] == '{':
          j += 1
          start_name = j
          while j < n and (command[j].isalnum() or command[j] == '_'):
            j += 1
          if j == start_name or j >= n or command[j] != '}':
            unfaithful = True
            break
          i = j + 1
        else:
          while j < n and (command[j].isalnum() or command[j] == '_'):
            j += 1
          if j == i + 1:
            unfaithful = True
            break
          i = j
        if _in_python_string_quote(''.join(parts)):
          parts.append('X')
        else:
          unfaithful = True
          break
      elif ch == '"' and parts and not in_outer_double:
        j = i + 1
        while j < n and command[j] != '"':
          if command[j] == '\\' and j + 1 < n:
            j += 2
          else:
            j += 1
        if j >= n:
          unfaithful = True
          break
        literal, has_dynamic = _decode_posix_double_quoted(command[i + 1:j])
        i = j + 1
        if not has_dynamic:
          parts.append(literal)
        elif _in_python_string_quote(''.join(parts)):
          parts.append('X')
        else:
          unfaithful = True
          break
      else:
        break
    cursor = max(i, match.end())
    if closed and parts and not unfaithful:
      raw = ''.join(parts)
      scripts.append((raw, _outer_double_decoded(command, match.end(), raw) if in_outer_double else None))
  return scripts


def _outer_double_decoded(command, pos, raw):
  # 外層雙引號（ssh host "..."、bash -c "..."）裡的 `\"` 送到內層時已是 `"`（避免誤擋遠端引號）。
  # 只在能確定內層收到什麼時才還原：有裸 `"`（外層引號本身寫壞）、本地會展開的 `$`／反引號、heredoc、
  # 或腳本不直接位在外層雙引號（中間隔著 `$(`、`(`、`<(`）時一律回 None，照舊版判定。
  if _has_bare_double_quote(raw) or '<<' in command[:pos]:
    return None
  if not _directly_in_double_quotes(command, pos):
    return None
  decoded, has_dynamic = _decode_posix_double_quoted(raw)
  return None if has_dynamic else decoded


def _directly_in_double_quotes(command, pos):
  # 從整段指令開頭掃：從行首掃會把跨行雙引號字串的結尾當成開頭。任何 `(`（含 `$((`、`<(`、子 shell）都算新的一層；
  # 遇到反引號（舊式指令替換，反斜線規則不同）直接放棄。
  stack = []
  i = 0
  while i < pos:
    ch = command[i]
    top = stack[-1] if stack else None
    if top == "'":
      if ch == "'":
        stack.pop()
    elif ch == '`':
      return False
    elif ch == '\\':
      i += 2
      continue
    elif top == '"':
      if ch == '"':
        stack.pop()
      elif command.startswith('$(', i):
        stack.append('(')
        i += 2
        continue
    else:
      if ch == "'":
        stack.append("'")
      elif ch == '"':
        stack.append('"')
      elif ch == '(':
        stack.append('(')
      elif ch == ')' and top == '(':
        stack.pop()
    i += 1
  return bool(stack) and stack[-1] == '"'


def _has_bare_double_quote(text):
  i = 0
  while i < len(text):
    if text[i] == '\\':
      i += 2
      continue
    if text[i] == '"':
      return True
    i += 1
  return False


def _syntax_error(code):
  try:
    ast.parse(code)
  except SyntaxError as err:
    return err.msg or 'SyntaxError'
  return None


def find_python_c_escaped_quote_error(command):
  for raw, decoded in _python_c_scripts(command):
    if '\\"' not in raw:
      continue
    err = _syntax_error(raw)
    # 原文失敗才可能擋；還原版解析得過就放行。還原版也失敗（例如少了結尾引號）照擋，所以新版擋下的一定是舊版也擋的。
    if err is not None and (decoded is None or _syntax_error(decoded) is not None):
      return err
  return None


def is_usage_query(match, tail):
  if not USAGE_QUERY_TAIL.fullmatch(tail):
    return False
  runner = match['runner'].strip()
  prefix = match.string[match.start():match.start('runner')]
  return not (SCRIPT_FILE_RUNNER.search(runner) or PACKAGE_SCRIPT_RUNNER.match(runner) or SHELL_SCRIPT_WRAPPER.search(prefix))


# `cargo test -- --list` 只列測試名稱，不會執行測試。
CARGO_LIST_ONLY_TAIL = re.compile(r'(?:^|\s)--\s+(?:[^\s;|&]+\s+)*--list(?=\s|$)')
# `測試 || rc=$?` 已把退出碼存進變數，後段印或用這個變數不算吞錯（同上 H1，2026-12-15 回放 2 筆）。
STATUS_CAPTURED = re.compile(r'\|\|\s*[A-Za-z_][A-Za-z0-9_]*=\$\?(?=\s|$)')


def is_list_only(match, tail):
  return match['runner'].strip().startswith('cargo') and bool(CARGO_LIST_ONLY_TAIL.search(tail))


def find_unprotected_test_pipe(command):
  if PIPEFAIL_GUARD.search(command):
    return None
  for match in TEST_PIPE_SWALLOW.finditer(command):
    if not is_usage_query(match, match['tail']) and not is_list_only(match, match['tail']):
      return f"{match.group('runner').strip()} | {match.group('sink')}"
  return None


def find_trailing_test_mask(command):
  errexit = bool(TOP_LEVEL_ERREXIT.match(LEADING_COMMENTS.sub('', command)))
  position = 0
  while True:
    match = TEST_TRAILING_MASK.search(command, position)
    if not match:
      return None
    tail = match.group('tail')
    code_tail = TRAILING_COMMENT.sub('', tail).rstrip()
    # 換行不同於分號：該行已接 `||`（如 `|| exit $?`）、`&&` 或續行時，測試失敗走不到下一行，不算遮蔽。
    exempt = match.group('sep') == '\n' and ('||' in code_tail or code_tail.endswith(('&&', '|', '\\')))
    # 頂層 set -e 讓測試一失敗 shell 就退出；只看測試這一段自己有沒有 `||`，下一行指令自帶的 fallback 不影響。
    exempt = exempt or (errexit and '||' not in tail)
    exempt = exempt or bool(STATUS_CAPTURED.search(code_tail)) or is_list_only(match, code_tail)
    if not exempt and not is_usage_query(match, code_tail):
      mask_cmd = match.group('mask').strip().split()[0]
      separator = ';' if match.group('sep') == ';' else '⏎'
      return f"{match.group('runner').strip()} ...{separator} {mask_cmd}"
    # 從分隔符號重找：被當成 mask 的那一行本身也可能是下一段檢查（如 `prettier --check`）。
    position = match.start('sep')


def find_test_or_true(command):
  for match in TEST_OR_TRUE.finditer(command):
    # 只查版本（--version／-V）不跑測試，接 `|| true` 沒有測試失敗可吞（避免誤擋版本查詢）。
    # 使用者只授權「查版本」，--help／-h 接 `|| true` 不豁免（--help 只在接 tail/head/grep 或尾接輸出指令時豁免）。
    if not SCRIPT_FILE_RUNNER.search(match.group('runner').strip()) and VERSION_QUERY_TAIL.match(command[match.end('runner'):match.start('fallback')]):
      continue
    return f"{match.group('runner').strip()} ... || {match.group('fallback')}"
  return None


SED_COMMAND_WORD = re.compile(r'(?:/usr/bin/|/bin/)?sed')
# An alias or function named sed in the same command can turn the quoted "script" into shell input.
SED_REDEFINED = re.compile(r'(?:^|[;&|\s])(?:alias\s+sed=|function\s+sed\b|sed\s*\(\s*\))')


def _timeout_inside_sed_script(command, pos):
  # Retro follow-up (one narrowing reset of a capped gate): a sed substitution that only
  # mentions `$(timeout …` was denied. Exempt only text the shell will not run; anything unclear keeps the old deny.
  if '<<' in command or SED_REDEFINED.search(command):
    return False
  quote, seg_start, i = None, 0, 0
  while i < pos:
    ch = command[i]
    if quote == "'":
      if ch == "'":
        quote = None
      elif ch == '\n':
        return False
    elif quote == '"':
      if ch == '\\':
        i += 2
        continue
      if ch == '"':
        quote = None
      elif ch == '`' or (ch == '$' and command[i + 1:i + 2] == '('):
        return False
      elif ch == '\n':
        return False
    else:
      if ch == '\\':
        i += 2
        continue
      if ch in '\'"':
        quote = ch
      elif ch in ';&|()\n`':
        seg_start = i + 1
    i += 1
  if quote is None:
    return False
  words = command[seg_start:pos].split()
  return bool(words) and SED_COMMAND_WORD.fullmatch(words[0]) is not None


def find_missing_bare_timeout(command):
  search_path = os.environ.get('PIPESTATUS_TIMEOUT_PATH', os.environ.get('PATH', ''))
  if shutil.which('timeout', path=search_path) is not None:
    return None
  # Every hit the old single search found is still a candidate; exemptions only remove hits (new deny ⊆ old deny).
  for match in BARE_TIMEOUT_PREFIX.finditer(command):
    if not _timeout_inside_sed_script(command, match.start('cmd')):
      return match.group('cmd').strip()
  return None


def main():
  payload = read_payload()
  if payload is None:
    return
  if payload.get('tool_name', 'Bash') != 'Bash':
    return
  tool_input = payload.get('tool_input')
  if not isinstance(tool_input, dict):
    return
  command = tool_input.get('command', '')
  if not isinstance(command, str):
    return
  legacy_command = strip_legacy_heredoc(command)
  scan_command = strip_data_heredocs(legacy_command)

  def find_violation(detector):
    result = detector(scan_command)
    # 略過資料也可能移掉舊版看見的 pipefail，或改變引號配對。各規則只縮小既有的拒絕範圍。
    if result is not None and scan_command != legacy_command and detector(legacy_command) is None:
      return None
    return result

  shell = outer_shell()
  py_err = find_violation(find_python_c_escaped_quote_error)
  if py_err is not None:
    append_audit(command, payload.get('session_id', ''), shell, reason='python-c-escaped-quote-syntax-error')
    reason = (
      '單引號 `python3 -c \'...\'` 內含 `\\"` 且無法通過 Python AST 語法解析。'
      '在單引號腳本的雙引號 f-string 表達式內寫 `\\"` 會直接觸發 SyntaxError；'
      '請改用 `python3 - <<\'PY\'` 多行單引號 heredoc、在 f-string 內改用單引號（或 Python 3.12+ 直接不加反斜線），或先抽為局部變數。'
      f'解析錯誤：{py_err}'
    )
    print(json.dumps({
      'hookSpecificOutput': {
        'hookEventName': 'PreToolUse',
        'permissionDecision': 'deny',
        'permissionDecisionReason': reason,
      }
    }, ensure_ascii=False))
    return
  swallowed = find_violation(find_unprotected_test_pipe)
  if swallowed is not None:
    append_audit(command, payload.get('session_id', ''), shell, reason='unprotected-test-pipe-tail-head')
    reason = (
      '偵測到測試／檢查命令直接 pipe 給 tail/head/grep，但未設定 `set -o pipefail`。'
      '這會讓 tail/head/grep 自己的退出碼取代上游測試或編譯失敗的退出碼；'
      '請在實際執行該管線的 shell 內加上 `set -o pipefail;`（若管線包在 `bash -c` 內，須加在內層 shell，或先執行測試保存退出碼再處理輸出；直接移除 `| tail`／`| head`／`| grep` 亦可），若只是寫文件或測試資料請改用 Write/Edit 落檔或 `<<\'EOF\'` 單引號 heredoc。'
      f'命中片段：`{swallowed}`'
    )
    print(json.dumps({
      'hookSpecificOutput': {
        'hookEventName': 'PreToolUse',
        'permissionDecision': 'deny',
        'permissionDecisionReason': reason,
      }
    }, ensure_ascii=False))
    return
  trailing_mask = find_violation(find_trailing_test_mask)
  if trailing_mask is not None:
    append_audit(command, payload.get('session_id', ''), shell, reason='trailing-command-masks-test-exit')
    reason = (
      '偵測到測試／檢查命令後段直接用分號 `;` 或換行尾接可能遮住前段狀態的指令。'
      '即使前段已設 `set -o pipefail`，尾段的 `ls`／`echo`／`true` 或成功的 eslint／prettier 仍會把整個 shell 的退出碼覆蓋為 0（吞掉測試紅燈）；'
      '請改用 `&&` 串接、拆成獨立呼叫，或顯式保存 `rc=$?; ...; exit $rc`，若只是寫文件或測試資料請改用 Write/Edit 落檔或 `<<\'EOF\'` 單引號 heredoc。'
      '要印退出碼又要看後續輸出，可照抄：`<測試命令> > log 2>&1; rc=$?; echo "exit=$rc"; <後續查看指令>; exit $rc`（只寫 `echo "exit=$?"` 不夠，整條命令仍回報成功）。'
      f'命中片段：`{trailing_mask}`'
    )
    print(json.dumps({
      'hookSpecificOutput': {
        'hookEventName': 'PreToolUse',
        'permissionDecision': 'deny',
        'permissionDecisionReason': reason,
      }
    }, ensure_ascii=False))
    return
  missing_timeout = find_violation(find_missing_bare_timeout)
  if missing_timeout is not None:
    append_audit(command, payload.get('session_id', ''), shell, reason='missing-gnu-timeout-command')
    reason = (
      '偵測到命令使用裸 `timeout` 前綴，但目前 macOS 環境 PATH 未安裝 GNU `timeout`（執行會報 Exit 127 command not found）。'
      '若需要「到期強制終止子程序」，請改用該命令自帶的限時旗標（如 `curl -m`）或 `python3 -I -c "import subprocess; subprocess.run([\'...\'], timeout=N, check=True)"`；'
      '若只需設定「前景等待上限」（注意：Bash 工具的 `timeout` 參數逾時後會將命令轉入背景繼續執行，不會自動終止子程序），請改填 Bash 工具的 `timeout` 參數，若只是寫文件或測試資料請改用 Write/Edit 落檔或 `<<\'EOF\'` 單引號 heredoc。'
      f'命中片段：`{missing_timeout}`'
    )
    print(json.dumps({
      'hookSpecificOutput': {
        'hookEventName': 'PreToolUse',
        'permissionDecision': 'deny',
        'permissionDecisionReason': reason,
      }
    }, ensure_ascii=False))
    return
  # 排在既有規則之後：同一呼叫同時命中時，保留原本的拒絕原因。
  test_or_true = find_violation(find_test_or_true)
  if test_or_true is not None:
    append_audit(command, payload.get('session_id', ''), shell, reason='test-or-true-swallow')
    reason = (
      '偵測到測試命令直接接 `|| true`／`|| :`，測試失敗會被改成成功退出，外層看不到紅燈。'
      '請改成 `cmd; rc=$?; ...; exit $rc` 保存退出碼，或拆成獨立呼叫直接看結果；'
      '若只是寫文件或測試資料請改用 Write/Edit 落檔或 `<<\'EOF\'` 單引號 heredoc。'
      f'命中片段：`{test_or_true}`'
    )
    print(json.dumps({
      'hookSpecificOutput': {
        'hookEventName': 'PreToolUse',
        'permissionDecision': 'deny',
        'permissionDecisionReason': reason,
      }
    }, ensure_ascii=False))
    return
  if not PIPESTATUS_USE.search(scan_command) or not PIPESTATUS_USE.search(legacy_command):
    return
  if BASH_PREFIX.search(scan_command) or BASH_PREFIX.search(legacy_command):
    return
  if outer_shell_is_bash(shell):
    return

  append_audit(command, payload.get('session_id', ''), shell)
  reason = (
    'PIPESTATUS 是 Bash 專屬變數，但偵測不到 Bash tool 的外層 shell 是 bash（多半是 zsh），這條指令會失敗。'
    '請改用明確的 if 分支保存 exit code，或把整段指令包進 `bash -lc`／`/bin/bash -c` 後重試。'
    f'偵測值 SHELL={shell or "(未設定)"}'
  )
  print(json.dumps({
    'hookSpecificOutput': {
      'hookEventName': 'PreToolUse',
      'permissionDecision': 'deny',
      'permissionDecisionReason': reason,
    }
  }, ensure_ascii=False))


if __name__ == '__main__':
  main()
