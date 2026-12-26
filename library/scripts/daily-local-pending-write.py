#!/usr/bin/env python3
"""Write the daily local-analysis workflow's pending_reports from its full result file.

The completion notification truncates long results, so main used to re-parse the
output by hand (KeyError, oversized prints). This reads the untruncated result file,
writes each report to its expected path, reads it back, and prints a short receipt.
Main stays the writer so a channel cannot claim a report it never wrote.
"""
import argparse
import datetime
import json
import os
import re
import sys
import tempfile

OUT_DIR = "~/code/social-info/reports/local-analysis"
KEY = re.compile(r"[a-z0-9][a-z0-9-]*")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
MAX_RESULT_BYTES = 64 * 1024 * 1024
# Rejected values are echoed into the receipt; keep them short so the receipt cannot truncate again.
ECHO_LIMIT = 200


def clip(value):
  return value[:ECHO_LIMIT] if isinstance(value, str) else None


def load_result(path):
  with open(path, "rb") as handle:
    raw = handle.read(MAX_RESULT_BYTES + 1)
  if len(raw) > MAX_RESULT_BYTES:
    raise ValueError(f"result file exceeds {MAX_RESULT_BYTES} bytes")
  data = json.loads(raw.decode("utf-8"))
  # The harness wraps the workflow return in {"summary", "result", ...}; accept either form.
  result = data.get("result") if isinstance(data, dict) and isinstance(data.get("result"), dict) else data
  if not isinstance(result, dict) or not isinstance(result.get("pending_reports"), list):
    raise ValueError("result has no pending_reports list")
  attempted = result.get("attempted", [])
  if not isinstance(attempted, list) or not all(isinstance(key, str) and KEY.fullmatch(key) for key in attempted):
    raise ValueError("attempted must be a list of channel keys")
  return result


def valid_date(text):
  if not DATE.fullmatch(text):
    return False
  try:
    datetime.date.fromisoformat(text)
  except ValueError:
    return False
  return True


def check(item, date, attempted, out_dir, seen):
  if not isinstance(item, dict):
    return "pending item is not an object"
  key = item.get("key")
  if not isinstance(key, str) or not KEY.fullmatch(key):
    return "invalid key"
  if key not in attempted:
    return "key was not attempted in this run"
  if key in seen:
    return "duplicate key in pending_reports"
  if item.get("report_path") != os.path.join(out_dir, f"{date}-{key}.md"):
    return "report_path is not this date's path for the key"
  body = item.get("report_markdown")
  if not isinstance(body, str) or not body.strip():
    return "report_markdown is empty or not text"
  try:
    body.encode("utf-8")
  except UnicodeEncodeError:
    return "report_markdown is not valid UTF-8 text"
  if os.path.islink(item["report_path"]):
    return "report_path is a symlink"
  return None


def write_back(path, body):
  data = body.encode("utf-8")
  fd, temp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".pending-", suffix=".md")
  try:
    with os.fdopen(fd, "wb") as handle:
      handle.write(data)
    os.replace(temp, path)
  finally:
    if os.path.exists(temp):
      os.unlink(temp)
  # Bytes, not text: text mode turns CRLF into LF on read and would fail a correct write.
  with open(path, "rb") as handle:
    return handle.read() == data


def receipt(item):
  if not isinstance(item, dict):
    return {"key": None, "report_path": None, "chars": 0, "deferred_writeback": False}
  body = item.get("report_markdown")
  return {"key": clip(item.get("key")), "report_path": clip(item.get("report_path")),
          "chars": len(body) if isinstance(body, str) else 0,
          "deferred_writeback": bool(item.get("deferred_writeback"))}


def index_mismatch(result):
  index = result.get("pending_index")
  if index is None:
    return None
  if not isinstance(index, list):
    return "pending_index is not a list"
  index_keys = [entry.get("key") if isinstance(entry, dict) else None for entry in index]
  report_keys = [item.get("key") if isinstance(item, dict) else None for item in result["pending_reports"]]
  return None if index_keys == report_keys else "pending_index keys differ from pending_reports"


def fail(message):
  print(json.dumps({"ok": False, "error": message}, ensure_ascii=False))
  return 2


def main():
  parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
  parser.add_argument("--result", required=True, help="workflow full result file (the path the notification names)")
  parser.add_argument("--date", required=True, help="run date, YYYY-MM-DD")
  parser.add_argument("--out-dir", default=OUT_DIR)
  parser.add_argument("--dry-run", action="store_true", help="validate only, write nothing")
  args = parser.parse_args()
  args.out_dir = args.out_dir.rstrip("/")
  use_home = args.out_dir == OUT_DIR
  if use_home:
    if not os.path.isabs(os.environ.get("HOME", "")):
      return fail("HOME must be absolute for the default report directory")
    args.out_dir = os.path.expanduser(OUT_DIR)
  if (not os.path.isabs(args.out_dir) or re.search(r"[\x00-\x1f\x7f]", args.out_dir) or
      any(part in ("", ".", "..") for part in args.out_dir[1:].split("/"))):
    return fail("--out-dir must be an absolute directory without empty or dot components")
  if not valid_date(args.date):
    return fail("--date must be a real YYYY-MM-DD date")
  try:
    result = load_result(args.result)
  except (OSError, ValueError, UnicodeDecodeError) as error:
    return fail(str(error))
  if result.get("date") not in (None, args.date):
    return fail(f"result date {clip(str(result.get('date')))} differs from --date")
  mismatch = index_mismatch(result)
  if mismatch:
    return fail(mismatch)
  attempted = set(result.get("attempted", []))
  seen = set()
  rows = []
  for item in result["pending_reports"]:
    if use_home and isinstance(item, dict):
      path = item.get("report_path")
      if isinstance(path, str) and path.startswith(OUT_DIR + "/"):
        item = {**item, "report_path": os.path.expanduser(path)}
    row = receipt(item)
    try:
      problem = check(item, args.date, attempted, args.out_dir, seen)
      if problem:
        row.update({"written": False, "error": problem})
      elif args.dry_run:
        seen.add(item["key"])
        row.update({"written": False, "dry_run": True})
      else:
        seen.add(item["key"])
        row["written"] = write_back(item["report_path"], item["report_markdown"])
        if not row["written"]:
          row["error"] = "read-back differs from report_markdown"
    except (OSError, ValueError, TypeError) as error:
      row.update({"written": False, "error": clip(str(error))})
    rows.append(row)
  ok = all(row.get("written") or row.get("dry_run") for row in rows)
  print(json.dumps({"ok": ok, "date": args.date, "count": len(rows), "reports": rows}, ensure_ascii=False))
  return 0 if ok else 2


if __name__ == "__main__":
  sys.exit(main())
