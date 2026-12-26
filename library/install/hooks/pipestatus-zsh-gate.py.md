為了避免測試失敗卻只看到 `tail` 成功，這個 hook 在 Bash 工具執行前，攔下幾種會掩蓋測試退出碼的寫法。

## 先在 repo 裡測試

需要 Python 3。保留同一版的 [hook](/library/hooks/pipestatus-zsh-gate.py)、[測試](/library/hooks/pipestatus-zsh-gate.test.py) 和 [設定範例](/library/settings.json) 的相對位置，在 repo 根目錄執行：

```bash
python3 -IB hooks/pipestatus-zsh-gate.test.py
```

退出碼為 0，且末行顯示 `All … checks passed.` 才算通過。測試從自己的位置找檔，直接呼叫 repo 裡的 hook，並核對設定範例。這不代表 Claude Code 已載入你自己的設定。

## 自行接線

先備份 `~/.claude/settings.json` 和已有的同名檔案。把 hook 複製到 `~/.claude/hooks/pipestatus-zsh-gate.py`。對照設定範例，只在 `hooks.PreToolUse` 的 `Bash` matcher 下加入這一筆。若已有相同指令，別重複加入。

- `type: command`，`timeout: 5`
- `command`：`python3 ~/.claude/hooks/pipestatus-zsh-gate.py`

在 Bash 或 zsh 終端機貼上這段，直接檢查安裝位置。指令文字只當作資料，不會真的跑 `pytest`。拒絕時會嘗試寫入一筆稽核紀錄。

```bash
python3 ~/.claude/hooks/pipestatus-zsh-gate.py <<'JSON'
{"tool_name":"Bash","session_id":"local-check","tool_input":{"command":"pytest -q | tail -5"}}
JSON
```

先看 `hookSpecificOutput.permissionDecision` 是否為 `deny`。再把範例中的指令改成 `pytest -q`，應該沒有輸出。兩次都應正常退出；只看退出碼分不出是否被拒絕。這一步不會驗證 Claude Code 的註冊。

## 什麼情況會被拒絕？

- 測試輸出直接接 `tail`、`head` 或 `grep` 時，請拆開執行，或在執行管線的 shell 內先設 `set -o pipefail`。即使設了 `pipefail`，後面另接 `; echo done` 或用 `|| true` 吞掉失敗，仍可能掩蓋退出碼。
- 外層 shell 不是 Bash 時，直接用 `$PIPESTATUS` 可能取錯值。hook 看的是環境變數 `SHELL`，不是實際程序。
- 找不到直接呼叫的 `timeout`，或 `python3 -c` 的 f-string 因雙引號跳脫而無法解析，也可能被拒絕。

## 放行不代表測試成功

hook 只辨認常見寫法。沒收到提示時，仍要看測試輸出和退出碼。新版對 `cargo test -- --list` 這類只列出測試名稱的指令，以及用 `|| rc=$?` 保存退出碼的寫法，會減少攔截。它不會確認最後是否傳回失敗碼。

例如測試退出 7，後面只用 `echo` 印出 7，外層 shell 仍可能退出 0。若需要在測試後查看輸出，請在子 shell 裡先設 `rc=0`，測試失敗時用 `|| rc=$?` 保存退出碼，最後用 `exit "$rc"` 把結果傳回呼叫端。

**資料去向**：拒絕提示可能包含命中片段，例如測試檔路徑。稽核紀錄預設追加到 `~/.claude/logs/pipestatus-zsh-gate-audit.jsonl`，可用 `PIPESTATUS_GATE_AUDIT` 指定其他檔案。紀錄包含時間、session 識別碼、動作、原因和 shell，不含指令正文。

**停用與移除**：先移除自己加的那筆註冊，保留共用的 `Bash` matcher 和其他 hook。確認沒有其他設定引用後，才移除自己複製的檔案。若曾覆寫舊檔，從備份還原；設定只還原這次改動的部分。稽核檔另行保留或清理。
