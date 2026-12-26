#!/usr/bin/env python3
"""開 bash 的 pi 審查席在一次性副本裡跑：建副本、改寫與換回路徑、清理、非 git 退回唯讀。"""
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
import unittest.mock

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

import seat_sandbox  # noqa: E402

FAKE_HC = r'''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path

root = Path(os.environ["FAKE_HC_ROOT"])
args = sys.argv[1:]
with (root / "hc_calls.jsonl").open("a", encoding="utf-8") as fh:
  fh.write(json.dumps(args, ensure_ascii=False) + "\n")
cmd = args[0] if args else ""
if cmd == "run":
  if os.environ.get("FAKE_HC_RUN_FAIL"):
    sys.exit(1)
  print(json.dumps({"address": "t0seat"}))
elif cmd == "wait":
  if os.environ.get("FAKE_HC_NOT_READY"):
    print(json.dumps({"status": "working"}))
  else:
    print(json.dumps({"status": "idle"}))
elif cmd == "send":
  print(json.dumps({"ok": True}))
elif cmd == "get":
  print(json.dumps({"status": "working", "turn": 1}))
elif cmd == "read":
  print("")
else:
  print(json.dumps({}))
'''


def git(cwd, *args):
  return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True).stdout


def make_repo(base: Path) -> Path:
  repo = base / "proj"
  repo.mkdir()
  git(repo, "init", "-q", "-b", "main")
  git(repo, "config", "user.email", "t@example.com")
  git(repo, "config", "user.name", "t")
  (repo / ".gitignore").write_text("deps/\n", encoding="utf-8")
  (repo / "app.py").write_text("print('v1')\n", encoding="utf-8")
  (repo / "sub").mkdir()
  (repo / "sub" / "lib.py").write_text("X = 1\n", encoding="utf-8")
  git(repo, "add", "-A")
  git(repo, "commit", "-q", "-m", "init")
  (repo / "app.py").write_text("print('v2 uncommitted')\n", encoding="utf-8")
  (repo / "new_file.py").write_text("NEW = True\n", encoding="utf-8")
  (repo / "deps").mkdir()
  (repo / "deps" / "big.bin").write_text("ignored\n", encoding="utf-8")
  return repo


