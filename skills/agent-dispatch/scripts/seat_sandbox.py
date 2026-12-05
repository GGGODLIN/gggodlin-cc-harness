#!/usr/bin/env python3
"""開 bash 的審查席用的一次性副本：建副本、改寫與換回路徑、清理。

副本放 git 追蹤檔加未追蹤（未 ignore）檔，git 目錄是獨立的本機 clone，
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


def _copy_file(src: Path, dst: Path, source_root: Path, copy_root: Path) -> None:
  dst.parent.mkdir(parents=True, exist_ok=True)
  if src.is_symlink():
    target = os.readlink(src)
    if os.path.isabs(target):
      norm = Path(os.path.normpath(target))
      if norm == source_root or source_root in norm.parents:
        # 指回原 repo 的絕對連結照抄的話，透過連結寫入會改到原檔。
        target = str(copy_root / norm.relative_to(source_root))
    os.symlink(target, dst)
    return
  # APFS clonefile 是寫入時才複製：不佔額外空間，副本被改也不會影響原檔（不同於 hardlink）。
  if _CLONEFILE is not None and _CLONEFILE(os.fsencode(src), os.fsencode(dst), _CLONE_NOFOLLOW) == 0:
    return
  shutil.copy2(src, dst)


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
    copied = skipped = 0
    for name in sorted(set(filter(None, listing.stdout.split("\0")))):
      src = top / name
      if src.is_symlink() or src.is_file():
        _copy_file(src, copy / name, top, copy_real)
        copied += 1
      else:
        # 已刪除的追蹤檔或子模組目錄：子模組的 .git 指回原 repo，複製過去會讓副本改到原 repo。
        skipped += 1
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
    info.update(copy_root=str(copy.resolve()), copied_files=copied, skipped_entries=skipped)
    info["copy_cwd"] = str((copy / rel).resolve()) if str(rel) != "." else str(copy.resolve())
    (base / MARKER).write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    return info
  except BaseException:
    shutil.rmtree(base, ignore_errors=True)
    raise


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
  a = ap.parse_args()
  if a.cmd == "cleanup":
    removed = cleanup(a.session)
    print(json.dumps({"session": a.session, "removed": removed}, ensure_ascii=False))
    return 0
  _prune_stale(sandbox_root())
  print(json.dumps({"pruned_under": str(sandbox_root())}, ensure_ascii=False))
  return 0


if __name__ == "__main__":
  sys.exit(main())
