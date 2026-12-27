# mem-guard

AI agent 開的程式失控、快把記憶體吃光時，讓開它的 agent 知道，必要時終止它。只支援 macOS，需要 Python 3.9 以上。

**狀態：試用中，預設只通知。** 高用量不代表程式壞了。先從事件紀錄確認哪些工作會被中止，再由人決定是否切換模式。只防誠實但出錯的 agent，不防同一帳號刻意修改看門狗或偽造來源。

## 為什麼有它

一個 agent 自己寫的變異測試執行器改壞了一支程式的迴圈。逾時只停掉測試本身，測試開出來的子程序繼續跑，吃掉的記憶體遠超過整台電腦的容量，最後只能強制重開。

只設逾時擋不住這種情況：逾時停的是你啟動的那個程序，不是它開出來的子孫。

## 兩層

| 層 | 檔案 | 作用 |
|---|---|---|
| 單次指令 | `memcap.py` | 包住一個指令，超過記憶體或時間上限就連同所有子孫程序一起**終止**，並印出原因與下一步 |
| 全機 | `guard.py` | 每輪掃描後等 10 秒。高用量只提醒，只有危急且持續增長的候選才可能被終止 |

### 提醒跟終止分開判斷

- **高用量**：單一程序達實體記憶體的 5/12（48 GiB 機器為 20 GiB）就提醒，之後用量翻倍再提醒。agent 看過通知又啟動同名程式時，提醒門檻降到 1/12（4 GiB），不降低終止門檻。先看工作是否還在前進，不要只憑用量終止。
- **初選**：同一個已辨識的 agent 程序（PID 與啟動時間相同），最近 3 次取樣都達原門檻且逐次增加，當下 macOS 記憶體壓力為危急。只有未歸屬的暫存路徑時，僅廣播提醒。單次 `once` 不足以判定趨勢。
- **複查**：兩種模式都重查程序身分、用量、模式、壓力及樣本時效。用量回落或身分改變就丟棄舊樣本。兩次取樣相隔超過 30 秒、時鐘倒退，或實際經過時間與不含休眠的運行時間相差超過 1 秒，都重新累積。這也適用於取樣與複查之間。壓力讀不到不會終止。
- **行動**：`observe` 不送終止訊號。只有 `kill` 模式通過複查才會對該程序及其子孫送出終止訊號，不等 agent 回應。每輪先做判斷、留下本機紀錄，才通知。通知失敗不撤銷判斷，也不讓同一輪其他組漏掉處置；同步通知若阻塞，仍可能延後下一輪。

程式與測試可以更新，事件紀錄只追加，啟用終止由使用者決定。正式模式設定與通知管道不由受檢工作指定。首次安裝見下方；更新時先在隔離的狀態目錄執行下方測試，再重啟既有 `launchd` 工作。誤判時用 `mode observe` 停止自動終止，或用 `mode off` 停止掃描。

通知怎麼到 agent 手上：

- `mem-guard-notice.py` 這支 hook 在工具回傳或下一則使用者訊息時，交給該 session 的主 agent 與每個 subagent，各一次。前景工作可能在 agent 看到通知前就已結束。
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

### 怎麼讀觀察紀錄

紀錄在 `~/.local/state/mem-guard/`。`memcap.jsonl` 是單次限制的終止紀錄，`incidents.jsonl` 是全機監控的本機紀錄，可能含指令片段，分享前先檢查。舊列原樣保留，不能從缺少的欄位回推當時會不會終止。`status` 顯示的是列數，不是程序數或事故數。

- `decision`：`candidate` 是初選；`would_kill` 表示這組至少一個程序通過複查，並非一定會成功終止。`killed` 表示至少一個被檢查的主程序已送出訊號，清單在 `killed_pids`。逐一看 `found` 內的 `pid`、`started`、`sample_times`、`sample_pressures`、`samples_gib`、`recheck`、`would_kill`、`killed`。同一程序持續入選時，即使沒有重複通知，仍記錄後續判斷。
- `delivery`：以 `ident` 連回判斷。`told` 與 `user` 分別是 agent 及使用者通知結果；外送例外只記類型，不重送。沒有這列不代表沒有處置。
- `followup`：以 `candidate_id`（首次入選的 `ident`）、PID 和啟動時間對照。追蹤期間的 `alive`、`peak_gib` 和 `pressure` 記在後續判斷或追蹤列。退出候選、觀測最高值或壓力改變、原程序消失時更新，不額外推播。`alive: false` 只表示這次程序表找不到原身分，不能證明工作成功；最高值也不包含兩次取樣之間的尖峰。關閉或重啟監控會中斷追蹤。
- `critical_no_candidate`：壓力危急但沒有程序通過複查。`reasons` 按原因計數，例如尚未取滿 3 次、用量未持續增加、來源不明或複查回落。`none_at_limit` 表示未觀察到達原門檻的程序。連續相同的原因與數量只記一次，不另外推播。沒有候選不代表機器安全。

## 量什麼

量 footprint（含被壓縮、換到硬碟的部分），不量 RSS。記憶體被壓縮後，失控的程序可能根本排不進 RSS 前幾名。

## 不保證

- 不保證 agent 會照通知做；閒置的 session 要到下次動作才會看到。
- Codex、pi 沒有接這支 hook，失控時只留紀錄，除非你在 `channels.py` 另寫 `tell_terminal`。
- 一般門檻只看單一程序，不加總。名稱比對（`LARGE_ON_PURPOSE`）排除的本地模型與虛擬機不單獨入選，但若是被終止程序的子孫，仍會被連帶處置。`killed_pids` 只列此次直接複查並送出訊號的程序。
- 來源不明不自動終止。來源也會從父程序、程序群組與已知暫存路徑推測；這不保證一定是 agent 啟動。
- 只防誠實但出錯的 agent，不防刻意隱藏。
- 至少需要 3 次達原門檻的取樣，間隔至少 10 秒。快速暴衝可能來不及攔，持平或起伏的高用量也可能不符合條件。壓力危急是全機訊號，不代表負擔一定來自候選程序。可預先估出預算的任務仍應單獨用 `memcap` 設限。
