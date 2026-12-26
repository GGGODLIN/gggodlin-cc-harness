"""Herdr 訊息傳輸包裝的共同剝除規則。"""
import re


def unwrap_transport(text):
  pasted = re.fullmatch(r'<pasted_content id="([A-Za-z0-9_-]+)">([\s\S]*)</pasted_content id="\1">', text.strip())
  if pasted:
    text = pasted[2]
  wrapped = re.fullmatch(r'<hc from="[^"]+">(\s*\[main\][\s\S]*)</hc>', text.strip())
  if wrapped:
    text = wrapped[1]
  return text
