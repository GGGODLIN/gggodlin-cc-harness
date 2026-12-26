import collections
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from ccsi_transcripts import CcsiError, TranscriptSourcesUnavailable, check_transcript_sources, list_transcripts


def main():
  cut = time.time() - 3 * 86400
  query = dict(vendors=['cc'], since=datetime.fromtimestamp(cut, timezone.utc).isoformat(), subagents='exclude')
  files = list_transcripts(**query)
  d = collections.defaultdict(list); src = collections.Counter()
  for f in files:
    for line in open(f, errors='replace'):
      if '"durationMs"' not in line or ('hookInfos' not in line and 'hook_' not in line):
        continue
      try: e = json.loads(line)
      except Exception: continue
      if 'hookInfos' in e:
        ev = e.get('subtype') or e.get('type')
        for h in [h for h in e['hookInfos'] if 'durationMs' in h]:
          d[(ev, h.get('command', '')[:70])].append(int(h['durationMs']))
        src[ev] += 1
      a = e.get('attachment') or {}
      if a.get('type', '').startswith('hook_') and 'durationMs' in a and a.get('hookEvent') in ('UserPromptSubmit', 'Stop'):
        d[('att:' + a['hookEvent'], a.get('command', '')[:70])].append(int(a['durationMs']))
  check_transcript_sources(**query)
  print('files', len(files), 'summary entries by subtype', dict(src))
  def pct(v, p): v = sorted(v); return v[min(len(v) - 1, int(p * len(v)))]
  for (ev, cmd), v in sorted(d.items(), key=lambda kv: -pct(kv[1], .95)):
    print(f'{ev[:26]:26} n={len(v):5} p50={pct(v,.5):6} p95={pct(v,.95):6} max={max(v):6}  {cmd}')


if __name__ == '__main__':
  try:
    main()
  except TranscriptSourcesUnavailable as error:
    sys.exit(error.skip_message)
  except CcsiError as error:
    sys.exit(str(error))
