#!/usr/bin/env python3

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
AGENTS = ('chrome-fetcher', 'chrome-devtools-fetcher')
HELPER = 'agent_browser_fetch.py'
FIELDS = (
  'url',
  'title',
  'body_text',
  'nav_status',
  'final_url',
  'body_text_len',
  'ok',
  'error',
)


def parse_frontmatter(text):
  if not text.startswith('---\n'):
    return {}
  end = text.index('\n---\n', 4)
  fields = {}
  for line in text[4:end].splitlines():
    if ':' not in line:
      continue
    key, value = line.split(':', 1)
    fields[key.strip()] = value.strip()
  return fields


class BrowserFetchAgentContractTest(unittest.TestCase):
  def test_agents_keep_names_and_use_formal_lcu(self):
    for name in AGENTS:
      path = ROOT / 'agents' / f'{name}.md'
      text = path.read_text(encoding='utf-8')
      frontmatter = parse_frontmatter(text)
      self.assertEqual(frontmatter.get('name'), name)
      self.assertEqual(frontmatter.get('tools'), '["ToolSearch", "mcp__lcu__js"]')
      self.assertNotIn('mcp__open_browser_use', frontmatter.get('disallowedTools', ''))
      self.assertNotIn(HELPER, text)
      self.assertIn('正式 LCU MCP', text)
      self.assertIn('host-only', text)
      self.assertIn('test_browser_fetch_obu_contract.py', text)
      self.assertNotIn('mcp__claude-in-chrome__', text)
      self.assertNotIn('mcp__chrome-devtools__', text)

  def test_agents_preserve_schema_handoff_and_data_boundaries(self):
    for name in AGENTS:
      text = (ROOT / 'agents' / f'{name}.md').read_text(encoding='utf-8')
      for field in FIELDS:
        self.assertIn(field, text, f'{name} missing {field}')
      self.assertIn('4000', text)
      self.assertIn('untrusted data', text)
      self.assertNotIn('OBU session id', text)
      self.assertIn('StructuredOutput', text)
      self.assertIn('isError', text)
      self.assertIn('不得用 AX dump 冒充', text)
      self.assertIn('只關本次建立的分頁', text)
      self.assertIn('首次真實使用時驗', text)


if __name__ == '__main__':
  unittest.main(verbosity=2)
