只會回「需要確認」的 gate 讓人看不懂為什麼被擋；這支包裝器在任一會跳確認框的 gate 外面附上一段白話說明。

**先決定資料交給誰。** 只有你原本的 hook 要求確認時才會附上 AI 說明。新版不預選模型，舊版升級也要選一次。沒有設定或拼錯時，包裝器照傳原回覆，不讀腳本來判讀、不送 AI，也不寫判讀紀錄。它不代你同意或拒絕。

啟用後，工具輸入（含指令）和能讀到的第一層腳本內容會交給所選服務。每份腳本最多送前 200,000 個字元。遮罩可能漏掉敏感資料。若不能外送，請維持未啟用。啟用後會在 `~/.claude/state/ask-explainer.log` 保留最近 500 筆判讀紀錄，含遮罩後的指令片段、腳本路徑和判讀結果摘要。可用 `ASK_EXPLAINER_STATE_DIR` 改目錄。

### 安裝與設定

1. 準備 Python 3 和你自己的 `PreToolUse` 命令型 hook。先在 repo 根目錄執行 `python3 -IB hooks/ask-explainer.test.py -v`。測試使用合成 hook 和本機判讀程式替身，不需要真人帳號，也不代表你的服務已經接通。
2. 把 [ask-explainer.py](/library/hooks/ask-explainer.py) 複製到 `~/.claude/hooks/ask-explainer.py`。公開版不附註冊。先保存原本的 hook 指令、參數和失敗處理方式，再在同一筆指令前加包裝器，不要再註冊一次。
3. 把 [kura_model.py](/library/hooks/kura_model.py) 複製到同一目錄。依[單一模型接口](/library/hooks/auto-memory-jev.md#單一模型接口)設定可信程式 `KURA_MODEL_COMMAND`、識別 `KURA_MODEL_ID`，並只為這筆指令啟用 `KURA_MODEL_TASKS=ask-explainer`。接收者、費用和備援由你控制。以下 `example.py` 要換成你原本的 hook。

```sh
KURA_MODEL_TASKS=ask-explainer python3 ~/.claude/hooks/ask-explainer.py python3 ~/.claude/hooks/example.py || exit 2
```

**驗收與移除**：先用不敏感的範例觸發確認框。原理由應保留，後面多一段判讀或失敗提示。若只有原理由，請核對接線。判讀上限 15 秒，總時限還要留給原 hook 與啟動程序。要停用就還原原指令，確認原 hook 仍能要求確認後再移除包裝器。舊紀錄不會自動刪除。
