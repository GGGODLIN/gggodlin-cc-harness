#!/usr/bin/env python3
"""Re-apply survived-mutant diffs to a clean copy and rerun the tests.

A survivor only means "the tests missed this change" if the tests actually ran against
the mutated code. Tools that link test directories back to the original tree can report
survivors the tests would in fact catch. Applying each diff by hand to a fresh copy and
rerunning the target tests tells real survivors (tests stay green) from false ones
(tests go red).

mutmut's `show` output uses function-relative line numbers and reflowed indentation, so
`patch` cannot apply it; this matches the single removed line's text instead and skips
diffs that are multi-line or whose text occurs more than once.

Usage: reapply_mutant_diffs.py --src DIR --target REL --test-cmd "CMD" DIFF [DIFF ...]
Writes only into temporary directories it removes.
"""
import argparse
import os
import shlex
import shutil
import subprocess
import tempfile


def changed_lines(diff_text):
    lines = diff_text.splitlines()
    minus = [l[1:] for l in lines if l.startswith('-') and not l.startswith('---')]
    plus = [l[1:] for l in lines if l.startswith('+') and not l.startswith('+++')]
    return minus, plus


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', required=True, help='clean project directory (not modified)')
    ap.add_argument('--target', required=True, help='mutated file, relative to --src')
    ap.add_argument('--test-cmd', required=True, help='command run inside the copy, e.g. "python3 -m unittest tests.test_x"')
    ap.add_argument('diffs', nargs='+')
    a = ap.parse_args()
    original = open(os.path.join(a.src, a.target), encoding='utf-8').read()
    real = false = skipped = 0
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
        work = tempfile.mkdtemp()
        try:
            shutil.copytree(a.src, work, dirs_exist_ok=True)
            with open(os.path.join(work, a.target), 'w', encoding='utf-8') as fh:
                fh.write(original.replace(old, new, 1))
            env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
            rc = subprocess.run(shlex.split(a.test_cmd), cwd=work, capture_output=True, env=env).returncode
        finally:
            shutil.rmtree(work, ignore_errors=True)
        verdict = 'REAL' if rc == 0 else 'FALSE'
        real += rc == 0
        false += rc != 0
        print(f'{name}: {verdict} test_exit={rc} {old!r} -> {new!r}')
    print(f'checked={real + false} real={real} false={false} skipped={skipped}')


if __name__ == '__main__':
    main()
