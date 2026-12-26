agent 刪 git worktree（常帶 `--force`）時，裡面還沒 commit 或沒進主線的檔案會一起消失；這支 gate 在 `git worktree remove` 前比對會遺失的檔案，和主線不同就擋下，並告訴 agent 先 `git -C <worktree> stash push -u` 或開 branch 存起來，存完再刪就放行。

**安裝**：把 `hooks/worktree-remove-gate.py` 複製到 `~/.claude/hooks/worktree-remove-gate.py`，保留執行權限。

**註冊**：在 `~/.claude/settings.json` 的 `hooks` 加入下列項目（與公開版 `settings.json` 相同）：
- `PreToolUse`（matcher `Bash`）：`python3 ~/.claude/hooks/worktree-remove-gate.py`（timeout 30 秒）

**測試**：`hooks/worktree-remove-gate.test.py`；在暫存目錄建真的 git repo 與 worktree，不連網。
