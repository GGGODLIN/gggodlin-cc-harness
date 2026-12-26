編輯 `SKILL.md` 或 command 時，如果找到對應測試，這支 hook 會攔下同一 session、同一檔案的第一次修改並列出測試。看完再重試。放行只表示提醒過，**不表示已跑過測試**。

**先確認信任範圍。** [查找工具](/library/scripts/contract-test-helper.sh)會讀取目標檔頭、測試檔裡的路徑和同一 skill 的測試目錄。這支 hook 不執行列出的命令；若另裝[編輯後自動測試](/library/install/hooks/contract-test-receipt-gate.sh.md)，請先確認信任那些測試和依賴。

如果 skill 有 `evals/eval.yaml`，清單可能列出 `~/.local/bin/skill-up`。這是手動評測提示，工具要自備。即使提醒寫著「改完必須跑上列測試」，也不代表你已授權 agent 執行外部評測。執行前先核對程式位置、輸出目錄、資料去向和費用；缺工具或未獲授權時，保留該項為未驗證。

1. 準備 Bash、`jq`、Python 3。在公開 repo 根目錄執行 `bash hooks/contract-test-preflight-gate.test.sh`。確認退出碼為 0、最後一行有 `fail=0`。也可以用 `bash scripts/contract-test-helper.sh skills/agent-dispatch/SKILL.md` 只看清單。
2. 備份自己的設定及同名檔。將[提醒 hook](/library/hooks/contract-test-preflight-gate.sh)和查找工具依原相對路徑放入 `~/.claude/`，兩檔都保留執行權限。
3. 對照 [settings.json](/library/settings.json)，只在 `PreToolUse` 加一條 matcher `Write|Edit`、命令 `~/.claude/hooks/contract-test-preflight-gate.sh`、逾時 10 秒的註冊。已有同一條就不要重複加入。

如果出現 `contract-test helper failed; allowing edit.`，請查工具的位置與執行權限。查找失敗會放行，沒有提醒不能當作沒有測試。

**移除**：先撤掉這條註冊，再還原提醒 hook。自動測試也用同一份查找工具，確認沒有其他使用者後才移除或還原工具。
