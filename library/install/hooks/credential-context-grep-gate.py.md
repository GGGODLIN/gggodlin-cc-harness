這支 hook 會拒絕它辨識出的憑證檔前後文搜尋，避免把命中行旁邊的金鑰帶進對話。

它不保證辨識所有檔名或指令，也不檢查每一筆輸出的內容。

**驗證範圍**：私人端保留原驗收；公開版以兩個合成案例替代。兩題使用相同的搜尋條件，分別確認受保護的設定檔會被拒絕、一般原始碼不會被誤擋。這只驗證 hook 對模擬輸入的判斷，不會真的執行這兩次搜尋。涉及敏感操作的兩道原題只在私人端驗證；公開測試通過不代表已驗證那些情況。

**先測試**：在公開 repo 根目錄執行 `python3 -IB hooks/credential-context-grep-gate.test.py`。保留[測試](/library/hooks/credential-context-grep-gate.test.py)和[主程式](/library/hooks/credential-context-grep-gate.py)在同一目錄。測試用暫存目錄和合成資料，不需要真的金鑰。結束碼為 0 且看到 `CREDENTIAL_CONTEXT_GREP_GATE_ALL_PASS` 才算通過；這不代表你的設定檔已在檢查範圍內。

### 必要接線：設定並驗證要保護的位置

🔌 接線點：搜尋保護的設定檔位置 — 見 WIRING.md

1. 先備妥 `/usr/bin/python3`、`rg` 和 Git。目錄搜尋會用到 `rg`，追蹤檔案的查詢會用到 Git。缺工具時不要假設檢查範圍相同。
2. 只改自己的本機副本。保留主程式 `KNOWN_RELATIVE` 的通用範例，逐一補入要保護的檔案相對於家目錄的位置，每項一個字串。例如 `~/demo-tool/profile.json` 填 `"demo-tool/profile.json",`。不要填檔案內容、提交這份副本或使用真實憑證測試。
3. 在副本根目錄執行下例。每次把 `rel` 改成剛才填的一項。程式只在暫存家目錄建立合成資料，送出兩個模擬事件，不執行搜尋。受保護位置要回覆 `deny`，普通檔案要放行。兩項都符合才會印出 `LOCATION_CHECK_OK`。

```bash
python3 -IB - <<'PY'
import json, os, subprocess, tempfile
from pathlib import Path

rel = Path('demo-tool/profile.json')
if not rel.parts or rel.is_absolute() or '..' in rel.parts or str(rel).startswith('~'):
    raise SystemExit('請使用相對於家目錄的檔案位置')
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp).resolve()
    home = root / 'home'
    protected = home / rel
    protected.parent.mkdir(parents=True)
    protected.write_text('{}')
    ordinary = root / 'notes.txt'
    ordinary.write_text('sample')
    for target, expected in [(protected, 'deny'), (ordinary, 'allow')]:
        event = {'hook_event_name': 'PreToolUse', 'tool_name': 'Grep', 'cwd': str(root),
                 'tool_input': {'path': str(target), 'pattern': 'sample', 'context': 1, 'output_mode': 'content'}}
        result = subprocess.run(['/usr/bin/python3', '-I', 'hooks/credential-context-grep-gate.py'],
                                input=json.dumps(event), text=True, capture_output=True, check=True,
                                env={'HOME': str(home), 'PATH': os.environ['PATH']})
        reply = result.stdout.strip()
        actual = json.loads(reply)['hookSpecificOutput']['permissionDecision'] if reply else 'allow'
        if actual != expected:
            raise SystemExit('位置驗證未通過，請先檢查副本及設定')
    print('LOCATION_CHECK_OK')
PY
```

如果使用符號連結，還須在暫存家目錄以合成檔案重現連結配置，分別確認連結和目標都受保護。普通檔測試不能代替這一步。任何位置未確認、結果不明或測試失敗，都不要安裝或註冊，也不能宣稱該位置已受保護。換版或搬移後重新驗證。

### 驗證通過後再安裝

**資料去向**：拒絕搜尋時，程式會嘗試在本機 `~/.claude/logs/credential-context-grep-audit.jsonl` 記下時間、session 識別、工具、結果和目標檔名。若不能留下這些資料，請勿啟用。紀錄寫入失敗時仍可能拒絕搜尋。

**安裝**：備份同名檔案和設定。把主程式放在 `~/.claude/hooks/credential-context-grep-gate.py`。由 Python 讀取，不需要執行權限。對照[公開設定](/library/settings.json)，在自己的 `~/.claude/settings.json` 只加入下列一條；已有相同註冊就不重複加。

- `PreToolUse`（matcher `Grep|Bash`）：`/usr/bin/python3 -I ~/.claude/hooks/credential-context-grep-gate.py`（`timeout: 5`）

**預期結果**：在獨立空目錄裡，用只含 `{}` 的 `providers.json` 和一份普通的 `notes.txt` 做對照。讓 Grep 在每份檔案中搜尋 `sample` 並顯示前後各一行。前者應收到 `deny`，後者不應被這支 hook 攔下。只看程式退出碼分不出兩者。

**停用與移除**：從自己的設定移除上述單條註冊，保留其他 hook。確認沒有其他註冊使用同一支程式後，再移走主程式。既有紀錄另行保留。若要復原，還原備份並核對註冊只出現一次。
