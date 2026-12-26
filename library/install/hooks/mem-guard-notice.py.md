agent 自己開的程式失控、快把記憶體吃光時，把這件事告訴開它的那個 agent，而不是只告訴你。

**狀態：試用中。** 這支 hook 只負責傳話，不阻擋也不終止任何程式。偵測由 `mem-guard/guard.py` 做，沒有先裝它，這支 hook 就永遠沒有訊息可傳。只支援 macOS。

**安裝**：先照 [mem-guard 說明](/library/mem-guard/README.md) 執行 `mem-guard/install.sh`，再把 `hooks/mem-guard-notice.py` 複製到 `~/.claude/hooks/`。

**註冊**：在 `~/.claude/settings.json` 的 `hooks` 底下，`PostToolUse`、`PostToolUseFailure`、`UserPromptSubmit` 各加一條：`/usr/bin/python3 -I ~/.claude/hooks/mem-guard-notice.py`。公開版 `settings.json` 的寫法多一層檢查，沒有通知時不啟動 Python。

**停用**：執行 `mem-guard/install.sh uninstall`，再移除這三條註冊。

**測試**：`mem-guard/test_mem_guard.py`。測試會短暫啟動真實程序，各自不超過 2.5 GB，並使用暫存紀錄夾。
