**啟用前先確認信任測試程式與依賴。** 編輯 `SKILL.md` 或 command 後，`PostToolUse` 會在當前工作目錄以你的權限自動執行符合條件的測試。測試可以讀寫檔案或連網。執行器會篩選命令和路徑，不會隔離測試內容。無法確認時不要註冊；可先用[編輯前提醒](/library/install/hooks/contract-test-preflight-gate.sh.md)查看清單。

1. 準備 Bash、`jq`、Python 3，另備測試用到的 Node.js 等工具。在公開 repo 根目錄執行 `bash hooks/contract-test-receipt-gate.test.sh`，確認退出碼為 0、最後一行有 `fail=0`。
2. 備份自己的設定及同名檔。將[收據 hook](/library/hooks/contract-test-receipt-gate.sh)、[查找工具](/library/scripts/contract-test-helper.sh)及[執行器](/library/scripts/contract-test-run)依原相對路徑放入 `~/.claude/`，三檔都保留執行權限。若已安裝編輯前提醒，請用同一版的查找工具。
3. 對照 [settings.json](/library/settings.json)，只加入下列兩條，各一次，命令都是 `~/.claude/hooks/contract-test-receipt-gate.sh`，逾時各 35 秒。不要覆蓋整份設定。
   - `PostToolUse`，matcher `Edit|Write`：自動執行支援的 Bash、Python、Node.js 測試。執行器不會自動執行清單裡的 `skill-up run evals/eval.yaml` 提示，也不替它開收據。只有這項提示時，沒有收據不代表評測通過。
   - `Stop`，不設 matcher：核對待驗項目和這個 session 的收據，不會代跑。若缺少有效的成功收據，可能要求先修正；重複攔截有上限，能結束不代表測試通過。

**驗證**：在可信的測試副本修改一份有契約測試的檔案。核對 `~/.claude/logs/contract-test-pending/` 的待驗紀錄和 `~/.claude/logs/contract-test-runs/` 的收據。確認目標、測試檔及最新結果相符。收據會記錄本機路徑和 session 識別，測試失敗時可能顯示測試輸出，不要公開原始紀錄。

若看到 `contract-test wrapper unavailable; allowing edit.` 或 `contract-test helper failed; allowing edit.`，先檢查兩支工具是否齊全且可執行。即使 hook 正常退出，這次修改也可能沒有跑測試。

**移除**：先撤掉上述兩條註冊，再移除或還原收據 hook 和執行器。若仍用編輯前提醒，保留共用查找工具。這些步驟不會刪掉已寫入的紀錄。
