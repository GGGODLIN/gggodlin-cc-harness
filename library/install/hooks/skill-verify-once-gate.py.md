Self-Verify 稽查第一次沒過時，main 容易再派一次 auditor 或叫它改判，讓稽查失去意義；這支 gate 擋下同一回合對同一 skill 的第二次稽查。

**安裝**：把 `hooks/skill-verify-once-gate.py` 複製到 `~/.claude/hooks/skill-verify-once-gate.py`，保留執行權限。

**註冊**：在 [公開設定](/library/settings.json) 核對以下三條。只有第一條在背景執行；不要把它的欄位套到執行前的兩條。這支 hook 針對 `skill-verify-auditor`，不涵蓋其他角色的稽查。
- `PostToolUse`（matcher `Agent`）：`python3 ~/.claude/hooks/skill-verify-once-gate.py post-agent`（`async: true`、`asyncRewake: true`、`timeout: 660`）
- `PreToolUse`（matcher `Agent`）：`python3 ~/.claude/hooks/skill-verify-once-gate.py pre-agent || exit 2`（`timeout: 10`）
- `PreToolUse`（matcher `SendMessage`）：`python3 ~/.claude/hooks/skill-verify-once-gate.py pre-sendmessage || exit 2`（`timeout: 10`）

**測試**：`hooks/skill-verify-once-gate.test.py`；裡面的路徑照原作者的機器寫，換環境可能要改。
