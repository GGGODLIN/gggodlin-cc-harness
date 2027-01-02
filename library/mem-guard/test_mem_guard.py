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
from unittest.mock import patch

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
    # Absolute argv would leak the test runner's scratch session into this detached fixture.
    launcher = ("import subprocess,sys\n"
                f"p=subprocess.Popen([sys.executable,{self.name!r}],start_new_session=True,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)\n"
                "p.stdout.readline(); print(p.pid)\n")
    pid = int(subprocess.run([sys.executable, "-c", launcher], cwd=self.dir, check=True, capture_output=True,
                             text=True, env=clean_env(**env)).stdout)
    self.addCleanup(lambda: pid in procs.table() and os.kill(pid, 9))
    return pid

  def mine(self, rows):
    return [r for r in rows if r["name"] == self.name]

  def set_mode(self, value):
    guard.write_json(Path(_state) / "config.json", {"mode": value})

  def hook(self, session, agent=None, event="PostToolUse"):
    payload = {"session_id": session, "hook_event_name": event, **({"agent_id": agent} if agent else {})}
    out = subprocess.run(["/usr/bin/python3", "-I", str(HOOK)], input=json.dumps(payload), check=False, capture_output=True, text=True, env=os.environ)
    self.assertEqual(out.returncode, 0)
    return json.loads(out.stdout)["hookSpecificOutput"]["additionalContext"] if out.stdout else ""


class Watch(Base):
  def test_observe_warns_and_does_not_kill(self):
    p = self.hold(CLAUDE_CODE_SESSION_ID=self.session)
    row, = self.mine(guard.Guard().scan())
    self.assertFalse(row["killed"])
    self.assertIsNone(p.poll())
    text = self.hook(self.session)
    self.assertIn(str(p.pid), text)
    self.assertIn("高用量", text)
    for part in ("失控", "kill -9", "memcap --gb 2", "不要原樣重跑"):
      self.assertNotIn(part, text)

  def critical_growth(self, *pids):
    # The test threshold is deliberately tiny. Never expose other processes to a simulated emergency.
    def table():
      return {pid: p for pid in pids if (p := procs.read(pid)) and not p.zombie}

    with patch.object(procs, "table", table), patch.object(procs, "pressure", return_value="critical"), \
         patch.object(procs, "footprint") as size:
      g = guard.Guard()
      for step in range(3):
        size.side_effect = lambda pid, step=step: guard.LIMIT + step * (1 << 20) if pid == pids[0] else 0
        rows = g.scan()
        if step < 2:
          self.assertIn(pids[0], table())
      return rows

  def test_kill_ends_it_and_the_agent_learns_why(self):
    self.set_mode("kill")
    p = self.hold(CLAUDE_CODE_SESSION_ID=self.session)
    row, = self.critical_growth(p.pid)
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
    self.critical_growth(p.pid, child)
    self.assertEqual(p.wait(5), -9)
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
    pid = self.hold_detached(TMPDIR="")
    self.assertEqual(self.critical_growth(pid), [])
    self.assertIn(pid, procs.table())

  def test_local_model_is_left_alone(self):
    self.set_mode("kill")
    shutil.copy(self.dir / self.name, self.dir / "mlx_lm_server.py")
    p = self.hold("mlx_lm_server.py", CLAUDE_CODE_SESSION_ID=self.session)
    self.assertEqual(self.critical_growth(p.pid), [])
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
    text = self.hook(self.session)
    self.assertIn("收到通知後同名程式再次達到提醒門檻", text)
    self.assertIn("第 2 次", text)

  def test_second_runaway_before_the_notice_was_read_is_not_a_retry(self):
    """Two tests in one tool call: the agent has read nothing yet when the second one starts."""
    self.hold(CLAUDE_CODE_SESSION_ID=self.session)
    g = guard.Guard()
    g.scan()
    self.hold(CLAUDE_CODE_SESSION_ID=self.session)
    row, = self.mine(g.scan())
    self.assertEqual(row["nth"], 1)
    text = self.hook(self.session)
    self.assertIn(self.name, text)
    self.assertNotIn("收到通知後同名程式再次達到提醒門檻", text)
    self.assertNotIn("第 2 次", text)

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


