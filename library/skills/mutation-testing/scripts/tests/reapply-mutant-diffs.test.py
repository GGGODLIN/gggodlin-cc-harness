#!/usr/bin/env python3
import importlib.util
import pathlib
import subprocess
import sys
import tempfile
import unittest

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / 'reapply_mutant_diffs.py'
sys.dont_write_bytecode = True

MODULE = 'LIMIT = 3\n\n\ndef ok(n):\n    return n < LIMIT\n'
TESTS = '''import unittest
import mod


class T(unittest.TestCase):
    def test_small(self):
        self.assertTrue(mod.ok(1))

    def test_large(self):
        self.assertFalse(mod.ok(9))
'''


class Reapply(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name)
        self.src = self.root / 'src'
        self.src.mkdir()
        (self.src / 'mod.py').write_text(MODULE)
        (self.src / 'test_mod.py').write_text(TESTS)

    def run_tool(self, old, new, test='test_mod'):
        diff = self.root / 'one.diff'
        diff.write_text(f'--- a\n+++ b\n@@ -1 +1 @@\n-{old}\n+{new}\n')
        return subprocess.run(
            [sys.executable, str(SCRIPT), '--src', str(self.src), '--target', 'mod.py',
             '--test-cmd', f'{sys.executable} -m unittest {test}', str(diff)],
            capture_output=True, text=True)

    def test_green_after_reapply_is_real(self):
        r = self.run_tool('return n < LIMIT', 'return n <= LIMIT')
        self.assertIn('one.diff: REAL test_exit=0', r.stdout)
        self.assertIn('checked=1 real=1 false=0 error=0 skipped=0', r.stdout)
        self.assertEqual(r.returncode, 0)

    def test_failed_assertion_is_false_and_shows_which_test(self):
        r = self.run_tool('return n < LIMIT', 'return n > LIMIT')
        self.assertIn('one.diff: FALSE test_exit=1', r.stdout)
        self.assertIn('FAIL: test_large', r.stdout)
        self.assertIn('AssertionError: ', r.stdout)
        self.assertIn('checked=1 real=0 false=1 error=0 skipped=0', r.stdout)

    def test_module_that_no_longer_loads_is_error_not_false(self):
        r = self.run_tool('def ok(n):', 'def ok(n:')
        self.assertIn('one.diff: ERROR test_exit=1', r.stdout)
        self.assertIn('SyntaxError', r.stdout)
        self.assertNotIn('FALSE', r.stdout)
        self.assertIn('checked=1 real=0 false=0 error=1 skipped=0', r.stdout)

    def test_exception_inside_the_code_is_error_not_false(self):
        r = self.run_tool('return n < LIMIT', 'return n < None')
        self.assertIn('one.diff: ERROR test_exit=1', r.stdout)
        self.assertIn('TypeError', r.stdout)

    def test_command_that_fails_on_unmodified_code_stops_before_any_verdict(self):
        r = self.run_tool('return n < LIMIT', 'return n > LIMIT', test='test_typo')
        self.assertEqual(r.returncode, 2)
        self.assertIn('BASELINE test_exit=1', r.stdout)
        self.assertIn('test_typo', r.stdout.split('BASELINE', 1)[1])
        for verdict in ('REAL', 'FALSE', 'checked='):
            self.assertNotIn(verdict, r.stdout)

    def test_source_directory_is_left_alone(self):
        self.run_tool('return n < LIMIT', 'return n > LIMIT')
        self.assertEqual((self.src / 'mod.py').read_text(), MODULE)
        self.assertEqual(sorted(p.name for p in self.src.iterdir()), ['mod.py', 'test_mod.py'])


class AssertionFailed(unittest.TestCase):
    """Output copied from real pytest 8 and unittest runs."""

    def setUp(self):
        spec = importlib.util.spec_from_file_location('reapply', SCRIPT)
        self.tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.tool)

    def test_reads_each_runner(self):
        cases = [
            ('pytest bare assert', 1, 'E   assert False\ntest_a.py:2: AssertionError\nFAILED test_a.py::t - assert False\n', True),
            ('pytest without traceback', 1, 'F   [100%]\nFAILED test_a.py::t - assert False\n1 failed in 0.00s\n', True),
            ('pytest missing raise', 1, "E       Failed: DID NOT RAISE <class 'ValueError'>\ntest_a.py:4: Failed\n", True),
            ('pytest crash', 1, "E       TypeError: '<' not supported\nmod.py:4: TypeError\nFAILED test_a.py::t - TypeError: '<' not\n", False),
            ('pytest collection', 2, "E   ModuleNotFoundError: No module named 'x'\nERROR test_load.py\n1 error in 0.04s\n", False),
            ('pytest assert while loading', 2, 'E   AssertionError: bad config\nERROR test_load.py\n1 error in 0.04s\n', False),
            ('pytest no such test', 4, 'ERROR: not found: test_a.py::t\nno tests ran in 0.00s\n', False),
            ('unittest both kinds', 1, 'AssertionError: 1 != 2\nFAILED (failures=1, errors=2)\n', True),
            ('unittest assert while loading', 1, 'AssertionError: bad config\nFAILED (errors=1)\n', False),
            ('unittest expected failures are not failures', 1, 'KeyError: 1\nFAILED (errors=1, expected failures=2)\n', False),
        ]
        for name, rc, out, want in cases:
            with self.subTest(name):
                self.assertIs(self.tool.assertion_failed(rc, out), want)


if __name__ == '__main__':
    unittest.main()
