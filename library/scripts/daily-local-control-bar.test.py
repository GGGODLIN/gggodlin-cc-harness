import json
from datetime import date, datetime
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).with_name('daily-local-control-bar.py')
DAY = date(2026, 12, 15)
START = '2026-12-07T16:00:00.000Z'
END = '2026-12-14T16:00:00.000Z'
SID = '00000000-1234-4567-8901-123456789012'
AUDIT = '[結案查漏｜fixture｜唯讀沙盒] 誤判請附證據反駁'


def handoff(ts, text, plugin='cc-mod-control-bar'):
  return {'type': 'user', 'timestamp': ts, 'sessionId': SID, 'origin': {'kind': 'plugin', 'name': plugin},
          'message': {'role': 'user', 'content': f'The {plugin} plugin sent a message:\n{text}'}}


def reply(text):
  return {'type': 'assistant', 'message': {'role': 'assistant', 'stop_reason': 'end_turn',
                                          'content': [{'type': 'text', 'text': text}]}}


class WeeklyReview(unittest.TestCase):
  def setUp(self):
    self.tmp = tempfile.TemporaryDirectory()
    self.addCleanup(self.tmp.cleanup)
    self.home = Path(self.tmp.name)
    self.chat = self.home / '.claude/projects/-fixture' / (SID + '.jsonl')
    self.chat.parent.mkdir(parents=True)
    self.log = self.home / '.cache/cc-ysk-log.jsonl'
    self.log.parent.mkdir()

  def collect(self, rows):
    self.chat.write_text(''.join(json.dumps(x, ensure_ascii=False) + '\n' for x in rows))
    hits = [{'path': str(self.chat), 'ts': x['timestamp']} for x in rows if 'timestamp' in x]
    with patch('subprocess.run') as run:
      run.return_value.stdout = ''.join(json.dumps(x) + '\n' for x in hits)
      result = runpy.run_path(str(SCRIPT))['collect'](DAY, self.home)
      sql = run.call_args.kwargs['input']
      self.assertIn(START, sql)
      self.assertIn(END, sql)
      self.assertIn('subagents', sql)
      return result

  def test_same_session_multiple_sources_and_human_boundary(self):
    rows = [handoff(START, AUDIT), {'type': 'user', 'message': {'content': [{'type': 'tool_result'}]}},
            reply('一條屬實，另一條誤判。不要輸出這段'),
            handoff('2026-12-08T00:00:00.000Z', '[該知道] 核實\n\n合作觀察：不要輸出這段'),
            {'type': 'user', 'origin': {'kind': 'human'}, 'message': {'content': '下一題'}},
            reply('誤報'), handoff('2026-12-08T02:00:00.000Z', '[該知道] 核實\n\n重要提醒：狀況'), reply('已處理')]
    result = self.collect(rows)
    self.assertEqual([(x['kind'], x['line'], x['reply'], x['disputed']) for x in result['handoffs']],
                     [('audit', 1, 3, True), ('observer', 4, None, False), ('ysk', 7, 8, False)])
    self.assertNotIn('不要輸出這段', json.dumps(result, ensure_ascii=False))

  def test_thinking_block_and_text_both_marked_end_turn(self):
    thinking = {'type': 'assistant', 'message': {'role': 'assistant', 'stop_reason': 'end_turn',
                                                'content': [{'type': 'thinking'}]}}
    result = self.collect([handoff(START, AUDIT), thinking, reply('紅燈是誤判')])
    self.assertEqual((result['handoffs'][0]['reply'], result['handoffs'][0]['disputed']), (3, True))

  def test_synthetic_api_error_is_not_a_main_reply(self):
    error = dict(reply('API Error'), isApiErrorMessage=True)
    error['message']['model'] = '<synthetic>'
    result = self.collect([handoff(START, AUDIT), error])
    self.assertIsNone(result['handoffs'][0]['reply'])

  def test_quotes_copied_summaries_and_other_plugins_are_not_handoffs(self):
    result = self.collect([handoff(START, AUDIT, 'other'), dict(handoff(START, AUDIT), isCompactSummary=True),
                           dict(handoff(START, AUDIT), origin={'kind': 'human'}), handoff(START, AUDIT), reply('屬實')])
    self.assertEqual([x['line'] for x in result['handoffs']], [4])
    self.assertFalse(result['handoffs'][0]['disputed'])
    self.assertTrue(result['warnings'])

  def test_only_explicit_feedback_inside_the_taipei_window(self):
    at = int(datetime.fromisoformat(START).timestamp() * 1000)
    rows = [dict(event='answered', at=at + offset, sessionId=SID, answer=answer, title='不複製標題')
            for offset, answer in [(-1, 'false_alarm'), (0, 'false_alarm'), (2, 'opened'), (3, 'ignored'),
                                   (4, 'superseded'), (5, 'overrated'), (6, 'not_relevant'), (7, 'helpful'),
                                   (7 * 86400000, 'helpful')]]
    self.log.write_text(''.join(json.dumps(x) + '\n' for x in rows))
    result = self.collect([])
    self.assertEqual([(v['at'], v['answer']) for v in result['votes']],
                     [(at, 'false_alarm'), (at + 5, 'overrated'), (at + 6, 'not_relevant'), (at + 7, 'helpful')])
    self.assertNotIn('不複製標題', json.dumps(result, ensure_ascii=False))
    self.assertEqual(result['warnings'], [])

  def test_short_log_and_broken_rows_are_visible(self):
    at = int(datetime.fromisoformat(START).timestamp() * 1000) + 86400000
    self.log.write_text('broken\n' + json.dumps(dict(event='checked', at=at)))
    result = self.collect([])
    self.assertEqual(result['votes'], [])
    self.assertIn('日誌', str(result['warnings']))
    self.assertIn('缺', str(result['warnings']))
    self.assertIn('解析', str(result['warnings']))


if __name__ == '__main__':
  unittest.main()