class Pressure(Base):
  def setUp(self):
    super().setUp()
    self.guard = guard.Guard()
    self.p = procs.Proc(70001, 1, 70001, time.time())
    self.sibling = procs.Proc(70002, 1, 70002, self.p.start)
    self.table = self.mock(procs, "table")
    self.mock(procs, "args_env").return_value = ([self.name], {"CLAUDE_CODE_SESSION_ID": self.session})
    self.size = self.mock(procs, "footprint")
    self.pressure = self.mock(procs, "pressure")
    self.kill = self.mock(procs, "kill")
    self.kill.return_value = True
    self.user = self.mock(guard, "tell_user")
    self.user.return_value = "off"

  def mock(self, module, name):
    patcher = patch.object(module, name)
    self.addCleanup(patcher.stop)
    return patcher.start()

  def scan(self, offset, pressure="critical", sibling=None):
    sizes = {self.p.pid: guard.LIMIT + offset}
    rows = {self.p.pid: self.p}
    if sibling is not None:
      sizes[self.sibling.pid] = guard.LIMIT + sibling
      rows[self.sibling.pid] = self.sibling
    self.size.side_effect = sizes.__getitem__
    self.table.return_value = rows
    self.pressure.return_value = pressure
    return self.guard.scan()

  def test_bad_config_keeps_observing_consecutive_samples(self):
    for raw in ("{", "[]", "null", '"kill"', "true", "42", '{"mode": ["kill"]}'):
      with self.subTest(raw=raw):
        self.guard = guard.Guard()
        self.set_mode("observe")
        self.scan(0)
        (Path(_state) / "config.json").write_text(raw)
        self.assertEqual(guard.mode(), "observe")
        self.scan(1)
        self.assertTrue(self.scan(2)[0]["would_kill"])
        self.kill.assert_not_called()

  def test_escalation_does_not_wait_for_doubling_or_count_as_a_retry(self):
    first, = self.scan(0, "normal")
    self.assertFalse(first["would_kill"])
    self.assertNotIn("kill -9", self.user.call_args.args[0])
    self.assertTrue(self.hook(self.session))
    self.assertEqual(self.scan(1, "warning"), [])
    urgent, = self.scan(2)
    self.assertTrue(urgent["would_kill"])
    self.assertFalse(urgent["killed"])
    self.assertEqual(urgent["pressure"], "critical")
    self.assertEqual(urgent["found"][0]["samples_gib"], [(guard.LIMIT + i) / guard.GB for i in range(3)])
    self.assertIn("觀察", self.user.call_args.args[0])
    self.assertIn("危急", self.hook(self.session))
    self.assertEqual(self.scan(3), [])
    self.kill.assert_not_called()
    self.assertEqual(len(self.guard.history), 1)
    records = self.records("decision")
    self.assertEqual([row["would_kill"] for row in records], [False, True, True])
    self.assertEqual([row["ident"] for row in self.records("delivery")], [first["ident"], urgent["ident"]])
    self.assertEqual(self.user.call_count, 2)

  def records(self, kind):
    path = Path(_state) / "incidents.jsonl"
    return [row for row in map(json.loads, path.read_text().splitlines()) if row.get("kind") == kind]

  def test_observe_rechecks_even_when_the_notice_is_suppressed(self):
    self.scan(0)
    self.scan(1)
    self.scan(2)
    self.pressure.side_effect = ["critical", "normal"]
    self.assertEqual(self.scan(3), [])
    checked = self.records("decision")[-1]
    self.assertTrue(checked["candidate"])
    self.assertFalse(checked["would_kill"])
    self.assertEqual(checked["found"][0]["recheck"], "pressure_recovered")
    self.assertEqual(self.records("critical_no_candidate")[-1]["reasons"], {"pressure_recovered": 1})
    self.kill.assert_not_called()

  def test_observe_never_sends_a_signal_even_if_mode_changes_during_recheck(self):
    self.scan(0)
    self.scan(1)
    with patch.object(guard, "mode", side_effect=["observe", "kill"]):
      self.scan(2)
    self.kill.assert_not_called()
    self.assertEqual(self.records("decision")[-1]["found"][0]["recheck"], "mode_changed")

  def test_drop_at_recheck_invalidates_old_growth_in_both_modes(self):
    for mode in ("observe", "kill"):
      with self.subTest(mode=mode):
        self.guard = guard.Guard()
        self.set_mode(mode)
        self.scan(0)
        self.scan(1)
        self.size.side_effect = [guard.LIMIT + 2, guard.LIMIT - 1]
        self.guard.scan()
        self.scan(3)
        self.scan(4)
        self.kill.assert_not_called()
        self.assertEqual(self.records("decision")[-1]["found"][0]["recheck"], "footprint_dropped")
        self.assertTrue(self.scan(5)[0]["would_kill"])
        self.assertEqual(self.kill.call_count, int(mode == "kill"))

  def test_long_gap_or_clock_rollback_restarts_growth(self):
    self.set_mode("kill")
    start = time.time()
    for gap, awake in ((31, 31), (-1, 1), (15, 10)):
      with self.subTest(gap=gap), patch.object(guard, "clocks", return_value=(start, 0)) as clock:
        self.guard = guard.Guard()
        self.scan(0)
        self.scan(1)
        clock.return_value = (start + gap, awake)
        self.scan(2)
        self.assertEqual(self.records("critical_no_candidate")[-1]["reasons"], {"sample_gap": 1})
        self.scan(3)
        self.kill.assert_not_called()
        clock.return_value = (start + gap + 30, awake + 30)
        row, = self.scan(4)
        self.assertEqual(row["found"][0]["sample_times"], [start + gap, start + gap, start + gap + 30])
        self.kill.assert_called_once_with(self.p)
        self.kill.reset_mock()

  def test_failed_group_decision_tracks_only_previously_recorded_candidates(self):
    self.scan(0, "normal", sibling=-1)
    self.scan(1, "normal", sibling=0)
    first, = self.scan(2, sibling=1)
    self.assertEqual([item["pid"] for item in first["found"]], [self.p.pid])
    with patch.object(guard, "log", side_effect=OSError("decision")) as save, self.assertRaises(OSError):
      self.scan(100, sibling=2)
    failed = save.call_args.args[0]
    self.assertEqual(failed["kind"], "decision")
    self.assertEqual([item["pid"] for item in failed["found"]], [self.p.pid, self.sibling.pid])
    self.table.return_value = {}
    self.guard.scan()
    self.assertEqual([(r["pid"], r["candidate_id"], r["alive"], r["peak_gib"]) for r in self.records("followup")],
                     [(self.p.pid, first["ident"], False, (guard.LIMIT + 100) / guard.GB)])
    self.kill.assert_not_called()

  def test_unwritten_followup_peak_survives_a_drop_and_is_recorded_once(self):
    self.scan(0, "normal")
    self.scan(1, "normal")
    first, = self.scan(2)
    with patch.object(guard, "log", side_effect=OSError("followup")) as save, self.assertRaises(OSError):
      self.scan(100, "normal")
    self.assertEqual(save.call_args.args[0]["kind"], "followup")
    self.scan(-1, "normal")
    self.scan(-1, "normal")
    self.table.return_value = {}
    self.guard.scan()
    self.assertEqual([(r["candidate_id"], r["alive"], r["peak_gib"]) for r in self.records("followup")],
                     [(first["ident"], alive, (guard.LIMIT + 100) / guard.GB) for alive in (True, False)])
    self.assertEqual(self.user.call_count, 2)

  def test_another_groups_log_error_cannot_hide_a_rechecked_peak(self):
    procs.args_env.side_effect = lambda pid: ([f"{pid}.py"], {"CLAUDE_CODE_SESSION_ID": self.session})
    self.scan(-1, "normal", sibling=0)
    self.scan(0, "normal", sibling=1)
    first, = self.scan(1, sibling=2)
    self.size.side_effect = [guard.LIMIT + n for n in (2, 3, 2, 100)]
    with patch.object(guard, "log", side_effect=OSError("first decision")) as save, self.assertRaises(OSError):
      self.guard.scan()
    self.assertEqual(save.call_args.args[0]["name"], f"{self.p.pid}.py")
    self.table.return_value = {}
    self.guard.scan()
    self.assertEqual([(r["pid"], r["candidate_id"], r["peak_gib"]) for r in self.records("followup")],
                     [(self.sibling.pid, first["ident"], (guard.LIMIT + 100) / guard.GB)])
    self.kill.assert_not_called()

  def test_candidate_followup_tracks_peak_below_threshold_and_pid_reuse(self):
    self.scan(0, "normal")
    self.scan(1, "warning")
    first, = self.scan(2)
    self.assertEqual(first["found"][0]["sample_pressures"], ["normal", "warning", "critical"])
    self.assertEqual(self.scan(100), [])
    self.assertEqual(self.scan(-guard.LIMIT + 100, "normal"), [])
    self.p = procs.Proc(self.p.pid, 1, self.p.pgid, self.p.start + 1)
    self.scan(-guard.LIMIT + 200, "warning")
    self.scan(-guard.LIMIT + 300, "normal")
    alive, gone = self.records("followup")
    self.assertEqual([alive["alive"], gone["alive"]], [True, False])
    self.assertEqual([alive["pressure"], gone["pressure"]], ["normal", "warning"])
    for row in (alive, gone):
      self.assertEqual(row["candidate_id"], first["ident"])
      self.assertEqual(row["started"], first["found"][0]["started"])
      self.assertEqual(row["peak_gib"], (guard.LIMIT + 100) / guard.GB)
    self.assertEqual(self.user.call_count, 2)

  def test_critical_without_candidate_explains_the_gap_without_notifying(self):
    self.scan(0, "normal")
    self.scan(0)
    self.scan(0)
    self.scan(-1)
    self.scan(-1, "normal")
    self.assertEqual([r["reasons"] for r in self.records("critical_no_candidate")],
                     [{"too_few_samples": 1}, {"not_increasing": 1}, {"none_at_limit": 1}])
    self.assertEqual(self.user.call_count, 1)

  def test_partial_signal_names_the_right_pid_and_recheck_outcome(self):
    self.set_mode("kill")
    self.scan(0, sibling=0)
    self.scan(1, sibling=1)
    self.hook(self.session)
    self.pressure.side_effect = ["critical", "critical", "normal"]
    row, = self.scan(2, sibling=2)
    self.assertEqual([r["killed"] for r in row["found"]], [True, False])
    self.assertEqual([r["would_kill"] for r in row["found"]], [True, False])
    self.assertEqual(self.records("decision")[-1]["killed_pids"], [self.p.pid])
    text = self.hook(self.session)
    self.assertIn(f"SIGKILL：{self.p.pid}", text)
    self.assertNotIn(f"SIGKILL：{self.sibling.pid}", text)
    self.assertIn("不要原樣重跑", text)

  def grow_same_name_jobs(self):
    jobs = {self.p.pid: "first", self.sibling.pid: "second"}
    procs.args_env.side_effect = lambda pid: ([self.name, jobs[pid]], {"CLAUDE_CODE_SESSION_ID": self.session})
    self.scan(0, sibling=0)
    self.scan(1, sibling=1)
    self.assertIn(f"指令：{self.name} first", self.hook(self.session))

  def test_observation_shows_the_command_that_passed_recheck(self):
    self.grow_same_name_jobs()
    self.pressure.side_effect = ["critical", "normal", "critical"]
    self.scan(2, sibling=2)
    text = self.hook(self.session)
    self.assertIn(f"候選 PID：{self.sibling.pid}。", text)
    self.assertIn(f"指令：{self.name} second", text)
    self.kill.assert_not_called()

  def test_partial_signal_shows_the_command_that_received_the_signal(self):
    self.set_mode("kill")
    self.grow_same_name_jobs()
    self.kill.side_effect = [False, True]
    row, = self.scan(2, sibling=2)
    self.assertEqual(row["killed_pids"], [self.sibling.pid])
    text = self.hook(self.session)
    self.assertIn(f"SIGKILL：{self.sibling.pid}。", text)
    self.assertIn(f"指令：{self.name} second", text)

  def test_failed_second_decision_does_not_consume_the_first_warning(self):
    procs.args_env.side_effect = lambda pid: ([f"{pid}.py"], {"CLAUDE_CODE_SESSION_ID": self.session})
    record = guard.log

    def fail_second(row):
      if row["kind"] == "decision" and row["name"] == f"{self.sibling.pid}.py":
        raise OSError("second decision")
      record(row)

    with patch.object(guard, "log", fail_second), self.assertRaisesRegex(OSError, "second decision"):
      self.scan(0, "normal", sibling=0)
    self.assertEqual([r["name"] for r in self.records("decision")], [f"{self.p.pid}.py"])
    self.user.assert_not_called()
    self.assertEqual(self.hook(self.session), "")
    self.scan(0, "normal", sibling=0)
    text = self.hook(self.session)
    for pid in (self.p.pid, self.sibling.pid):
      self.assertEqual(text.count(f"指令：{pid}.py"), 1)
    self.assertEqual(self.scan(0, "normal", sibling=0), [])
    self.assertEqual(self.user.call_count, 2)

  def test_history_error_does_not_drop_a_pending_emergency(self):
    self.scan(-1, "normal", sibling=0)
    self.scan(-1, "normal", sibling=1)
    self.assertIn(f"PID {self.sibling.pid}）", self.hook(self.session))
    conflict = guard.STATE / "recent.tmp"
    conflict.mkdir()
    with self.assertRaises(IsADirectoryError):
      self.scan(0, sibling=2)
    conflict.rmdir()
    text = self.hook(self.session)
    self.assertIn(f"PID {self.p.pid}）", text)
    self.assertIn(f"候選 PID：{self.sibling.pid}。", text)
    self.assertEqual([r["ident"] for r in self.records("delivery")], [r["ident"] for r in self.records("decision")])
    self.assertEqual(self.scan(0, "normal", sibling=2), [])
    self.assertEqual(self.user.call_count, 3)
    self.kill.assert_not_called()

  def test_failed_delivery_record_does_not_skip_or_replay_a_warning(self):
    procs.args_env.side_effect = lambda pid: ([f"{pid}.py"], {"CLAUDE_CODE_SESSION_ID": self.session})
    record = guard.log
    failed = []

    def fail_first_receipt(row):
      if row["kind"] == "delivery" and not failed:
        failed.append(row["ident"])
        raise OSError("first receipt")
      record(row)

    with patch.object(guard, "log", fail_first_receipt), self.assertRaisesRegex(OSError, "first receipt"):
      self.scan(0, "normal", sibling=0)
    first, second = self.records("decision")
    self.assertEqual(failed, [first["ident"]])
    self.assertEqual([r["ident"] for r in self.records("delivery")], [second["ident"]])
    text = self.hook(self.session)
    for pid in (self.p.pid, self.sibling.pid):
      self.assertEqual(text.count(f"指令：{pid}.py"), 1)
    self.assertEqual(self.scan(0, "normal", sibling=0), [])
    self.assertEqual(self.user.call_count, 2)

  def test_notification_errors_cannot_erase_or_delay_other_decisions(self):
    self.set_mode("kill")
    procs.args_env.side_effect = lambda pid: ([f"{pid}.py"], {"CLAUDE_CODE_SESSION_ID": self.session})
    self.scan(0, sibling=0)
    self.scan(1, sibling=1)
    counts = []

    def fail(*args):
      counts.append((self.kill.call_count, len(self.records("decision"))))
      raise RuntimeError("test delivery error")

    self.user.side_effect = fail
    with patch.object(guard, "deliver", side_effect=fail):
      rows = self.scan(2, sibling=2)
    self.assertEqual(counts, [(2, 4)] * 4)
    self.assertEqual(len(rows), 2)
    for row in self.records("delivery")[-2:]:
      self.assertEqual((row["told"], row["user"]), ("error:RuntimeError", "error:RuntimeError"))
    self.assertEqual(len(self.guard.samples), 2)

  def test_hook_cannot_consume_a_notice_while_it_is_being_written(self):
    folder = guard.STATE / "notices" / self.session
    write = Path.write_text
    during = []

    def pause(path, text):
      if path.parent == folder:
        write(path, text[:12])
        during.append(self.hook(self.session))
      return write(path, text)

    with patch.object(Path, "write_text", pause):
      row, = self.scan(0, "normal")
    self.assertEqual(row["told"], "hook")
    self.assertEqual(during, [""])
    self.assertIn(f"指令：{self.name}", self.hook(self.session))
    self.assertEqual(self.hook(self.session), "")
    self.assertIn(f"指令：{self.name}", self.hook(self.session, "helper"))

  def test_failed_write_leaves_no_partial_notice(self):
    folder = guard.STATE / "notices" / self.session
    write = Path.write_text

    def interrupt(path, text):
      if path.parent == folder:
        write(path, text[:12])
        raise OSError("interrupted notice")
      return write(path, text)

    with patch.object(Path, "write_text", interrupt):
      row, = self.scan(0, "normal")
    self.assertEqual(row["told"], "error:OSError")
    self.assertEqual(self.hook(self.session), "")
    self.assertEqual(list(folder.iterdir()), [])
    self.scan(guard.LIMIT, "normal")
    self.assertIn(f"指令：{self.name}", self.hook(self.session))

  def test_same_name_jobs_notify_their_own_sessions_despite_a_user_channel_error(self):
    other = str(uuid.uuid4())
    sessions = {self.p.pid: self.session, self.sibling.pid: other}
    procs.args_env.side_effect = lambda pid: ([self.name, str(pid)], {"CLAUDE_CODE_SESSION_ID": sessions[pid]})
    self.user.side_effect = [RuntimeError("test delivery error"), "off"]
    self.scan(0, sibling=0)
    self.assertEqual([r["user"] for r in self.records("delivery")], ["error:RuntimeError", "off"])
    for pid, session in sessions.items():
      with self.subTest(pid=pid):
        text = self.hook(session)
        self.assertIn(f"指令：{self.name} {pid}", text)
        self.assertEqual(text.count("指令："), 1)
        self.assertEqual(self.hook(session), "")

  def test_sleep_between_sampling_and_recheck_blocks_a_signal(self):
    self.set_mode("kill")
    self.scan(0)
    self.scan(1)
    start = time.time()
    with patch.object(guard, "clocks", side_effect=[(start, time.clock_gettime(time.CLOCK_UPTIME_RAW)),
                                                    (start + 5, time.clock_gettime(time.CLOCK_UPTIME_RAW))]):
      self.scan(2)
    self.assertEqual(self.records("decision")[-1]["found"][0]["recheck"], "stale_sample")
    self.kill.assert_not_called()

  def test_off_discards_tracking_and_leaves_incident_log_untouched(self):
    self.scan(0)
    self.scan(1)
    self.scan(2)
    path = Path(_state) / "incidents.jsonl"
    original = path.read_bytes()
    self.set_mode("off")
    self.assertEqual(self.scan(3), [])
    self.assertEqual(path.read_bytes(), original)
    self.set_mode("observe")
    self.scan(4)
    self.assertFalse(self.records("decision")[-1]["candidate"])
    self.assertEqual(self.records("followup"), [])

  def test_redirected_incident_log_is_rejected_without_touching_target(self):
    other = self.dir / "unrelated"
    other.write_bytes(b"unchanged")
    path = Path(_state) / "incidents.jsonl"
    path.parent.mkdir(exist_ok=True)
    for create in (lambda: path.symlink_to(other), lambda: os.link(other, path), lambda: os.mkfifo(path)):
      create()
      try:
        with self.assertRaises(OSError):
          guard.log({"kind": "decision"})
        self.assertEqual(other.read_bytes(), b"unchanged")
      finally:
        path.unlink()

  def test_only_current_critical_pressure_permits_action(self):
    self.set_mode("kill")
    for i, level in enumerate(("critical", "critical", "normal", "warning", "unknown")):
      self.scan(i, level)
      self.kill.assert_not_called()
    self.scan(5)
    self.kill.assert_called_once_with(self.p)

  def test_plateau_drop_and_below_threshold_break_growth(self):
    self.set_mode("kill")
    for offset in (0, 1, 1, 2, 0, 1, -1, 0, 1):
      self.scan(offset)
      self.kill.assert_not_called()
    self.scan(2)
    self.kill.assert_called_once_with(self.p)

  def test_retry_limit_only_lowers_the_warning(self):
    self.set_mode("kill")
    self.scan(0)
    self.assertTrue(self.hook(self.session))
    self.p = procs.Proc(self.p.pid, 1, self.p.pgid, time.time() + 1)
    retry, = self.scan(-3)
    self.assertEqual(retry["nth"], 2)
    for offset in (-2, -1, 0, 1):
      self.scan(offset)
    self.kill.assert_not_called()
    self.scan(2)
    self.kill.assert_called_once_with(self.p)

  def test_same_name_does_not_pull_in_a_stable_sibling(self):
    self.set_mode("kill")
    self.scan(0)
    self.scan(1)
    rows = self.scan(2, sibling=10)
    self.assertEqual({(r["found"][0]["pid"], r["would_kill"]) for r in rows},
                     {(self.p.pid, True), (self.sibling.pid, False)})
    self.kill.assert_called_once_with(self.p)

  def test_off_and_pid_reuse_discard_samples(self):
    self.set_mode("kill")
    self.scan(0)
    self.scan(1)
    self.p = procs.Proc(self.p.pid, 1, self.p.pgid, self.p.start + 1)
    self.scan(2)
    self.scan(3)
    self.set_mode("off")
    self.assertEqual(self.scan(4), [])
    self.set_mode("kill")
    self.scan(5)
    self.scan(6)
    self.kill.assert_not_called()
    self.scan(7)
    self.kill.assert_called_once_with(self.p)

  def test_pressure_recovers_before_signal(self):
    self.set_mode("kill")
    self.scan(0)
    self.scan(1)
    self.pressure.side_effect = ["critical", "normal"]
    self.scan(2)
    self.kill.assert_not_called()
    self.pressure.side_effect = None
    self.scan(3)
    self.kill.assert_called_once_with(self.p)

  def test_mode_is_rechecked_and_observation_cannot_hide_a_later_emergency(self):
    for step in range(3):
      self.scan(step)
    self.kill.assert_not_called()
    self.set_mode("kill")
    with patch.object(guard, "mode", side_effect=["kill", "observe"]) as mode:
      self.scan(3)
      self.assertEqual(mode.call_count, 2)
      self.kill.assert_not_called()
    self.scan(4)
    self.kill.assert_called_once_with(self.p)

  def test_footprint_drop_before_signal_cancels_action(self):
    self.set_mode("kill")
    self.scan(0)
    self.scan(1)
    self.table.return_value = {self.p.pid: self.p}
    self.size.side_effect = [guard.LIMIT + 2, guard.LIMIT - 1]
    self.guard.scan()
    self.kill.assert_not_called()

  def test_no_family_signals_after_pid_reuse(self):
    self.set_mode("kill")
    self.scan(0)
    self.scan(1)
    replacement = procs.Proc(self.p.pid, 1, self.p.pgid, self.p.start + 1)
    child = procs.Proc(70003, self.p.pid, self.p.pgid, replacement.start)
    self.table.side_effect = [{self.p.pid: self.p}, {replacement.pid: replacement, child.pid: child}]
    self.scan(2)
    self.kill.assert_not_called()


