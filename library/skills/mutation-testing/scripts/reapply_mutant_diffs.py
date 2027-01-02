#!/usr/bin/env python3
# 本檔在契約測試底下：python3 ~/.claude/skills/mutation-testing/scripts/tests/reapply-mutant-diffs.test.py
"""Re-apply survived-mutant diffs to a clean copy and rerun the tests.

A survivor only means "the tests missed this change" if the tests actually ran against
the mutated code. Tools that link test directories back to the original tree can report
survivors the tests would in fact catch. Applying each diff by hand to a fresh copy and
rerunning the target tests tells real survivors (tests stay green) from false ones
(tests go red).

A nonzero exit alone does not prove the tests caught the change: a mistyped test name or
a diff that broke the syntax when re-applied exits nonzero too. So the tests must first
pass on an unmodified copy, and a red run without a failed assertion is reported as ERROR
with its message, to be read before it counts as a false survivor.

mutmut's `show` output uses function-relative line numbers and reflowed indentation, so
`patch` cannot apply it; this matches the single removed line's text instead and skips
diffs that are multi-line or whose text occurs more than once.

Usage: reapply_mutant_diffs.py --src DIR --target REL --test-cmd "CMD" DIFF [DIFF ...]
Writes only into temporary directories it removes.
"""
import argparse
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile


def changed_lines(diff_text):
    lines = diff_text.splitlines()
    minus = [l[1:] for l in lines if l.startswith('-') and not l.startswith('---')]
    plus = [l[1:] for l in lines if l.startswith('+') and not l.startswith('+++')]
    return minus, plus


def run_tests(src, target, text, test_cmd):
    work = tempfile.mkdtemp()
    try:
        shutil.copytree(src, work, dirs_exist_ok=True)
        with open(os.path.join(work, target), 'w', encoding='utf-8') as fh:
            fh.write(text)
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
        run = subprocess.run(shlex.split(test_cmd), cwd=work, env=env, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, encoding='utf-8', errors='replace')
        return run.returncode, run.stdout
    finally:
        shutil.rmtree(work, ignore_errors=True)


def assertion_failed(rc, output):
    unittest_summary = re.search(r'^FAILED \((.*)\)$', output, re.M)
    if unittest_summary:
        return bool(re.search(r'(?<!expected )failures=', unittest_summary[1]))
    # pytest exits 1 only when collected tests ran and failed; 2 to 5 mean it never got that far.
    return rc == 1 and bool(re.search(
        r'\bAssertionError\b|^E\s+(assert\b|Failed:)|^FAILED .* - (assert\b|Failed:)', output, re.M))


def print_evidence(output):
    lines = [l.strip() for l in output.splitlines() if l.strip()]
    telling = [l for l in lines if re.match(r'(FAIL|FAILED|ERROR):? |E  |[\w.]*(Error|Exception)\b', l)]
    for line in telling[:4] or lines[-4:]:
        print(f'    {line[:200]}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', required=True, help='clean project directory (not modified)')
    ap.add_argument('--target', required=True, help='mutated file, relative to --src')
    ap.add_argument('--test-cmd', required=True, help='command run inside the copy, e.g. "python3 -m unittest tests.test_x"')
    ap.add_argument('diffs', nargs='+')
    a = ap.parse_args()
    original = open(os.path.join(a.src, a.target), encoding='utf-8').read()
    rc, output = run_tests(a.src, a.target, original, a.test_cmd)
    if rc != 0:
        print(f'BASELINE test_exit={rc}: the tests fail on unmodified code, so no diff was tried')
        print_evidence(output)
        sys.exit(2)
    real = false = error = skipped = 0
    for path in a.diffs:
        name = os.path.basename(path)
        minus, plus = changed_lines(open(path, encoding='utf-8').read())
        if len(minus) != 1 or len(plus) != 1:
            print(f'{name}: SKIP multi-line diff')
            skipped += 1
            continue
        old, new = minus[0].strip(), plus[0].strip()
        count = original.count(old)
        if count != 1:
            print(f'{name}: SKIP {count} matches for {old!r}')
            skipped += 1
            continue
        rc, output = run_tests(a.src, a.target, original.replace(old, new, 1), a.test_cmd)
        verdict = 'REAL' if rc == 0 else 'FALSE' if assertion_failed(rc, output) else 'ERROR'
        real += verdict == 'REAL'
        false += verdict == 'FALSE'
        error += verdict == 'ERROR'
        print(f'{name}: {verdict} test_exit={rc} {old!r} -> {new!r}')
        if rc != 0:
            print_evidence(output)
    print(f'checked={real + false + error} real={real} false={false} error={error} skipped={skipped}')


if __name__ == '__main__':
    main()
