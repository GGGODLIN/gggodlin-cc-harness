#!/usr/bin/env python3
"""credential-context-grep-gate 四件 fixture：known-bad、known-good、邊界、自身生命週期。

全部用暫存目錄與合成金鑰；HOME 與稽核路徑指到暫存處，不碰真實設定。
全過時最後一行印 CREDENTIAL_CONTEXT_GREP_GATE_ALL_PASS。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOK = Path(__file__).with_name('credential-context-grep-gate.py')
PYTHONS = [p for p in ('/usr/bin/python3', sys.executable) if os.path.exists(p)]
FAKE_KEY = 'sk-synthetic-NOT-A-REAL-KEY-0000000000'


class GateTest(unittest.TestCase):
  def setUp(self):
    self.tmp = tempfile.TemporaryDirectory()
    root = Path(self.tmp.name).resolve()
    self.home = root / 'home'
    (self.home / '.claude/hooks').mkdir(parents=True)
    self.audit = root / 'audit.jsonl'
    self.cfg = root / 'cfg' / 'magpie'
    self.cfg.mkdir(parents=True)
    (self.cfg / 'providers.json').write_text(json.dumps({'providers': [{'name': 'subq', 'key': FAKE_KEY}]}, indent=1))
    (self.cfg / 'settings.json').write_text('{"theme": "dark"}\n')
    (self.cfg / 'notes.md').write_text('subq notes\n')
    self.src = root / 'src'
    self.src.mkdir()
    (self.src / 'app.py').write_text('print("subq")\n')
    (self.src / '.env.example').write_text('API_KEY=changeme\n')
    self.root = root

  def tearDown(self):
    self.tmp.cleanup()

  def run_hook(self, tool_name, tool_input, cwd=None, extra_env=None, raw=None, python=None):
    env = {'HOME': str(self.home), 'PATH': os.environ.get('PATH', '/usr/bin:/bin'),
           'CREDENTIAL_CONTEXT_GREP_GATE_AUDIT': str(self.audit)}
    env.update(extra_env or {})
    payload = raw if raw is not None else json.dumps({
      'session_id': 'test-session', 'tool_name': tool_name, 'tool_input': tool_input, 'cwd': str(cwd or self.root)})
    proc = subprocess.run([python or PYTHONS[0], '-I', str(HOOK)], input=payload, capture_output=True, text=True, env=env, timeout=30)
    self.assertEqual(proc.returncode, 0, proc.stderr)
    return proc.stdout.strip()

  def assertDeny(self, out):
    self.assertTrue(out, 'expected deny, got allow')
    data = json.loads(out)
    self.assertEqual(data['hookSpecificOutput']['permissionDecision'], 'deny')
    self.assertNotIn(FAKE_KEY, out)
    return data['hookSpecificOutput']['permissionDecisionReason']

  def assertAllow(self, out):
    self.assertEqual(out, '', f'expected allow, got {out[:200]}')

  # known-bad
  def test_incident_replica_directory_glob_with_context_is_denied(self):
    for python in PYTHONS:
      reason = self.assertDeny(self.run_hook('Grep', {
        'pattern': 'subq', 'path': str(self.cfg), 'glob': '*.{json,yaml,yml}', 'context': 4,
        'output_mode': 'content', '-n': True, 'head_limit': 50}, python=python))
      self.assertIn('providers.json', reason)

  def test_grep_tool_on_credential_file_with_dash_c(self):
    self.assertDeny(self.run_hook('Grep', {'pattern': 'subq', 'path': str(self.cfg / 'providers.json'), '-C': 2, 'output_mode': 'content'}))

  def test_bash_variants_are_denied(self):
    (self.cfg / '.env').write_text(f'TOKEN={FAKE_KEY}\n')
    (self.src / 'auth.json').write_text(f'{{"token": "{FAKE_KEY}"}}\n')
    commands = [
      f'rg -C 4 subq {self.cfg}',
      f'rg --context=3 subq {self.cfg}',
      f'grep -nC3 key {self.cfg}/providers.json',
      f'cat {self.cfg}/providers.json | grep -C2 subq',
      f'grep -4 TOKEN {self.cfg}/.env',
      f'grep -r -A2 token {self.src}',
      f'command grep -B 1 key {self.cfg}/providers.json',
      f'cd {self.root} && rg -iA2 subq cfg/magpie',
      f'grep -C2 subq < {self.cfg}/providers.json',
      f"bash -c 'rg -C4 subq {self.cfg}'",
      f'head -50 {self.cfg}/providers.json | grep -A3 subq',
      f'jq . {self.cfg}/providers.json | grep -C2 key',
    ]
    for command in commands:
      with self.subTest(command=command):
        self.assertDeny(self.run_hook('Bash', {'command': command}))

  def test_grep_tool_relative_path_uses_payload_cwd(self):
    self.assertDeny(self.run_hook('Grep', {'pattern': 'subq', 'path': 'magpie', '-A': 1, 'output_mode': 'content'}, cwd=self.root / 'cfg'))

  def test_malformed_payload_fails_closed(self):
    self.assertDeny(self.run_hook(None, None, raw='{not json'))
    self.assertDeny(self.run_hook('Grep', 'oops'))

  # known-good
  def test_non_content_or_context_free_grep_is_allowed(self):
    base = {'pattern': 'subq', 'path': str(self.cfg), 'glob': '*.{json,yaml,yml}'}
    self.assertAllow(self.run_hook('Grep', {**base, 'context': 4}))  # 預設 files_with_matches
    self.assertAllow(self.run_hook('Grep', {**base, 'context': 4, 'output_mode': 'count'}))
    self.assertAllow(self.run_hook('Grep', {**base, 'output_mode': 'content'}))
    self.assertAllow(self.run_hook('Grep', {**base, 'output_mode': 'content', 'context': 0}))

  def test_glob_or_type_that_excludes_credential_files_is_allowed(self):
    self.assertAllow(self.run_hook('Grep', {'pattern': 'subq', 'path': str(self.cfg), 'glob': '*.md', 'context': 3, 'output_mode': 'content'}))
    self.assertAllow(self.run_hook('Grep', {'pattern': 'subq', 'path': str(self.cfg), 'type': 'md', '-C': 3, 'output_mode': 'content'}))
    self.assertAllow(self.run_hook('Bash', {'command': f"rg -C3 -g '*.md' subq {self.cfg}"}))
    self.assertAllow(self.run_hook('Bash', {'command': f"rg -C3 -g '!providers.json' subq {self.cfg}"}))

  def test_ordinary_code_search_and_safe_files_are_allowed(self):
    for command in (
      f'rg -C 3 subq {self.src}',
      f'grep -A2 API_KEY {self.src}/.env.example',
      f"jq 'keys' {self.cfg}/providers.json",
      f'grep -c subq {self.cfg}/providers.json',
      f'grep -C2 subq {self.cfg}',  # grep 未帶 -r 不會讀目錄內檔案
      'python3 ~/.claude/hooks/credential-context-grep-gate.test.py',
      'echo "-C 4 providers.json"',
    ):
      with self.subTest(command=command):
        self.assertAllow(self.run_hook('Bash', {'command': command}))
    self.assertAllow(self.run_hook('Read', {'file_path': str(self.cfg / 'providers.json')}))

  def test_gitignored_credential_file_is_not_searched_by_rg(self):
    repo = self.root / 'repo'
    repo.mkdir()
    subprocess.run(['git', 'init', '-q', str(repo)], check=True)
    (repo / '.gitignore').write_text('.env\n')
    (repo / '.env').write_text(f'TOKEN={FAKE_KEY}\n')
    (repo / 'main.py').write_text('x = 1\n')
    self.assertAllow(self.run_hook('Bash', {'command': f'rg -C2 x {repo}'}))
    self.assertAllow(self.run_hook('Grep', {'pattern': 'x', 'path': str(repo), '-C': 2, 'output_mode': 'content'}))
    self.assertDeny(self.run_hook('Bash', {'command': f'rg -uu -C2 x {repo}'}))
    self.assertDeny(self.run_hook('Bash', {'command': f'grep -r -C2 x {repo}'}))  # grep 不看 .gitignore

  def test_rg_skips_hidden_dirs_unless_asked(self):
    hidden = self.src / '.cfg'
    hidden.mkdir()
    (hidden / 'providers.json').write_text(f'{{"key": "{FAKE_KEY}"}}\n')
    self.assertAllow(self.run_hook('Bash', {'command': f'rg -C2 subq {self.src}'}))
    self.assertDeny(self.run_hook('Bash', {'command': f'rg --hidden -C2 subq {self.src}'}))
    self.assertDeny(self.run_hook('Bash', {'command': f'rg -C2 subq {hidden}'}))  # 明指隱藏目錄就會搜

  def test_review_false_positives_stay_allowed(self):
    # 2026-12-04 對抗審查回報的誤擋：只輸出計數／檔名、管線文字、搜尋字樣、cd 後相對路徑、rg／grep 排除選項。
    (self.cfg / 'one').mkdir()
    (self.cfg / 'one' / 'two').mkdir()
    (self.cfg / 'one' / 'two' / 'providers.json').write_text('{}\n')
    (self.src / 'generated').mkdir()
    (self.src / 'generated' / 'auth.json').write_text('{}\n')
    docs = self.root / 'docs'
    docs.mkdir()
    (docs / 'README.md').write_text('providers.json is documented here\n')
    for cwd, command in (
      (self.root, f'grep -c -C2 subq {self.cfg}/providers.json'),
      (self.root, f'grep -l -C2 subq {self.cfg}/providers.json'),
      (self.root, f'rg --count -C2 subq {self.cfg}'),
      (self.root, f'rg -l -C2 subq {self.cfg}'),
      (self.root, "printf '%s\\n' before providers.json after | grep -C2 providers.json"),
      (self.root, "printf '%s\\n' before needle after | rg -C2 needle"),
      (docs, "rg -C2 -F 'providers.json'"),
      (self.cfg, 'cd ../../docs && rg -C2 needle .'),
      (self.root, f'rg -C2 --type-not json subq {self.cfg}'),
      (self.root, f'rg -T json -C2 subq {self.cfg}'),
      (self.root, f'grep -r --exclude-dir=generated -C2 subq {self.src}'),
      (self.root, f'rg --max-depth 1 -C2 subq {self.cfg / "one"}'),
      (self.root, f'rg -d 1 -C2 subq {self.cfg / "one"}'),
      (self.root, f"rg -g 'one/*.json' -C2 subq {self.cfg}"),
    ):
      with self.subTest(command=command):
        self.assertAllow(self.run_hook('Bash', {'command': command}, cwd=cwd))
    # 對照：rg 的路徑型 glob 相對於使用者寫的搜尋路徑比對——不給路徑時 one/** 會命中，給絕對路徑時不會（rg 15.1.0 實測）
    self.assertDeny(self.run_hook('Bash', {'command': "rg -g 'one/**/*.json' -C2 subq"}, cwd=self.cfg))
    self.assertAllow(self.run_hook('Bash', {'command': f"rg -g 'one/**/*.json' -C2 subq {self.cfg}"}))
    self.assertDeny(self.run_hook('Bash', {'command': f'grep -r -C2 subq {self.src}'}))

  def test_replay_false_positives_stay_allowed(self):
    # 2026-12-04 hook-replay（14 天、31 筆改擋）裡的誤擋形狀，以合成檔重現。
    (self.src / 'coverage').mkdir()
    (self.src / 'coverage' / 'credentials.rs').write_text('fn load() {}\n')
    (self.cfg / 'logins.json').write_text('{}\n')
    for command in (
      # 多行：第二行 git log -7 不能被當成上一行 rg 的前後文
      f"rg -n 'subq' {self.src}/app.py\ngit -C {self.root} log -7 --oneline -- cfg",
      # 寫檔用的 heredoc 主體是資料
      f"cat > {self.root}/build.sh <<'EOF'\nrg -C2 subq {self.cfg}\nEOF",
      # 原始碼檔名含 credentials
      f'grep -rn -C 5 load {self.src}',
      # 解析失敗（引號套疊），而且只有 head -5、git -C，沒有跟在 grep 後面的前後文
      f"""cd {self.cfg} && for f in logins.json providers.json; do echo "$f: $(command grep -o '/Users/x[^"]\\{{0,60\\}}' $f | head -5)"; done""",
      # 管線經過 case 分支後的 rg 讀的是 stdin
      "printf 'a\\n' | nl -ba | case x in x) rg -n -C 4 'ignored';; esac",
    ):
      with self.subTest(command=command[:60]):
        self.assertAllow(self.run_hook('Bash', {'command': command}, cwd=self.cfg))
    # 對照：多行裡真的有前後文搜憑證檔的那一行仍擋
    self.assertDeny(self.run_hook('Bash', {'command': f"git -C {self.root} log -3 --oneline\nrg -n -A 10 subq {self.cfg}/providers.json"}))

  def test_git_grep_follows_the_index(self):
    repo = self.root / 'gitrepo'
    repo.mkdir()
    subprocess.run(['git', 'init', '-q', str(repo)], check=True)
    (repo / 'main.py').write_text('needle = 1\n')
    (repo / 'providers.json').write_text(f'{{"key": "{FAKE_KEY}"}}\n')
    subprocess.run(['git', '-C', str(repo), 'add', 'main.py'], check=True)
    self.assertAllow(self.run_hook('Bash', {'command': 'git grep -C2 needle'}, cwd=repo))  # providers.json 未追蹤
    self.assertDeny(self.run_hook('Bash', {'command': 'git grep --untracked -C2 needle'}, cwd=repo))
    subprocess.run(['git', '-C', str(repo), 'add', 'providers.json'], check=True)
    self.assertDeny(self.run_hook('Bash', {'command': 'git grep -C2 needle'}, cwd=repo))
    self.assertDeny(self.run_hook('Bash', {'command': 'git grep -C2 needle -- providers.json'}, cwd=repo))

  def test_v2_replay_false_positives_stay_allowed(self):
    # 2026-12-04 第二次 hook-replay（v1→v2 新增 25 筆改擋）裡的誤擋形狀：變數路徑、testdata 假檔、*_oauth.json、.git 內的分支名。
    fixture = self.src / 'internal' / 'testdata'
    fixture.mkdir(parents=True)
    (fixture / 'opencode-claude-auth.json').write_text('{}\n')
    reports = self.root / 'reports'
    reports.mkdir()
    (reports / 'nov02_oauth.json').write_text('{}\n')
    refs = self.root / 'gitish' / '.git' / 'refs' / 'heads' / 'docs'
    refs.mkdir(parents=True)
    (refs / 'x-shared-cloud-data-credentials').write_text('0' * 40 + '\n')
    for command in (
      f'p={self.src}; rg -n -C 4 subq "$p" | head -3',
      f'W={self.src}; command grep -n -A3 subq $W/app.py',
      f'grep -rn -C2 subq {self.src}',
      f'grep -rn -C2 subq {reports}',
      f'grep -rn -C2 subq {self.root / "gitish"}',
      'rg -C2 subq "$UNSET_DIR"',
      # 上游是一般搜尋只送命中行，下游 -A 挑不到檔案相鄰行
      f"rg -n '\"name\": \"subq\"' {self.cfg}/providers.json | grep -A 2 '1:'",
    ):
      with self.subTest(command=command[:60]):
        self.assertAllow(self.run_hook('Bash', {'command': command}))
    # 對照：直接點名 testdata 裡的憑證檔、解析不了的變數但同段寫了憑證檔名，仍擋
    self.assertDeny(self.run_hook('Bash', {'command': f'grep -C2 x {fixture}/opencode-claude-auth.json'}))
    self.assertDeny(self.run_hook('Bash', {'command': 'grep -C2 subq "$UNSET_DIR/providers.json"'}))
    self.assertDeny(self.run_hook('Bash', {'command': f'd={self.cfg}; for f in providers.json logins.json; do grep -C2 subq "$d/$f"; done'}))

  def test_rg_inside_block_after_pipe_reads_stdin(self):
    # 2026-12-04 retro 第 6 步重播的 v2 誤擋（去識別）：管線後接 if 區塊，區塊裡不帶路徑的 rg 讀管線，不是搜目前資料夾。
    for command in (
      "gh api repos/o/r/contents/x | nl -ba | if true; then rg -n -C3 subq; else rg -n subq; fi",
      'printf "a\\nb\\n" | while read -r line; do rg -C2 subq; done',
      'printf x | { rg -C2 subq; }',
      'printf x | if true; then if true; then rg -C2 subq; fi; fi',
    ):
      with self.subTest(command=command[:60]):
        self.assertAllow(self.run_hook('Bash', {'command': command}, cwd=self.cfg))
    # 對照：上游送的是憑證檔、區塊裡點名憑證檔、區塊不是從管線進來、區塊收尾改讀檔、離開區塊後的 rg、grep -r，都照舊擋
    for command in (
      f'cat {self.cfg}/providers.json | if true; then rg -C2 subq; fi',
      f'printf x | if true; then rg -C2 subq {self.cfg}/providers.json; fi',
      'if true; then rg -C2 subq; fi',
      f'printf x | while read -r l; do rg -C2 subq; done < {self.cfg}/providers.json',
      'printf x | if true; then :; fi; rg -C2 subq',
      'printf x | if true; then grep -r -C2 subq; fi',
    ):
      with self.subTest(command=command[:60]):
        self.assertDeny(self.run_hook('Bash', {'command': command}, cwd=self.cfg))

  def test_piped_block_rg_never_blocks_more_than_v2(self):
    # 原則是「只少擋不多擋」：資料夾裡沒有憑證檔時 v2 全部放行，這裡也要全部放行。
    # 前三條真的會把金鑰印出來，是 v2 起就有的已知缺口（三席審查 2026-12-04 實跑確認），不是本次新開的洞。
    # 最後一條上游的 *.json 要用進區塊前的資料夾解析（v2 會因區塊內 cd 進憑證目錄而誤擋）。
    clean = self.root / 'clean'
    clean.mkdir()
    (clean / 'summary.json').write_text('{"ok": true}\n')
    cfg = self.cfg / 'providers.json'
    for command in (
      f'cat {cfg} | if true; then rg -C2 subq; fi',
      f'cat {cfg} | while IFS= read -r first; do rg -C2 subq; done',
      f'cat {cfg} | for n in subq; do rg -C2 "$n"; done',
      f"jq '{{name}}' {cfg} | if true; then rg -C2 subq; fi",
      f'head -n 2 {cfg} | if true; then rg -C2 subq; fi',
      f"printf '%s\\n' {cfg} | if true; then rg -F -C2 providers.json; fi",
      f'cat {cfg} | if test -s optional.log; then rg -C2 subq; fi',
      f'cat {cfg} | if true; then rg -C2 subq; fi | wc -l',
      f'cat *.json | if true; then cd {self.cfg}; rg -C2 subq; fi',
    ):
      with self.subTest(command=command[:60]):
        self.assertAllow(self.run_hook('Bash', {'command': command}, cwd=clean))

  def test_accepted_gap_program_wrappers_are_not_parsed(self):
    # 已接受不支援：程式（python）自己呼叫 grep。這段真的會執行搜尋，不是誤擋；只記錄 hook 目前不檢查它。
    command = f"python3 - <<'PY'\nimport subprocess\nsubprocess.run(['grep', '-C', '3', 'subq', '{self.cfg}/providers.json'])\nPY"
    self.assertAllow(self.run_hook('Bash', {'command': command}))

  def test_review_confirmed_bypasses_are_denied(self):
    # 2026-12-04 三席送審（第三方 Fable、ChatGPT Pro、Gemini）列出、main 實測確認放行的寫法。
    (self.cfg / 'providers.json.bak').write_text(f'{{"key": "{FAKE_KEY}"}}\n')
    cc = self.root / 'ccdir'
    cc.mkdir()
    (cc / '.credentials.json').write_text(f'{{"t": "{FAKE_KEY}"}}\n')
    gcp = self.root / 'gcp'
    gcp.mkdir()
    (gcp / 'google_credentials.json').write_text('{}\n')
    (gcp / '.envrc').write_text(f'export K={FAKE_KEY}\n')
    repo = self.root / 'ignrepo'
    repo.mkdir()
    subprocess.run(['git', 'init', '-q', str(repo)], check=True)
    (repo / '.gitignore').write_text('credentials.json\n')
    (repo / 'credentials.json').write_text(f'{{"needle": "{FAKE_KEY}"}}\n')
    (repo / 'main.json').write_text('{"needle": 1}\n')
    trepo = self.root / 'trepo'
    trepo.mkdir()
    subprocess.run(['git', 'init', '-q', str(trepo)], check=True)
    (trepo / 'providers.json').write_text('{}\n')
    subprocess.run(['git', '-C', str(trepo), 'add', 'providers.json'], check=True)
    other = self.root / 'elsewhere'
    other.mkdir()
    cfg = self.cfg
    bash_cases = [
      f'grep -n -C4 subq {cfg}/*.json',
      f'rg -C3 subq {cfg}/*.{{json,yaml}}',
      f'cat {cfg}/*.json | grep -C2 subq',
      f'cd {cfg} && rg -n -C4 subq 2>/dev/null',
      f'cat {cfg}/providers.json | grep -C2 subq 2>&1',
      f'cd {cfg} && ls -la | head -20 && rg -n -C3 subq',
      f'rg -n -C 4 subq \\\n  {cfg}',
      f'cd {cfg} && for f in providers.json; do grep -C2 subq "$f"; done',
      f'f={cfg}/providers.json; grep -C2 subq "$f"',
      f'grep -C3 subq {cfg}/providers.json.bak',
      f'grep --color -C2 x {cfg}/providers.json',
      'cd "$HOME/../cfg/magpie" && rg -C2 subq .',
      f'cd -- {cfg} && rg -C2 subq .',
      f'git -C {trepo} grep -C2 subq -- providers.json',
      f'git -C {trepo} --no-pager grep -C2 subq',
      f"grep -v '^#' {cfg}/providers.json | grep -C2 subq",
      f"bash <<'EOF'\nrg -C2 subq {cfg}/providers.json\nEOF",
      f'cat <<< hello\nrg -C2 subq {cfg}/providers.json',
      f"rg -C2 -g '!*.json' -g 'providers.json' subq {cfg}",
      f"rg --iglob '*.JSON' -C2 subq {cfg}",
      f'grep -d recurse -C2 subq {cfg}',
      f'python3 -m json.tool {cfg}/providers.json | grep -C2 subq',
      f'rg --passthru subq {cfg}/providers.json',
      f'echo "$(rg -C2 subq {cfg})"',
      f'cat {cfg}/providers.json |& grep -C2 subq',
      f"# check what's in magpie config\nrg -C4 subq {cfg}",
      f"rg -C4 subq {cfg} # don't modify",
      f'grep -C3 key {gcp}/google_credentials.json',
      f'grep -C3 K {gcp}/.envrc',
      f'timeout 10 rg -C2 subq {cfg}',
      f'nice -n 10 rg -C2 subq {cfg}',
      f'rg -.C2 subq {cfg}',
      f'if [ -f {cfg}/providers.json ]; then grep -C4 subq {cfg}/providers.json; fi',
      f'ag -C subq {cfg}',
      f"rg -l -g '*.json' needle {repo} >/dev/null; rg -C2 -g '*.json' needle {repo}",
      f"find {cfg} -name '*.json' -exec grep -C2 subq {{}} +",
      f"find {cfg} -name '*.json' | xargs -0 grep -C2 subq",
    ]
    for command in bash_cases:
      with self.subTest(command=command[:70]):
        self.assertDeny(self.run_hook('Bash', {'command': command}, cwd=other))
    grep_cases = [
      {'pattern': 'subq', 'path': str(cfg), 'glob': '!*.md', 'context': 4, 'output_mode': 'content'},
      {'pattern': 't', 'path': str(cc), 'context': 3, 'output_mode': 'content'},
      {'pattern': 'subq', 'path': str(cfg), 'context': 4.0, 'output_mode': 'content'},
      {'pattern': 'needle', 'path': str(repo), 'glob': '*.json', '-C': 3, 'output_mode': 'content'},
    ]
    for tool_input in grep_cases:
      with self.subTest(tool_input=tool_input):
        self.assertDeny(self.run_hook('Grep', tool_input, cwd=other))
    # 對照：同一 repo 不帶 glob 時，被 .gitignore 的 credentials.json 不會被 rg 搜到
    self.assertAllow(self.run_hook('Grep', {'pattern': 'needle', 'path': str(repo), '-C': 3, 'output_mode': 'content'}, cwd=other))
    self.assertAllow(self.run_hook('Bash', {'command': f'rg -C2 needle {repo}'}, cwd=other))

  # 邊界
  def test_deep_and_known_locations_are_denied(self):
    deep = self.src / 'a' / 'b' / 'c'
    deep.mkdir(parents=True)
    (deep / 'providers.json').write_text('{}\n')
    self.assertDeny(self.run_hook('Bash', {'command': f'rg -C2 subq {self.src}'}))
    known = self.home / '.magpie-machine' / 'home' / '.config' / 'magpie'
    known.mkdir(parents=True)
    (known / 'providers.json').write_text(f'{{"key": "{FAKE_KEY}"}}\n')
    self.assertDeny(self.run_hook('Grep', {'pattern': 'subq', 'path': str(self.home / '.magpie-machine'),
                                           'glob': '*.{json,yaml,yml}', 'context': 4, 'output_mode': 'content'}))

  def test_without_rg_falls_back_to_conservative_walk(self):
    bare_path = '/usr/bin:/bin'
    self.assertDeny(self.run_hook('Bash', {'command': f'rg -C2 subq {self.cfg}'}, extra_env={'PATH': bare_path}))
    self.assertDeny(self.run_hook('Grep', {'pattern': 'subq', 'path': str(self.cfg), 'context': 2, 'output_mode': 'content'},
                                  extra_env={'PATH': bare_path}))
    self.assertAllow(self.run_hook('Bash', {'command': f'rg -C2 subq {self.src}'}, extra_env={'PATH': bare_path}))

  # 自身生命週期
  def test_recovery_switches_allow(self):
    bad = {'pattern': 'subq', 'path': str(self.cfg), 'context': 4, 'output_mode': 'content'}
    self.assertDeny(self.run_hook('Grep', bad))
    self.assertAllow(self.run_hook('Grep', bad, extra_env={'CREDENTIAL_CONTEXT_GREP_GATE_OFF': '1'}))
    sentinel = self.home / '.claude/hooks/credential-context-grep-gate.off'
    sentinel.write_text('')
    self.assertAllow(self.run_hook('Grep', bad))
    sentinel.unlink()
    self.assertDeny(self.run_hook('Grep', bad))

  def test_audit_log_records_basename_only_and_refuses_symlink(self):
    self.assertDeny(self.run_hook('Grep', {'pattern': 'subq', 'path': str(self.cfg), 'context': 1, 'output_mode': 'content'}))
    rows = [json.loads(line) for line in self.audit.read_text().splitlines()]
    self.assertEqual(rows[-1]['target'], 'providers.json')
    self.assertNotIn(FAKE_KEY, self.audit.read_text())
    victim = self.root / 'victim.txt'
    victim.write_text('untouched\n')
    self.audit.unlink()
    self.audit.symlink_to(victim)
    self.assertDeny(self.run_hook('Grep', {'pattern': 'subq', 'path': str(self.cfg), 'context': 1, 'output_mode': 'content'}))
    self.assertEqual(victim.read_text(), 'untouched\n')


if __name__ == '__main__':
  result = unittest.main(exit=False, verbosity=1).result
  ok = result.wasSuccessful()
  if ok:
    print('CREDENTIAL_CONTEXT_GREP_GATE_ALL_PASS')
  sys.exit(0 if ok else 1)
