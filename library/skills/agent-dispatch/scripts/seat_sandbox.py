#!/usr/bin/env python3
"""開 bash 的審查席用的一次性副本：建副本、改寫與換回路徑、清理。

副本放 git 追蹤檔加未追蹤（未 ignore）檔，外加 node_modules；git 目錄是獨立的本機 clone，
所以席位在副本裡跑任何指令都碰不到原 repo 的工作樹、index 或 refs。
"""
import argparse
import ctypes
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

MARKER = "sandbox.json"
STALE_SECONDS = 3 * 24 * 3600
_SID_RE = re.compile(r"[A-Za-z0-9._-]+")
_CLONE_NOFOLLOW = 0x0001
DEPENDENCY_DIR = "node_modules"
LINK_PASSES = 10


class NotGitRepo(ValueError):
  pass


def sandbox_root(root: Path | None = None) -> Path:
  if root is not None:
    return Path(root)
  # 不用 TMPDIR：不同 session 的 TMPDIR 不同，worker-turns 換回路徑時要找得到同一份登記。
  env = os.environ.get("SEAT_SANDBOX_ROOT", "").strip()
  return Path(env).expanduser() if env else Path.home() / ".cache" / "seat-sandboxes"


def _check_sid(session_id: str) -> None:
  if not isinstance(session_id, str) or not _SID_RE.fullmatch(session_id) or session_id in (".", ".."):
    raise ValueError(f"invalid session id for sandbox: {session_id!r}")


_GIT_LOCATION_VARS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
                      "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_COMMON_DIR", "GIT_NAMESPACE", "GIT_PREFIX")


def _git_env() -> dict[str, str]:
  # 從 git hook 或帶 GIT_DIR 的環境開席時，這些變數會讓 `git -C <副本>` 改到原 repo 的 index 與 refs。
  return {k: v for k, v in os.environ.items() if k not in _GIT_LOCATION_VARS}


def _git(args: list[str], cwd: Path) -> subprocess.CompletedProcess:
  return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, env=_git_env())


def _libc_clonefile():
  try:
    fn = ctypes.CDLL(None).clonefile
  except (AttributeError, OSError):
    return None
  fn.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint32]
  fn.restype = ctypes.c_int
  return fn


_CLONEFILE = _libc_clonefile()


def _file_id(path) -> tuple[int, int] | None:
  try:
    st = os.stat(path)
  except OSError:
    return None
  return st.st_dev, st.st_ino


def _keep_link_in_copy(link: str, copy: Path, moved: dict[tuple[int, int], Path]) -> bool:
  """副本裡的連結若實際通回原專案，就改指副本並回傳 True。

  看的是放好之後通到哪裡，並比對檔案身分：絕對或相對、經過別名、大小寫不同的寫法都會落到同一個資料夾。
  """
  real = Path(os.path.realpath(link))
  if real == copy or copy in real.parents:
    return False
  for parent in (real, *real.parents):
    new = moved.get(_file_id(parent))
    if new is not None:
      os.unlink(link)
      os.symlink(new / real.relative_to(parent), link)
      return True
  return False


def _keep_links_in_copy(copy: Path, moved: dict[tuple[int, int], Path], folders: list[Path] | None = None) -> bool:
  changed = False
  pending = [copy] if folders is None else list(folders)
  while pending:
    with os.scandir(pending.pop()) as entries:
      for entry in entries:
        if entry.is_symlink():
          changed |= _keep_link_in_copy(entry.path, copy, moved)
        elif entry.is_dir(follow_symlinks=False):
          pending.append(Path(entry.path))
  return changed


def _stays_in_copy(copy: Path, name: str) -> bool:
  # 追蹤的資料夾可能已換成連結；照著寫會穿過連結改到原專案。
  parent = Path(name).parent
  return os.path.realpath(copy / parent) == os.path.normpath(copy / parent)


def _copy_file(src: Path, dst: Path) -> None:
  dst.parent.mkdir(parents=True, exist_ok=True)
  if src.is_symlink():
    os.symlink(os.readlink(src), dst)
    return
  # APFS clonefile 是寫入時才複製：不佔額外空間，副本被改也不會影響原檔（不同於 hardlink）。
  if _CLONEFILE is not None and _CLONEFILE(os.fsencode(src), os.fsencode(dst), _CLONE_NOFOLLOW) == 0:
    return
  shutil.copy2(src, dst)


