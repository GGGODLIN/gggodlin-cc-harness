#!/usr/bin/env python3
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parent.parent
HOOK = ROOT / 'hooks/pipestatus-zsh-gate.py'
SETTINGS = ROOT / 'hooks/hooks.json'
PASS = 0


def check(condition, message):
  global PASS
  if not condition:
    raise AssertionError(message)
  PASS += 1
  print(f'PASS: {message}')


def run_hook(command, audit, shell='/bin/zsh'):
  env = {key: value for key, value in os.environ.items() if key != 'SHELL'}
  env['PIPESTATUS_GATE_AUDIT'] = str(audit)
  if shell is not None:
    env['SHELL'] = shell
  result = subprocess.run(
    [sys.executable, str(HOOK)],
    input=json.dumps({
      'session_id': 'pipestatus-test',
      'tool_name': 'Bash',
      'tool_input': {'command': command},
    }),
    capture_output=True,
    text=True,
    env=env,
    check=False,
  )
  check(result.returncode == 0, f'hook exits zero: {command[:40]}')
  return result.stdout.strip()


def assert_deny(output, message):
  check(bool(output), message)
  data = json.loads(output)['hookSpecificOutput']
  check(data['hookEventName'] == 'PreToolUse', f'{message} uses PreToolUse')
  check(data['permissionDecision'] == 'deny', f'{message} denies execution')
  check('PIPESTATUS' in data['permissionDecisionReason'], f'{message} names PIPESTATUS')
  check('bash' in data['permissionDecisionReason'].lower(), f'{message} gives Bash alternative')


