派工時，如果模型別名已經改接到別的模型，就告訴主對話實際會跑哪個模型。例如你派的是 `opus`，環境變數卻把它指到 GPT，報告就不該寫成 Claude 的意見。

**什麼時候用得到**：你用啟動器或環境變數改接過模型別名。全部使用原生 Claude 時，它不會出聲。

**安裝**：需要 Python 3，只用標準函式庫。把 [model-mapping-notice.py](/library/hooks/model-mapping-notice.py) 複製到 `~/.claude/hooks/`。提示文字會引用 [subagent-routing.md](/library/references/subagent-routing.md) 的「派工前核對實際模型」一節，想用就一起放到 `~/.claude/references/`。

**它讀什麼、寫什麼**：讀取 hook 輸入，以及 `ANTHROPIC_DEFAULT_OPUS_MODEL`、`ANTHROPIC_DEFAULT_SONNET_MODEL`、`ANTHROPIC_DEFAULT_HAIKU_MODEL`、`ANTHROPIC_DEFAULT_FABLE_MODEL`、`CLAUDE_CODE_SUBAGENT_MODEL` 五個環境變數。已提示過的內容記在 `~/.claude/hooks/state/model-mapping-notice/`，同一組對應每場只說一次。不連網，不擋派工。

**註冊**：在 `~/.claude/settings.json` 的 `hooks` 加入下列項目（與公開版 `settings.json` 相同）：
- `PreToolUse`，matcher 為 `Agent|Workflow`：`python3 -IB ~/.claude/hooks/model-mapping-notice.py`，逾時 5 秒。

**限制**：提示跟著派工結果送達，不是在派出之前。它不保證報告寫對，也看不到另開終端機的 agent、subagent 內再派的席位，或模型在服務端被換掉的情況。

**停用**：建立空檔 `~/.claude/hooks/state/model-mapping-notice.off`，刪掉就恢復。要移除時，撤下這條註冊即可。

**測試**：從 repo 根目錄執行 `python3 -IB hooks/model-mapping-notice.test.py`。測試只用暫存目錄，不會改你的設定。