def _dependency_dir(top: Path, name: str) -> str | None:
  parts = Path(name).parts
  if DEPENDENCY_DIR not in parts:
    return None
  found = Path(*parts[:parts.index(DEPENDENCY_DIR) + 1])
  return str(found) if (top / found).is_dir() else None


def _ignored_dependencies(top: Path) -> set[str]:
  listing = _git(["ls-files", "-oi", "--exclude-standard", "--directory", "-z"], top)
  return {d for name in filter(None, listing.stdout.split("\0")) if (d := _dependency_dir(top, name))}


def _copy_dependencies(top: Path, copy: Path, names: set[str],
                       moved: dict[tuple[int, int], Path]) -> tuple[list[str], list[str]]:
  """席位缺套件時會自己把原專案的 node_modules 連進副本，套件工具就可能清掉原資料夾，所以先給它一份。

  只用 clonefile：不支援時逐檔複製動輒數百 MB，寧可沒有套件。只寫進副本裡還不存在的位置，所以不必刪任何東西。
  沒複製成的列在第二個回傳值。
  """
  done, missing = [], []
  for name in sorted(names):
    dst = copy / name
    try:
      src = (top / name).resolve(strict=True)
      if not _stays_in_copy(copy, name) or os.path.lexists(dst):
        raise OSError(f"destination is not a fresh path in the copy: {dst}")
      dst.parent.mkdir(parents=True, exist_ok=True)
      shared = str(src.relative_to(top)) if top in src.parents else None
      inside = shared is not None and shared != name
      if inside and (_dependency_dir(top, str(Path(shared).parent)) in names or shared in names or (copy / shared).is_dir()):
        # 指到專案內另一份：保留連結，那一份自己會進副本。寫法若繞出專案再回來，在副本裡會斷，才改寫。
        target = os.readlink(top / name)
        if os.path.realpath(dst.parent / target) != str(copy / shared):
          target = os.path.relpath(copy / shared, dst.parent)
        os.symlink(target, dst)
        done.append(name)
        continue
      if _CLONEFILE is None or _CLONEFILE(os.fsencode(src), os.fsencode(dst), _CLONE_NOFOLLOW) != 0:
        raise OSError(f"clonefile failed: {src}")
      moved[_file_id(src)] = dst
      done.append(name)
    except OSError:
      missing.append(name)
  return done, missing


def _path_variants(path: str) -> list[str]:
  variants = [path]
  for real_prefix, alias in (("/private/tmp/", "/tmp/"), ("/private/var/", "/var/")):
    if path.startswith(real_prefix):
      variants.append(alias + path[len(real_prefix):])
  home = str(Path.home())
  for p in list(variants):
    if p == home or p.startswith(home + "/"):
      variants.append("~" + p[len(home):])
  return variants


def _replace_root(text: str, old: str, new: str) -> str:
  for variant in sorted(_path_variants(old), key=len, reverse=True):
    # 前後都要是路徑邊界：`/backup/Users/x/repo` 這種中途含根字串的路徑不換；`file://` 連結照換。
    pattern = r"(?:(?<=file://)|(?<![\w.\-/~]))" + re.escape(variant) + r"(?=/|[^\w.\-/]|$)"
    text = re.sub(pattern, lambda _m: new, text)
  return text


def rewrite_to_copy(text: str, info: dict) -> str:
  return _replace_root(text, info["source_root"], info["copy_root"])


def restore_to_source(text: str, info: dict) -> str:
  return _replace_root(text, info["copy_root"], info["source_root"])


def _prune_stale(root: Path) -> None:
  if not root.is_dir():
    return
  now = time.time()
  for child in root.iterdir():
    marker = child / MARKER
    try:
      if marker.is_file() and now - marker.stat().st_mtime > STALE_SECONDS:
        shutil.rmtree(child)
    except OSError:
      continue


