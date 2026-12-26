一次升級很多工具時，個別工具的釘版或配套步驟容易被漏掉；這支 gate 在升級指令命中登記過的工具時要求先處理注意事項。

**安裝**：把 `hooks/tool-upgrade-guard.py` 複製到 `~/.claude/hooks/tool-upgrade-guard.py`，保留執行權限。

**註冊**：備妥下方清單並測試後，再對照[公開設定](/library/settings.json)的 `hooks`。只複製 `PreToolUse`、matcher `Bash` 中命令為 `python3 ~/.claude/hooks/tool-upgrade-guard.py` 的那一項，保留 `timeout: 10` 和 `statusMessage`。已註冊就不要重複加，不要覆蓋同組其他 hook。

**必要檔案**：預設讀 `~/.claude/references/tool-upgrade-notes.json`。清單缺失或格式錯誤時，啟用中的 hook 會拒絕它辨識出的升級指令，不保證辨識所有寫法。清單有效但沒登記該工具時，不會替它檢查指定版本。

- 如果要自建清單，可從[格式範例](/library/examples/tool-upgrade-notes/tool-upgrade-notes.json)開始。未暫緩時，`mode` 填 `nudge` 只提醒；填 `pinned` 還要補釘版欄位，見[主程式](/library/hooks/tool-upgrade-guard.py)的 `load_json`。
- 範例不含 `skillevaluator` 和 `chrome-devtools`。如果要保留這兩筆，請對照[隨附清單](/library/references/tool-upgrade-notes.json)，將需要的項目合併到自己的清單，先備份，不要覆蓋既有設定。前者的 `pin_file` 指向[指定版本來源](/library/scripts/skillevaluator-trial.py)，只需讀取，不要執行。後者的 `pin_files` 指向本機 MCP 設定，需有唯一明確的 `npx` 套件版本。多份設定的版本須一致，不要提交個人設定。
- 如果要暫緩更新，在該工具填入 `hold_until`（`YYYY-MM-DD`，含當日）和 `hold_reason`。暫緩期間即使版本相符也會拒絕。到期後仍檢查指定版本。若也使用[每日提醒](/library/social-info/scripts/local-analysis/cc-tool-updates-daily.sh)，兩者預設讀同一份清單；改位置時分別設定 hook 的 `TOOL_UPGRADE_NOTES` 和每日提醒的 `CCTOOL_UPGRADE_NOTES`。每日提醒不是升級授權。
- 若使用每日提醒，另備[追蹤清單](/library/social-info/scripts/local-analysis/cc-tool-manifest.json)和[忽略清單](/library/social-info/scripts/local-analysis/cc-tool-ignore.txt)。三份清單讀不到，或日報使用的格式有誤，報告會列「未檢查」。如果個別工具查不到新版號，先查報告的「未檢查」或 JSON 的 `errors`。日報只核對它讀取的欄位，不驗證 hook 的釘版來源或註冊。
- 如果只有暫緩項，文字報告仍會靜默；要核對暫緩清單，請看 `--json` 的 `held`。日報原測試第 5d 項要求看到暫緩段，若該案例沒有其他待列項目，就會因靜默而失敗。

**先用合成資料測試**：在公開 repo 根目錄執行 `bash hooks/tool-upgrade-guard.test.sh` 和 `python3 -IB hooks/tool-upgrade-guard-npm.test.py`。兩者都須退出 0，前者應看到 `TOOL_UPGRADE_GUARD_ALL_PASS_87c2`，後者應看到 `OK`。測試不會真的升級，也不證明你的清單或註冊已生效。

**確認生效**：只有原本就打算升級時，才執行例如 `brew upgrade example-cli`（換成已登記、由 Homebrew 管理的工具）。放行時指令會真的升級，不能當作無副作用的測試。核對是否出現對應提醒或拒絕。要暫停整支 gate，建立 `~/.claude/hooks/tool-upgrade-guard.off`。
