"""Run session-retro validate once, keeping the raw streams out of the preview."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile


VALIDATOR = Path.home() / 'code/social-info/scripts/local-analysis/session-retro.py'


def brief(text):
  line = ' '.join(text.split())
  return line if len(line) <= 100 else line[:99] + '…'


def main():
  parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
  parser.add_argument('--plan', type=Path, required=True, help='其餘參數沿用 session-retro.py validate')
  args, _ = parser.parse_known_args()
  summary = {'pass': False, 'passed': None, 'failed': None, 'reasons': []}
  try:
    # 補跑會重用同一份 plan，逐次分目錄才能保留前一輪的失敗與警告。
    folder = Path(tempfile.mkdtemp(prefix='validate-', dir=args.plan.resolve().parent))
    stdout, stderr = folder / 'stdout.json', folder / 'stderr.log'
    with stdout.open('wb') as out, stderr.open('wb') as err:
      summary.update(stdout_path=str(stdout), stderr_path=str(stderr))
      rc = subprocess.run([sys.executable, '-I', VALIDATOR, 'validate', *sys.argv[1:]],
                          stdout=out, stderr=err).returncode
  except OSError as error:
    summary['reasons'] = [f'無法建立驗收紀錄或啟動驗收：{error.strerror}（{args.plan}）']
    print(json.dumps(summary, ensure_ascii=False))
    return 2

  try:
    raw = json.loads(stdout.read_bytes())
    if 'error' in raw:
      summary['reasons'] = [brief(raw['error'])]
    else:
      counts = raw['counts']
      failed = [u for u in raw['units'] if u['pass'] is not True]
      summary.update(passed=counts['passed'], failed=counts['failed'], validation_path=raw['validation_path'])
      summary['reasons'] = [brief(f"{u['unit']}: {'; '.join(u['errors'])}") for u in failed[:3]]
      summary['pass'] = rc == 0 and raw['pass'] is True and not failed and counts['failed'] == 0
      if not summary['pass'] and not failed:
        summary['reasons'] = [f'驗收未通過（退出碼 {rc}），請查原始紀錄']
  except (ValueError, KeyError, TypeError, AttributeError):
    summary['reasons'] = ['驗收 JSON 無法判讀，請查原始輸出和錯誤紀錄']
  print(json.dumps(summary, ensure_ascii=False))
  return rc if rc else (0 if summary['pass'] else 2)


if __name__ == '__main__':
  sys.exit(main())
