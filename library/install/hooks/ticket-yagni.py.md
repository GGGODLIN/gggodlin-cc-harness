ticket 交付時常夾帶規格沒要求的額外功能；這支 hook 在交付前對 ticket 做一次 YAGNI 審查並把結論送回 main session。

**先確認適用範圍**：這支程式審查 `issues/` 下的個別工作票，不接受 OpenSpec 的 `tasks.md`。正式審查會把工作票、同批派工單摘錄、可取得的測試決策、規格摘要和程式差異交給[自備的跨模型後端](/WIRING.md#跨模型後端)。若不能傳送這些材料，請勿啟用。

**安裝**：將 [hook](/library/hooks/ticket-yagni.py) 和 [審查程式](/library/hooks/ticket-yagni-runner.py) 放到 `~/.claude/hooks/`，保留檔名及執行權限。預設還要在 `~/.claude/config/gpt-models.env` 備妥 [版本表](/library/config/gpt-models.env) 的 `GPT_SOL` 欄位。只放兩支程式時，若讀不到該欄位，預設連試算都無法開始。不要用範例覆蓋既有設定。

**註冊**：依[公開設定](/library/settings.json)核對這三條。登記和收件有背景執行欄位，寫入前的檢查沒有。
- `PostToolUse`（matcher `Agent`）：`python3 ~/.claude/hooks/ticket-yagni.py register`（`async: true`、`asyncRewake: true`、`timeout: 660`）
- `PreToolUse`（matcher `Edit|Write|MultiEdit`）：`python3 ~/.claude/hooks/ticket-yagni.py gate`（`timeout: 15`）
- `UserPromptSubmit`：`python3 ~/.claude/hooks/ticket-yagni.py deliver`（`async: true`、`asyncRewake: true`、`timeout: 660`）

**測試**：`hooks/ticket-yagni-pi.test.py`、`hooks/ticket-yagni-prompt-source.test.py`、`hooks/ticket-yagni-runner-unreviewed.test.py`、`hooks/ticket-yagni-sync-delivery.test.py`、`hooks/ticket-yagni-ticket-file.test.py`、`hooks/ticket-yagni.test.sh`；裡面的路徑照原作者的機器寫，換環境可能要改。
