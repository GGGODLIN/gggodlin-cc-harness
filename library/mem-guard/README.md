# mem-guard

AI agent 開的程式失控、快把記憶體吃光時，讓開它的 agent 知道，必要時終止它。只支援 macOS，需要 Python 3.9 以上。

**狀態：試用中。** 縮小版事故演練與測試都通過，但看門狗還沒有抓到過真實的失控事件。預設只通知，不終止任何程式。

## 為什麼有它

一個 agent 自己寫的變異測試執行器改壞了一支程式的迴圈。逾時只停掉測試本身，測試開出來的子程序繼續跑，吃掉的記憶體遠超過整台電腦的容量，最後只能強制重開。

只設逾時擋不住這種情況：逾時停的是你啟動的那個程序，不是它開出來的子孫。

## 兩層

| 層 | 檔案 | 作用 |
|---|---|---|
| 單次指令 | `memcap.py` | 包住一個指令，超過記憶體或時間上限就連同所有子孫程序一起**終止**，並印出原因與下一步 |
| 全機 | `guard.py` | 每 10 秒掃一次，AI 開的程式太大就**通知**；切到 `kill` 模式才會終止 |

看門狗的門檻跟著機器走：第一次通知在記憶體的 5/12（24 GB 的機器是 10 GB）。agent 看過通知又啟動同一支程式，門檻降到 1/12（2 GB），訊息改成要求停手回報。

通知怎麼到 agent 手上：

- `mem-guard-notice.py` 這支 hook 在下一次用工具或下一則訊息時，交給該 session 的主 agent 與每個 subagent，各一次。
- 查不到是哪個 session：廣播給所有 session，30 分鐘後失效。
- 想另外通知自己：在 `guard.py` 旁邊放一支 `channels.py`，寫一個 `tell_user(text)`，回傳一個代表結果的字串。沒有這支檔案就只記錄，不外送。

## 安裝

```bash
./install.sh             # 用 launchd 常駐 guard.py，並把 memcap 連到 ~/.local/bin
```

安裝後不要搬動這個資料夾，launchd 和 `memcap` 都指向它。

再把 `mem-guard-notice.py` 放到 `~/.claude/hooks/`，並在 `~/.claude/settings.json` 的 `PostToolUse`、`PostToolUseFailure`、`UserPromptSubmit` 各加一條：

```json
{ "hooks": [{ "type": "command", "command": "/usr/bin/python3 -I ~/.claude/hooks/mem-guard-notice.py", "timeout": 5 }] }
```

移除：`./install.sh uninstall`，再拿掉那三條設定。紀錄會留著。

## 操作

```bash
./guard.py status
./guard.py mode observe   # 只通知（預設）
./guard.py mode kill      # 會終止；由你決定何時切換，不要讓 agent 代切
./guard.py mode off
memcap --gb 4 --sec 300 -- <指令>   # 這兩個數字就是預設值
python3 -m unittest test_mem_guard.py
```

`memcap` 的預設上限是 4 GB。訂得更低會誤砍正常工作：大型 TypeScript 專案的型別檢查就可能用到 2 GB 以上。變異測試這類小測試，請自己收緊到 `--gb 2 --sec 60`，而且每個變異各包一次，不要包整支執行器。

紀錄在 `~/.local/state/mem-guard/`：`incidents.jsonl` 是看門狗事件，`memcap.jsonl` 是 `memcap` 終止紀錄。兩者都含完整指令，貼給別人前先看過。

## 量什麼

量 footprint（含被壓縮、換到硬碟的部分），不量 RSS。記憶體被壓縮後，失控的程序可能根本排不進 RSS 前幾名。

## 不保證

- 不保證 agent 會照通知做；閒置的 session 要到下次動作才會看到。
- Codex、pi 沒有接這支 hook，失控時只留紀錄，除非你在 `channels.py` 另寫 `tell_terminal`。
- 不管本地模型與虛擬機（名稱比對，見 `LARGE_ON_PURPOSE`），也不管許多小程式加起來很大的情況。
- 不是 AI 開的程式，任何模式都不終止。
- 只防誠實但出錯的 agent，不防刻意隱藏。
- 看門狗每 10 秒才看一次，極快的暴衝可能先讓電腦變慢。