def create(source_cwd, session_id: str, root: Path | None = None) -> dict:
  _check_sid(session_id)
  cwd = Path(source_cwd).expanduser().resolve(strict=True)
  top_res = _git(["rev-parse", "--show-toplevel"], cwd)
  if top_res.returncode != 0 or not top_res.stdout.strip():
    raise NotGitRepo(f"not inside a git work tree: {cwd}")
  top = Path(top_res.stdout.strip()).resolve()
  rel = cwd.relative_to(top)
  base_root = sandbox_root(root)
  _prune_stale(base_root)
  base = base_root / session_id
  if base.exists() or base.is_symlink():
    raise ValueError(f"sandbox already exists for session {session_id}: {base}")
  base.mkdir(parents=True)
  copy = base / "repo"
  info = {
    "session_id": session_id,
    "dir": str(base.resolve()),
    "source_root": str(top),
    "source_cwd": str(cwd),
    "copy_root": str(copy.resolve() if copy.exists() else base.resolve() / "repo"),
    "copy_cwd": str(base.resolve() / "repo" / rel) if str(rel) != "." else str(base.resolve() / "repo"),
    "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
  }
  # 先寫標記：中途失敗時 cleanup 仍認得這個目錄是自己建的。
  (base / MARKER).write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
  try:
    listing = _git(["ls-files", "-co", "--exclude-standard", "-z"], top)
    if listing.returncode != 0:
      raise ValueError(f"git ls-files failed: {listing.stderr.strip()}")
    copy.mkdir()
    copy_real = copy.resolve()
    moved = {_file_id(top): copy_real}
    copied = skipped = 0
    dependencies = _ignored_dependencies(top)
    dependency_files = []

    def copy_entry(name: str) -> None:
      nonlocal copied, skipped
      src = top / name
      if (src.is_symlink() or src.is_file()) and _stays_in_copy(copy_real, name):
        _copy_file(src, copy_real / name)
        copied += 1
      else:
        # 已刪除的追蹤檔或子模組目錄：子模組的 .git 指回原 repo，複製過去會讓副本改到原 repo。
        skipped += 1

    for name in sorted(set(filter(None, listing.stdout.split("\0")))):
      if dependency := _dependency_dir(top, name):
        dependencies.add(dependency)
        dependency_files.append((dependency, name))
      else:
        copy_entry(name)
    dependency_dirs, dependency_dirs_missing = _copy_dependencies(top, copy_real, dependencies, moved)
    for dependency, name in dependency_files:
      # 整份沒複製成時，至少把 git 看得到的檔放回來，否則審查會看到假的刪除。連進來的資料夾照抄會連回原處，所以不放。
      if dependency in dependency_dirs_missing and name != dependency:
        copy_entry(name)
    # 改一個連結可能讓經過它的另一個通回原專案，所以掃到整輪都不必改為止；停不下來就不給副本。
    if all(_keep_links_in_copy(copy_real, moved) for _ in range(LINK_PASSES)):
      raise ValueError("links in the copy keep leading back to the original repo")
    head = _git(["rev-parse", "--verify", "-q", "HEAD"], top).stdout.strip()
    if head:
      clone_tmp = base / "clone-tmp"
      # --shared 只透過 alternates 讀原 repo 的物件，副本的寫入一律進自己的目錄；--local 的 hardlink 會共用檔案。
      res = subprocess.run(["git", "clone", "-q", "--shared", "--no-checkout", str(top), str(clone_tmp)],
                           capture_output=True, text=True, env=_git_env())
      if res.returncode != 0:
        raise ValueError(f"git clone for sandbox failed: {res.stderr.strip()}")
      shutil.move(str(clone_tmp / ".git"), str(copy / ".git"))
      shutil.rmtree(clone_tmp, ignore_errors=True)
      branch = _git(["symbolic-ref", "-q", "--short", "HEAD"], top).stdout.strip()
      if branch:
        _git(["update-ref", f"refs/heads/{branch}", head], copy)
        _git(["symbolic-ref", "HEAD", f"refs/heads/{branch}"], copy)
      else:
        _git(["update-ref", "--no-deref", "HEAD", head], copy)
      _git(["reset", "-q"], copy)
      _git(["remote", "remove", "origin"], copy)
    else:
      _git(["init", "-q"], copy)
    # cwd 若只含被 ignore 的檔，副本裡不會有這個目錄，席位會開不起來。
    (copy / rel).mkdir(parents=True, exist_ok=True)
    info.update(copy_root=str(copy.resolve()), copied_files=copied, skipped_entries=skipped,
                dependency_dirs=dependency_dirs, dependency_dirs_missing=dependency_dirs_missing)
    info["copy_cwd"] = str((copy / rel).resolve()) if str(rel) != "." else str(copy.resolve())
    (base / MARKER).write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    return info
  except BaseException:
    shutil.rmtree(base, ignore_errors=True)
    raise