class Cap(Base):
  def cap(self, *args, code=GROW, **env):
    (self.dir / self.name).write_text(code)
    return subprocess.run([sys.executable, "-I", str(MEMCAP), *args, "--", sys.executable, str(self.dir / self.name)],
                          check=False, capture_output=True, text=True, env=clean_env(**env), timeout=30)

  def leftovers(self):
    return subprocess.run(["pgrep", "-f", self.name], check=False, capture_output=True, text=True).stdout.split()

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
                         check=False, capture_output=True, text=True, env=clean_env(), timeout=30)
    self.assertEqual((out.returncode, out.stdout, out.stderr), (0, "hi\n", ""))

  def test_second_breach_of_the_same_command_says_so(self):
    self.cap("--gb", "0.3")
    self.assertIn("第 2 次", self.cap("--gb", "0.3").stderr)


class Portable(Base):
  """What a reader without the author's own notification channels gets."""

  def test_sysctl_uses_dispatch_flags_and_fails_safe(self):
    def read_level(name, out, size, new, length):
      self.assertEqual(name, b"kern.memorystatus_vm_pressure_level")
      out._obj.value = flag
      size._obj.value = count
      return status

    with patch.object(procs._libc, "sysctlbyname", read_level):
      for flag, count, status, expected in ((1, 4, 0, "normal"), (2, 4, 0, "warning"), (4, 4, 0, "critical"),
                                             (3, 4, 0, "unknown"), (4, 2, 0, "unknown"), (4, 4, -1, "unknown")):
        self.assertEqual(procs.pressure(), expected)

  def test_limits_follow_this_machine(self):
    ram = 1 << 30
    self.assertEqual([round(x / ram, 1) for x in guard.default_limits(24 * ram)], [10.0, 2.0])
    self.assertEqual([round(x / ram, 1) for x in guard.default_limits(16 * ram)], [6.7, 1.3])

  def test_notice_names_the_real_memory_size(self):
    self.hold(CLAUDE_CODE_SESSION_ID=self.session)
    guard.Guard().scan()
    self.assertIn(f"這台有 {guard.RAM / guard.GB:.0f} GiB", self.hook(self.session))

  def test_without_channels_the_hook_still_tells_and_the_log_says_so(self):
    self.hold(CLAUDE_CODE_SESSION_ID=self.session, HC_TERMINAL_ID="t1")
    row, = self.mine(guard.Guard().scan())
    self.assertEqual((row["told"], row["user"]), ("hook", "off"))
    self.assertTrue(self.hook(self.session))


class Hook(Base):
  def test_garbage_in_is_silence(self):
    (Path(_state) / "notices/any").mkdir(parents=True)
    for text in ("", "not json", "[]", '{"session_id": "../../etc"}'):
      out = subprocess.run(["/usr/bin/python3", "-I", str(HOOK)], input=text, check=False, capture_output=True, text=True, env=os.environ)
      self.assertEqual((out.returncode, out.stdout, out.stderr), (0, "", ""))


if __name__ == "__main__":
  unittest.main()
