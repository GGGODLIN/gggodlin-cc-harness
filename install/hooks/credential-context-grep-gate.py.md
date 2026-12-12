agent 用帶前後文的搜尋（Grep 的 `context`、`grep`／`rg` 的 `-A`／`-B`／`-C`）查憑證設定檔時，命中行旁邊的金鑰行會一起進入 context；這支 gate 擋下這類搜尋，只輸出計數或檔名、不帶前後文的搜尋照常放行。

**安裝**：把 `hooks/credential-context-grep-gate.py` 複製到 `~/.claude/hooks/credential-context-grep-gate.py`，保留執行權限。憑證檔清單照原作者的工具配置寫，照用前先依自己的設定檔位置調整。

**註冊**：在 `~/.claude/settings.json` 的 `hooks` 加入下列項目（與公開版 `settings.json` 相同）：
- `PreToolUse`（matcher `Grep|Bash`）：`/usr/bin/python3 -I ~/.claude/hooks/credential-context-grep-gate.py`

**測試**：`hooks/credential-context-grep-gate.test.py`；在暫存目錄建假的設定檔與假金鑰，不連網。
