#!/usr/bin/env python3
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
HOOK = ROOT / 'hooks/code-search-root-gate.py'


class CodeSearchRootGateTest(unittest.TestCase):
  def setUp(self):
    self.temp_root = Path(tempfile.mkdtemp(prefix='code-search-gate-test.'))
    self.audit = self.temp_root / 'audit.jsonl'
    self.untouched = self.temp_root / 'untouched.txt'
    self.untouched.write_text('keep-me', encoding='utf-8')

  def tearDown(self):
    shutil.rmtree(self.temp_root, ignore_errors=True)

  def run_hook(self, command, tool_name='Bash', extra_env=None, tool_input=None):
    env = {
      'PATH': os.environ.get('PATH', '/usr/bin:/bin'),
      'HOME': os.environ.get('HOME', str(self.temp_root)),
      'CODE_SEARCH_GATE_AUDIT': str(self.audit),
    }
    if extra_env:
      env.update(extra_env)
    payload = {
      'hook_event_name': 'PreToolUse',
      'session_id': 'code-search-test',
      'tool_name': tool_name,
      'tool_input': {'command': command} if tool_input is None else tool_input,
    }
    res = subprocess.run(
      [sys.executable, '-I', str(HOOK)],
      input=json.dumps(payload),
      capture_output=True,
      text=True,
      env=env,
      timeout=3,
      check=False,
    )
    self.assertEqual(res.returncode, 0, res.stderr)
    self.assertEqual(self.untouched.read_text(encoding='utf-8'), 'keep-me')
    return res.stdout.strip()

  def test_known_bad_giant_root_and_bare_recursive_grep_deny(self):
    bad_cases = [
      ('giant-claude-root-no-exclude', 'command grep -rn "hy4" ~/.claude/'),
      ('giant-home-root-find', 'find ~ -name "*.jsonl"'),
      ('giant-fs-root-find', 'find / -name "oci" -type f 2>/dev/null'),
      ('giant-user-root-rg', 'rg "secret" ~/.claude'),
      ('giant-projects-subdir-grep', 'command grep -rl "skill" ~/.claude/projects/'),
      ('rg-files-no-pattern-giant-root', 'rg --files ~/.claude'),
      ('explicit-e-flag-giant-root', 'command grep -rn -e "alpha" -e "beta" ~/.claude'),
      ('giant-pattern-and-giant-target', 'command grep -rn "~" ~/.claude'),
      ('rg-literal-equals-giant-root', 'rg = ~/.claude'),
      ('bare-recursive-grep', 'grep -rn "pattern" src/'),
      ('bare-recursive-grep-in-cmd-sub', 'F=$(grep -rl "pattern" src/)'),
      (
        'py-heredoc-glob-projects',
        "python3 - <<'PY'\nimport glob, os\nfiles = glob.glob(os.path.expanduser('~/.claude/projects/**/*.jsonl'), recursive=True)\nprint(len(files))\nPY",
      ),
      (
        'py-dash-c-glob-projects',
        'python3 -c "import glob; print(glob.glob(\'~/.claude/projects/-Users-x/*.jsonl\'))"',
      ),
      (
        'py-heredoc-pathlib-root-glob-projects',
        "python3 -I - <<'PY'\nimport pathlib\nroot = pathlib.Path.home() / '.claude/projects/-Users-you-Desktop-projects'\nprint(list(root.glob('*.jsonl')))\nPY",
      ),
      (
        'py-heredoc-split-segments-rglob-projects',
        "python3 - <<'PY'\nfrom pathlib import Path\nroot = Path.home() / '.claude' / 'projects'\nfor p in root.rglob('*.jsonl'):\n  print(p)\nPY",
      ),
      (
        'py-dash-c-os-walk-projects',
        'python3 -c "import os; print(list(os.walk(os.path.expanduser(\'~/.claude/projects\'))))"',
      ),
      (
        'py-dash-c-os-listdir-projects',
        'python3 -c "import os; print(os.listdir(\'~/.claude/projects/-Users-x\'))"',
      ),
      (
        'chained-cd-py-heredoc-glob-projects',
        "cd /tmp && python3 - <<'PY'\nimport glob\nprint(glob.glob('~/.claude/projects/*.jsonl'))\nPY",
      ),
      (
        'uv-run-py-dash-c-glob-projects',
        'uv run python -c "import glob, os; print(glob.glob(os.path.expanduser(\'~/.claude/projects/**/*.jsonl\'), recursive=True))"',
      ),
      (
        'bash-dash-c-find-projects',
        'bash -c \'find ~/.claude/projects -name "*.jsonl"\'',
      ),
      (
        'bash-euo-pipefail-dash-c-grep',
        'bash -euo pipefail -c "grep -rn foo src/"',
      ),
      (
        'bash-heredoc-single-quoted-find-projects',
        "bash <<'EOF'\nfind ~/.claude/projects -name '*.jsonl'\nEOF",
      ),
      (
        'bash-dash-c-wrapping-py-glob-projects',
        'bash -c "python3 -c \'import glob, os; print(glob.glob(os.path.expanduser(\\\"~/.claude/projects/*.jsonl\\\")))\'"',
      ),
      (
        'leading-py-does-not-exempt-chained-bare-grep',
        "python3 -c 'print(1)' && grep -rn 'pattern' src/",
      ),
      # 2026-11-21 Level-1 重驗補洞：cd + .、~/.claude*/projects 萬用字元、for 迴圈與 Python 遞迴掃 ~/.claude 根目錄
      (
        'cd-projects-then-command-grep-dot',
        "cd ~/.claude/projects && command grep -l -F '$15' -r --include=*.jsonl .",
      ),
      (
        'find-claude-wildcard-projects',
        "find ~/.claude*/projects -name '*.jsonl' -mtime -30 -print0",
      ),
      (
        'for-loop-claude-projects-command-grep',
        'for d in ~/.claude/projects ~/.claude-alt-*/projects; do command grep -rl foo "$d"; done',
      ),
      (
        'py-dash-c-rglob-claude-root',
        'python3 -c "from pathlib import Path; list(Path(\'~/.claude\').expanduser().rglob(\'relay-provider.mjs\'))"',
      ),
      # 2026-11-24 放行 `ast.walk` 後的邊界：真正的 `os.walk` 照擋；以裸名或別名呼叫的 walk 認不出來源，照舊擋。
      (
        'py-os-walk-claude-root-still-deny',
        'python3 -c "import os; print(list(os.walk(os.path.expanduser(\'~/.claude\'))))"',
      ),
      (
        'py-bare-walk-from-ast-import-still-deny',
        'python3 -c "from ast import walk, parse; root = \'~/.claude\'; print(len(list(walk(parse(\'x = 1\')))))"',
      ),
      # 回歸案例：command grep 無排除掃 ~/.claude/。
      (
        'recurrence-multi-root-command-grep-with-claude',
        'type -a custom-cli-alias 2>&1 || true\ncommand grep -rn \'custom-cli-alias\' ~/.zshrc ~/.zprofile ~/.local/bin/ ~/.claude/ 2>&1 | head -n 15 || true\necho "=== Inspect fixture jsonl error entries ==="\ntail -n 6 ~/.claude-alt/projects/-tmp-fixture-worktree/11111111-2222-3333-4444-555555555555.jsonl | python3 -c \'\nimport sys, json\nfor line in sys.stdin:\n    d = json.loads(line)\n    print(d.get("type"), d.get("timestamp"), d.get("isApiErrorMessage"), str(d.get("message",{}).get("model")), str(d.get("message",{}).get("content"))[:160])\n\'',
      ),
      (
        'recurrence-scratch-and-claude-command-grep',
        'command grep -rn "SampleProject" ~/Desktop/projects/.scratch/ ~/.claude/ 2>/dev/null | grep -E "2026-11-22|digest|SampleProject" | head -n 20 || true',
      ),      # 回歸案例：glob 樣式自帶 `.claude/**`，接收者是家目錄。
      (
        'py-heredoc-home-glob-claude-recursive-pattern',
        "python3 - <<'PY'\nimport pathlib\nprint(list(pathlib.Path.home().glob('.claude/**/ccsi*.db')))\nPY",
      ),
      (
        'py-dash-c-home-glob-claude-variant-recursive-pattern',
        'python3 -c "import pathlib; list(pathlib.Path.home().glob(\'.claude-alt/**/*.db\'))"',
      ),      (
        'py-glob-expanduser-claude-recursive',
        'python3 -c "import glob, os; glob.glob(os.path.expanduser(\'~/.claude/**/*.db\'), recursive=True)"',
      ),
      (
        'py-glob-fstring-home-claude-recursive',
        "python3 - <<'PY'\nimport glob, os\nhome = os.path.expanduser('~')\nprint(glob.glob(f'{home}/.claude/**/*.db', recursive=True))\nPY",
      ),
      (
        'py-home-glob-pattern-keyword',
        'python3 -c "import pathlib; list(pathlib.Path.home().glob(pattern=\'.claude/**/ccsi*.db\'))"',
      ),
      (
        'py-home-glob-claude-star-wildcard',
        'python3 -c "import pathlib; list(pathlib.Path.home().glob(\'.claude*/**/*.db\'))"',
      ),      (
        'py-cd-home-relative-path-glob',
        'cd ~ && python3 -c "import pathlib; list(pathlib.Path(\'.\').glob(\'.claude/**/*.db\'))"',
      ),
      (
        'py-cd-home-heredoc-module-glob-recursive',
        "cd ~ && python3 - <<'PY'\nimport glob\nprint(glob.glob('.claude/**/*.db', recursive=True))\nPY",
      ),
    ]
    for label, cmd in bad_cases:
      with self.subTest(label=label):
        out = self.run_hook(cmd)
        self.assertTrue(bool(out), f'{label} should deny')
        data = json.loads(out)['hookSpecificOutput']
        self.assertEqual(data['permissionDecision'], 'deny')

    projects_out = json.loads(
      self.run_hook('find ~/.claude/projects -name "*.jsonl"')
    )['hookSpecificOutput']['permissionDecisionReason']
    self.assertIn('ccsi search', projects_out)
    self.assertIn('ccsi events', projects_out)
    self.assertIn('-maxdepth 2', projects_out)
    self.assertIn('-name subagents -prune', projects_out)

    py_projects_out = json.loads(
      self.run_hook("python3 - <<'PY'\nimport glob\nglob.glob('~/.claude/projects/**/*.jsonl', recursive=True)\nPY")
    )['hookSpecificOutput']['permissionDecisionReason']
    self.assertIn('ccsi search', py_projects_out)
    self.assertIn('ccsi events', py_projects_out)

  def test_known_good_and_boundary_cases_allow(self):
    good_cases = [
      ('single-file-bare-grep', 'grep -n "events" retro-store.py | head'),
      ('usr-bin-grep-recursive', '/usr/bin/grep -rn "pattern" src/'),
      ('command-grep-with-exclude', 'command grep -rn -D skip --exclude-dir={.git,projects,cache} "pattern" ~/.claude'),
      ('desktop-projects-not-blocked-for-projects-name', 'command grep -rn "Vibe coding" ~/Desktop/projects/CLAUDE.md'),
      ('shallow-find-maxdepth', 'find ~ -maxdepth 1 -name "*.md"'),
      ('specific-subdir', 'command grep -rn "lcu" ~/.claude/hooks ~/.claude/rules'),
      ('command-grep-in-var-cmd-sub', 'F=$(command grep -rl --include=*.js -E \'name: *"read"\' "$R"/)'),
      ('single-jsonl-file-grep', 'command grep -n "skill" ~/.claude/projects/-Users-x/abc.jsonl'),
      ('heredoc-body-ignored', "python3 -I - <<'PY'\n# grep -rn foo ~/.claude\nprint('ok')\nPY"),
      # 2026-11-14 trial-review 反向斷言：audit #80 grep pattern 含 /Users/<u > 但目標為具體小目錄
      (
        'grep-pattern-is-home-path-on-small-target',
        'command grep -rn "~" ~/code/.worktrees/claude-x/workflows/tests/daily-topic.mjs',
      ),
      (
        'grep-context-flag-before-home-pattern',
        'command grep -rn -C 2 "~" ~/.claude/hooks',
      ),
      # 2026-11-14 trial-review 反向斷言：audit #49 遠端雙引號 heredoc 內 Python 變數 ag = ... + "/"
      (
        'embedded-python-ag-assignment-not-search-tool',
        'ssh remote-host \'/usr/bin/python3 -I - << "PY"\nag = str(r.get("agent")) + "/" + str(r.get("protocol"))\nPY\'',
      ),
      # 2026-11-14 M11 反向斷言：內嵌 Python 讀取已知單一 .jsonl 檔案放行，且串接 cd && python3 變數賦值不誤判
      (
        'py-heredoc-single-jsonl-file-open-allow',
        "python3 - <<'PY'\nimport json\npath = '~/.claude/projects/-Users-you-code-social-info/aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee.jsonl'\nwith open(path) as f:\n  print(sum(1 for _ in f))\nPY",
      ),
      (
        'py-dash-c-single-jsonl-pathlib-allow',
        "python3 -c \"from pathlib import Path; p = Path.home() / '.claude/projects/-Users-x/11111111-1111-1111-1111-111111111111.jsonl'; print(p.exists())\"",
      ),
      (
        'py-heredoc-single-jsonl-plus-unrelated-tmp-glob-allow',
        "python3 - <<'PY'\nimport glob\nf = '~/.claude/projects/-Users-x/11111111-1111-1111-1111-111111111111.jsonl'\nprint(f, glob.glob('/tmp/scratch/*.json'))\nPY",
      ),
      (
        'py-heredoc-string-literal-mentioning-glob-not-called-allow',
        "python3 - <<'PY'\ns = 'glob.glob(\"~/.claude/projects/**/*.jsonl\")'\nprint(len(s))\nPY",
      ),
      (
        'chained-cd-py-dash-c-ag-assignment-allow',
        'cd /tmp && python3 -c \'ag = str(1) + "/"\'',
      ),
      (
        'chained-cd-py-dash-c-multiline-giant-root-assignment-allow',
        'cd /tmp && python3 -c \'\nag = "/"\nrg = "~"\nprint(ag, rg)\n\'',
      ),
      (
        'chained-cd-py-heredoc-ag-assignment-allow',
        "cd /tmp && python3 - <<'PY'\nag = str(1) + '/'\nprint(ag)\nPY",
      ),
      (
        'inert-cat-single-quoted-heredoc-allow',
        "cat > /tmp/doc.md <<'EOF'\npython3 -c 'import glob; glob.glob(\"~/.claude/projects/*.jsonl\")'\ngrep -rn foo ~/.claude\nEOF",
      ),
      (
        'bash-script-file-not-dash-c-allow',
        'bash scripts/vpn-precheck.test.sh',
      ),
      # 2026-11-21 Level-1 重驗正對照：具體子目錄 cd/for/rglob 與 ~/.claude 淺層 iterdir 皆應放行
      (
        'cd-hooks-subdir-command-grep-dot-allow',
        'cd ~/.claude/hooks && command grep -rn "extract_search_targets" .',
      ),
      (
        'for-loop-hooks-rules-command-grep-allow',
        'for d in ~/.claude/hooks ~/.claude/rules; do command grep -rl "ccsi" "$d"; done',
      ),
      (
        'py-rglob-hooks-subdir-allow',
        'python3 -c "from pathlib import Path; list(Path(\'~/.claude/hooks\').expanduser().rglob(\'*.py\'))"',
      ),
      (
        'py-project-receiver-claude-recursive-allow',
        'python3 -c "import pathlib; list(pathlib.Path(\'~/Desktop/projects/my-repo\').glob(\'.claude/**/*.md\'))"',
      ),
      (
        'py-fstring-project-claude-recursive-allow',
        'python3 -c "import glob; repo=\'/x/r\'; glob.glob(f\'{repo}/.claude/**/*.md\', recursive=True)"',
      ),
      (
        'py-project-cwd-relative-glob-allow',
        'cd ~/Desktop/projects/my-repo && python3 -c "import glob; glob.glob(\'.claude/**/*.md\', recursive=True)"',
      ),
      (
        'py-module-glob-non-recursive-allow',
        'python3 -c "import glob; print(glob.glob(\'.claude/**/*.md\'))"',
      ),
      (
        'py-home-glob-claude-subdir-recursive-allow',
        'python3 -c "import pathlib; list(pathlib.Path.home().glob(\'.claude/hooks/**/*.py\'))"',
      ),
      (
        'py-home-glob-claude-shallow-allow',
        'python3 -c "import pathlib; list(pathlib.Path.home().glob(\'.claude/*.json\'))"',
      ),
      (
        'py-shallow-iterdir-claude-root-allow',
        'python3 -c "from pathlib import Path; list(Path(\'~/.claude\').expanduser().iterdir())"',
      ),
      # 2026-11-24 retro 第 7 步：`ast.walk` 走語法樹不碰檔案系統；11-21 版把它當目錄遞迴，審計 682 誤擋同形指令。
      (
        'py-ast-walk-git-show-claude-repo-allow',
        "python3 - <<'PY'\nimport ast, subprocess\nsrc = subprocess.check_output(['git', '-C', '~/.claude', 'show', 'HEAD:hooks/code-search-root-gate.py'], text=True)\nprint(sum(1 for n in ast.walk(ast.parse(src))))\nPY",
      ),
      (
        'py-ast-walk-claude-root-string-allow',
        'python3 -c "import ast; root = \'~/.claude\'; print(len(list(ast.walk(ast.parse(\'x = 1\')))))"',
      ),
      # 自身生命週期 update 路徑：執行本測試與搜 hooks 子目錄放行
      ('self-update-test-run', 'python3 ~/.claude/hooks/code-search-root-gate.test.py'),
      ('self-update-syntax-check-self', 'python3 -m py_compile ~/.claude/hooks/code-search-root-gate.py'),
      ('self-update-hooks-grep', 'command grep -rn "extract_search_targets" ~/.claude/hooks/'),
    ]
    for label, cmd in good_cases:
      with self.subTest(label=label):
        self.assertEqual(self.run_hook(cmd), '')

  def test_historical_home_subdirectory_scans_allow(self):
    cases = {
      'fixture-case-01': '''python3 - <<'PY'
import os, json
from pathlib import Path

home = Path.home()

print("=== E. ~/.pi/agent/extensions/*.ts headers ===")
for name in ["length-resume.ts", "quota-retry.ts", "agent-state.ts"]:
    p = home / ".pi/agent/extensions" / name
    if p.exists():
        lines = p.read_text(errors="replace").splitlines()
        print(f"--- {name} ({len(lines)} lines) ---")
        for l in lines[:18]:
            print("  ", l)

print("\\n=== F. ~/.config/example-app/mods vs installed.json & frame/ ===")
happ = home / ".config/example-app"
installed = json.loads((happ / "installed.json").read_text())
mods = sorted(p.name for p in (happ / "mods").iterdir() if p.is_dir())
not_in_installed = [m for m in mods if m not in installed]
print(f"  mods total={len(mods)}, installed keys={len(installed)}, mods not in installed.json={not_in_installed}")
for m in not_in_installed:
    d = happ / "mods" / m
    files = sorted(p.name for p in d.iterdir())[:8]
    print(f"    {m}: {files}")

print("\\n=== G. ~/.agents/skills vs ~/.claude/skills & ~/.pi/agent/skills & ~/.codex/skills ===")
ag_skills = set(p.name for p in (home / ".agents/skills").iterdir())
cl_skills = set(p.name for p in (home / ".claude/skills").iterdir())
pi_skills = set(p.name for p in (home / ".pi/agent/skills").iterdir())
cx_skills = set(p.name for p in (home / ".codex/skills").iterdir())
print(f"  counts: .agents={len(ag_skills)}, .claude={len(cl_skills)}, .pi={len(pi_skills)}, .codex={len(cx_skills)}")
ag_unreferenced = sorted(ag_skills - cl_skills - pi_skills - cx_skills)
print(f"  .agents/skills not in .claude/.pi/.codex ({len(ag_unreferenced)}): {ag_unreferenced}")
# Check if ~/.claude/skills has symlinks into ~/.agents/skills
cl_to_ag = []
for p in (home / ".claude/skills").iterdir():
    if p.is_symlink() and ".agents" in os.readlink(p):
        cl_to_ag.append(p.name)
print(f"  .claude/skills symlinks into .agents ({len(cl_to_ag)}): {sorted(cl_to_ag)[:15]}")

print("\\n=== H. ~/.claude-fresh & ~/.claude-test-fresh & ~/.claude.json.bak* ===")
w27_dir = Path("/Users/example/Desktop/projects/example-repo/waves/wave27-example")
for pat in [".claude-fresh", ".claude-test-fresh", ".claude.json.bak"]:
    found = False
    for f in w27_dir.rglob("*.md"):
        if pat in f.read_text(errors="replace"):
            found = True
            break
    print(f"  {pat} mentioned: {found}")
PY''',
      'fixture-case-02': '''python3 - <<'PY'
import subprocess, re
from pathlib import Path

# 1. Search ccsi for actual Skill tool invocation or slash command usage
r = subprocess.run(["ccsi", "search", '"[Skill] example-skill"', "-k", "10"], capture_output=True, text=True)
print("=== ccsi [Skill] example-skill ===")
print(r.stdout.strip() or "(0 hits)")

r2 = subprocess.run(["ccsi", "search", '"/example-skill"', "-k", "10"], capture_output=True, text=True)
print("=== ccsi /example-skill ===")
print(r2.stdout.strip() or "(0 hits)")

# 2. Check latest skill-trigger-health or local-analysis reports under ~/code/example-repo/
si = Path.home() / "code/example-repo"
hits = []
for p in sorted(si.glob("output/**/skill-trigger*"), reverse=True)[:3]:
    txt = p.read_text(errors="replace")
    for i, line in enumerate(txt.splitlines(), 1):
        if "example-skill" in line:
            hits.append((str(p), i, line.strip()[:160]))
print("=== example-repo skill-trigger reports ===")
for h in hits[:10]:
    print(" ", h)
if not hits:
    # check ~/.claude/logs/skill-* or ~/.claude/scripts/
    r3 = subprocess.run(["command", "grep", "-rn", '"skill":"example-skill"', str(Path.home() / ".claude/logs")], capture_output=True, text=True)
    print("  ~/.claude/logs skill invoke hits:", len(r3.stdout.splitlines()))
    if r3.stdout.strip():
        print(r3.stdout[:400])

# 3. Check git log of ~/.claude/skills/example-skill
g = subprocess.run(["git", "-C", str(Path.home() / ".claude"), "log", "--oneline", "-5", "--", "skills/example-skill"], capture_output=True, text=True)
print("=== git log ~/.claude/skills/example-skill ===")
print(g.stdout.strip())
PY''',
    }
    for label, command in cases.items():
      with self.subTest(label=label):
        self.assertEqual(self.run_hook(command), '')

  def test_single_existing_file_target_is_not_a_history_root(self):
    # 邊界案例：根目錄比對放寬成 `.claude[^\s/]*` 後，
    # 一般設定檔 ~/.claude.json 也被當成歷史根目錄。搜尋單一既存一般檔案不會遞迴，放行；其餘照擋。
    home = self.temp_root / 'home'
    (home / '.claude' / 'projects').mkdir(parents=True)
    (home / '.claude-alt').mkdir()
    (home / '.claude.json').write_text('{"fixture": 1}\n', encoding='utf-8')
    (home / '.claude-linked.json').symlink_to(home / '.claude', target_is_directory=True)
    env = {'HOME': str(home)}
    allowed = {
      'grep on ~/.claude.json': "command grep -rn -i 'fixture' ~/.claude.json 2>/dev/null | head",
      'grep on $HOME/.claude.json': 'command grep -rn fixture "$HOME/.claude.json"',
      'rg on ~/.claude.json': 'rg fixture ~/.claude.json',
    }
    for label, command in allowed.items():
      with self.subTest(label=label):
        self.assertEqual(self.run_hook(command, extra_env=env), '')
    denied = {
      'directory root': 'command grep -rn fixture ~/.claude',
      'sibling config dir': 'command grep -rn fixture ~/.claude-alt',
      'missing file stays fail-closed': 'command grep -rn fixture ~/.claude-missing.json',
      'symlink to a directory': 'command grep -rn fixture ~/.claude-linked.json',
      'file next to a directory root': 'command grep -rn fixture ~/.claude.json ~/.claude',
    }
    for label, command in denied.items():
      with self.subTest(label=label):
        output = self.run_hook(command, extra_env=env)
        self.assertTrue(output)
        self.assertEqual(json.loads(output)['hookSpecificOutput']['permissionDecision'], 'deny')

  def test_recursive_grep_on_claude_root_must_skip_devices(self):
    # 邊界案例：~/.claude 根目錄可能殘留測試的具名管道
    # （seat-harness.test.py 的 watcher.pipe），grep -r 讀到沒有寫入端的 FIFO 會卡到逾時（實測 >170 秒）。
    denied = {
      'projects excluded, no -D': 'command grep -rn --exclude-dir={.git,projects,cache} "pattern" ~/.claude',
      'usr-bin grep, trailing slash': '/usr/bin/grep -rl --exclude-dir=projects foo ~/.claude/',
      'explicit -D read': 'command grep -rn --exclude-dir=projects -D read foo ~/.claude',
      'explicit --devices=read': 'command grep -rn --exclude-dir=projects --devices=read foo ~/.claude',
      'last -D wins': 'command grep -rn --exclude-dir=projects -D skip -D read foo ~/.claude',
      'cd into root then dot': 'cd ~/.claude && command grep -rn --exclude-dir=projects foo .',
      'sibling config root': 'command grep -rl --exclude-dir=projects foo ~/.claude-alt',
      'egrep recursive': 'egrep -r --exclude-dir=projects foo ~/.claude',
    }
    for label, command in denied.items():
      with self.subTest(label=label):
        output = self.run_hook(command)
        self.assertTrue(output, f'{label} should deny')
        data = json.loads(output)['hookSpecificOutput']
        self.assertEqual(data['permissionDecision'], 'deny')
        self.assertIn('-D skip', data['permissionDecisionReason'])
        self.assertIn('FIFO', data['permissionDecisionReason'])
    allowed = {
      '-D skip': 'command grep -rn -D skip --exclude-dir=projects foo ~/.claude',
      '--devices=skip': 'command grep -rn --exclude-dir=projects --devices=skip foo ~/.claude',
      '--devices skip': 'command grep -rn --exclude-dir=projects --devices skip foo ~/.claude',
      'bundled -rnD skip': 'command grep -rnD skip --exclude-dir=projects foo ~/.claude',
      'attached -Dskip': 'command grep -rn -Dskip --exclude-dir=projects foo ~/.claude',
      'cd into root with -D skip': 'cd ~/.claude && command grep -rn -D skip --exclude-dir=projects foo .',
      'specific subdirectory': 'command grep -rn foo ~/.claude/hooks',
      'rg is not grep': "rg -n -g '!projects/**' foo ~/.claude",
      'find does not read file contents': 'find ~/.claude -name projects -prune -o -name "*.md" -print',
      'non-recursive single file': 'command grep -n foo ~/.claude/settings.json',
      # 解析器把 -D 的值當成搜尋字串時，後面的家目錄字樣會被誤當成搜尋目標。
      'home-path pattern after -D skip': 'command grep -rn -D skip "~" ~/.claude/hooks',
    }
    for label, command in allowed.items():
      with self.subTest(label=label):
        self.assertEqual(self.run_hook(command), '')
    unbounded = json.loads(self.run_hook('command grep -rn "hy4" ~/.claude/'))['hookSpecificOutput']
    self.assertIn('-D skip --exclude-dir=', unbounded['permissionDecisionReason'])

  def test_home_walk_boundaries(self):
    cases = [
      # 程式碼不含 `.claude` 字樣時本 gate 不檢查；這次只縮小誤擋，不新增對整個家目錄遞迴的攔截。
      ('home-rglob-legacy-allow', 'Path.home().rglob("*.jsonl")', False),
      ('home-glob-legacy-allow', 'Path.home().glob("**/*.jsonl")', False),
      ('home-alias-glob-legacy-allow', 'home = Path.home(); pattern = "**/*.jsonl"; home.glob(pattern=pattern)', False),
      ('home-glob-claude', 'Path.home().glob(".claude/**/*")', True),
      ('claude-rglob', '(Path.home() / ".claude").rglob("*.jsonl")', True),
      ('claude-alias-rglob', 'home = Path.home(); root = home / ".claude"; root.rglob("*.jsonl")', True),
      ('claude-projects-glob', '(Path.home() / ".claude" / "projects").glob("*.jsonl")', True),
      ('claude-projects-dynamic-pattern', 'root = Path.home() / ".claude/projects"; root.glob(pattern())', True),
      ('claude-variant-walk', 'root = Path.home() / ".claude-alt" / "projects"; os.walk(root)', True),
      ('claude-variant-shallow-glob-legacy-allow', 'Path.home().glob(".claude-*/projects/*")', False),
      ('codex-history-not-exempt-from-legacy-check', 'claude = Path.home() / ".claude"; (Path.home() / ".codex/sessions").rglob("*.jsonl")', True),
      ('pi-history-not-exempt-from-legacy-check', 'claude = Path.home() / ".claude"; os.walk(Path.home() / ".pi/agent/sessions")', True),
      ('history-lookup-policy-preserved', 'glob.glob(os.path.expanduser("~/.codex/sessions/2026/11/*/*.jsonl"))', False),
      ('literal-module-home-policy-preserved', 'glob.glob("/Users/example/**/target.py", recursive=True)', False),
      ('shallow-root-discovery-policy-preserved', 'Path.home().glob(".claude*/projects")', False),
      ('mixed-roots', 'home = Path.home(); repo = home / "code/example"; repo.rglob("*.py"); (home / ".claude").rglob("*.jsonl")', True),
      ('parent-traversal', 'root = Path.home() / "code" / ".." / ".claude"; root.rglob("*.jsonl")', True),
      ('ambiguous-reassignment', 'root = Path.home() / "code"; root = Path.home() / ".claude"; root.rglob("*.jsonl")', True),
      ('home-shallow', 'Path.home().glob("*.md")', False),
      ('home-bounded-glob', 'Path.home().glob("code/example/**/*.py")', False),
      ('claude-hooks-rglob', 'root = Path.home() / ".claude/hooks"; root.rglob("*.py")', False),
      ('projects-name-in-repo', 'root = Path.home() / "code/example/projects"; root.rglob("*.py")', False),
      # 邊界案例：只對歷史目錄查狀態，glob 落在家目錄具體子目錄。
      ('nonrecursive-subdir-with-projects-stat', 'h = Path.home(); r = h / ".app/home/.config/app"; p = h / ".claude/projects"; p.exists(); sorted((r / "routing").glob("2026-11-2*.jsonl"))', False),
      ('nonrecursive-projects-glob', 'h = Path.home(); p = h / ".claude/projects"; sorted(p.glob("*"))', True),
      ('nonrecursive-claude-root-projects-pattern', 'h = Path.home(); sorted((h / ".claude").glob("projects/*/*.jsonl"))', True),
      # 送審顧問反例：未展開的環境變數不能當成具體子目錄。
      ('expandvars-unresolved-subdir', 'os.environ["D"] = ".claude/projects"; root = os.path.expandvars("$HOME/$D"); glob.glob(root + "/*")', True),
      ('nonrecursive-codex-sessions-glob', 'claude = Path.home() / ".claude/projects"; sorted((Path.home() / ".codex/sessions").glob("*/*.jsonl"))', True),
    ]
    for label, code, deny in cases:
      with self.subTest(label=label):
        command = f"python3 - <<'PY'\nimport glob, os\nfrom pathlib import Path\n{code}\nPY"
        out = self.run_hook(command)
        if deny:
          self.assertTrue(out)
          self.assertEqual(json.loads(out)['hookSpecificOutput']['permissionDecision'], 'deny')
        else:
          self.assertEqual(out, '')

  def test_retro_2026_12_10_recurrence_inputs_deny(self):
    # A retro run counted these two as "recurred after verdict"; the session record shows the gate
    # blocked both at the time, so they stay here as regression inputs rather than open misses.
    cases = [
      ('claude-star-root-find', 'find ~/.claude* -name "codex-companion.mjs" 2>/dev/null | head -n 5'),
      ('bare-recursive-grep-with-pipe', "grep -rn 'renderPanel(' src/view/*.go | grep -v _test"),
    ]
    for label, cmd in cases:
      with self.subTest(label=label):
        out = self.run_hook(cmd)
        self.assertTrue(bool(out), f'{label} should deny')
        self.assertEqual(json.loads(out)['hookSpecificOutput']['permissionDecision'], 'deny')

  def test_retro_2026_12_11_remote_root_find_allows(self):
    # A retro run counted this as a recurrence; the find runs on a remote host over ssh, which is
    # outside this local-disk gate, so it stays allowed.
    cmd = (
      "ssh -o ConnectTimeout=10 remote-host 'grep -E \"2026-01-01T00\" ~/app.jsonl | head; "
      "echo ---logs; find / -xdev -name \"service.log\" -newermt \"2026-01-01 00:00\" 2>/dev/null | head -5' 2>&1 | head -30"
    )
    self.assertEqual(self.run_hook(cmd), '')

  def test_self_lifecycle_and_pathological_audit_targets(self):
    for tool_name, target in (('Write', HOOK), ('Edit', Path(__file__).resolve())):
      with self.subTest(lifecycle=tool_name):
        self.assertEqual(self.run_hook('', tool_name=tool_name, tool_input={'file_path': str(target)}), '')
    self.assertEqual(
      self.run_hook('grep -rn "x" ~/.claude', extra_env={'CODE_SEARCH_GATE_DISABLE': '1'}),
      '',
    )
    self.assertEqual(self.run_hook('grep -rn "x" ~/.claude', tool_name='Read'), '')

    symlink_audit = self.temp_root / 'symlink-audit.jsonl'
    symlink_audit.symlink_to(self.untouched)
    out = self.run_hook('grep -rn "x" ~/.claude', extra_env={'CODE_SEARCH_GATE_AUDIT': str(symlink_audit)})
    self.assertTrue(bool(out))
    self.assertEqual(self.untouched.read_text(encoding='utf-8'), 'keep-me')

    hardlink_audit = self.temp_root / 'hardlink-audit.jsonl'
    os.link(self.untouched, hardlink_audit)
    out_hardlink = self.run_hook(
      'grep -rn "x" ~/.claude',
      extra_env={'CODE_SEARCH_GATE_AUDIT': str(hardlink_audit)},
    )
    self.assertTrue(bool(out_hardlink))
    self.assertEqual(self.untouched.read_text(encoding='utf-8'), 'keep-me')

    fifo_audit = self.temp_root / 'fifo-audit.jsonl'
    os.mkfifo(fifo_audit)
    out_fifo = self.run_hook('grep -rn "x" ~/.claude', extra_env={'CODE_SEARCH_GATE_AUDIT': str(fifo_audit)})
    self.assertTrue(bool(out_fifo))


if __name__ == '__main__':
  unittest.main()