def main():
  check(HOOK.exists(), 'PIPESTATUS gate hook exists')
  temp_root = Path(tempfile.mkdtemp(prefix='pipestatus-gate-test.'))
  try:
    audit = temp_root / 'audit.jsonl'

    bad_commands = [
      'test ${PIPESTATUS[0]} -eq 1',
      'grep -q value file | head -1; [ ${PIPESTATUS[0]} -eq 0 ]',
      'cd repo && test $PIPESTATUS -eq 0',
      'echo bash; test ${PIPESTATUS[1]} -eq 0',
      "python3 - <<PY\nprint('${PIPESTATUS[0]}')\nPY",
      "# docs <<'NOPE'\ntest ${PIPESTATUS[0]} -eq 0\nNOPE",
      "cat <<EOF\ntext <<'X'\n${PIPESTATUS[0]}\nX\nEOF",
      "cat <<A <<'B'\n${PIPESTATUS[0]}\nA\nsafe ${PIPESTATUS[0]}\nB",
      "python3 - <<'PY'\nprint('${PIPESTATUS[0]}')\nPY\ntest ${PIPESTATUS[0]} -eq 0",
    ]
    for index, command in enumerate(bad_commands):
      assert_deny(run_hook(command, audit), f'outer-shell PIPESTATUS case {index + 1}')

    good_commands = [
      'grep -q value file || true',
      "bash -lc 'grep -q value file | head -1; test ${PIPESTATUS[0]} -eq 0'",
      "/bin/bash -c 'false | true; test ${PIPESTATUS[0]} -eq 1'",
      "command bash -lc 'false | true; test ${PIPESTATUS[0]} -eq 1'",
      "bash <<'EOF'\nfalse | true\ntest ${PIPESTATUS[0]} -eq 1\nEOF",
      "python3 - <<'PY'\npayload = {'command': 'printf x | cat; echo ${PIPESTATUS[0]}'}\nPY",
    ]
    for index, command in enumerate(good_commands):
      check(run_hook(command, audit) == '', f'explicit Bash or unrelated case {index + 1} stays silent')

    audit_rows = [json.loads(line) for line in audit.read_text().splitlines()]
    check(len(audit_rows) == len(bad_commands), 'audit count matches denied commands')
    check(all(row['action'] == 'deny' for row in audit_rows), 'audit records deny action')
    check(all('command' not in row and 'command_hash' not in row for row in audit_rows), 'audit stores neither command text nor command hash')
    check(all(set(row) == {'ts', 'session', 'action', 'reason', 'shell'} for row in audit_rows), 'audit row fields are ts, session, action, reason, shell')
    check(all(row.get('shell') == '/bin/zsh' for row in audit_rows), 'audit records detected outer shell')

    bash_audit = temp_root / 'bash-audit.jsonl'
    for shell in ['/bin/bash', '/opt/homebrew/bin/bash']:
      for index, command in enumerate(bad_commands):
        check(run_hook(command, bash_audit, shell) == '', f'outer bash {shell} allows PIPESTATUS case {index + 1}')
    check(not bash_audit.exists(), 'outer bash writes no deny audit')

    boundary_audit = temp_root / 'boundary-audit.jsonl'
    for label, shell in [('unset', None), ('empty', ''), ('bash-lookalike', '/usr/local/bin/bashful'), ('sh', '/bin/sh')]:
      output = run_hook(bad_commands[0], boundary_audit, shell)
      assert_deny(output, f'undetectable outer shell ({label}) still denies')
      reason = json.loads(output)['hookSpecificOutput']['permissionDecisionReason']
      check('SHELL=' in reason, f'undetectable outer shell ({label}) reason names detected SHELL')

    zsh_reason = json.loads(run_hook(bad_commands[0], temp_root / 'zsh-reason.jsonl'))['hookSpecificOutput']['permissionDecisionReason']
    check('SHELL=/bin/zsh' in zsh_reason, 'zsh deny reason names detected SHELL value')

    py_audit = temp_root / 'py-audit.jsonl'
    py_bad_commands = [
      'python3 -c \'import json; d={"id": 1}; print(f"{d.get(\\"id\\")}")\'',
      'python3 -I -c \'d={"k": "v"}; print(f"val={d[\\"k\\"]}")\'',
      'cd /tmp && /usr/bin/python3.14 -u -c \'print(f"{\\"a\\"}")\'',
      'ssh example-host "python3 -c \'import json; d={\"id\": 1}; print(f\"{d.get(\\\"id\\\")}\")\'"',
      "S=/tmp/demo; python3 -I -c '\nimport json\nrows=json.load(open(\"'$S'/demo.json\"))\nprint(f\"x={r.get(\\\"k\\\")}\")\n'",
      "S=/tmp/demo; python3 -I -Wignore -c 'p=\"'${S}'/a.json\"; print(f\"x={d[\\\"k\\\"]}\")'",
      "S=/tmp/demo; python3 -c 'p=\"'\"$S\"'/a.json\"; print(f\"x={d[\\\"k\\\"]}\")'",
      "python3 -c 'd={\"k\":1}; print('\\''v'\\'', f\"{d[\\\"k\\\"]}\")'",
      'python3 -c \'print("a\\"b"); print(\'"f\\"{\\\\\\"a\\\\\\"}\\""\')\'',
    ]
    for index, command in enumerate(py_bad_commands):
      for shell in ['/bin/zsh', '/bin/bash']:
        out = run_hook(command, py_audit, shell)
        check(bool(out), f'python -c escaped quote SyntaxError case {index + 1} ({shell}) denies')
        data = json.loads(out)['hookSpecificOutput']
        check(data['permissionDecision'] == 'deny', f'python -c case {index + 1} ({shell}) decision is deny')
        check('SyntaxError' in data['permissionDecisionReason'], f'python -c case {index + 1} ({shell}) names SyntaxError')
        check("<<'PY'" in data['permissionDecisionReason'], f'python -c case {index + 1} ({shell}) suggests heredoc')
        check('python3 script.py' in data['permissionDecisionReason'], f'python -c case {index + 1} ({shell}) keeps piped stdin usable')
        check('-I - <<' not in data['permissionDecisionReason'], f'python -c case {index + 1} ({shell}) does not force -I')

    py_good_commands = [
      'python3 -c \'print("hello \\"world\\"")\'',
      'python3 -I -c \'import json; d={"id": 1}; print(f"{d.get(\'id\' if False else \\"x\\" if False else 1)}")\'' if False else 'python3 -I -c \'import json; d={"id": 1}; print(f"{d.get(\\"id\\")}" if False else "ok")\'',
      'python3 -c \'d={"id": 1}; print(f"{d.get("id")}")\'',
      "python3 - <<'PY'\npython3 -c 'print(f\"{\\\"id\\\"}\")'\nPY",
      f'{sys.executable} {HOOK} < /dev/null',
    ]
    # Remove any syntactically invalid command from py_good_commands and test true good ones
    py_good_commands = [
      'python3 -c \'print("hello \\"world\\"")\'',
      'python3 -I -c \'d={"id": 1}; print(f"{d.get(\\"id\\" if False else "id")}")\'' if False else 'python3 -I -c \'d={"id": 1}; print(d.get("id"), "\\\"")\'',
      'python3 -c \'d={"id": 1}; print(f"{d.get("id")}")\'',
      "S=/tmp/demo; python3 -I -c 'rows=open(\"'$S'/demo.json\").read(); print(\"say \\\"OK\\\"\")'",
      'python3 -c \'print(\'"\'"\'hello world\'"\'"\'); print("say \\"OK\\"")\'',
      'python3 -c \'print("a\\"b")\'"; print(1)"',
      'bash -c "python3 -c \'print(1)\'" && echo "\'a \\" b\'"',
      'python3 -c \'print("a\\"b"); \'$DYNAMIC_STMT',
      'python3 -c \'print("ok")\'; echo \'a \\" b\'',
      "python3 - <<'PY'\n# heredoc body mentioning python3 -c 'print(f\"{\\\"id\\\"}\")'\nprint('ok')\nPY",
      f'{sys.executable} {HOOK} < /dev/null',
    ]
    for index, command in enumerate(py_good_commands):
      check(run_hook(command, py_audit, '/bin/zsh') == '', f'valid python -c or heredoc case {index + 1} stays silent')

    py_audit_rows = [json.loads(line) for line in py_audit.read_text().splitlines()]
    check(len(py_audit_rows) == len(py_bad_commands) * 2, 'py_audit count matches denied python -c commands')
    check(all(row['reason'] == 'python-c-escaped-quote-syntax-error' for row in py_audit_rows), 'py_audit records python-c reason')

    pipe_audit = temp_root / 'pipe-audit.jsonl'
    pipe_bad_commands = [
      'npx tsc --noEmit 2>&1 | tail -20',
      '.venv/bin/pytest tests/test_capture.py 2>&1 | tail -25',
      'PYTHONPATH=tests /opt/homebrew/bin/python3 -m unittest discover -s tests 2>&1 | tail -20',
      'cd /tmp/relay-kit && npm ci --ignore-scripts 2>&1 | tail -2 && npm run build 2>&1 | tail -3',
      'uv run pytest -q | head -n 30',
      'cd ~/.claude/workflows && node --test tests/daily-topic-hardening-blockers.test.mjs 2>&1 | tail -15',
      'yarn -s test:integration pending-jobs --maxWorkers=2 2>&1 | tail -25',
      'npm run -s typecheck 2>&1 | tail -5',
      'bash ~/.claude/hooks/fable-gate.test.sh | tail -n 10',
      'pytest tests/test_capture.py 2>&1 | grep -v SKIP | tail -20',
      'set +o pipefail; pytest tests/test_capture.py | tail -15',
      'claude plugin test . 2>&1 | head -n 30',
      'pnpm exec tsc --noEmit 2>&1 | tail -5; echo "tsc exit=$?"',
      'node --test tests/devin-pool-usage.test.mjs 2>&1 | command grep -E "pass|fail"',
      'node /fixture/prismantis/scripts/test.mjs 2>&1 | tail -n 15',
      'npx prettier --check src/index.ts 2>&1 | tail -1',
      'pnpm exec eslint src 2>&1 | tail -20',
      'npx stylelint "src/**/*.css" 2>&1 | head -n 20',
      'bunx biome check . 2>&1 | tail -10',
      'python3 -I session-audit.test.py 2>&1 | tail -5',
      'python3 tests/test_capture.py | head -20',
      '/opt/homebrew/bin/python3 scripts/retro_store_test.py 2>&1 | grep -E "FAIL|OK"',
      'npx -y react-doctor@latest web --no-score --json 2>&1 | tail -20',
      'herdr-app check 2>&1 | tail -3',
      # 回歸案例：變數 runner、time 前綴、大括號群組、playwright test、test-*.sh 命名。
      'PY=/opt/py/bin/python3.9; $PY -B -m unittest test_explorer test_controller 2>&1 | tail -15',
      'git rev-parse HEAD && (time npm run typecheck) 2>&1 | tail -5 && (time npm test) 2>&1 | tail -25',
      'pgrep -f "vitest|jest" >/dev/null && echo busy || { yarn test:e2e test/terms/ --maxWorkers=3 2>&1 | tail -60; }',
      'npm ci 2>&1 | tail -1 && (npx playwright test 2>&1 | tail -15)',
      'bash tests/test-skill-source.sh | tail -n 2',
      '"$PY" -m pytest -q 2>&1 | tail -20',
      '"${PY}" -m unittest discover 2>&1 | tail -5',
      'sh "tests/test-smoke.sh" | head -5',
      # 回歸案例：openspec validate、tdd-policy.mjs、pack-clean-archive.sh 接 tail。
      'cd ~/.claude && openspec validate demo-change --strict 2>&1 | tail -15; echo "validate rc=$?"',
      'MATT_TDD_ROOT=$(mktemp -d) node skills/implement/scripts/tdd-policy.mjs init --tickets "$T" 2>&1 | tail -12',
      'bash ~/.claude/skills/devin-cloud-sandbox/scripts/pack-clean-archive.sh /tmp/repo /tmp/out.tar.gz --ref abc123 2>&1 | tail -3',
      # 2026-12-22 H1 豁免的反例：同一條指令裡真的有測試被吞，或引號內容會被 shell 執行。
      "rg '(vitest|jest)' notes.md | head -3; npx vitest run | tail -5",
      "rg '(vitest|jest)' $(npx vitest run | tail -1)",
      'pnpm exec eslint $(git diff --name-only | command grep -v gen.ts) | tail -5',
      'npx eslint "$(git diff --name-only | command grep -v gen.ts)" 2>&1 | head -20',
      'npx eslint $(npx vitest run --reporter=json | tail -1)',
      "bash -c '(vitest run | tail -3)'",
      "bash -c \"rg '(vitest|jest)' notes.md; vitest run | tail -3\"",
      # 同日獨立審查找到的漏洞。
      "# grep's output follows\npytest -q | tail -3",
      'npx eslint "$(command pytest --collect-only -q | head -1)"',
      'npx eslint "$(git bisect run pytest -q | head -1)"',
      'pytest $(' * 1000 + 'printf a | head -1' + ')' * 1000,
      # 同日複審。
      "pytest -q $(cat test-files.txt | xargs pytest --collect-only -q | grep '::')",
    ]
    for index, command in enumerate(pipe_bad_commands):
      out = run_hook(command, pipe_audit, '/bin/zsh')
      check(bool(out), f'unprotected test pipe case {index + 1} denies')
      data = json.loads(out)['hookSpecificOutput']
      check(data['permissionDecision'] == 'deny', f'unprotected test pipe case {index + 1} decision is deny')
      check('pipefail' in data['permissionDecisionReason'], f'unprotected test pipe case {index + 1} names pipefail')
      check('Write/Edit' in data['permissionDecisionReason'], f'unprotected test pipe case {index + 1} names fallback')

    pipe_good_commands = [
      'set -o pipefail; npx tsc --noEmit 2>&1 | tail -20',
      'set -o pipefail; npx prettier --check src/index.ts 2>&1 | tail -1',
      'set -euo pipefail && pnpm exec eslint src 2>&1 | tail -20',
      'set -o pipefail; npx stylelint "src/**/*.css" 2>&1 | head -n 20',
      'set -o pipefail; bunx biome check . 2>&1 | tail -10',
      'npx eslint src && npx stylelint "src/**/*.css" && bunx biome check .',
      'set -euo pipefail && .venv/bin/pytest tests/test_capture.py 2>&1 | tail -25',
      "bash -lc 'npx tsc --noEmit 2>&1 | tail -20; test ${PIPESTATUS[0]} -eq 0'",
      'pytest tests/test_capture.py && tail -n 20 test.log',
      'lsof -nP -iTCP -sTCP:LISTEN 2>/dev/null | head',
      "python3 - <<'PY'\n# heredoc mentioning npx tsc --noEmit 2>&1 | tail -20\nprint('ok')\nPY",
      f'{sys.executable} {Path(__file__).resolve()}',
      'set -o pipefail; python3 -I session-audit.test.py 2>&1 | tail -5',
      'set -o pipefail; npx -y react-doctor@latest web --json 2>&1 | tail -20',
      'python3 scripts/build_index.py | tail -5',
      'python3 my_test_helper.py | tail -5',
      # 同名但不是在跑測試：安裝瀏覽器、變數指向的建置腳本、非 test 命名的檢查腳本。
      'npx playwright install chromium webkit 2>&1 | tail -3',
      'PY=/opt/py/bin/python3.9; $PY scripts/build_app.py 2>&1 | tail -5',
      'bash scripts/check-index.sh 2>&1 | tail -1',
      'set -o pipefail; (time npm test) 2>&1 | tail -25',
      '{ echo start; ls; } | tail -3',
      'bash test_smoke.sh | tail -5',
      'set -o pipefail; openspec validate demo-change --strict 2>&1 | tail -15',
      'openspec list | head -5',
      "node -p 'process.argv[1]' scripts/ui-check/check_ui.mjs | head -1",
      'node scripts/check_ui.mjs.bak | head -1',
      # 不應誤擋：測試名稱只出現在 grep／rg 的引號樣式裡，或管線其實在 `$(…)` 參數裡面。
      "command grep -nE '^\\s*\"(vitest|@vitest/[^\" ]+)\"' web/package.json | command grep -m 4 .",
      "ps -eo pid,comm | rg '(vitest|bun)$' | sort -k3nr | head -18",
      "git -C repo ls-files | command grep -E '(^|/)(eslint[^/]*|README.md)$' | head -45",
      "rg -n '^\\s*(//|/\\*)\\s*(eslint-|@ts-)' src | head -30",
      'rg -n "(eslint|prettier)-ignore" src | head -30',
      "pnpm exec eslint $(git diff --name-only -- '*.ts' | command grep -v gen.ts) && git status --short",
      'npx eslint "$(git diff --name-only | head -1)"',
      "npx eslint $(git diff --name-only | sort -u | head -20)",
    ]
    for index, command in enumerate(pipe_good_commands):
      check(run_hook(command, pipe_audit, '/bin/zsh') == '', f'protected or non-test pipe case {index + 1} stays silent')

    pipe_audit_rows = [json.loads(line) for line in pipe_audit.read_text().splitlines()]
    check(len(pipe_audit_rows) == len(pipe_bad_commands), 'pipe_audit count matches denied test pipe commands')
    check(all(row['reason'] == 'unprotected-test-pipe-tail-head' for row in pipe_audit_rows), 'pipe_audit records test-pipe reason')

    # 已知漏擋：node --import 帶獨立參數值時放行。
    # 刻意不補此特例，這裡斷言現行放行；有人修好這個洞時會轉紅，屆時把案例移進 pipe_bad_commands。
    known_gap_audit = temp_root / 'known-gap-audit.jsonl'
    known_gap = 'SEED=7 node --import ./fixture-seed.mjs --test tests/fixture.test.mjs 2>&1 | tail -8'
    check(run_hook(known_gap, known_gap_audit, '/bin/zsh') == '', 'known gap: node --import with a separate value still passes (capped, not patched)')
    # 同樣斷言現行放行的三個已知邊界案例：
    # sed 引號內的分號讓管線掃描提早結束；檔名含 pipestatus 被誤當退出碼防護；`do` 後緊接的測試不被當成指令起點。
    for gap_command, gap_label in [
      ("./bin/tsc --noEmit && ./bin/vitest run tests/demo.test.ts 2>&1 | sed -E 's/x[0-9;]*m//g' | command grep -E 'PASS|FAIL'",
       'a quoted semicolon inside sed stops the pipe scan'),
      ('cd fixture && python3 pipestatus-fixture.test.py 2>&1 | tail -5',
       'pipestatus in a test filename is mistaken for an exit-status guard'),
      ("for target in unit smoke; do /usr/bin/python3 -m unittest discover -s tests/$target -p 'test_*.py' 2>&1 | tail -3; done",
       'a test right after `do` is not treated as a command start'),
    ]:
      check(run_hook(gap_command, known_gap_audit, '/bin/zsh') == '', f'known gap: {gap_label}')
    # 已知漏擋（封頂不修）：`uv run` 與 pytest 之間的旗標讓啟動器比對認不出測試（去掉 --frozen 會被擋）。
    check(run_hook('time (uv run --frozen pytest -q tests/test_demo.py::test_smoke 2>&1 | tail -10)', known_gap_audit, '/bin/zsh') == '',
          'known gap: a flag between uv run and pytest hides the test from the launcher match')

    mask_audit = temp_root / 'mask-audit.jsonl'
    mask_bad_commands = [
      'set -o pipefail; python3 -m unittest discover -s tests 2>&1 | tail -6; ls -la',
      'npx prettier --check docs/guide.md; echo "prettier exit=$?"',
      'pytest tests/test_capture.py; true',
      'npm test 2>&1; printf "done\\n"',
      'set -o pipefail; cd ~/.claude && python3 -m pytest -q scripts/test_semble_docs_retirement.py 2>&1 | tail -3; echo "pytest exit=$?"; bash hooks/config-dir-symlink-check.test.sh 2>&1 | tail -2; echo "symlink test exit=$?"',
      'npx jest tests/api.test.ts > receipt.txt 2>&1; cat receipt.txt',
      'set -o pipefail; pnpm vitest run 2>&1 | tail -30; npx eslint src && npx prettier --check src',
      'set -o pipefail; pnpm exec tsc --noEmit | tail -5; pnpm exec eslint src',
      'python3 -I session-retro.test.py; echo "exit=$?"',
      'herdr-app check; echo done',
      'set -e; pytest tests/test_capture.py || true; echo done',
      'cd repo; set -e; pytest -q; echo done',
      # 回歸案例：else 分支、換行分隔（失敗後仍往下執行）、尾接指令後還有下一行。
      'if pgrep -f jest >/dev/null; then echo busy; else NODE_ENV=test npx jest src/a.spec.ts > ../run.log 2>&1; echo "rc=$?"; fi',
      '.venv/bin/pytest tests -v\necho "=== GREP VERIFY ==="\ncommand grep -rn PATTERN src || echo none',
      'python3 tests/seat-harness.test.py\necho "---"\ngit status --short',
      'pytest -q; echo done\ngit status --short',
      # 前一段豁免後，被當成 mask 的那一行本身是下一段檢查。
      'pytest -q || exit $?\nnpx prettier --check .\necho done',
      # 回歸案例：check_ui.mjs 與 python3 -I -W ignore / -Wignore session-retro.py validate 尾接 echo。
      'node ~/.claude/scripts/ui-check/check_ui.mjs http://localhost:4333/tier/ --out /tmp/out ; echo "EXIT=$?"',
      'python3 -I -W ignore scripts/local-analysis/session-retro.py validate --plan /tmp/plan.json --stage verify ; echo "exit=$?"',
      'python3 -I -Wignore "scripts/local-analysis/session-retro.py" validate --plan /tmp/plan.json --stage verify ; echo "exit=$?"',
      # 2026-12-22 H1 豁免的反例：累加了卻沒用它結束、被重設、在子 shell／管線／背景裡遺失，或外層又蓋掉。
      'rc=0; pytest -q || rc=1; echo done',
      'pytest -q || rc=1; echo x; rc=0; exit $rc',
      'pytest -q || rc=1; echo x; exit $other',
      'pytest -q || rc=0; echo x; exit $rc',
      'pytest -q || rc=1; echo x; ruff check; rc=$?; exit $rc',
      '(pytest -q || rc=1; echo x); exit $rc',
      'for f in a b; do rc=0; true; pytest $f || rc=1; echo $f; done; exit $rc',
      'for f in a b; do true; pytest $f || rc=1; echo $f; done | tee run.log; exit $rc',
      'cat list | while read f; do true; pytest $f || rc=1; echo $f; done; exit $rc',
      '{ true; pytest -q || rc=1; echo x; } & wait; exit $rc',
      'pytest -q || rc=1; echo "; exit $rc"',
      "bash -lc 'export A=1\nset -e\npytest -q\necho ok'; echo done",
      "bash -lc 'export A=1\npytest -q\necho mid\nset -e\necho ok'",
      "bash -lc 'set -e\nset +e\npytest -q\necho ok'",
      "printf '%s\\n' 'cd web && pytest -q; echo ok' | bash",
      "printf '%s\\n' 'cd web && pytest -q' > run.sh; echo ok; bash run.sh",
      "printf '%s\\n' 'cd web && pytest -q' > run.sh; echo ok; ./run.sh",
      "printf '%s\\n' 'cd web && pytest -q' > \"$d/run.sh\"; echo ok; \"$d/run.sh\"",
      "printf '%s\\n' 'cd web && pytest -q' > run.sh; echo ok; 'bash' run.sh",
      "printf '%s\\n' 'x && pytest -q' && pytest -q; echo ok",
      # 同日獨立審查找到的漏洞。
      "# Inspect the log (grep's output follows)\npytest -q; echo \"exit=$?\"",
      "echo ok # it's fine; printf '\npytest -q; echo done",
      "echo $'it\\'s' && rg 'x' f; pytest -q; echo 'done'",
      "printf '%s\\n' 'cd . && pytest -q; echo done' | make -f -",
      "printf '%s\\n' 'cd . && pytest -q' > Makefile; echo ok; make all",
      'rc=0; run_tests() { local rc=0; pytest -q || rc=1; echo done; }; run_tests; exit "$rc"',
      'rc=0; pytest -q || rc=1; echo done; ((rc = 0)); exit "$rc"',
      'rc=0; pytest -q || rc=1; echo done; read -r rc < s.txt; exit "$rc"',
      'rc=0; pytest -q || rc=1; echo done; printf -v rc 0; exit "$rc"',
      'rc=0; pytest -q || rc=1; echo done; [ -f summary.txt ] || exit 0; exit "$rc"',
      'rc=0; pytest -q || rc=1; echo done # TODO: save report; exit $rc',
      'rc=0; pytest -q || rc=256; echo done; exit $rc',
      'rc=0; pytest -q || rc=1; echo done; [ -f s.txt ] || exit 256; exit $rc',
      "bash -c 'MODE=ci; set -e; pytest -q && echo passed; echo done'",
      "bash -c 'MODE=ci\nset -e\n{\npytest -q\necho mid\n} || true\necho done'",
      'rc=0; pytest -q || rc=1; echo x; rc="0"; exit $rc',
      "bash -c 'MODE=ci\nset -e\nif true; then\npytest -q\necho mid\nfi || true\necho done'",
      # 同日複審：測試不在同一層 shell、共用腳本改寫狀態、群組或命令替換讓 set -e 失效、寫出的腳本用檔名直接執行。
      "rc=0; bash -c 'rc=0; pytest -q || rc=1; echo done; exit \"$rc\"'; exit \"$rc\"",
      'rc=0; pytest -q || rc=1; echo done; . ./reset-rc.sh; exit "$rc"',
      "bash -c 'MODE=ci; set -e; (pytest -q; echo done) && echo success; echo finished'",
      "bash -c 'MODE=ci\nset -e\n(pytest -q\necho done) | cat\necho finished'",
      "bash -c 'MODE=ci\nset -e\nfor f in a b; do\npytest -q $f\necho $f\ndone && echo ok\necho finished'",
      "bash -c 'MODE=ci; set -e; out=$(pytest -q 2>&1; echo \"exit=$?\"); printf \"%s\\n\" \"$out\"'",
      "bash -c 'MODE=ci; set -e; source ./disable-errexit.sh; pytest -q; echo done'",
      "bash -c 'MODE=ci; set -e; . ./disable-errexit.sh; pytest -q; echo done'",
      "printf '%s\\n' '#!/bin/bash' 'cd . && pytest -q; echo done' > bin/run-smoke; chmod +x bin/run-smoke; run-smoke",
    ]
    for index, command in enumerate(mask_bad_commands):
      out = run_hook(command, mask_audit, '/bin/zsh')
      check(bool(out), f'trailing status mask case {index + 1} denies')
      data = json.loads(out)['hookSpecificOutput']
      check(data['permissionDecision'] == 'deny', f'trailing status mask case {index + 1} decision is deny')
      check('退出碼覆蓋為 0' in data['permissionDecisionReason'], f'trailing status mask case {index + 1} explains exit code masking')
      # 仍須攔截，並提供一行能保留退出碼的寫法。
      check('可照抄' in data['permissionDecisionReason'] and 'exit $rc' in data['permissionDecisionReason'], f'trailing status mask case {index + 1} offers a copyable template')
      check('Write/Edit' in data['permissionDecisionReason'], f'trailing status mask case {index + 1} names fallback')

    mask_good_commands = [
      'set -o pipefail; python3 -m unittest discover -s tests 2>&1 | tail -6 && ls -la',
      'pytest tests/test_capture.py; rc=$?; ls -la; exit $rc',
      "bash -lc 'npx tsc --noEmit 2>&1 | tail -20; test ${PIPESTATUS[0]} -eq 0'",
      'npx prettier --check docs/guide.md',
      "python3 - <<'PY'\n# heredoc mentioning pytest tests/test_capture.py; ls -la\nprint('ok')\nPY",
      f'{sys.executable} {HOOK} < /dev/null',
      'set -o pipefail; pnpm vitest run | tail -30 && npx eslint src && npx prettier --check src',
      'pnpm exec tsc --noEmit; rc=$?; pnpm exec eslint src; exit $rc',
      'node scripts/test.mjs > test.log 2>&1; rc=$?; cat test.log; exit $rc',
      'set -e; pytest tests/test_capture.py; echo done',
      'set -euo pipefail; python3 -m unittest discover -s tests 2>&1 | tail -6; ls -la',
      'set -o errexit\nnpm test; printf "done\\n"',
      # 換行但失敗走不到下一行：已接 `|| exit`、行尾 `&&`、頂層 set -e、先存退出碼。
      'pytest -q || exit $?\necho done',
      'pytest -q &&\necho done',
      'set -e\npytest -q\necho done',
      'pytest -q\nrc=$?\necho "rc=$rc"\nexit $rc',
      'set -e\npytest -q\ncat test.log || echo "no log"',
      '# smoke tests\nset -e\npytest -q\necho done',
      'pytest -q && # only print on success\necho done',
      'node ~/.claude/scripts/ui-check/check_ui.mjs http://localhost:4333/tier/ --out /tmp/out && echo "ok"',
      'python3 -I -W ignore scripts/local-analysis/session-retro.py inventory --out /tmp/inv ; echo "done"',
      # 不應誤擋：失敗已累加進變數且最後以它結束、內層 shell 先開 set -e、測試名稱只是 printf 的文字。
      'rc=0; npx vitest run a.test.ts > t.log 2>&1 || rc=1; echo "== tsc"; npx tsc --noEmit >> t.log 2>&1 || rc=1; echo "overall_rc=$rc"; exit $rc',
      'rc=0; for f in a b; do n=$(basename $f); pnpm test $f > $n.log 2>&1 || rc=1; echo "$n: $(command grep Tests $n.log)"; done; exit $rc',
      "runner --no-sync -- bash -lc 'export PATH=\"$HOME/.bun/bin:$PATH\"\nset -e\nbun test ./cli\n(cd web && bun run build)\necho \"all green\"'",
      "{\n  printf '%s\\n' 'cd web && bunx vitest run --project dom'\n  printf '%s\\n' 'dom suite started later'\n} > notes.txt",
      "{\n  printf '%s\\n' 'cd web && bunx vitest run --project dom'\n  printf '%s\\n' 'dom suite (git 0123456). Final commits changed docs only.'\n} > \"$receipts/checks/notes.txt\"",
      'cd web || exit 1; rc=0; pytest -q > t.log 2>&1 || rc=1; echo "rc=$rc"; exit $rc',
    ]
    for index, command in enumerate(mask_good_commands):
      check(run_hook(command, mask_audit, '/bin/zsh') == '', f'non-masking trailing command case {index + 1} stays silent')

    mask_audit_rows = [json.loads(line) for line in mask_audit.read_text().splitlines()]
    check(len(mask_audit_rows) == len(mask_bad_commands), 'mask_audit count matches denied trailing-mask commands')
    check(all(row['reason'] == 'trailing-command-masks-test-exit' for row in mask_audit_rows), 'mask_audit records trailing-mask reason')

    ortrue_audit = temp_root / 'ortrue-audit.jsonl'
    ortrue_bad_commands = [
      '(claude plugin test . > out.txt 2>&1 || true) && python3 parse_results.py',
      'pytest tests/ || true',
      'npm test || :',
      'npx vitest run 2>&1 || true',
      'pytest -q ||\ntrue',
      'if [ -f report.txt ]; then cat report.txt; else pytest -q || true; fi',
    ]
    for index, command in enumerate(ortrue_bad_commands):
      out = run_hook(command, ortrue_audit, '/bin/zsh')
      check(bool(out), f'test or-true swallow case {index + 1} denies')
      data = json.loads(out)['hookSpecificOutput']
      check(data['permissionDecision'] == 'deny', f'test or-true swallow case {index + 1} decision is deny')
      check('|| true' in data['permissionDecisionReason'], f'test or-true swallow case {index + 1} names || true')
      check('Write/Edit' in data['permissionDecisionReason'], f'test or-true swallow case {index + 1} names fallback')

    # 管線末端才容錯的診斷寫法、非測試命令與保存退出碼的寫法皆放行。
    ortrue_good_commands = [
      "set -o pipefail; claude plugin test . 2>&1 | command grep -E '(fail)' || true",
      'grep -q value file || true',
      'pytest tests/; rc=$?; exit $rc',
      'pytest tests/ || exit 1',
      'pytest -q || true-fallback',
      'npx prettier --write src || true',
      'npm run build || true',
      'bash ~/.claude/skills/devin-cloud-sandbox/scripts/pack-clean-archive.sh /tmp/repo /tmp/out.tar.gz --ref abc123 || true',
    ]
    for index, command in enumerate(ortrue_good_commands):
      check(run_hook(command, ortrue_audit, '/bin/zsh') == '', f'non-swallowing or-true case {index + 1} stays silent')

    ortrue_audit_rows = [json.loads(line) for line in ortrue_audit.read_text().splitlines()]
    check(len(ortrue_audit_rows) == len(ortrue_bad_commands), 'ortrue_audit count matches denied or-true commands')
    check(all(row['reason'] == 'test-or-true-swallow' for row in ortrue_audit_rows), 'ortrue_audit records or-true reason')

    timeout_audit = temp_root / 'timeout-audit.jsonl'
    piped_timeout = "printf 'x\\n' | timeout 60 ./bin/worker --text-only 2>&1 | cut -c1-300 | head -5"
    os.environ['PIPESTATUS_TIMEOUT_PATH'] = '/nonexistent'
    try:
      out_timeout = run_hook('timeout 15 python3 probe.py', timeout_audit, '/bin/bash')
      check(bool(out_timeout), 'missing gnu timeout denies when timeout not in PATH')
      timeout_data = json.loads(out_timeout)['hookSpecificOutput']
      check(timeout_data['permissionDecision'] == 'deny', 'missing gnu timeout decision is deny')
      check('轉入背景繼續執行' in timeout_data['permissionDecisionReason'], 'missing gnu timeout explains foreground vs process kill difference')
      out_piped = run_hook(piped_timeout, timeout_audit, '/bin/bash')
      check(bool(out_piped), 'missing gnu timeout after a single pipe denies')
      check('timeout' in json.loads(out_piped)['hookSpecificOutput']['permissionDecisionReason'], 'piped timeout reason names timeout')
      # A retro run: the script body is written by a heredoc and run with bash, so the
      # bare timeout sits in data the hook skips; all four mutation runs exited 127. Known gap, pinned so a fix flips it.
      heredoc_script_timeout = (
        "cat > /tmp/mut.sh <<'EOF'\n#!/bin/bash\nrun() {\n"
        "  out=$(timeout 120 bun test test/policy.test.ts 2>&1); rc=$?\n  echo \"== $1 rc=$rc\"\n}\nrun fixed\nEOF\n"
        "bash /tmp/mut.sh"
      )
      check(run_hook(heredoc_script_timeout, timeout_audit, '/bin/bash') == '',
            'KNOWN GAP: timeout inside a heredoc-written script run by bash is not denied')
      # Retro follow-up: timeout only as sed script text is allowed; anything the shell could run stays denied.
      sed_allowed = [
        # The real mis-block.
        "sed -i '' \"s/out=\\$(timeout 120 bun test/out=\\$(perl -e 'alarm 150; exec @ARGV' bun test/\" /tmp/mut.sh"
        " && command grep -n perl /tmp/mut.sh && bash /tmp/mut.sh",
        "sed -E 's/(timeout 120 bun)/x/' file.sh",
        "/usr/bin/sed -n '/(timeout 5 ls/p' notes.txt",
      ]
      for index, command in enumerate(sed_allowed):
        check(run_hook(command, timeout_audit, '/bin/bash') == '', f'timeout only inside sed script is allowed {index + 1}')
      sed_still_denied = [
        "sed \"s/a/$(timeout 5 date)/\" file",
        "sed 's/a/b/' file; timeout 5 ls",
        "sed 's/a/b/' file | timeout 5 cat",
        "bash -c \"sed 's/a/b/' f; timeout 5 ls\"",
        "xargs sed 's/(timeout 5 x/y/' < list",
        "LC_ALL=C sed 's/(timeout 5 x/y/' f",
        "\"sed\" 's/(timeout 5 x/y/' f",
        "sed 's/(timeout 5 x/y/' f <<'EOF'\nbody\nEOF",
        "sed \"s/a/b\n$(timeout 5 x)/\" f",
        "gsed 's/(timeout 5 x/y/' f",
        "sed 's/a/b/' \"$(timeout 5 x)\"",
        "sed 's/a/b/' f && (timeout 5 x)",
        "sed \"s/a/b/;$(timeout 5 x)\" f",
        "sed 's/x/y/' <(timeout 5 x)",
        # Adversarial review (Codex seat): a multi-line single quote must keep the old deny, as the header states.
        "sed 's/a/\n(timeout 5 x/' /dev/null",
        "alias sed=sh\nsed -c '(timeout 5 x)'",
        "sed() { bash -c \"$1\"; }; sed '(timeout 5 x)'",
        "function sed { sh -c \"$1\"; }; sed '(timeout 5 x)'",
      ]
      for index, command in enumerate(sed_still_denied):
        out = run_hook(command, timeout_audit, '/bin/bash')
        check(bool(out) and json.loads(out)['hookSpecificOutput']['permissionDecision'] == 'deny',
              f'timeout reachable by the shell near sed stays denied {index + 1}')
    finally:
      os.environ.pop('PIPESTATUS_TIMEOUT_PATH', None)
    fake_bin = temp_root / 'fake-bin'
    fake_bin.mkdir()
    fake_timeout = fake_bin / 'timeout'
    fake_timeout.write_text('#!/bin/sh\nexit 0\n')
    fake_timeout.chmod(0o755)
    os.environ['PIPESTATUS_TIMEOUT_PATH'] = str(fake_bin)
    try:
      check(run_hook(piped_timeout, timeout_audit, '/bin/bash') == '', 'piped timeout stays silent when timeout is on PATH')
    finally:
      os.environ.pop('PIPESTATUS_TIMEOUT_PATH', None)

    # 效能回歸案例：重疊的 regex 分支讓這幾種長指令讓 hook 卡超過 3 秒；每次 Bash 呼叫都會等這支 hook。
    slow_audit = temp_root / 'slow-audit.jsonl'
    long_inputs = [
      'time env ' + ' '.join(f'FLAG_{i}="on"' for i in range(22)) + ' printf ok\n:',
      'time pytest -q' + ' | cat' * 22 + '\n:',
      'pytest -q' + ' | cat' * 22 + '\n:',
      'env ' + ' '.join(f'FLAG_{i}="on"' for i in range(22)) + ' printf ok | timeout_wrapper\n:',
      'python3 -W ' * 60 + 'ignore -c "pass"',
      "python3 -c ''${ " * 60,
    ]
    for index, command in enumerate(long_inputs):
      started = time.monotonic()
      run_hook(command, slow_audit, '/bin/zsh')
      check(time.monotonic() - started < 2.0, f'long input case {index + 1} returns within 2 seconds')

    # 回歸案例：npm --prefix test、bash wrapper node --test、pnpm install 與 e2e runner 接 pipe。
    retro20_audit = temp_root / 'retro20-audit.jsonl'
    for idx, bad_cmd in enumerate([
      'npm --prefix /tmp/wt-demo test 2>&1 | tail -n 30 || true',
      "bash /tmp/stryker-demo/run-node.sh node --test --test-reporter=tap scripts/readme.test.mjs | grep -E '^(ok|not ok)'",
      'pnpm install --frozen-lockfile 2>&1 | tail -15',
      'node /tmp/scratch/run-sample-e2e.cjs /tmp/e2e.log | tail -1',
      'node scripts/e2e-smoke.mjs 2>&1 | tail -n 25',
      'node e2e.mjs | head -n 10',
      'yarn --cwd /tmp/app test | head -n 20',
      'npm --prefix=/tmp/wt-demo test || true',
    ], 1):
      out = run_hook(bad_cmd, retro20_audit, '/bin/bash')
      check(out != '', f'retro20 known-bad case {idx} denies')
      if out:
        payload = json.loads(out)
        check(payload['hookSpecificOutput']['permissionDecision'] == 'deny', f'retro20 known-bad case {idx} decision is deny')

    for idx, good_cmd in enumerate([
      'set -o pipefail; npm --prefix /tmp/wt-demo test 2>&1 | tail -n 30',
      "set -o pipefail; bash /tmp/stryker-demo/run-node.sh node --test scripts/readme.test.mjs | grep -E '^(ok|not ok)'",
      'set -o pipefail; pnpm install --frozen-lockfile 2>&1 | tail -15',
      'bash ~/.claude/scripts/x-search.sh "query" 2>&1 | head -n 50',
      'pnpm install --frozen-lockfile || true',
      'node scripts/print-summary.cjs | tail -n 5',
      'node scripts/free2edit.mjs | tail -n 5',
    ], 1):
      check(run_hook(good_cmd, retro20_audit, '/bin/bash') == '', f'retro20 known-good case {idx} stays silent')

    # 邊界案例（只縮誤擋）：查版本／說明不跑測試，接 `|| true` 不算吞錯；
    # ssh／bash -c 外層雙引號內的 `\"` 到遠端已是 `"`，還原後 AST 可解析就不該擋。
    narrowed_audit = temp_root / 'narrowed.jsonl'
    for idx, good_cmd in enumerate([
      'python3 -m pytest --version || true',
      "cat <<'SH' > run.sh\nset -uo pipefail\npython3 -m pytest --version || true\nSH\ncat <<'EOF' > b.txt\nx\nEOF",
      'pytest -V || :',
      'python3 -m pytest --version 2>&1 || true',
      'ssh remote-host "for d in $J/e2-*; do python3 -c \'import json,sys; d=json.load(open(sys.argv[1])); print(json.dumps(d.get(\\"evals\\"))[:300])\' \\$d/result.json 2>/dev/null; done"',
      'bash -c "python3 -c \'print(\\"ok\\")\'"',
      # 邊界反例：舊版放行的合法指令，新版不可改成擋（前一行雙引號字串跨行）。
      "echo \"phase\ntwo\"; python3 -c 'if True:\n    # literal \\\\\\\" \\\n    pass'",
    ], 1):
      check(run_hook(good_cmd, narrowed_audit, '/bin/bash') == '', f'c8 narrowed known-good case {idx} stays silent')
    for idx, bad_cmd in enumerate([
      'python3 -m pytest tests/ || true',
      # 第一段查版本被豁免後，迴圈仍要找到第二段真正跑測試的 `|| true`。
      'python3 -m pytest --version || true; python3 -m pytest tests/ || true',
      # 邊界反例：以下都會讓真錯誤被放行，必須照舊版擋下。
      'npx vitest --help || true',
      "node --test --test-name-pattern 'prints --version output' tests/ || true",
      'python3 tests/test_api.py --version || true',
      "bash -c \"python3 -c 'print(\\\"ok)'\"",
      "out=\"$(n=$((1 + 2)); python3 -c 'print(\\\"ok\\\")')\"",
      "out=\"$( (:); python3 -c 'print(\\\"ok\\\")')\"",
      "echo \"phase\ntwo\"; python3 -c 'print(\\\"ok\\\")'",
      "ssh remote-host \"python3 -c 'print(\\\"$(printf a)\\\")'\"",
      "echo \"` python3 -c 'print(d.get(\\\"k\\\"))'`\"",
      "echo \"$(cat <(python3 -c 'print(\\\"k\\\")'))\"",
      'pytest -x --maxfail=1 tests/test_versioning.py || true',
      'node --version\nnpm --prefix /tmp/app test\nnode --test /tmp/app/scripts/*.test.mjs 2>&1 || true',
      "python3 -c 'print(f\"{d[\\\"k\\\"]}\")'",
      'ssh remote-host "python3 -c \'print(f\\"{d[\\\\\\"k\\\\\\"]}\\")\'"',
      'echo "H=$(python3 -c \'print(urllib.request.urlopen(\\"http://h/x\\").status)\' 2>&1)"',
    ], 1):
      out = run_hook(bad_cmd, narrowed_audit, '/bin/bash')
      check(out != '' and json.loads(out)['hookSpecificOutput']['permissionDecision'] == 'deny', f'c8 narrowed known-bad case {idx} still denies')

    # 只列測試名稱或已將退出碼存入變數，不算吞錯。
    h1_audit = temp_root / 'h1-narrowed.jsonl'
    for idx, good_cmd in enumerate([
      'cargo test -- --list | head -20',
      'cargo test --workspace -- --list --ignored 2>&1 | tail -5',
      'cargo test -- --list; echo done',
      "rc=0; pytest tests > log.txt 2>&1 || rc=$?; printf 'exit %s\\n' \"$rc\"; grep -c FAIL log.txt",
      'rc=0; python3 -m unittest > u.log 2>&1 || rc=$?; echo "rc=$rc"',
      # deny 訊息給的照抄範本本身必須過得了這道 gate。
      'pytest tests > log 2>&1; rc=$?; echo "exit=$rc"; command grep -c FAIL log; exit $rc',
    ], 1):
      check(run_hook(good_cmd, h1_audit, '/bin/bash') == '', f'h1 narrowed known-good case {idx} stays silent')
    for idx, bad_cmd in enumerate([
      'cargo test | tail -5',
      'cargo test -- --nocapture | tail -5',
      'cargo test -- --exact list | head',
      'pytest -- --list | tail',
      'pytest tests; echo done',
      'pytest tests || echo $?; echo done',
      'pytest a || rc=$?; pytest b; echo done',
      'pytest tests | tail -5',
    ], 1):
      out = run_hook(bad_cmd, h1_audit, '/bin/bash')
      check(out != '' and json.loads(out)['hookSpecificOutput']['permissionDecision'] == 'deny', f'h1 narrowed known-bad case {idx} still denies')

    # 保留 audit 誤擋的命令結構，縮短專案路徑與 heredoc 內無關資料。
    retro_good_commands = {
      1: 'S=/fixture/scripts/local-analysis; python3 -I $S/session-retro.py stage-args --help; echo ---; python3 -I $S/session-retro.py validate --help; echo ---; wc -l /fixture/workflows/retro-workflow.js',
      2: '''EXP=/fixture/experiment
cat <<'EOF' > "$EXP/run-verify.sh"
set -uo pipefail
cat <<'CFG' > config.mjs
export default {};
CFG
./node_modules/.bin/vitest run tests/example.test.ts > test.log 2>&1
 echo "test_rc=$?" >> results.txt
EOF
chmod +x "$EXP/run-verify.sh"''',
      3: '''set -euo pipefail
cat > "$FIRST/run_quality.sh" <<'EOF'
timeout 2100 worker --model demo
EOF
chmod +x "$FIRST/run_quality.sh"
cat > "$SECOND/run_bf1.sh" <<'EOF'
timeout 2100 worker --model demo
EOF
chmod +x "$SECOND/run_bf1.sh"''',
      4: '''repo='/fixture/dashboard'
cd "$repo" || exit
export PATH="/fixture/bin:$PATH"
pnpm exec vitest --help | command grep -Ei 'cache|configLoader|related|maxWorkers'
git -C "$repo" ls-files '*overview*test.ts' | command grep -E 'overview|prediction' ''',
      5: r'''python3 - <<'PY'
case = {"command": "python3 -c 'f=open(\"usage.jsonl\",\"rb\"); print(f.read())'"}
placeholder = "<<RULE_SITE>>"
runner = r"""
python3 - <<'PY'
print('fixture')
PY
python3 /fixture/scripts/brief_lint.py --strict /fixture/briefs''',
      6: r'''python3 - <<'PY'
placeholder = "<<RULE_SITE>>"
case = {"command": "python3 -c 'import glob,json; fs=glob.glob(\"config/*.json\"); print(f\"checked {len(fs)}\")'"}
runner = r"""
python3 - <<'PY'
print('audit')
PY
python3 /fixture/scripts/brief_lint.py --strict /fixture/briefs''',
    }
    retro_audit = temp_root / 'retro25-audit.jsonl'
    os.environ['PIPESTATUS_TIMEOUT_PATH'] = '/nonexistent'
    try:
      for audit_line, command in retro_good_commands.items():
        check(run_hook(command, retro_audit) == '', f'regression fixture {audit_line} stays silent')

      for command in [
        'pytest -h 2>&1 | head -10',
        'vitest --version; echo done',
        'npx vitest --help | grep -i timeout; pytest -h | tail -5',
        'tee -a notes.txt <<-"DOC"\n\tpytest -q | tail -5\n\ttext <<\n\tDOC',
        "node - <<'JS' > log\nconst example = `\npytest -q | tail -5\ninclude << literal\n`;\nJS",
        'cat <<\'DOC\' > notes\npytest -q | tail -5\nDOC\ntrue',
        # 舊版把資料裡的 pipefail 算成 guard，這次保留該放行結果。
        "cat <<'DOC' > notes\nset -o pipefail\nDOC\npytest -q | tail -5",
        "cat <<'SH' > \"$DIR/run.sh\"\ntimeout 15 python3 probe.py\nSH\nchmod +x \"$DIR/run.sh\"\nbash -n \"$DIR/run.sh\" && echo syntax-ok",
        # regression fixture：續行裡的變數路徑是 cp 的參數，不是指令。
        "cat > \"$DIR/run.sh\" <<'EOF'\ntimeout 15 python3 probe.py\nEOF\ncp \\\n   \"$SRC/a.py\" \"${SRC}/b.py\" \"$DIR/\"",
        # regression fixture：後面 heredoc 的資料內文不算前一段寫出檔案的後續指令。
        "cat > \"$A/r1.sh\" <<'EOF'\ntimeout 15 python3 probe.py\nEOF\ncat > \"$B/r2.sh\" <<'EOF'\nPROMPT=$(cat \"briefs/a.md\")\nEOF\nchmod +x \"$B/r2.sh\"",
        # bootstrap、update 和 recovery 的命令形狀只交給 hook 判讀。
        f'test -x {HOOK} && test -r {SETTINGS}',
        f'cat > {HOOK} <<\'PY\'\n# Example << operator\npytest -q | tail -5\nPY',
        f'{sys.executable} -m py_compile {HOOK} {Path(__file__).resolve()}',
        f'{sys.executable} {HOOK} < /dev/null',
      ]:
        check(run_hook(command, retro_audit) == '', f'query, data, or lifecycle fixture stays silent: {command.splitlines()[0]}')
      check(not retro_audit.exists(), 'permitted regression inputs write no audit')

      data_doc = "cat <<'DOC' > notes\npytest -q | tail -5\nDOC\n"
      for command, reason in [
        (data_doc + 'pytest -q | tail -5', 'unprotected-test-pipe-tail-head'),
        (data_doc + 'pytest -q | head -5', 'unprotected-test-pipe-tail-head'),
        (data_doc + 'pytest -q | grep FAIL', 'unprotected-test-pipe-tail-head'),
        (data_doc + 'pytest -q; echo done', 'trailing-command-masks-test-exit'),
        (data_doc + 'pytest -q || true', 'test-or-true-swallow'),
        (data_doc + 'timeout 15 python3 probe.py', 'missing-gnu-timeout-command'),
        ("cat <<'SH' > $DIR/run.sh\ntimeout 15 python3 probe.py\nSH\nfor x in 1 2; do bash \"${DIR}/run.sh\" $x; done", 'missing-gnu-timeout-command'),
        ("tee <<'SH' run.sh\npytest -q | tail -5\nSH\nbash -n ./run.sh && source ./run.sh", 'unprotected-test-pipe-tail-head'),
        ('pytest -k help | tail -5', 'unprotected-test-pipe-tail-head'),
        ('pytest -k "--help"; echo done', 'trailing-command-masks-test-exit'),
        ('pytest -k --help || true', 'test-or-true-swallow'),
        ('pytest -- --help | tail -5', 'unprotected-test-pipe-tail-head'),
        ('vitest --help; pytest -q; echo done', 'trailing-command-masks-test-exit'),
        ('vitest --help | grep foo; pytest -q | tail -5', 'unprotected-test-pipe-tail-head'),
        ('vitest --help || true; pytest -q || true', 'test-or-true-swallow'),
        ('python3 tests/test_api.py --help; echo done', 'trailing-command-masks-test-exit'),
        ('npm run test -- --help | head -10', 'unprotected-test-pipe-tail-head'),
        # 2026-11-26 對抗覆核反例：寫出的腳本經變數、cd、群組管線或命令替換間接執行，舊版擋、新版不可放行。
        ("tee run.sh <<'SH' > /dev/null\npytest -q | tail -5\nSH\nscript=run\nbash \"$script.sh\"", 'unprotected-test-pipe-tail-head'),
        ("cat <<'SH' > scripts/run.sh\npytest -q | tail -5\nSH\ncd scripts && bash run.sh", 'unprotected-test-pipe-tail-head'),
        ("{\ncat <<'SH' > /dev/stdout\npytest -q | tail -5\nSH\n} | bash", 'unprotected-test-pipe-tail-head'),
        ("script=$(\ncat <<'SH' > /dev/stdout\npytest -q | tail -5\nSH\n)\neval \"$script\"", 'unprotected-test-pipe-tail-head'),
        ("cat <<-'SH' > scripts/run.sh\n\tpytest -q | tail -5\n\tSH\ncd scripts && zsh run.sh", 'unprotected-test-pipe-tail-head'),
        ("cat <<'SH' > run.sh\npytest -q | tail -5\nSH\n. ./run.sh", 'unprotected-test-pipe-tail-head'),
        ("cat <<'SH' > \"$DIR/a.sh\"\npytest -q | tail -5\nSH\nf=\"$DIR/a.sh\"; \"$f\"", 'unprotected-test-pipe-tail-head'),
        ("(\ncat <<'SH' > run.sh\npytest -q | tail -5\nSH\n)", 'unprotected-test-pipe-tail-head'),
        ("cat <<'SH' > \"$DIR/run.sh\"\npytest -q | tail -5\nSH\ncd \"$DIR\" && \\\n  ./run.sh", 'unprotected-test-pipe-tail-head'),
        ("cat <<'SH' > \"$DIR/a.sh\"\npytest -q | tail -5\nSH\ncat <<'SH' > \"$DIR/b.sh\"\necho data\nSH\nbash \"$DIR/b.sh\"", 'unprotected-test-pipe-tail-head'),
        ("cat <<'SH' > ~/bin/runme\npytest -q | tail -5\nSH\nchmod +x ~/bin/runme && runme", 'unprotected-test-pipe-tail-head'),
        # 2026-11-26 送審顧問反例：後面的 Python heredoc 是程式，會執行前面寫出的腳本。
        ("cat <<'SH' > run.sh\npytest -q | tail -5\nSH\npython3 - <<'PY'\nimport subprocess\nsubprocess.run(['bash', 'run.sh'])\nPY", 'unprotected-test-pipe-tail-head'),
        # 2026-11-26 第二輪對抗覆核反例：絕對路徑 shell 執行寫出的檔案、重新定義消費端名稱。
        ("cat <<'RUN' > case.script\npytest -q 2>&1 | grep FAIL\nRUN\nenv /bin/sh c[a]se.script", 'unprotected-test-pipe-tail-head'),
        ("tee case.script <<'RUN' > /dev/null\npytest -q 2>&1 | grep FAIL\nRUN\ncommand /bin/bash c[a]se.script", 'unprotected-test-pipe-tail-head'),
        ("cat <<'RUN' > case.script\npytest -q 2>&1 | grep FAIL\nRUN\nnice /bin/zsh -f -s < c[a]se.script", 'unprotected-test-pipe-tail-head'),
        ("cat <<'RUN' > case.script\npytest -q 2>&1 | grep FAIL\nRUN\nprintf '%s\\n' c[a]se.script | xargs /bin/sh", 'unprotected-test-pipe-tail-head'),
      ] + [
        (f"{definition}\n{opener} <<'RUN' > consumer.log\npytest -q 2>&1 | grep FAIL\nRUN\ncommand cat con[s]umer.log", 'unprotected-test-pipe-tail-head')
        for definition, opener in (
          ('function cat { /bin/sh; }', 'cat'),
          ('tee() { /bin/sh; }', 'tee'),
          ('function python3 { /bin/sh; }', 'python3 -'),
          ("alias node='/bin/sh'", 'node -'),
        )
      ] + [
        ("cat <<'SH' > \"$D/t.sh\"\npytest -q | tail -5\nSH\nfind \"$D\" -name '*.sh' -exec {} \\;", 'unprotected-test-pipe-tail-head'),
        ("cat <<'DOC' | bash\npytest -q | tail -5\nDOC", 'unprotected-test-pipe-tail-head'),
        ("cat <<DOC\npytest -q | tail -5\nDOC", 'unprotected-test-pipe-tail-head'),
        ("cat <<'DOC'\npytest -q | tail -5\nDOC_MISSING", 'unprotected-test-pipe-tail-head'),
        ("bash -s <<'SH'\ncat <<'DOC'\npytest -q | tail -5\nDOC\nSH", 'unprotected-test-pipe-tail-head'),
      ] + [
        (f"{consumer} <<'SH' > run.log\npytest -q | tail -5\nSH", 'unprotected-test-pipe-tail-head')
        for consumer in ('bash', 'sh', 'zsh', 'ssh host', 'eval', 'source /dev/stdin')
      ]:
        output = run_hook(command, retro_audit)
        check(bool(output), f'boundary fixture produces a denial: {command.splitlines()[0]}')
        decision = json.loads(output)['hookSpecificOutput']
        check(decision['permissionDecision'] == 'deny', f'boundary fixture denies: {command.splitlines()[0]}')
        check(json.loads(retro_audit.read_text().splitlines()[-1])['reason'] == reason, f'boundary fixture records {reason}')
    finally:
      os.environ.pop('PIPESTATUS_TIMEOUT_PATH', None)

    settings = json.loads(SETTINGS.read_text())
    bash_hooks = [
      hook.get('command', '')
      for entry in settings['hooks']['PreToolUse']
      if entry.get('matcher') == 'Bash'
      for hook in entry.get('hooks', [])
    ]
    check(any('pipestatus-zsh-gate.py' in command for command in bash_hooks), 'settings wire PIPESTATUS gate to PreToolUse Bash')
  finally:
    shutil.rmtree(temp_root, ignore_errors=True)

  print(f'All {PASS} checks passed.')


if __name__ == '__main__':
  main()
