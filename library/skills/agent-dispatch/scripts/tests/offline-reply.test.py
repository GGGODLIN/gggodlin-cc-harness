import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


READER = Path(__file__).resolve().parents[1] / 'worker-turns.py'


class OfflineReplyTest(unittest.TestCase):
  def read_reply(self, text, code, status, run_status='SUCCESS'):
    with tempfile.TemporaryDirectory() as tmp:
      path = Path(tmp) / 'sample reply.json'
      data = {'conversation_id': 'demo-1', 'status': run_status, 'response': text}
      path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
      result = subprocess.run(
        [sys.executable, '-EsSB', str(READER), '--harness', 'agy', '--reply', str(path)],
        cwd=tmp, env={'HOME': tmp, 'TMPDIR': tmp}, capture_output=True, encoding='utf-8', timeout=10,
      )
    self.assertEqual(result.returncode, code, result.stderr)
    reply = json.loads(result.stdout)
    self.assertEqual((reply['harness'], reply['session'], reply['status']), ('agy', 'demo-1', status))
    self.assertIs(reply['delivered'], code == 0)
    return reply

  def test_delivered(self):
    text = '做完了\n範例報告：標題清楚。'
    self.assertEqual(self.read_reply(text, 0, 'delivered')['reply'], text)

  def test_stuck(self):
    self.assertEqual(self.read_reply('卡住了：缺原文', 1, 'stuck')['missing'], '缺原文')

  def test_empty_response(self):
    self.read_reply('', 1, 'not_delivered')

  def test_failed_run_is_not_delivery(self):
    self.read_reply('做完了', 1, 'not_delivered', run_status='ERROR')


if __name__ == '__main__':
  unittest.main()
