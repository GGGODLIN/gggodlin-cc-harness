"""Which repos count as the operator's own, what their trunk is, and what the closeout policy says.

One copy of these rules, shared by the closeout check hook and the nightly closeout
script: when each kept its own, the two disagreed about scope and trunk.
"""
from concurrent.futures import CancelledError, ThreadPoolExecutor
from contextlib import contextmanager
import json
import os
from pathlib import Path
import signal
import subprocess
from threading import Event, local
from time import monotonic


TRUNK_FALLBACKS = (
  "refs/remotes/origin/main",
  "refs/remotes/origin/master",
  "refs/heads/main",
  "refs/heads/master",
)

WORK_TRUNK_FALLBACKS = (
  "refs/remotes/origin/stage",
  "refs/remotes/origin/main",
  "refs/remotes/origin/master",
  "refs/heads/main",
  "refs/heads/master",
)

WORK_PARENTS = (("Desktop", "work", "acme"),)

# Seconds before a git child is abandoned; None waits forever. The unattended
# nightly run sets this, because one hung git would otherwise hold up every repo
# after it and the morning summary with them.
GIT_TIMEOUT = None

# 逾時後先給 git 這幾秒自己收尾（它收到 SIGTERM 會刪掉自己的 lock 檔），之後才強制結束。
# 直接 SIGKILL 會把 index.lock 留在 repo 裡，擋住之後每一個 git 寫入。
STOP_GRACE_SECONDS = 5

INSPECTION_WORKERS = 6
INSPECTION_CANCEL_INTERVAL = 0.1
_git_worker = local()


