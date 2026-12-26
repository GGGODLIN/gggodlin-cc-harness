"""python3 -m unittest mem_guard/test_mem_guard.py  (real processes, each under 700 MB)"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOOK = next((p for p in (HERE.parent / "hooks/mem-guard-notice.py", Path.home() / ".claude/hooks/mem-guard-notice.py") if p.is_file()),
            Path("mem-guard-notice.py"))
MEMCAP = HERE / "memcap.py"
# Holds 400 MB, then waits: big enough to cross the test limit, never growing.
HOLD = "import sys,time\nx=b'x'*(400<<20)\nprint('up',flush=True)\ntime.sleep(60)\n"
GROW = "a=[]\nwhile True: a.append(bytes(1<<20)+b'x')\n"

os.environ.update(MEM_GUARD_LIMIT_GB="0.3", MEM_GUARD_REPEAT_GB="0.1", MEM_GUARD_CHANNELS="off")
_state = tempfile.mkdtemp(prefix="mem-guard-test-")
os.environ["MEM_GUARD_STATE"] = _state
sys.path.insert(0, str(HERE))
import guard
import procs


def clean_env(**extra):
  env = {k: v for k, v in os.environ.items() if k not in ("HC_TERMINAL_ID", "CLAUDE_CODE_SESSION_ID", "PWD", "OLDPWD")}
  return {**env, **extra}


class Base(unittest.TestCase):
  def setUp(self):
    self.dir = Path(tempfile.mkdtemp(prefix="mg-"))
    self.session = str(uuid.uuid4())
    self.started = []
    self.name = f"runaway-{self.session[:8]}.py"
    (self.dir / self.name).write_text(HOLD)

  def tearDown(self):
    for p in self.started:
      if p.poll() is None:
        p.kill()
      p.wait()
      if p.stdout:
        p.stdout.close()
    shutil.rmtree(self.dir)
    shutil.rmtree(_state, ignore_errors=True)

  def hold(self, name=None, wait=True, **env):
    p = subprocess.Popen([sys.executable, str(self.dir / (name or self.name))], stdout=subprocess.PIPE, text=True,
                         env=clean_env(**env), start_new_session=True)
    self.started.append(p)
    if wait:
      p.stdout.readline()
    return p

  def hold_detached(self, **env):
    """Its launcher is gone before the first scan, so only its own args and env can identify it."""
    launcher = ("import subprocess,sys\n"
                f"p=subprocess.Popen([sys.executable,{str(self.dir / self.name)!r}],start_new_session=True,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)\n"
                "p.stdout.readline(); print(p.pid)\n")
    pid = int(subprocess.run([sys.executable, "-c", launcher], capture_output=True, text=True, env=clean_env(**env)).stdout)
    self.addCleanup(lambda: pid in procs.table() and os.kill(pid, 9))
    return pid

  def mine(self, rows):
    return [r for r in rows if r["name"] == self.name]

  def set_mode(self, value):
    guard.write_json(Path(_state) / "config.json", {"mode": value})

  def hook(self, session, agent=None, event="PostToolUse"):
    payload = {"session_id": session, "hook_event_name": event, **({"agent_id": agent} if agent else {})}
    out = subprocess.run(["/usr/bin/python3", "-I", str(HOOK)], input=json.dumps(payload), capture_output=True, text=True, env=os.environ)
    self.assertEqual(out.returncode, 0)
    return json.loads(out.stdout)["hookSpecificOutput"]["additionalContext"] if out.stdout else ""


class Watch(Base):
  def test_observe_warns_and_does_not_kill(self):
    p = self.hold(CLAUDE_CODE_SESSION_ID=self.session)
    row, = self.mine(guard.Guard().scan())
    self.assertFalse(row["killed"])
    self.assertIsNone(p.poll())
    text = self.hook(self.session)
    self.assertIn(f"kill -9 {p.pid}", text)
    self.assertIn("不要原樣重跑", text)

  def test_kill_ends_it_and_the_agent_learns_why(self):
    self.set_mode("kill")
    p = self.hold(CLAUDE_CODE_SESSION_ID=self.session)
    row, = self.mine(guard.Guard().scan())
    self.assertTrue(row["killed"])
    self.assertEqual(p.wait(5), -9)
    text = self.hook(self.session)
    for part in (self.name, "SIGKILL", "不是測試自己失敗", "不要原樣重跑", "memcap"):
      self.assertIn(part, text)

  def test_kill_takes_children_too(self):
    self.set_mode("kill")
    (self.dir / self.name).write_text("import subprocess,sys\nc=subprocess.Popen(['sleep','60'])\nprint(c.pid,flush=True)\n" + HOLD)
    p = subprocess.Popen([sys.executable, str(self.dir / self.name)], stdout=subprocess.PIPE, text=True,
                         env=clean_env(CLAUDE_CODE_SESSION_ID=self.session))
    self.started.append(p)
    child = int(p.stdout.readline())
    p.stdout.readline()
    guard.Guard().scan()
    p.wait(5)
    time.sleep(0.2)
    self.assertNotIn(child, procs.table())

  def test_each_agent_of_the_session_is_told_once_and_others_never(self):
    self.hold(CLAUDE_CODE_SESSION_ID=self.session)
    guard.Guard().scan()
    self.assertTrue(self.hook(self.session))
    self.assertTrue(self.hook(self.session, "a3e5663983e943dcb"))
    self.assertEqual(self.hook(self.session), "")
    self.assertEqual(self.hook(self.session, "a3e5663983e943dcb"), "")
    self.assertEqual(self.hook(str(uuid.uuid4())), "")

  def test_orphan_with_stripped_env_is_traced_through_its_process_group(self):
    """The harness died, its grandchild lived on under pid 1 with a cleaned environment."""
    code = ("import subprocess,sys,time\n"
            f"subprocess.Popen([sys.executable,{str(self.dir / self.name)!r}],env={{'PATH':'/usr/bin'}})\ntime.sleep(60)\n")
    g = guard.Guard()
    harness = subprocess.Popen([sys.executable, "-c", code], env=clean_env(CLAUDE_CODE_SESSION_ID=self.session),
                               stdout=subprocess.PIPE, text=True, start_new_session=True)
    self.started.append(harness)
    g.owners.update(procs.table())
    harness.stdout.readline()
    harness.kill()
    harness.wait()
    row, = self.mine(g.scan())
    self.assertEqual(row["owner"]["session"], self.session)
    for f in row["found"]:
      os.kill(f["pid"], 9)

  def test_traced_through_scratch_path_after_restart(self):
    number = str(time.time_ns())
    learn = self.hold(CLAUDE_CODE_SESSION_ID=self.session, TMPDIR=f"/private/tmp/claude-501/s/{number}/scratchpad")
    lost = self.hold_detached(TMPDIR=f"/private/tmp/claude-501/s/{number}/scratchpad/tmp")
    row = self.mine(guard.Guard().scan())
    self.assertEqual({r["owner"]["session"] for r in row}, {self.session})
    self.assertEqual({f["pid"] for r in row for f in r["found"]}, {learn.pid, lost})

  def test_unknown_agent_is_broadcast(self):
    self.hold_detached(TMPDIR=f"/private/tmp/claude-501/s/{time.time_ns()}/scratchpad")
    row, = self.mine(guard.Guard().scan())
    self.assertEqual(row["told"], "broadcast")
    self.assertIn("不是你或你的 subagent 開的就忽略", self.hook(str(uuid.uuid4())))

  def test_program_no_agent_started_is_never_killed(self):
    self.set_mode("kill")
    pid = self.hold_detached()
    row, = self.mine(guard.Guard().scan())
    self.assertFalse(row["killed"])
    self.assertIn(pid, procs.table())

  def test_local_model_is_left_alone(self):
    self.set_mode("kill")
    shutil.copy(self.dir / self.name, self.dir / "mlx_lm_server.py")
    p = self.hold("mlx_lm_server.py", CLAUDE_CODE_SESSION_ID=self.session)
    self.assertEqual([r for r in guard.Guard().scan() if "mlx" in r["name"]], [])
    self.assertIsNone(p.poll())

  def test_below_the_limit_is_silent(self):
    (self.dir / self.name).write_text(HOLD.replace("400<<20", "150<<20"))
    self.hold(CLAUDE_CODE_SESSION_ID=self.session)
    self.assertEqual(self.mine(guard.Guard().scan()), [])

  def test_same_process_is_reported_once_until_it_doubles(self):
    self.hold(CLAUDE_CODE_SESSION_ID=self.session)
    g = guard.Guard()
    self.assertEqual(len(self.mine(g.scan())), 1)
    self.assertEqual(self.mine(g.scan()), [])

  def test_retry_after_the_notice_is_caught_earlier_and_escalates(self):
    self.hold(CLAUDE_CODE_SESSION_ID=self.session)
    g = guard.Guard()
    g.scan()
    self.assertTrue(self.hook(self.session))
    (self.dir / self.name).write_text(HOLD.replace("400<<20", "150<<20"))
    self.hold(CLAUDE_CODE_SESSION_ID=self.session)
    row, = self.mine(g.scan())
    self.assertEqual(row["nth"], 2)
    self.assertIn("第 2 次", self.hook(self.session))

  def test_second_runaway_before_the_notice_was_read_is_not_a_retry(self):
    """Two tests in one tool call: the agent has read nothing yet when the second one starts."""
    self.hold(CLAUDE_CODE_SESSION_ID=self.session)
    g = guard.Guard()
    g.scan()
    self.hold(CLAUDE_CODE_SESSION_ID=self.session)
    row, = self.mine(g.scan())
    self.assertEqual(row["nth"], 1)
    self.assertNotIn("又失控", self.hook(self.session))

  def test_three_at_once_are_one_notice_not_a_retry(self):
    for _ in range(3):
      self.hold(CLAUDE_CODE_SESSION_ID=self.session)
    row, = self.mine(guard.Guard().scan())
    self.assertEqual((len(row["found"]), row["nth"]), (3, 1))

  def test_slower_sibling_that_was_already_running_is_not_a_retry(self):
    g = guard.Guard()
    big = (self.dir / self.name).read_text()
    (self.dir / self.name).write_text(big.replace("400<<20", "150<<20"))
    self.hold(CLAUDE_CODE_SESSION_ID=self.session)
    (self.dir / self.name).write_text(big)
    self.hold(CLAUDE_CODE_SESSION_ID=self.session)
    self.assertEqual(len(self.mine(g.scan())), 1)
    self.assertEqual(self.mine(g.scan()), [])

  def test_off_is_off(self):
    self.set_mode("off")
    self.hold(CLAUDE_CODE_SESSION_ID=self.session)
    self.assertEqual(guard.Guard().scan(), [])


class Cap(Base):
  def cap(self, *args, code=GROW, **env):
    (self.dir / self.name).write_text(code)
    return subprocess.run([sys.executable, "-I", str(MEMCAP), *args, "--", sys.executable, str(self.dir / self.name)],
                          capture_output=True, text=True, env=clean_env(**env), timeout=30)

  def leftovers(self):
    return subprocess.run(["pgrep", "-f", self.name], capture_output=True, text=True).stdout.split()

  def test_memory(self):
    out = self.cap("--gb", "0.3", "--sec", "20")
    self.assertEqual(out.returncode, 137)
    self.assertIn("也可能這支程式本來就要這麼多", out.stderr)
    self.assertNotIn("多半是迴圈", out.stderr)
    self.assertEqual(self.leftovers(), [])

  def test_a_healthy_type_check_sized_program_fits_the_default(self):
    """A type check of a large TypeScript project can pass 2 GB and still finish by itself."""
    out = self.cap(code="x=b'x'*(2300<<20)\nimport time; time.sleep(0.5)\nprint('done')")
    self.assertEqual((out.returncode, out.stdout), (0, "done\n"), out.stderr)

  def test_time_does_not_claim_a_loop(self):
    out = self.cap("--sec", "0.5", code="import time; time.sleep(30)")
    self.assertEqual(out.returncode, 124)
    self.assertIn("也可能只是本來就慢", out.stderr)

  def test_detached_grandchild_with_stripped_env(self):
    grow = self.dir / f"grow-{self.name}"
    grow.write_text(GROW)
    code = (f"import subprocess,sys,time\nsubprocess.Popen([sys.executable,{str(grow)!r}],start_new_session=True,"
            "env={'PATH':'/usr/bin'})\ntime.sleep(20)\n")
    self.assertEqual(self.cap("--gb", "0.3", "--sec", "15", code=code).returncode, 137)
    self.assertEqual(self.leftovers(), [])

  def test_passes_output_and_exit_code_through(self):
    out = self.cap(code="import sys; print('hi'); sys.exit(3)")
    self.assertEqual((out.returncode, out.stdout, out.stderr), (3, "hi\n", ""))

  def test_works_inside_another_memcap(self):
    (self.dir / self.name).write_text("print('hi')")
    out = subprocess.run([sys.executable, str(MEMCAP), "--", sys.executable, str(MEMCAP), "--gb", "3", "--sec", "600", "--", sys.executable, str(self.dir / self.name)],
                         capture_output=True, text=True, env=clean_env(), timeout=30)
    self.assertEqual((out.returncode, out.stdout, out.stderr), (0, "hi\n", ""))

  def test_second_breach_of_the_same_command_says_so(self):
    self.cap("--gb", "0.3")
    self.assertIn("第 2 次", self.cap("--gb", "0.3").stderr)


class Portable(Base):
  """What a reader without the author's own notification channels gets."""

  def test_limits_follow_this_machine(self):
    ram = 1 << 30
    self.assertEqual([round(x / ram, 1) for x in guard.default_limits(24 * ram)], [10.0, 2.0])
    self.assertEqual([round(x / ram, 1) for x in guard.default_limits(16 * ram)], [6.7, 1.3])

  def test_notice_names_the_real_memory_size(self):
    self.hold(CLAUDE_CODE_SESSION_ID=self.session)
    guard.Guard().scan()
    self.assertIn(f"這台有 {guard.RAM / guard.GB:.0f} GB", self.hook(self.session))

  def test_without_channels_the_hook_still_tells_and_the_log_says_so(self):
    self.hold(CLAUDE_CODE_SESSION_ID=self.session, HC_TERMINAL_ID="t1")
    row, = self.mine(guard.Guard().scan())
    self.assertEqual((row["told"], row["user"]), ("hook", "off"))
    self.assertTrue(self.hook(self.session))


class Hook(Base):
  def test_garbage_in_is_silence(self):
    (Path(_state) / "notices/any").mkdir(parents=True)
    for text in ("", "not json", "[]", '{"session_id": "../../etc"}'):
      out = subprocess.run(["/usr/bin/python3", "-I", str(HOOK)], input=text, capture_output=True, text=True, env=os.environ)
      self.assertEqual((out.returncode, out.stdout, out.stderr), (0, "", ""))


if __name__ == "__main__":
  unittest.main()