def copy_dependencies(source, target) -> dict:
  """把 source checkout 每一層 node_modules 各給 target checkout 一份獨立的；target 沒有的子資料夾略過。"""
  top, copy = (Path(p).expanduser().resolve(strict=True) for p in (source, target))
  for checkout in (top, copy):
    res = _git(["rev-parse", "--show-toplevel"], checkout)
    if res.returncode != 0 or Path(res.stdout.strip()).resolve() != checkout:
      raise NotGitRepo(f"not the top of a git checkout: {checkout}")
  if top == copy:
    raise ValueError(f"source and target are the same checkout: {top}")
  # 連進來的 node_modules 不會被 `node_modules/` 這種只比對資料夾的 ignore 規則蓋到，所以未追蹤的也要看。
  untracked = _git(["ls-files", "-o", "--exclude-standard", "-z"], top).stdout.split("\0")
  found = _ignored_dependencies(top) | {d for name in filter(None, untracked) if (d := _dependency_dir(top, name))}
  names = {name for name in found if (copy / name).parent.is_dir()}
  moved = {_file_id(top): copy}
  done, missing = _copy_dependencies(top, copy, names, moved)
  folders = [copy / name for name in done if not (copy / name).is_symlink()]
  # 只掃這次放進去的資料夾：target 是真的 worktree，改到它自己追蹤的連結會變成假的 diff。
  if all(_keep_links_in_copy(copy, moved, folders) for _ in range(LINK_PASSES)):
    for name in done:
      placed = copy / name
      placed.unlink() if placed.is_symlink() else shutil.rmtree(placed)
    raise ValueError("links in the copied node_modules keep leading back to the source checkout")
  return {"copied": done, "missing": missing}


def load(session_id: str, root: Path | None = None) -> dict | None:
  try:
    _check_sid(session_id)
  except ValueError:
    return None
  marker = sandbox_root(root) / session_id / MARKER
  try:
    data = json.loads(marker.read_text(encoding="utf-8"))
  except (OSError, ValueError):
    return None
  if not (isinstance(data, dict) and data.get("copy_root") and data.get("source_root")):
    return None
  try:
    # 收件與叫回都會讀登記；更新標記時間，讓還在用的副本不被三天清理誤刪。
    os.utime(marker)
  except OSError:
    pass
  return data


def cleanup(session_id: str, root: Path | None = None) -> bool:
  _check_sid(session_id)
  base_root = sandbox_root(root).resolve()
  entry = base_root / session_id
  if entry.is_symlink():
    raise ValueError(f"sandbox entry is a symlink, refusing to follow: {entry}")
  base = entry.resolve()
  if base.parent != base_root:
    raise ValueError(f"sandbox path escapes root: {base}")
  if not (base / MARKER).is_file():
    return False
  shutil.rmtree(base)
  return True


def main() -> int:
  ap = argparse.ArgumentParser(description=__doc__)
  sub = ap.add_subparsers(dest="cmd", required=True)
  c = sub.add_parser("cleanup", help="收席後刪掉該 session 的副本（只刪帶標記的目錄）")
  c.add_argument("--session", required=True)
  sub.add_parser("prune", help=f"刪掉超過 {STALE_SECONDS // 86400} 天的副本")
  d = sub.add_parser("copy-deps", help="把一個 checkout 的每層 node_modules 複製一份到另一個 checkout（不連結、不安裝）")
  d.add_argument("--from", dest="source", required=True)
  d.add_argument("--to", dest="target", required=True)
  a = ap.parse_args()
  if a.cmd == "copy-deps":
    try:
      result = copy_dependencies(a.source, a.target)
    except (OSError, ValueError) as exc:
      print(f"copy-deps failed: {exc}", file=sys.stderr)
      return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["copied"] and not result["missing"] else 1
  if a.cmd == "cleanup":
    removed = cleanup(a.session)
    print(json.dumps({"session": a.session, "removed": removed}, ensure_ascii=False))
    return 0
  _prune_stale(sandbox_root())
  print(json.dumps({"pruned_under": str(sandbox_root())}, ensure_ascii=False))
  return 0


if __name__ == "__main__":
  sys.exit(main())