def _git_environment():
  return {**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0"}


@contextmanager
def inspection_pool():
  """Bound concurrent read-only Git work and cancel it if the scan unwinds."""
  cancelled = Event()
  env = _git_environment()

  def init_worker():
    _git_worker.cancelled = cancelled
    _git_worker.env = env

  pool = ThreadPoolExecutor(max_workers=INSPECTION_WORKERS, initializer=init_worker)
  try:
    yield pool
  finally:
    cancelled.set()
    pool.shutdown(wait=True, cancel_futures=True)


def home_directory():
  value = os.environ.get("HOME")
  return Path(value) if value else Path.home()


def resolved(path):
  return Path(path).resolve()


def personal_roots():
  home = home_directory()
  return (
    resolved(home / "Desktop" / "projects"),
    resolved(home / ".claude"),
    resolved(home / "code" / "social-info"),
  )


def contained(path, root):
  return path == root or root in path.parents


def work_parents():
  home = home_directory()
  return tuple(resolved(home.joinpath(*parts)) for parts in WORK_PARENTS)


def repo_scope(repo):
  if contained(repo, resolved(home_directory() / "Desktop" / "work")):
    for parent in work_parents():
      # acme 頂層目錄本身是無 remote 的本機私人治理層；只有其下的子 repo 才是公司 repo。
      if repo == parent:
        return "personal"
      if parent in repo.parents:
        return "work"
    return None
  if repo == resolved(home_directory() / "Desktop" / "projects"):
    return None
  if any(contained(repo, root) for root in personal_roots()):
    return "personal"
  return None


def run_git(cwd, *args, timeout=None):
  limit = GIT_TIMEOUT if timeout is None else timeout
  argv = ["git", "-C", str(cwd), *args]
  cancelled = getattr(_git_worker, "cancelled", None)
  if cancelled is not None and cancelled.is_set():
    raise CancelledError()
  # 有時限時讓 git 自成一個 process group：git 留下的子程序（ssh、hook）還握著輸出管線，
  # 只殺 git 本身的話，收尾的讀取會等到它們自己結束，時限就形同虛設。
  own_group = limit is not None or cancelled is not None
  with subprocess.Popen(
    argv,
    env=_git_worker.env if cancelled is not None else _git_environment(),
    start_new_session=own_group,
    stderr=subprocess.PIPE,
    stdin=subprocess.DEVNULL,
    stdout=subprocess.PIPE,
    text=True,
  ) as process:
    try:
      if cancelled is None:
        out, err = process.communicate(timeout=limit)
      else:
        out, err = _communicate_inspection(process, limit, cancelled)
    except BaseException:
      _stop(process, own_group)
      raise
  return subprocess.CompletedProcess(argv, process.returncode, out, err)


def _communicate_inspection(process, limit, cancelled):
  deadline = monotonic() + limit if limit is not None else None
  while not cancelled.is_set():
    remaining = deadline - monotonic() if deadline is not None else INSPECTION_CANCEL_INTERVAL
    try:
      return process.communicate(timeout=min(remaining, INSPECTION_CANCEL_INTERVAL))
    except subprocess.TimeoutExpired as error:
      if deadline is not None and monotonic() >= deadline:
        raise subprocess.TimeoutExpired(error.cmd, limit, error.output, error.stderr) from None
  raise CancelledError()


def _stop(process, own_group):
  def send(number):
    try:
      if own_group:
        os.killpg(process.pid, number)
      else:
        process.send_signal(number)
    except (ProcessLookupError, PermissionError):
      pass

  send(signal.SIGTERM)
  try:
    process.wait(timeout=STOP_GRACE_SECONDS)
  except subprocess.TimeoutExpired:
    pass
  # 再送一次 SIGKILL：git 已經結束時，它留下的子程序（hook、ssh）可能還在同一個 group 裡。
  send(signal.SIGKILL)


def git_lines(cwd, *args):
  result = run_git(cwd, *args)
  if result.returncode != 0:
    return []
  return [line for line in result.stdout.splitlines() if line.strip()]


def git_value(cwd, *args):
  result = run_git(cwd, *args)
  if result.returncode != 0:
    return None
  return result.stdout.strip() or None


def ref_exists(cwd, ref):
  # --verify --quiet can return 1 for both a missing ref and a corrupt loose ref.
  result = run_git(cwd, "show-ref", "--exists", ref)
  if result.returncode == 0:
    return True
  if result.returncode == 2:
    return False
  raise RuntimeError(f"git show-ref failed ({result.returncode}): {result.stderr.strip()[:200]}")


def _existing_refs(cwd, refs):
  result = run_git(cwd, "show-ref", "--", *refs)
  if result.returncode == 0:
    found = set()
    for line in result.stdout.splitlines():
      sep = line.find(" ")
      if sep != -1:
        found.add(line[sep + 1:])
    return found
  if result.returncode == 1 and not result.stderr.strip():
    return set()
  raise RuntimeError(f"git show-ref failed ({result.returncode}): {result.stderr.strip()[:200]}")


def trunk_ref(cwd, scope="personal", declared=None):
  if scope == "work":
    existing = _existing_refs(cwd, WORK_TRUNK_FALLBACKS)
    for ref in WORK_TRUNK_FALLBACKS:
      if ref in existing:
        return ref
    return None
  if declared:
    candidates = (f"refs/remotes/origin/{declared}", f"refs/heads/{declared}")
    existing = _existing_refs(cwd, candidates)
    for ref in candidates:
      if ref in existing:
        return ref
    return None
  existing = _existing_refs(cwd, ("refs/remotes/origin/HEAD", *TRUNK_FALLBACKS))
  if "refs/remotes/origin/HEAD" in existing:
    sym = run_git(cwd, "symbolic-ref", "--quiet", "refs/remotes/origin/HEAD")
    if sym.returncode == 0:
      head = sym.stdout.strip() or None
    elif sym.returncode == 1:
      head = None
    else:
      raise RuntimeError(f"git symbolic-ref origin/HEAD failed: {sym.stderr.strip()[:200]}")
    if head is not None and (head in existing or ref_exists(cwd, head)):
      return head
  for ref in TRUNK_FALLBACKS:
    if ref in existing:
      return ref
  return None


def trunk_name(ref):
  for prefix in ("refs/remotes/origin/", "refs/heads/"):
    if ref.startswith(prefix):
      return ref[len(prefix):]
  return ref


def worktree_entries(cwd):
  """One {"path", "branch"} per worktree of the repo, the main checkout included; branch is None when detached."""
  result = run_git(cwd, "worktree", "list", "--porcelain", "-z")
  if result.returncode != 0:
    raise RuntimeError(f"git worktree list failed: {result.stderr.strip()[:200]}")
  entries = []
  current = None
  for field in result.stdout.split("\0"):
    if not field:
      current = None
      continue
    key, _, value = field.partition(" ")
    if key == "worktree":
      current = {"path": Path(value), "branch": None}
      entries.append(current)
    elif key == "branch" and current is not None:
      current["branch"] = trunk_name(value)
  return entries


def source_repo(cwd):
  value = git_value(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir")
  if value is None:
    return None
  common = resolved(value)
  if common.name == ".git":
    return common.parent
  git_dir = git_value(cwd, "rev-parse", "--path-format=absolute", "--git-dir")
  toplevel = git_value(cwd, "rev-parse", "--path-format=absolute", "--show-toplevel")
  if git_dir is not None and resolved(git_dir) == common and toplevel is not None:
    return resolved(toplevel)
  try:
    trees = worktree_entries(cwd)
  except (OSError, RuntimeError):
    trees = []
  if trees:
    return resolved(trees[0]["path"])
  return common


def normalized_identity(url):
  text = url.strip().split("?", 1)[0].split("#", 1)[0]
  scheme = "://" in text
  if scheme:
    text = text.split("://", 1)[1]
  if "@" in text:
    text = text.split("@", 1)[1]
  if not scheme and ":" in text:
    host, _, tail = text.partition(":")
    text = f"{host}/{tail.lstrip('/')}"
  text = text.rstrip("/")
  if text.endswith(".git"):
    text = text[: -len(".git")]
  return text


def repo_identity(cwd, repo):
  result = run_git(cwd, "config", "--get", "remote.origin.url")
  if result.returncode == 1:
    return repo.name
  if result.returncode != 0:
    raise RuntimeError(f"git config remote.origin.url failed: {result.stderr.strip()[:200]}")
  url = result.stdout.strip()
  if not url:
    return repo.name
  return normalized_identity(url) or repo.name


def branch_of_ref(ref):
  return ref[len("refs/heads/"):] if ref.startswith("refs/heads/") else ref


def policy_file():
  return home_directory() / ".claude" / "policies" / "personal-main-closeout" / "ignore.jsonl"


def read_policy():
  """The policy file as (records, bad_lines).

  `records` holds every JSON object in file order. `bad_lines` holds the 1-based
  numbers of lines that are not a JSON object: a damaged line must stay visible,
  because skipping it silently turns one user decision into a reminder that
  never stops, or one that never comes. A missing file is an empty policy.
  """
  try:
    content = policy_file().read_text(encoding="utf-8")
  except FileNotFoundError:
    return [], []
  records = []
  bad_lines = []
  for number, line in enumerate(content.splitlines(), start=1):
    if not line.strip():
      continue
    try:
      record = json.loads(line)
    except ValueError:
      bad_lines.append(number)
      continue
    if not isinstance(record, dict):
      bad_lines.append(number)
      continue
    records.append(record)
  return records, bad_lines


def ignore_entries(records):
  """Branch-preservation entries: records that carry both `identity` and `ref`."""
  entries = []
  for record in records:
    identity = record.get("identity")
    ref = record.get("ref")
    if not isinstance(identity, str) or not isinstance(ref, str):
      continue
    tip = record.get("tip")
    entries.append(
      {
        "identity": normalized_identity(identity),
        "branch": branch_of_ref(ref),
        "tip": tip if isinstance(tip, str) else None,
      }
    )
  return entries


# `"ref": "*"` 把整個 repo 交給別的工具或 agent 管（例如 Codex 做到一半的專案），
# 收尾檢查對它一律不報；只有使用者明確核准才寫進 ignore.jsonl。
def repo_excluded(identity, entries):
  target = identity.lower()
  return any(entry["branch"] == "*" and entry["identity"].lower() == target for entry in entries)


def _repo_rule(identity, records, key, valid):
  """Last value of a per-repo rule record: an object with `identity` and `key` and no `ref`.

  The last record wins so a rule is changed by appending, never by editing a line.
  """
  target = identity.lower()
  value = None
  for record in records:
    owner = record.get("identity")
    if not isinstance(owner, str) or "ref" in record or key not in record:
      continue
    if normalized_identity(owner).lower() != target or not valid(record[key]):
      continue
    value = record[key]
  return value


def declared_trunk(identity, records):
  """The branch this repo's policy names as its trunk, or None for the default."""
  name = _repo_rule(identity, records, "trunk", lambda value: isinstance(value, str) and value.strip())
  return name.strip() if name else None


def pushed_equal_enabled(identity, records):
  """Whether pushed branches level with their remote are left out of this repo's pending list."""
  return _repo_rule(identity, records, "pushed_equal", lambda value: isinstance(value, bool)) is True


def level_with_remote(cwd, branch):
  """True when the local branch and `origin/<branch>` are the same commit right now.

  Compared at read time on purpose: a recorded answer would go stale the moment
  the branch moved, which is the repeated bookkeeping this rule replaces.
  """
  local = git_value(cwd, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}")
  remote = git_value(cwd, "rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{branch}")
  return local is not None and local == remote


def child_repositories(parent, include_hidden=False):
  """Direct child directories of `parent` that are git checkouts.

  The closeout check skips dot-prefixed children (tool-owned folders such as
  `.worktrees`); the nightly run passes `include_hidden` because a real repo
  such as the trials ledger lives in one.
  """
  children = []
  for child in sorted(parent.iterdir()):
    if not child.is_dir():
      continue
    if child.name.startswith(".") and not include_hidden:
      continue
    try:
      os.lstat(child / ".git")
    except (FileNotFoundError, NotADirectoryError):
      continue
    except OSError:
      # Unreadable directory: include so caller surfaces "unreadable" instead of silently skipping.
      children.append(child)
      continue
    children.append(child)
  return children


def scan_targets(parent, include_hidden=False):
  children = child_repositories(parent, include_hidden)
  if (parent / ".git").exists():
    return [parent, *children]
  return children


def _resolve_checkout(path):
  try:
    repo = source_repo(path)
  except subprocess.TimeoutExpired:
    return path, None, "timeout"
  return path, repo, "unreadable" if repo is None else None


def personal_repositories(map_checkouts=map):
  """Every personal repo on this machine as (checkout path, source repo, problem), each once.

  A linked worktree resolves to its source repo, so a repo is listed once however
  many checkouts it has. A checkout git cannot read comes back with source repo
  None and a problem of "unreadable" or "timeout", so the caller can report it
  instead of losing it.
  """
  home = home_directory()
  candidates = []
  projects = home / "Desktop" / "projects"
  if projects.is_dir():
    candidates.extend(scan_targets(projects, include_hidden=True))
  # 公司樹的頂層治理目錄（WORK_PARENTS）在 repo_scope 仍算 personal，收尾檢查照舊看它；
  # 這裡刻意不列，無人值守的夜間執行不判定也不寫入它。
  singles = (home / ".claude", home / "code" / "social-info")
  candidates.extend(path for path in singles if (path / ".git").exists())
  found = []
  seen = set()
  for path, repo, problem in map_checkouts(_resolve_checkout, candidates):
    key = repo if repo is not None else resolved(path)
    if key in seen or repo_scope(key) != "personal":
      continue
    seen.add(key)
    found.append((path, repo, problem))
  return found
