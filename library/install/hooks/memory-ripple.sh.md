新增一條 memory 時，同主題的舊記憶可能已經過時或互相矛盾；這支 hook 在寫入 memory 後找出可能要一起更新的兄弟檔。

**單裝不會啟動隔日掃描。** 提示中的「隔天 memory channel 會 triage」指原環境的分工，不是排程收據。[每日分析](/library/install/workflows/local-analysis.js.md)缺少 `memory-ripple-check` 子 workflow；[記憶檢查](/library/commands/memory-audit.md)在日報中只統計這些事件的積壓，不逐檔檢查。未接好前，別把提示當作明天會有人處理。要手動找同主題候選，安裝後執行 `bash "$HOME/.claude/hooks/memory-ripple.sh" --siblings "筆記的絕對路徑"`，自行核對列出的筆記。

**安裝**：把 `hooks/memory-ripple.sh` 複製到 `~/.claude/hooks/memory-ripple.sh`，保留執行權限。
同時複製它用到的同名檔：`hooks/memory-ripple-gemini-prompt-v1.txt`、`hooks/memory-ripple-runtime.py`。

**註冊**：在 `~/.claude/settings.json` 的 `hooks` 加入下列項目（與公開版 `settings.json` 相同）：
- `PostToolUse` 的 matcher 為 `Write|Edit`。只註冊一次 `~/.claude/hooks/memory-ripple.sh`，並在這筆命令設定 `"timeout": 20`。

**選配判讀**：另把 [kura_model.py](/library/hooks/kura_model.py) 放在同一目錄。先依[單一模型接口](/library/hooks/auto-memory-jev.md#單一模型接口)確認接收方、費用及備援，再設 `KURA_MODEL_COMMAND`、`KURA_MODEL_ID` 和 `KURA_MODEL_TASKS=memory-ripple`。接線會收到檔名、裁短的修改前後內容與判讀規則。若不允許交付這些資料，保持未設定。未接好或判讀失敗時只用本機規則，成功時可補上或取消提醒。`MEMORY_RIPPLE_DISABLE_GEMINI=1` 保留為停用模型的相容開關。

**測試前**，請確認已在 `$HOME/.claude/settings.json` 註冊這支 hook。測試會讀取該檔，核對註冊次數和逾時秒數。如果想在安裝前試跑，請用空白測試家目錄，把 repo 的 [settings.json](/library/settings.json) 複製到該目錄的 `.claude/settings.json`，再讓這次測試的 `HOME` 指向該目錄。請勿覆蓋日常設定。

在公開 repo 根目錄執行 `bash hooks/memory-ripple.test.sh`，另用 `python3 -IB hooks/kura_model.test.py -v` 驗三項接線。

**移除前**，先備份設定。只移除該筆註冊，若其他 hook 仍使用共用模組就保留它。