class SandboxModuleTest(unittest.TestCase):
  def setUp(self):
    self._tmp = tempfile.TemporaryDirectory()
    self.base = Path(self._tmp.name).resolve()
    self.root = self.base / "sandboxes"
    self.repo = make_repo(self.base)

  def tearDown(self):
    self._tmp.cleanup()

  def test_01_copy_has_working_tree_state_but_not_ignored_files(self):
    info = seat_sandbox.create(self.repo / "sub", "sid-1", root=self.root)
    copy = Path(info["copy_root"])
    self.assertEqual(Path(info["copy_cwd"]), copy / "sub")
    self.assertEqual((copy / "app.py").read_text(encoding="utf-8"), "print('v2 uncommitted')\n")
    self.assertTrue((copy / "new_file.py").is_file())
    self.assertTrue((copy / "sub" / "lib.py").is_file())
    self.assertFalse((copy / "deps").exists())
    diff = git(copy, "diff", "HEAD", "--name-only")
    self.assertIn("app.py", diff)
    self.assertIn("new_file.py", git(copy, "status", "--porcelain"))
    self.assertEqual(git(copy, "remote").strip(), "")
    self.assertEqual(git(copy, "rev-parse", "HEAD"), git(self.repo, "rev-parse", "HEAD"))

  def test_02_writes_in_copy_never_reach_original(self):
    info = seat_sandbox.create(self.repo, "sid-2", root=self.root)
    copy = Path(info["copy_root"])
    before_status = git(self.repo, "status", "--porcelain")
    (copy / "app.py").write_text("tampered\n", encoding="utf-8")
    git(copy, "add", "-A")
    git(copy, "-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "in copy")
    git(copy, "stash", "list")
    self.assertEqual((self.repo / "app.py").read_text(encoding="utf-8"), "print('v2 uncommitted')\n")
    self.assertEqual(git(self.repo, "status", "--porcelain"), before_status)
    self.assertEqual(git(self.repo, "log", "--oneline").count("\n"), 1)

  def test_03_linked_worktree_source_gets_independent_git_dir(self):
    wt = self.base / "wt"
    git(self.repo, "worktree", "add", "-q", "-b", "feat", str(wt))
    (wt / "app.py").write_text("print('wt change')\n", encoding="utf-8")
    info = seat_sandbox.create(wt, "sid-3", root=self.root)
    copy = Path(info["copy_root"])
    self.assertTrue((copy / ".git").is_dir())
    git(copy, "-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-qam", "copy only")
    self.assertEqual((wt / "app.py").read_text(encoding="utf-8"), "print('wt change')\n")
    self.assertIn("app.py", git(wt, "status", "--porcelain"))
    self.assertEqual(git(wt, "log", "--oneline").count("\n"), 1)

  def test_04_rewrite_and_restore_paths_respect_boundaries(self):
    info = seat_sandbox.create(self.repo, "sid-4", root=self.root)
    src, copy = str(self.repo), info["copy_root"]
    text = f"看 {src}/app.py 與 {src}；不要動 {src}-other/x.py"
    rewritten = seat_sandbox.rewrite_to_copy(text, info)
    self.assertIn(f"{copy}/app.py", rewritten)
    self.assertIn(f"{src}-other/x.py", rewritten)
    self.assertNotIn(f"{src}/app.py", rewritten)
    restored = seat_sandbox.restore_to_source(f"[app.py]({copy}/app.py:3) 與 {copy}", info)
    self.assertEqual(restored, f"[app.py]({src}/app.py:3) 與 {src}")

  def test_05_cleanup_removes_only_marked_sandbox_dirs(self):
    info = seat_sandbox.create(self.repo, "sid-5", root=self.root)
    self.assertTrue(Path(info["dir"]).is_dir())
    self.assertTrue(seat_sandbox.cleanup("sid-5", root=self.root))
    self.assertFalse(Path(info["dir"]).exists())
    stray = self.root / "sid-stray"
    stray.mkdir(parents=True)
    (stray / "keep.txt").write_text("x", encoding="utf-8")
    self.assertFalse(seat_sandbox.cleanup("sid-stray", root=self.root))
    self.assertTrue((stray / "keep.txt").is_file())
    with self.assertRaises(ValueError):
      seat_sandbox.cleanup("../escape", root=self.root)
    self.assertTrue(self.repo.is_dir())

  def test_06_non_git_directory_raises_not_git_repo(self):
    plain = self.base / "plain"
    plain.mkdir()
    with self.assertRaises(seat_sandbox.NotGitRepo):
      seat_sandbox.create(plain, "sid-6", root=self.root)
    self.assertFalse((self.root / "sid-6").exists())

  def test_07_load_returns_registered_info_and_keeps_it_fresh(self):
    info = seat_sandbox.create(self.repo, "sid-7", root=self.root)
    marker = Path(info["dir"]) / seat_sandbox.MARKER
    os.utime(marker, (1, 1))
    self.assertEqual(seat_sandbox.load("sid-7", root=self.root)["copy_root"], info["copy_root"])
    self.assertGreater(marker.stat().st_mtime, 1000)
    self.assertIsNone(seat_sandbox.load("missing", root=self.root))

  def test_08_git_location_env_does_not_redirect_copy_git_to_original(self):
    (self.repo / "staged.py").write_text("S = 1\n", encoding="utf-8")
    git(self.repo, "add", "staged.py")
    before = git(self.repo, "diff", "--cached", "--name-only")
    old = os.environ.get("GIT_DIR")
    os.environ["GIT_DIR"] = str(self.repo / ".git")
    try:
      seat_sandbox.create(self.repo, "sid-8", root=self.root)
    finally:
      if old is None:
        os.environ.pop("GIT_DIR", None)
      else:
        os.environ["GIT_DIR"] = old
    self.assertEqual(git(self.repo, "diff", "--cached", "--name-only"), before)
    self.assertIn("staged.py", before)

  def test_09_absolute_symlink_into_source_is_retargeted_into_copy(self):
    os.symlink(str(self.repo / "app.py"), self.repo / "link_abs.py")
    os.symlink("sub/lib.py", self.repo / "link_rel.py")
    info = seat_sandbox.create(self.repo, "sid-9", root=self.root)
    copy = Path(info["copy_root"])
    self.assertEqual(os.readlink(copy / "link_abs.py"), str(copy / "app.py"))
    self.assertEqual(os.readlink(copy / "link_rel.py"), "sub/lib.py")
    (copy / "link_abs.py").write_text("through link\n", encoding="utf-8")
    self.assertEqual((self.repo / "app.py").read_text(encoding="utf-8"), "print('v2 uncommitted')\n")

  def test_10_embedded_root_string_is_not_rewritten_but_file_urls_are(self):
    info = seat_sandbox.create(self.repo, "sid-10", root=self.root)
    src, copy = str(self.repo), info["copy_root"]
    text = f"/backup{src}/x.py 與 file://{src}/app.py"
    out = seat_sandbox.rewrite_to_copy(text, info)
    self.assertIn(f"/backup{src}/x.py", out)
    self.assertIn(f"file://{copy}/app.py", out)

  def test_11_cleanup_refuses_symlinked_session_entry(self):
    victim = seat_sandbox.create(self.repo, "sid-victim", root=self.root)
    os.symlink(victim["dir"], self.root / "sid-link")
    with self.assertRaises(ValueError):
      seat_sandbox.cleanup("sid-link", root=self.root)
    self.assertTrue(Path(victim["dir"]).is_dir())

  def test_12_cwd_with_only_ignored_files_still_exists_in_copy(self):
    info = seat_sandbox.create(self.repo / "deps", "sid-12", root=self.root)
    self.assertTrue(Path(info["copy_cwd"]).is_dir())
    self.assertFalse((Path(info["copy_cwd"]) / "big.bin").exists())

  def test_13_copy_git_objects_are_not_hardlinked_to_original(self):
    info = seat_sandbox.create(self.repo, "sid-13", root=self.root)
    copy_objects = Path(info["copy_root"]) / ".git" / "objects"
    linked = [p for p in copy_objects.rglob("*") if p.is_file() and p.stat().st_nlink > 1]
    self.assertEqual(linked, [])
    self.assertTrue((copy_objects / "info" / "alternates").is_file())

  def test_14_dependency_folders_are_copied_and_never_lead_back(self):
    with (self.repo / ".gitignore").open("a", encoding="utf-8") as fh:
      fh.write("node_modules\n")
    outside = self.base / "other-worktree" / "node_modules"
    for folder in (self.repo / "node_modules", self.repo / "sub" / "node_modules", outside):
      (folder / "pkg").mkdir(parents=True)
      (folder / "pkg" / "index.js").write_text("original\n", encoding="utf-8")
    (self.repo / "node_modules" / "self").symlink_to(self.repo / "node_modules" / "pkg")
    (self.repo / "node_modules" / "app").symlink_to(self.repo / "app.py")
    alias = self.base / "current"
    alias.symlink_to(self.repo)
    (self.repo / "node_modules" / "via-alias").symlink_to(alias / "sub")
    links = ["self", "app", "via-alias"]
    other_case = self.base / "PROJ"
    if other_case.exists():
      (self.repo / "node_modules" / "other-case").symlink_to(other_case / "sub")
      links.append("other-case")
    (self.repo / "node_modules" / "cross").symlink_to(outside / "pkg")
    links.append("cross")
    (self.repo / "linked").mkdir()
    (self.repo / "linked" / "node_modules").symlink_to(outside)
    info = seat_sandbox.create(self.repo, "sid-14", root=self.root)
    copy = Path(info["copy_root"])
    names = ["node_modules", "sub/node_modules", "linked/node_modules"]
    self.assertEqual(sorted(info["dependency_dirs"]), sorted(names))
    self.assertEqual(info["dependency_dirs_missing"], [])
    for name in names:
      self.assertFalse((copy / name).is_symlink())
      (copy / name / "pkg" / "index.js").write_text("tampered\n", encoding="utf-8")
    for link in links:
      self.assertIn(copy, (copy / "node_modules" / link).resolve().parents)
    for folder in (self.repo / "node_modules", self.repo / "sub" / "node_modules", outside):
      self.assertEqual((folder / "pkg" / "index.js").read_text(encoding="utf-8"), "original\n")
    self.assertNotIn("node_modules", git(copy, "status", "--porcelain"))

  def make_review_worktree(self):
    with (self.repo / ".gitignore").open("a", encoding="utf-8") as fh:
      fh.write("node_modules/\n.worktrees/\n")
    git(self.repo, "add", ".gitignore")
    git(self.repo, "commit", "-q", "-m", "ignore")
    review = self.repo / ".worktrees" / "review-pr-1"
    git(self.repo, "worktree", "add", "-q", "--detach", str(review))
    for folder in ("", "sub", "not-in-review"):
      pkg = self.repo / folder / "node_modules" / "pkg"
      pkg.mkdir(parents=True)
      (pkg / "index.js").write_text("original\n", encoding="utf-8")
    (self.repo / "node_modules" / "workspace").symlink_to("../sub")
    (self.repo / "node_modules" / "absolute").symlink_to(self.repo / "sub")
    return review.resolve()

  def copy_deps(self, source, target):
    return subprocess.run([sys.executable, str(SCRIPTS / "seat_sandbox.py"), "copy-deps", "--from", str(source),
                           "--to", str(target)], capture_output=True, text=True)

  def test_14b_copy_deps_gives_a_review_worktree_its_own_folders(self):
    review = self.make_review_worktree()
    res = self.copy_deps(self.repo, review)
    self.assertEqual(res.returncode, 0, res.stderr)
    self.assertEqual(json.loads(res.stdout), {"copied": ["node_modules", "sub/node_modules"], "missing": []})
    self.assertFalse((review / "not-in-review").exists())
    for link in ("workspace", "absolute"):
      self.assertEqual((review / "node_modules" / link).resolve(), review / "sub")
    for folder in ("", "sub"):
      self.assertFalse((review / folder / "node_modules").is_symlink())
      shutil.rmtree(review / folder / "node_modules" / "pkg")
      self.assertTrue((self.repo / folder / "node_modules" / "pkg" / "index.js").is_file())
    self.assertEqual(git(review, "status", "--porcelain"), "")
    git(self.repo, "worktree", "remove", str(review))
    self.assertFalse(review.exists())
    self.assertTrue((self.repo / "node_modules" / "pkg" / "index.js").is_file())

  def test_14c_copy_deps_leaves_an_existing_folder_alone_and_fails(self):
    review = self.make_review_worktree()
    (review / "node_modules").symlink_to(self.repo / "node_modules")
    res = self.copy_deps(self.repo, review)
    self.assertEqual(res.returncode, 1)
    self.assertEqual(json.loads(res.stdout)["missing"], ["node_modules"])
    self.assertTrue((review / "node_modules").is_symlink())
    self.assertTrue((self.repo / "node_modules" / "absolute").resolve().samefile(self.repo / "sub"))

  def test_14e_copy_deps_copies_a_folder_the_source_itself_links_to(self):
    review = self.make_review_worktree()
    outside = self.base / "other-worktree" / "node_modules"
    outside.parent.mkdir()
    (self.repo / "node_modules").rename(outside)
    (self.repo / "node_modules").symlink_to(outside)
    res = self.copy_deps(self.repo, review)
    self.assertEqual(res.returncode, 0, res.stderr)
    self.assertFalse((review / "node_modules").is_symlink())
    shutil.rmtree(review / "node_modules")
    self.assertTrue((outside / "pkg" / "index.js").is_file())

  def test_14f_copy_deps_with_nothing_to_copy_fails(self):
    review = self.base / "plain"
    git(self.repo, "worktree", "add", "-q", "--detach", str(review))
    res = self.copy_deps(self.repo, review)
    self.assertEqual((res.returncode, json.loads(res.stdout)), (1, {"copied": [], "missing": []}))

  def test_14d_copy_deps_refuses_the_same_checkout_or_a_plain_folder(self):
    for target in (self.repo, self.repo / "sub", self.base):
      res = self.copy_deps(self.repo, target)
      self.assertEqual(res.returncode, 1)
      self.assertIn("copy-deps failed", res.stderr)

  def test_16_linked_dependency_folder_missed_by_a_directory_only_ignore(self):
    with (self.repo / ".gitignore").open("a", encoding="utf-8") as fh:
      fh.write("node_modules/\n")
    outside = self.base / "other-worktree" / "node_modules"
    outside.mkdir(parents=True)
    (outside / "index.js").write_text("original\n", encoding="utf-8")
    (self.repo / "node_modules").symlink_to(outside)
    info = seat_sandbox.create(self.repo, "sid-16", root=self.root)
    copied = Path(info["copy_root"]) / "node_modules"
    self.assertEqual(info["dependency_dirs"], ["node_modules"])
    self.assertFalse(copied.is_symlink())
    (copied / "index.js").write_text("tampered\n", encoding="utf-8")
    self.assertEqual((outside / "index.js").read_text(encoding="utf-8"), "original\n")

  def test_17_dependency_folder_with_a_tracked_file_is_copied_whole(self):
    (self.repo / "node_modules" / "pkg").mkdir(parents=True)
    (self.repo / "node_modules" / ".gitkeep").touch()
    git(self.repo, "add", "-f", "node_modules/.gitkeep")
    git(self.repo, "commit", "-q", "-m", "keep")
    (self.repo / "node_modules" / "pkg" / "index.js").write_text("original\n", encoding="utf-8")
    with (self.repo / ".gitignore").open("a", encoding="utf-8") as fh:
      fh.write("node_modules\n")
    info = seat_sandbox.create(self.repo, "sid-17", root=self.root)
    copied = Path(info["copy_root"]) / "node_modules"
    self.assertEqual(info["dependency_dirs"], ["node_modules"])
    self.assertTrue((copied / "pkg" / "index.js").is_file())
    self.assertTrue((copied / ".gitkeep").is_file())

  def test_18_failed_copy_keeps_tracked_files(self):
    (self.repo / "node_modules").mkdir()
    (self.repo / "node_modules" / ".gitkeep").touch()
    alias = self.base / "current"
    alias.symlink_to(self.repo)
    (self.repo / "node_modules" / "link").symlink_to(alias / "sub")
    (self.repo / ".node_modules.staged").mkdir()
    (self.repo / ".node_modules.staged" / "keep.txt").touch()
    git(self.repo, "add", "-f", "node_modules", ".node_modules.staged")
    git(self.repo, "commit", "-q", "-m", "keep")
    original, seat_sandbox._CLONEFILE = seat_sandbox._CLONEFILE, None
    try:
      info = seat_sandbox.create(self.repo, "sid-18", root=self.root)
    finally:
      seat_sandbox._CLONEFILE = original
    copy = Path(info["copy_root"])
    self.assertEqual(info["dependency_dirs_missing"], ["node_modules"])
    self.assertTrue((copy / "node_modules" / ".gitkeep").is_file())
    self.assertTrue((copy / ".node_modules.staged" / "keep.txt").is_file())
    self.assertIn(copy, (copy / "node_modules" / "link").resolve().parents)

  def test_19_dependency_folder_git_does_not_ignore_is_reported_as_copied(self):
    (self.repo / "node_modules" / "pkg").mkdir(parents=True)
    (self.repo / "node_modules" / "pkg" / "index.js").write_text("original\n", encoding="utf-8")
    info = seat_sandbox.create(self.repo, "sid-19", root=self.root)
    self.assertEqual(info["dependency_dirs"], ["node_modules"])
    self.assertTrue((Path(info["copy_root"]) / "node_modules" / "pkg" / "index.js").is_file())

  def test_20_tracked_folder_replaced_by_a_link_never_touches_the_original(self):
    (self.repo / "old" / "node_modules").mkdir(parents=True)
    (self.repo / "old" / "node_modules" / "a.js").write_text("a\n", encoding="utf-8")
    (self.repo / "old" / "b.txt").write_text("b\n", encoding="utf-8")
    git(self.repo, "add", "-f", "old")
    git(self.repo, "commit", "-q", "-m", "old")
    elsewhere = self.base / "elsewhere"
    (self.repo / "old").rename(elsewhere)
    (self.repo / "old").symlink_to(elsewhere)
    before = {f: f.stat().st_mtime_ns for f in elsewhere.rglob("*")}
    info = seat_sandbox.create(self.repo, "sid-20", root=self.root)
    self.assertEqual({f: f.stat().st_mtime_ns for f in elsewhere.rglob("*")}, before)
    self.assertEqual(info["dependency_dirs"], [])

  def test_21_a_plain_file_named_like_the_dependency_folder_is_just_a_file(self):
    (self.repo / "node_modules").write_text("not a folder\n", encoding="utf-8")
    info = seat_sandbox.create(self.repo, "sid-21", root=self.root)
    self.assertEqual((info["dependency_dirs"], info["dependency_dirs_missing"]), ([], []))
    self.assertTrue((Path(info["copy_root"]) / "node_modules").is_file())

  def test_22_no_link_in_the_copy_leads_back_however_it_is_written(self):
    # 副本位置固定，才造得出「從副本裡解析剛好回到原專案」的相對連結。
    copy = self.root / "sid-22" / "repo"
    with (self.repo / ".gitignore").open("a", encoding="utf-8") as fh:
      fh.write("node_modules\n")
    (self.repo / "shared" / "node_modules" / "pkg").mkdir(parents=True)
    (self.repo / "node_modules").symlink_to("shared/node_modules")
    (self.repo / "relative").symlink_to(os.path.relpath(self.repo / "sub", copy))
    (self.repo / "chain").symlink_to("relative")
    inside = Path("shared") / "node_modules" / "back"
    (self.repo / inside).symlink_to(os.path.relpath(self.repo / "app.py", copy / inside.parent))
    info = seat_sandbox.create(self.repo, "sid-22", root=self.root)
    self.assertEqual(Path(info["copy_root"]), copy)
    links = [p for p in copy.rglob("*") if p.is_symlink()]
    self.assertGreaterEqual(len(links), 4)
    for link in links:
      self.assertIn(copy, link.resolve().parents, link)
      self.assertTrue(link.exists(), link)

  def test_23_link_that_leads_back_only_after_another_link_is_fixed(self):
    copy = self.root / "sid-23" / "repo"
    (self.repo / "z").symlink_to(self.repo / "sub")
    (self.repo / "a").symlink_to("z/" + os.path.relpath(self.repo / "app.py", copy / "sub"))
    info = seat_sandbox.create(self.repo, "sid-23", root=self.root)
    self.assertEqual(Path(info["copy_root"]), copy)
    self.assertEqual((copy / "a").resolve(), copy / "app.py")

  def test_24_copy_is_refused_when_links_never_settle(self):
    with unittest.mock.patch.object(seat_sandbox, "_keep_links_in_copy", return_value=True):
      with self.assertRaises(ValueError):
        seat_sandbox.create(self.repo, "sid-24", root=self.root)
    self.assertFalse((self.root / "sid-24").exists())

  def test_25_nested_and_oddly_written_links_to_an_inner_dependency_folder(self):
    with (self.repo / ".gitignore").open("a", encoding="utf-8") as fh:
      fh.write("node_modules/\n")
    inner = Path("shared") / "node_modules" / "pkg" / "node_modules"
    (self.repo / inner).mkdir(parents=True)
    (self.repo / inner / "index.js").write_text("original\n", encoding="utf-8")
    (self.repo / "node_modules").symlink_to(inner)
    (self.repo / "sub" / "node_modules").symlink_to(Path("..") / ".." / self.repo.name / inner)
    git(self.repo, "add", "node_modules", "sub/node_modules")
    git(self.repo, "commit", "-q", "-m", "links")
    copy = Path(seat_sandbox.create(self.repo, "sid-25", root=self.root)["copy_root"])
    for name in ("node_modules", "sub/node_modules"):
      self.assertEqual((copy / name).resolve(), copy / inner)
    self.assertNotIn(" D", git(copy, "status", "--porcelain"))

  def test_15_dependency_copy_failure_keeps_the_sandbox_without_a_link_back(self):
    with (self.repo / ".gitignore").open("a", encoding="utf-8") as fh:
      fh.write("node_modules\n")
    (self.repo / "node_modules" / "pkg").mkdir(parents=True)
    original, seat_sandbox._CLONEFILE = seat_sandbox._CLONEFILE, None
    try:
      info = seat_sandbox.create(self.repo, "sid-15", root=self.root)
    finally:
      seat_sandbox._CLONEFILE = original
    self.assertEqual((info["dependency_dirs"], info["dependency_dirs_missing"]), ([], ["node_modules"]))
    self.assertFalse(os.path.lexists(Path(info["copy_root"]) / "node_modules"))


class SandboxSeatOpenTest(unittest.TestCase):
  def setUp(self):
    self._tmp = tempfile.TemporaryDirectory()
    self.base = Path(self._tmp.name).resolve()
    self.repo_root = self.base / "claude"
    (self.repo_root / "config").mkdir(parents=True)
    (self.repo_root / "agents").mkdir()
    (self.repo_root / "skills" / "review-method").mkdir(parents=True)
    (self.repo_root / "config" / "gpt-models.env").write_text("GPT_SOL=gpt-6.2-sol\n", encoding="utf-8")
    (self.repo_root / "agents" / "python-reviewer.md").write_text(
      "---\nname: python-reviewer\nskills:\n  - review-method\n---\n\nROLE_BODY\n", encoding="utf-8")
    (self.repo_root / "skills" / "review-method" / "SKILL.md").write_text(
      "---\nname: review-method\n---\n\n載入標記：review-method/v1 loaded\n", encoding="utf-8")
    seat = {
      "id": "python-reviewer", "display_name": "Python Reviewer", "dispatch": "v2", "harness": "pi",
      "launch": {"type": "pi", "provider": "cc-relay"}, "model_sources": ["GPT_SOL"],
      "agent": "python-reviewer", "effort": "high", "permission_mode": "pi-sandbox-bash",
      "allowed_tools": ["read", "grep", "find", "ls", "bash"], "main_group": None, "sub_seat_groups": [],
      "quota_source": "test", "status": "active", "exception_reason": None,
    }
    (self.repo_root / "config" / "second-opinion-seats.json").write_text(
      json.dumps({"seats": [seat]}, ensure_ascii=False), encoding="utf-8")
    self.scripts = self.repo_root / "skills" / "agent-dispatch" / "scripts"
    shutil.copytree(SCRIPTS, self.scripts, ignore=shutil.ignore_patterns("tests", "__pycache__"))
    bin_dir = self.base / "bin"
    bin_dir.mkdir()
    self.hc = bin_dir / "hc"
    self.hc.write_text(FAKE_HC, encoding="utf-8")
    self.hc.chmod(self.hc.stat().st_mode | stat.S_IEXEC)
    self.target = make_repo(self.base)
    self.brief = self.base / "brief.md"
    self.brief.write_text(f"審查 {self.target}/app.py。第一行寫「做完了」。\n", encoding="utf-8")
    self.sandboxes = self.base / "sandboxes"
    self.logs = self.base / "logs"

  def tearDown(self):
    self._tmp.cleanup()

  def run_open(self, cwd, env_extra=None, extra=()):
    env = {**os.environ, "HC_TERMINAL_ID": "t0main", "HC_BIN": str(self.hc), "FAKE_HC_ROOT": str(self.base),
           "SEAT_SANDBOX_ROOT": str(self.sandboxes), **(env_extra or {})}
    cmd = [sys.executable, str(self.scripts / "open-seat.py"), "python-reviewer", str(self.brief), str(cwd),
           "--log-dir", str(self.logs), *extra]
    return subprocess.run(cmd, capture_output=True, text=True, env=env)

  def calls(self):
    log = self.base / "hc_calls.jsonl"
    return [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines() if x.strip()] if log.exists() else []

  def test_01_sandbox_seat_runs_in_copy_with_bash_and_rewritten_brief(self):
    res = self.run_open(self.target)
    self.assertEqual(res.returncode, 0, res.stderr)
    receipt = json.loads(res.stdout)
    sandbox = receipt["sandbox"]
    copy = sandbox["copy_root"]
    self.assertTrue(copy.startswith(str(self.sandboxes)))
    self.assertEqual(receipt["cwd"], sandbox["copy_cwd"])
    self.assertEqual(receipt["source_cwd"], str(self.target))
    self.assertIn("bash", receipt["allowed_tools"])
    run = next(c for c in self.calls() if c[0] == "run")
    self.assertEqual(run[run.index("--cwd") + 1], sandbox["copy_cwd"])
    self.assertIn("--tools read,grep,find,ls,bash", run[-1])
    sent = next(c for c in self.calls() if c[0] == "send")[-1]
    self.assertIn(f"{copy}/app.py", sent)
    self.assertNotIn(f"{self.target}/app.py", sent)
    self.assertIn("一次性副本", sent)
    self.assertIn("不要把原 repo 或其他目錄的 `node_modules` 連進副本", sent)
    self.assertEqual(sandbox["dependency_dirs"], [])
    self.assertIn("副本沒有完整的 `node_modules`", sent)

  def test_02_non_git_cwd_falls_back_to_read_only_without_bash(self):
    plain = self.base / "plain"
    plain.mkdir()
    res = self.run_open(plain)
    self.assertEqual(res.returncode, 0, res.stderr)
    receipt = json.loads(res.stdout)
    self.assertEqual(receipt["permission_mode"], "pi-read-only")
    self.assertNotIn("bash", receipt["allowed_tools"])
    self.assertEqual(receipt["sandbox"]["fallback"], "not_git_repo")
    run = next(c for c in self.calls() if c[0] == "run")
    self.assertEqual(run[run.index("--cwd") + 1], str(plain))
    self.assertIn("--tools read,grep,find,ls ", run[-1] + " ")
    self.assertFalse(self.sandboxes.exists() and any(self.sandboxes.iterdir()))

  def test_06_sandbox_creation_failure_falls_back_to_read_only(self):
    blocker = self.base / "blocker"
    blocker.write_text("not a directory", encoding="utf-8")
    res = self.run_open(self.target, env_extra={"SEAT_SANDBOX_ROOT": str(blocker / "sub")})
    self.assertEqual(res.returncode, 0, res.stderr)
    receipt = json.loads(res.stdout)
    self.assertEqual(receipt["permission_mode"], "pi-read-only")
    self.assertEqual(receipt["sandbox"]["fallback"], "sandbox_failed")
    run = next(c for c in self.calls() if c[0] == "run")
    self.assertEqual(run[run.index("--cwd") + 1], str(self.target))

  def test_03_failed_seat_start_removes_the_copy(self):
    res = self.run_open(self.target, env_extra={"FAKE_HC_NOT_READY": "1"})
    self.assertNotEqual(res.returncode, 0)
    self.assertFalse(self.sandboxes.exists() and any(self.sandboxes.iterdir()))

  def test_04_worker_turns_restores_source_paths_in_reply(self):
    res = self.run_open(self.target)
    receipt = json.loads(res.stdout)
    sid, copy = receipt["session_id"], receipt["sandbox"]["copy_root"]
    pi_dir = self.base / "pi-agent"
    sess_dir = pi_dir / "sessions" / "--x--"
    sess_dir.mkdir(parents=True)
    records = [
      {"type": "session", "id": sid, "cwd": receipt["cwd"]},
      {"type": "message", "message": {"role": "user", "content": [{"type": "text", "text": "[main] 審查"}]}},
      {"type": "message", "message": {"role": "assistant", "stopReason": "stop",
                                      "content": [{"type": "text", "text": f"做完了\n問題在 {copy}/app.py:1"}]}},
    ]
    (sess_dir / f"2026-12-04T00-00-00-000Z_{sid}.jsonl").write_text(
      "\n".join(json.dumps(r, ensure_ascii=False) for r in records) + "\n", encoding="utf-8")
    env = {**os.environ, "PI_CODING_AGENT_DIR": str(pi_dir), "SEAT_SANDBOX_ROOT": str(self.sandboxes)}
    out = subprocess.run([sys.executable, str(self.scripts / "worker-turns.py"), "--harness", "pi",
                          "--session", sid, "--turn", "1"], capture_output=True, text=True, env=env)
    self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
    reply = json.loads(out.stdout)["reply"]
    self.assertIn(f"{self.target}/app.py:1", reply)
    self.assertNotIn(copy, reply)

  def test_05_cleanup_cli_removes_copy_after_seat_closed(self):
    res = self.run_open(self.target)
    receipt = json.loads(res.stdout)
    env = {**os.environ, "SEAT_SANDBOX_ROOT": str(self.sandboxes)}
    out = subprocess.run([sys.executable, str(self.scripts / "seat_sandbox.py"), "cleanup", "--session",
                          receipt["session_id"]], capture_output=True, text=True, env=env)
    self.assertEqual(out.returncode, 0, out.stderr)
    self.assertFalse(Path(receipt["sandbox"]["dir"]).exists())
    self.assertTrue((self.target / "app.py").is_file())


if __name__ == "__main__":
  unittest.main()
