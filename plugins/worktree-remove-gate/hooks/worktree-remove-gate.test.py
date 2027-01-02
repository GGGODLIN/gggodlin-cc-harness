#!/usr/bin/env python3
"""Fixtures for worktree-remove-gate.py: real git repos and worktrees in a temp dir, no network."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOK = Path(__file__).with_name('worktree-remove-gate.py')


def git(cwd, *args):
  subprocess.run(['git', '-C', str(cwd), *args], check=True, capture_output=True,
                 env={**os.environ, 'GIT_AUTHOR_NAME': 't', 'GIT_AUTHOR_EMAIL': 't@t', 'GIT_COMMITTER_NAME': 't',
                      'GIT_COMMITTER_EMAIL': 't@t'})


class GateTest(unittest.TestCase):
  def setUp(self):
    self.root = Path(tempfile.mkdtemp()).resolve()
    self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
    self.repo = self.root / 'repo'
    self.repo.mkdir()
    git(self.repo, 'init', '-q', '-b', 'main')
    (self.repo / 'app.py').write_text('v1\n')
    git(self.repo, 'add', '.')
    git(self.repo, 'commit', '-q', '-m', 'base')
    self.state = self.root / 'state'

  def worktree(self, name):
    path = self.root / 'wt' / name
    git(self.repo, 'worktree', 'add', '-q', '--detach', str(path), 'main')
    return path

  def run_hook(self, command, raw=None):
    if command and ' ' in str(self.root):
      import re
      command = re.sub(re.escape(str(self.root)) + r'[\w./-]*', lambda m: '"' + m[0] + '"', command)
    payload = raw if raw is not None else json.dumps(
      {'tool_name': 'Bash', 'tool_input': {'command': command}, 'cwd': str(self.repo)})
    result = subprocess.run([sys.executable, str(HOOK)], input=payload, capture_output=True, text=True, timeout=30,
                            env={**os.environ, 'WORKTREE_REMOVE_GATE_STATE_DIR': str(self.state)})
    self.assertEqual(result.returncode, 0, result.stderr)
    if not result.stdout.strip():
      return 'allow', ''
    out = json.loads(result.stdout)['hookSpecificOutput']
    return out['permissionDecision'], out['permissionDecisionReason']

  # known-good: the 2026-12-05 shape where a worker's uncommitted edit was applied to main as a patch.
  def test_dirty_worktree_whose_content_is_already_on_main_is_allowed(self):
    tree = self.worktree('t03')
    (tree / 'app.py').write_text('v2\n')
    (self.repo / 'app.py').write_text('v2\n')
    git(self.repo, 'commit', '-qam', 'integrate t03')
    self.assertEqual(self.run_hook(f'git -C {self.repo} worktree remove --force {tree}')[0], 'allow')

  def test_clean_worktree_and_unrelated_commands_are_allowed(self):
    tree = self.worktree('clean')
    self.assertEqual(self.run_hook(f'git -C {self.repo} worktree remove {tree}')[0], 'allow')
    self.assertEqual(self.run_hook('git worktree list')[0], 'allow')
    self.assertEqual(self.run_hook('git status')[0], 'allow')

  def test_missing_target_is_allowed(self):
    self.assertEqual(self.run_hook(f'git -C {self.repo} worktree remove {self.root}/gone')[0], 'allow')

  # known-bad: uncommitted content that differs from main (the t04/t05 shape).
  # 2026-12-09: an ask prompt stalled unattended sessions until a human answered; the session must be able to save and retry.
  def test_dirty_file_differing_from_main_is_denied_with_a_save_path(self):
    tree = self.worktree('t04')
    (tree / 'app.py').write_text('worker version\n')
    decision, reason = self.run_hook(f'git -C {self.repo} worktree remove --force {tree}')
    self.assertEqual(decision, 'deny')
    self.assertIn('app.py', reason)
    self.assertIn(str(tree), reason)
    first = reason.split('\n', 1)[0]
    self.assertTrue(first.startswith('[worktree-remove-gate] ⚠️ 先保存再刪工作樹，裡面有沒保存的改動：'), first)
    self.assertIn(f'{tree}（1 個檔）', first)
    self.assertIn(f'git -C {tree} stash push -u', reason)

  # lifecycle of the save path: after stashing, the same removal passes and the content is still in the repo's stash.
  def test_stashing_then_removing_is_allowed_and_keeps_the_content(self):
    tree = self.worktree('stash')
    (tree / 'app.py').write_text('worker version\n')
    (tree / 'notes.md').write_text('only here\n')
    git(tree, 'stash', 'push', '-u', '-q', '-m', 'before remove')
    self.assertEqual(self.run_hook(f'git -C {self.repo} worktree remove --force {tree}')[0], 'allow')
    listed = subprocess.run(['git', '-C', str(self.repo), 'stash', 'list'], capture_output=True, text=True).stdout
    self.assertIn('before remove', listed)

  def test_untracked_new_file_is_denied(self):
    tree = self.worktree('new')
    (tree / 'notes.md').write_text('only here\n')
    decision, reason = self.run_hook(f'git -C {self.repo} worktree remove --force {tree}')
    self.assertEqual(decision, 'deny')
    self.assertIn('notes.md', reason)

  # known-good: removing a worktree keeps its branch, so commits on a branch are not lost.
  def test_commit_kept_by_a_branch_is_allowed(self):
    tree = self.worktree('branch')
    git(tree, 'switch', '-q', '-c', 'feature')
    (tree / 'feature.py').write_text('x\n')
    git(tree, 'add', '.')
    git(tree, 'commit', '-q', '-m', 'feature')
    self.assertEqual(self.run_hook(f'cd {self.repo} && git worktree remove {tree}')[0], 'allow')

  # known-bad: a commit on a detached HEAD that no ref contains disappears with the worktree.
  def test_detached_commit_no_ref_contains_is_denied_until_a_branch_keeps_it(self):
    tree = self.worktree('detached')
    (tree / 'feature.py').write_text('x\n')
    git(tree, 'add', '.')
    git(tree, 'commit', '-q', '-m', 'detached work')
    decision, reason = self.run_hook(f'git -C {self.repo} worktree remove {tree}')
    self.assertEqual(decision, 'deny')
    self.assertIn('feature.py', reason)
    self.assertIn(f'git -C {tree} branch', reason)
    git(tree, 'branch', 'save/detached')
    self.assertEqual(self.run_hook(f'git -C {self.repo} worktree remove {tree}')[0], 'allow')

  # fail closed without a prompt: a target that cannot be inspected is denied, never asked.
  def test_uninspectable_target_is_denied(self):
    plain = self.root / 'not-a-worktree'
    plain.mkdir()
    decision, reason = self.run_hook(f'git -C {self.repo} worktree remove {plain}')
    self.assertEqual(decision, 'deny')
    self.assertIn(str(plain), reason)

  def test_one_differing_target_in_a_chain_is_denied(self):
    good = self.worktree('good')
    bad = self.worktree('bad')
    (bad / 'app.py').write_text('changed\n')
    decision, reason = self.run_hook(
      f'git -C {self.repo} worktree remove {good} && git -C {self.repo} worktree remove --force {bad}')
    self.assertEqual(decision, 'deny')
    self.assertIn(str(bad), reason)
    self.assertNotIn(str(good) + '（', reason)

  # known-good from the 14-day replay: shapes that were false blocks before.
  def test_literal_variable_and_home_paths_are_expanded(self):
    tree = self.worktree('expand')
    (tree / 'app.py').write_text('changed\n')
    decision, reason = self.run_hook(f'R={self.repo}; S={self.root}/wt; git -C "$R" worktree remove --force "$S/expand"')
    self.assertEqual(decision, 'deny')
    self.assertIn('app.py', reason)
    self.worktree('clean2')
    self.assertEqual(self.run_hook(f'R={self.repo}; git -C $R worktree remove ${{R}}/../wt/clean2')[0], 'allow')

  def test_worktree_created_in_the_same_command_is_allowed(self):
    command = ('cd ~/x && wt=$(mktemp -d)/wt && git worktree add -q "$wt" HEAD && (cd "$wt" && make test); '
               'git worktree remove --force "$wt"')
    self.assertEqual(self.run_hook(command)[0], 'allow')

  def test_text_mentions_and_heredoc_scripts_are_not_parsed(self):
    self.assertEqual(self.run_hook("ccsi search 'past-incident worktree remove' -k 5")[0], 'allow')
    script = "python3 -I - <<'PY'\nimport subprocess as s\ns.run(['git','worktree','remove',p])\nPY"
    self.assertEqual(self.run_hook(script)[0], 'allow')

  def test_quoted_search_text_is_ignored_and_trap_cleanup_is_parsed(self):
    for command in ("rg -n 'worktree remove|worktree prune' ~/.claude/hooks",
                    'command grep -rln "worktree remove\\|prune" ~/.claude/hooks | head'):
      self.assertEqual(self.run_hook(command)[0], 'allow', command)
    command = (f'TMP=$(mktemp -d); git -C {self.repo} worktree add -q "$TMP" HEAD; '
               f"trap 'git -C {self.repo} worktree remove --force \"$TMP\"' EXIT; make -C \"$TMP\" test")
    self.assertEqual(self.run_hook(command)[0], 'allow')
    tree = self.worktree('trapped')
    (tree / 'app.py').write_text('changed\n')
    decision, _ = self.run_hook(f"trap 'git -C {self.repo} worktree remove --force {tree}' EXIT; true")
    self.assertEqual(decision, 'deny')

  # known-good: a search pattern is data. 2026-12-15..28 blocked twelve read-only searches, some for quotes inside the pattern.
  def test_search_patterns_that_spell_out_the_command_are_allowed(self):
    for command in (
        "command grep -nE 'rm -f |git worktree remove|NO_REMOTE' notes.txt | cut -c1-155",
        """P=a.txt; command grep -nE '"name": "(Skill|mcp__[^ "]+)"|git worktree remove|rm -?f? ' "$P" | head""",
        """cat a.txt | command grep -v '"git worktree remove' | cut -c1-154""",
        "cd /tmp && rg -n 'force|git worktree remove|--force' src",
        "for f in a b; do /usr/bin/grep -c 'git worktree remove' \"$f\"; done",
        "n=$(LC_ALL=C grep -c 'git worktree remove' a.txt); echo $n",
        """awk '/^x/{l=$1} /"name": "(Bash|Skill)"/ && /Skill"|git fetch|worktree remove|git rm /{print l}' a.txt""",
        "find . -name '*.md' -print0 | xargs -0 command grep -l 'git worktree remove'"):
      self.assertEqual(self.run_hook(command)[0], 'allow', command)

  # known-bad pair: a search next to, feeding, or naming a removal does not exempt the removal itself.
  def test_a_search_does_not_exempt_a_real_removal(self):
    tree = self.worktree('searched')
    (tree / 'app.py').write_text('changed\n')
    remove = f'git -C {self.repo} worktree remove --force {tree}'
    for command in (f"grep -n 'git worktree remove' notes.txt; {remove}",
                    f"rg -q 'x' notes.txt && {remove}",
                    f"bash -c '{remove}'",
                    f"grep -q x notes.txt || bash -c '{remove}'",
                    'rg -l x | xargs git worktree remove --force',
                    """awk '{ system("echo; git worktree remove --force " $1) }' list.txt""",
                    f"rg -l x | xargs -I{{}} sh -c '{remove}'"):
      self.assertEqual(self.run_hook(command)[0], 'deny', command)

  # boundary: targets the gate cannot read are denied, including the exact 2026-12-05 loop.
  def test_loop_variable_target_is_denied(self):
    command = (f'for w in t03 t04; do git -C {self.repo} worktree remove --force {self.root}/wt/worker-$w '
               '|| echo "FAILED $w"; done')
    decision, reason = self.run_hook(command)
    self.assertEqual(decision, 'deny')
    self.assertIn('絕對路徑', reason)

  def test_glob_substitution_and_relative_after_cd_are_denied(self):
    for command in (f'git -C {self.repo} worktree remove {self.root}/wt/*',
                    f'git worktree remove "$(ls -d {self.root}/wt/x)"',
                    f'cd {self.root}/wt && git -C {self.repo} worktree remove x'):
      self.assertEqual(self.run_hook(command)[0], 'deny', command)

  def test_relative_target_without_cd_resolves_against_cwd(self):
    tree = self.worktree('rel')
    (tree / 'app.py').write_text('changed\n')
    decision, _ = self.run_hook(f'git worktree remove ../wt/rel'.replace('../wt', os.path.relpath(self.root / 'wt', self.repo)))
    self.assertEqual(decision, 'deny')

  def test_unreadable_payload_mentioning_removal_is_denied(self):
    self.assertEqual(self.run_hook(None, raw='not json git worktree remove x')[0], 'deny')
    self.assertEqual(self.run_hook(None, raw='not json at all')[0], 'allow')

  def test_non_bash_tool_is_ignored(self):
    payload = json.dumps({'tool_name': 'Write', 'tool_input': {'file_path': '/tmp/x', 'content': 'git worktree remove y'}})
    self.assertEqual(self.run_hook(None, raw=payload)[0], 'allow')

  # lifecycle and state pathology: the log never follows a symlink, and the gate keeps deciding when it cannot log.
  def test_symlinked_log_is_not_followed(self):
    self.state.mkdir()
    victim = self.root / 'victim.txt'
    victim.write_text('untouched\n')
    (self.state / 'worktree-remove-gate.log').symlink_to(victim)
    tree = self.worktree('sym')
    (tree / 'app.py').write_text('changed\n')
    self.assertEqual(self.run_hook(f'git -C {self.repo} worktree remove {tree}')[0], 'deny')
    self.assertEqual(victim.read_text(), 'untouched\n')

  def test_gate_has_no_agent_switch(self):
    source = HOOK.read_text()
    self.assertNotIn('DISABLE', source)
    self.assertNotIn('BYPASS', source)

  # reverse assertion: no decision path may wait on a human again.
  def test_gate_never_asks(self):
    self.assertNotIn("'ask'", HOOK.read_text())


if __name__ == '__main__':
  result = unittest.main(exit=False, verbosity=1).result
  if result.wasSuccessful():
    print('WORKTREE_REMOVE_GATE_ALL_PASS')
  sys.exit(0 if result.wasSuccessful() else 1)
