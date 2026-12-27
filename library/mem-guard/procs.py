"""macOS process facts read straight from libproc/sysctl: no ps, so a scan of ~1000 processes stays under 0.1 s."""
from __future__ import annotations

import ctypes
import os
import signal
from dataclasses import dataclass

_proc = ctypes.CDLL("/usr/lib/libproc.dylib", use_errno=True)
_libc = ctypes.CDLL("/usr/lib/libSystem.dylib", use_errno=True)
_U32, _U64 = ctypes.c_uint32, ctypes.c_uint64


class _Bsd(ctypes.Structure):
  _fields_ = [(n, _U32) for n in (
    "flags", "status", "xstatus", "pid", "ppid", "uid", "gid", "ruid", "rgid", "svuid", "svgid", "rfu")] + [
    ("comm", ctypes.c_char * 16), ("name", ctypes.c_char * 32)] + [(n, _U32) for n in (
      "nfiles", "pgid", "pjobc", "tdev", "tpgid")] + [("nice", ctypes.c_int32), ("sec", _U64), ("usec", _U64)]


class _Usage(ctypes.Structure):
  _fields_ = [("uuid", ctypes.c_uint8 * 16)] + [(n, _U64) for n in (
    "user", "system", "pkg_wake", "int_wake", "pageins", "wired", "resident", "footprint", "start", "exit")]


@dataclass(frozen=True)
class Proc:
  pid: int
  ppid: int
  pgid: int
  start: float
  zombie: bool = False

  @property
  def key(self) -> tuple[int, float]:
    """A pid is reused; pid plus start time is not."""
    return self.pid, self.start


def read(pid: int) -> Proc | None:
  info = _Bsd()
  if _proc.proc_pidinfo(pid, 3, _U64(0), ctypes.byref(info), ctypes.sizeof(info)) != ctypes.sizeof(info):
    return None
  return Proc(pid, info.ppid, info.pgid, info.sec + info.usec / 1e6, info.status == 5)


def table() -> dict[int, Proc]:
  size = _proc.proc_listallpids(None, 0) + 256
  buffer = (ctypes.c_int * size)()
  count = _proc.proc_listallpids(buffer, ctypes.sizeof(buffer))
  return {p.pid: p for pid in buffer[:count] if pid > 0 and (p := read(pid)) and not p.zombie}


def pressure() -> str:
  # The sysctl exports NOTE_MEMORYSTATUS_PRESSURE_* flags, not XNU's internal enum.
  level = _U32()
  size = ctypes.c_size_t(ctypes.sizeof(level))
  if _libc.sysctlbyname(b"kern.memorystatus_vm_pressure_level", ctypes.byref(level), ctypes.byref(size), None, 0) != 0:
    return "unknown"
  if size.value != ctypes.sizeof(level):
    return "unknown"
  return {1: "normal", 2: "warning", 4: "critical"}.get(level.value, "unknown")


def footprint(pid: int) -> int:
  """Bytes the process is charged for, compressed and swapped pages included. RSS leaves those out,
  so a runaway whose memory got compressed can be missing from the top of the RSS list."""
  usage = _Usage()
  return usage.footprint if _proc.proc_pid_rusage(pid, 0, ctypes.byref(usage)) == 0 else 0


def args_env(pid: int) -> tuple[list[str], dict[str, str]]:
  mib, size = (ctypes.c_int * 3)(1, 49, pid), ctypes.c_size_t(1 << 20)
  buffer = ctypes.create_string_buffer(size.value)
  if _libc.sysctl(mib, 3, buffer, ctypes.byref(size), None, 0) != 0 or size.value < 4:
    return [], {}
  raw = buffer.raw[:size.value]
  argc = int.from_bytes(raw[:4], "little")
  rest = raw[4:]
  rest = rest[rest.find(b"\0"):].lstrip(b"\0")
  parts = [x.decode("utf-8", "replace") for x in rest.split(b"\0")]
  env = dict(x.split("=", 1) for x in parts[argc:] if "=" in x)
  return parts[:argc], env


def descendants(roots: set[int], rows: dict[int, Proc]) -> set[int]:
  found, grew = set(roots), True
  while grew:
    more = {p.pid for p in rows.values() if p.ppid in found} - found
    found |= more
    grew = bool(more)
  return found


def kill(proc: Proc) -> bool:
  """SIGKILL, only if the pid still belongs to the process that was measured."""
  now = read(proc.pid)
  if now is None or now.key != proc.key:
    return False
  try:
    os.kill(proc.pid, signal.SIGKILL)
  except (ProcessLookupError, PermissionError):
    return False
  return True
