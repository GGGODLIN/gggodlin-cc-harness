---
name: agent-dispatch
description: "如果 main 有已驗證的 Herdr 身分（HC_TERMINAL_ID，或 HERDR_PANE_ID 與 HERDR_WORKSPACE_ID 齊全）且需要另一個 agent session，尤其是不同模型的第二意見或 Codex／pi 外殼，就主動觸發 agent-dispatch；使用者不必點名 Herdr 或 agent-dispatch。也適用明說派 worker或用 agent-dispatch。小改、同模型搜尋或盤點不適用；subagent、workflow agent、受委派 worker 或沒有 Herdr 身分時不適用。"
---

<!-- 本檔在契約測試底下：bash ~/.claude/skills/agent-dispatch/scripts/tests/explicit-consent-contract.test.sh && bash ~/.claude/skills/agent-dispatch/scripts/tests/seat-dispatch-contract.test.sh -->

# Agent Dispatch

main 開 Herdr session 的總入口，分**實作 worker**（一 repo 一包票、worktree、Claude Code／Codex CLI／pi）與**唯讀單席**（只回判斷、不開 worktree 不寫檔）。啟動、等待、回報與關閉沿用收據的 backend、外殼與 target identity；main 送進 worker 的每則訊息一律加 `[main]` 前綴以與真人輸入區分。

## 選路與模式

1. 只有 main 能開 Herdr session；subagent、workflow agent、受委派 worker 都不開。需要另一席時回報 main；workflow 內部席位依目錄例外沿原路。
2. 小改 main 自己做；同模型的搜尋或盤點用 subagent，不開 Herdr。有已驗證 Herdr 身分（`HC_TERMINAL_ID`，或 `HERDR_PANE_ID`＋`HERDR_WORKSPACE_ID` 齊全）且需另開 session（特別是跨模型或 Codex／pi 外殼）即主動走本入口。
3. 第二意見或委派能不能用 headless（`claude -p`、`codex exec`、launcher 加 `-p`）、使用者點名後算到什麼時候、要提醒什麼，照 `~/.claude/rules/common/terminal-backend-routing.md` 的「第二意見或委派任務」那條，這裡不重抄。尚未遷移的呼叫端既有路徑照舊（advisor 的原生 Fable Agent）；啟動前判定例外讀 `references/session-routing.md`。
4. 無完整 Herdr 身分回報「該席目前不可用（無 Herdr 身分）」，不退 headless、不換模型、不自動拉起 Herdr server；backend 未跑或 target 不 live 亦停止回報。只有 ccroute Router main 的一般派工（含總管為「嚴格」的互動 main），如果 Herdr 未運行、無身分或開席失敗，就依 Router 規則改派原生 `Agent` 並用一句說明原因。
5. 外部額度席未被使用者明確選定時不開（通道選路不授選席權）。如果席位目錄沒有該席或尚未啟用，就回報該席目前不可用，不退回 headless 或換模型。
6. 目錄新路席（如 `harness: "pi"` 審查驗收席）→「單席交接（新路）」；既有第二意見唯讀席 →「唯讀單席」（唯讀單席不另問派工同意）；唯讀掃描 worker（既有 repo 目錄、不建 worktree）與實作 worker（worktree）→ Step 0 取得當次同意。


## 單席交接（新路）

1. **寫交代並開席**：依 `assets/seat-handoff-template.md` 分列任務／邊界／脈絡，逐字貼使用者原話、另列 main 判讀，要求回覆第一行只寫「做完了」或「卡住了：缺什麼」。跑 `python3 scripts/open-seat.py <seat-id> <brief-file> <cwd> --log-dir <目錄>`（僅使用者當次明講模型／effort 才加 `--model`/`--effort`，禁指定外殼）。失敗或 Herdr 未跑即停下回報，不改走原生 subagent 或 pi-subtask、不換模型、不拉起 Herdr。
   - Claude 唯讀席沿用已信任的 repo。若需讀暫存材料，就在開席前依 `references/herdr-notes.md`「新 worktree 的信任確認框」準備與 brief 同層的獨立私人資料夾，`--add-dir` 只指向那一包，不傳 brief 的父目錄。
2. **核首則送達並記三識別**：記 `terminal`、`session_id` 與送出時 `turn`（首則 `1`）。收據的 `first_message.sent` 與 `first_message.started` 都是布林值 `true` 才算接到，否則 `hc read <terminal>` 看畫面回報、不自動重送。
3. **背景等待並收件**：背景 Bash 跑 `hc wait <terminal> --timeout 1800 --json`（最多等 30 分鐘）（指名位址供 Stop 檢查辨歸屬）。
   - 喚醒後跑 `python3 scripts/worker-turns.py --harness <harness> --session <session_id> --turn <turn>`（Claude Code 加 `--cwd <cwd>`）讀本輪回覆全文：首行「做完了」才算交件；「卡住了：…」、空白、舊答案或讀檔失敗算未交付並回報。
   - 逾時未回時 `hc read <terminal>` 看畫面回報未交付。
   - 如果 reply 是 `API Error: 4xx` 且表示請求內容被上游拒絕（如 `intention_rejected`），就在下一次 `hc send` 或 `--resume` 前讀 `references/herdr-notes.md`「子席被上游依內容拒絕」：被拒訊息留在紀錄裡，不先移除就重送會一直被拒。
4. **追問、收起與叫回**：追問用 `hc send --json <terminal> "[main] ..."` 並 `turn + 1` 重複第 3 步；需原脈絡用 `python3 scripts/open-seat.py <seat-id> <follow-up-brief> <cwd> --resume <session_id> --log-dir <目錄>` 叫回（保唯讀鎖與新路標記，`turn + 1` 收件）。不再追問就 `hc kill <terminal>` → `hc rm <terminal>`（留席須寫原因），再處理工作目錄：
   - **清理前保留附件**：把評審或回件引用、會隨工作目錄刪除的附件複製到 main 的收據目錄（須在待清理目錄之外），並改寫回件與交給評審的連結指向副本。若取件已把 sandbox 路徑換回原 repo，依收據的 `sandbox.copy_root` 找實際附件；先開啟新連結，不可讀就先不刪工作目錄，回報缺口。
   - **清理工作目錄**：收據有 `sandbox.dir` 時，確定不再叫回才跑 `python3 scripts/seat_sandbox.py cleanup --session <session_id>` 刪一次性副本；`sandbox.fallback` 表示該次退回唯讀、沒有副本可刪（cwd 不在 git repo 內，或副本建立失敗）。
   - **清理後驗讀**：從改寫後的回件逐一開啟連結，確認附件仍可讀；有斷鏈就回報，不把它當成可用的評審證據。
- **不做**：不做通用格式驗證／自動重試重播／每席監看腳本／「接到了」握手回覆／完整收據檢查；格式需求寫進交代檔。
- **唯讀鎖異動重測**：目錄席新建或換外殼／唯讀鎖後，正式用前必跑一次「請它寫檔」確認檔案未出現；`pi-sandbox-bash` 席位改確認檔案只出現在副本、原 repo 沒有。

完成：已記 `terminal`/`session_id`/`turn`、經 `worker-turns.py --turn` 驗首行「做完了」或報未交付、無追問席已 `hc kill`/`hc rm`；若刪了工作目錄，回件引用的附件已改連結並在清理後驗讀，讀不到就回報缺口（到此結束，不接 Step 0–5）。

## 唯讀單席

1. 依呼叫端規則定席，跑 `python3 scripts/open-seat.py --list` 讀目錄並按 `quota_source` 顯示額度來源（不複製模型配方到呼叫端）。配方席的 `recipe_check.ok` 為 `true` 只代表本機配方檢查通過，選定時仍可能開席失敗。
2. 在既有 repo 目錄跑 `python3 scripts/open-seat.py <seat-id> <brief-file> <cwd> --log-dir <收據目錄>`（不建 worktree，存輸出為該席獨立 `receipt.json`，不自行組 start-worker）。
   - 額外限制加 `--permission-mode zero-tools|codex-read-only|tool-allowlist`（白名單重複 `--allow-tool <規則>`，Codex 續接 `--resume <session-id>` 維持唯讀不帶 bypass）。
   - Codex 目錄席 `launch` 寫 `{"type":"codex","model":"GPT_ASTRA"}`、`model_sources` 存同 key，開席讀 `config/gpt-models.env` 解析進收據（缺 key 或表不建 terminal），收席核對 rollout 的 model／effort／read-only sandbox。
   - 零工具席由啟動參數＋零工具使用判定；session 無可用工具清單時不宣稱從紀錄驗出為空。
3. 等 watcher 喚醒；僅 timeout check-in 且仍在工作時回報仍在跑、不判敗不重送不關席，並在背景重掛等待（Herdr Core：`hc wait <pane_id> --timeout 1800 --json`；舊 Herdr：`herdr agent wait <pane_id> --until idle --until blocked --until done`）。不把喚醒當完成證明（限制見 `references/session-routing.md`）。
4. 喚醒後跑 `python3 scripts/finish-seat.py <receipt.json>` 取完整答案並核對回合結束、方法組、實際模型與寫入工具，預設關閉該席（失敗亦關；僅舊路收據走此步，目錄標 `dispatch: "v2"` 的新路收據無舊 `seat` 欄，一律走上方「單席交接（新路）」）。要保留或只看狀態加 `--keep-open`（下次不帶再關）；回 `still_running`（exit 3）未關席則回報並照 `rewait` 欄背景重等；`seat_activity` 為 `blocked` 時 `hc read <pane_id>` 回報卡點由人決；使用者放棄才 `--force-close` 記敗。
5. 任一檢查失敗保留答案並標不可當該席意見（模型失敗標模型未核對），不冒充、不自動重送或換模型；寫入檢查不含 Bash／MCP 副作用；報告檔由 main 寫。

完成：每席有收據、僅全檢通過標成功並只關該席 terminal（到此結束，不接 Step 0–5）。

## Step 0：取得當次派工同意

如果一次派 2 件以上，就在送出開跑訊息前讀 `~/.claude/references/verification-recipes-and-probes.md`「批次評測／Calibration 前導試跑」的「開跑說明」與「進度總表」兩段。

啟動或續派實作／唯讀掃描 worker 前，先讀 `~/.claude/rules/common/dispatch-and-verify.md`〈終端派工只由 main 管理〉（狀態與併發掃描 worker 另於提問前讀 `~/.claude/references/state-machine-scan-brief-template.md`，於既有 repo 目錄啟動不開 worktree），並先用確定性指令查詢同專案或 Herdr 活躍 session（如 `hc ls --json`、`git worktree list` 與專案認領帳本），確認不與進行中任務撞題重疊。`HERDR_*`/`HC_TERMINAL_ID` 與 brief 不代替 main 邊界。

一般實作授權不等於 agent-dispatch 派工授權。建立 worktree、寫 brief、建立收據目錄或啟動 worker 之前，先確認使用者是否已明確同意這一次派工。使用者明說「派 worker」或「用 agent-dispatch」且指向本次任務才算同意（「可以實作」「照做」「繼續」或同意 plan 皆不算）；自動模式開啟且派工停點有標註推薦開啟 Herdr 實作 worker 時，依 ADR 0012 經 `decision.py` 回 `allow-auto` 處理並寫入自決紀錄（推薦外殼標「未拍板」、壓低動作與一般模式照舊）。呈現派工資訊前讀 `references/harness-recommendations.md`：模型在表上即附推薦外殼、理由、證據強度並標「未拍板」（表上無則不推薦；使用者指定外殼照辦）。

只有 ccroute Router main 可將使用者這次直接要求的任務與 repo 視為這次派 Herdr pi worker 的同意（含在 Herdr 控制列把總管切到「嚴格」的互動 main，「寬鬆」與「日常」不算）：同時最多 4 個，在回覆中一行公告數量、repo 與工作（非 repo 寫目標目錄）。超出範圍仍先問，不取代高風險動作的本人確認。符合例外就不另問，依 ccroute Router 的派工規則準備 cwd，接 Step 2。

未取得同意時以短訊息交代：(1) 任務與 repo；(2) main 不自做理由；(3) worker 數；外殼、配方與 backend 寫在同一則同意訊息（未指定外殼寫 Claude Code；推薦表別殼另起句標「未拍板」；配方為 Claude Code `model+effort`／`cc-pick`、Codex `model+effort`、pi `pi-pick`）；(4) 額外 token／等待成本與 worktree 隔離。外殼為 Codex 或 pi 時（含使用者已明說時）必附一句：**這個 worker 不套用 repo 的 Claude Code hook、skill 與 settings，驗收靠 main 核對 commit、測試、票與收據。**

僅給三個標了字母的選項，然後停止：`a. 允許這次派工`（同一行寫明派幾個、做什麼、會送出什麼）／`b. main 自己做`／`c. 暫停`。使用者選 a 就是同意，不再請使用者打出整句；直接回「允許這次派工」也算。同一則還有別題時加題號（`1a`），只回一個字母又對不上是哪一題就先問清楚，不派工。未回覆、拒絕或取消時不派工，也不反覆遊說。同意只限當次具名的任務、repo、worker 數。如果任務或 repo 改變，或 worker 數增加，就在副作用前重新取得同意。先呈現派工資訊後回「照預設」才算同意。

如果同意後只換配方，就告知新配方後繼續，不得重新詢問派工同意。如果同意後只換外殼，就告知新外殼後繼續，不得重新詢問派工同意。如果換到 Codex 或 pi，就在告知訊息附治理差異：worker 不套用 repo 的 Claude Code hook、skill 與 settings，驗收靠 main 核對 commit、測試、票與收據。告知形狀：
> 本次任務、repo 與 worker 數沿用已取得的同意；配方改為 `sonnet medium`，接著啟動。
>
> 本次任務、repo 與 worker 數沿用已取得的同意；外殼改為 pi，使用已具備的完整 pi-pick 配方。worker 不套用 repo 的 Claude Code hook、skill 與 settings，驗收靠 main 核對 commit、測試、票與收據；接著啟動。

同意後一次收齊缺漏參數（預設 Claude Code `opus[1m]` 走號池；Codex 缺 effort 或 pi 缺完整 pi-pick 配方只問缺參不重問同意）。backend 固定 Herdr，不增第二條 backend 決策。達成後接 Backend routing 與 Step 1。

## Backend routing

`scripts/start-worker.sh` 僅於 Herdr parent identity 完整且 live 時派工，不因 CLI 已裝就猜 backend：
- **新版 Herdr App / Core（`BACKEND=herdr-core`）**：存在 `HC_TERMINAL_ID`（與舊變數並存時優先，但舊兩欄只出現其一仍報錯）；以 `hc get "$HC_TERMINAL_ID"` 驗 `address` 相符且 `state == "live"`。
- **舊版 Herdr TUI（`BACKEND=herdr`）**：`HERDR_PANE_ID` 與 `HERDR_WORKSPACE_ID` 齊全（缺一直接報錯）；以 `herdr pane get "$HERDR_PANE_ID"` 驗 live 與 `workspace_id`。
- 缺 identity、不 live 或 CLI `ok:false` 皆在建／注前停止，禁對任意 active pane／terminal 發字。指令／watcher 報錯重試前讀 `references/herdr-notes.md`。

## Step 1：開工位

1. 依專案指示定 base branch，用 `git -C <repo>` 從 main 目錄開 worktree（不 `cd`；已有指定 worktree 不另建）。
2. 複製必要 gitignored 檔（env、settings.local）。
3. 依慣例放票檔／規格複本（無慣例留正本、brief 指路徑）；建不會被測試清空的收據目錄。

## Step 2：寫 brief、起 worker

1. 照 `assets/brief-template.md` 寫 brief 檔放正本目錄（多行文字走檔案避免 terminal 拆送），逐字貼使用者原話標「以下為使用者原話」、main 判讀另段標明。
2. 跑 `scripts/start-worker.sh <name> <worktree> <brief> [外殼與配方] [--agent <agent-name>] [--inline-brief] [--label L] [--log-dir D] [--no-watch]`，外殼與配方擇一：
   - **Claude Code**：不帶外殼。預設走號池，帳號額度用完會自動換下一個：`--recipe '{"main":"opus[1m]","fable":"","opus":"","sonnet":"","subagent":""}'`（換模型就改 `main`；五槽位空字串＝原生；思考強度用設定預設值）。如果使用者點名思考強度，就改用 `--model M --effort E`，並告知這種直連單一帳號，額度用完會停住等人處理。
   - **Codex**：`--harness codex --model <id> --effort <e>`（兩者必給）。
   - **pi**：`--harness pi --recipe '<pi-pick JSON>'`（照 `pi-pick --last --dry-run` 的 `recipe` 欄）。
   - **launcher**：`--launcher <name>`（如 `ccp-sol`），僅支援 Herdr App／Core（舊版拒絕；launcher 不存在時不建 terminal，並指名缺哪一個），不得配 `--recipe` 或明確 `--model`，不補預設模型，`--agent`／session id／明確 `--effort` 原樣傳入。
   - `--agent <agent-name>` 僅適用 Claude Code；`--agent` 搭配 `--recipe` 時，可再指定 `--model`／`--effort`（model 優先明確參數否則取配方 `ANTHROPIC_MODEL`，皆空拒啟；無 `--agent` 時 `--recipe` 禁混 `--model`/`--effort`；pi 參數全放配方）。
   - 預設將 `[main] Read …` 當單一位置參數；無法開工前用工具讀檔者改 `--inline-brief`（pi inline brief 若 `@` 開頭須先加 `[main]` 標頭防被當檔案引用）。帶 `--recipe` 會先 dry-run 驗證，不合法不建 tab。腳本驗 identity、開 worker 確認首輪、掛 watcher 後回 JSON。
3. 將收據（`backend`/`harness`/`recipe`/`tab_id`/`pane_id`/`session_id`/`log`）記進狀態檔；`tab_id`/`pane_id` 為唯一操作 target，`session_id` 為日後取件與續接來源（pi 為 main 指定 uuid）。

## Step 3：等待與轉達

ccroute Router 的 pi 收件與追問依 Router 規則。

- 無法確認首輪時腳本嘗試關 terminal 並回報。watcher 等 `idle`（含文字發問）／`blocked`/`done` 後喚醒 parent target。
- **看畫面**：`herdr-core` 用 `hc read <pane_id>`；舊 `herdr` 用 `herdr agent read --source visible`。**取歷史結果一律用收據 `session_id`**（不猜最新檔）：Claude Code 跑 `scripts/worker-turns.py <worktree> --session <session_id> --last-assistant`；Codex／pi 跑 `scripts/worker-turns.py --harness codex|pi --session <session_id>`。
- **轉達答案**：`herdr-core` 用 `hc send <pane_id> "[main] 以下為使用者原話：「…」"`，舊 `herdr` 用 `herdr agent prompt <name> "[main] 以下為使用者原話：「…」"`（main 補充另句標「main 判讀」），停下後從同收據重掛 `scripts/agent-watch.sh`。使用者直進 worker 談則不用轉達。

## Step 4：收工對帳

ccroute Router 的 pi 收件與關席依 Router 規則，不套用本節第 1、5 項。

1. **取交付**：Claude Code 跑 `scripts/worker-turns.py <worktree> --session <session_id> --last-assistant --full`（預覽預設截 3,000 字標 `last_assistant_truncated`，正式取件必加 `--full`）；`human` 為真人裁決（逐條寫回規格與狀態檔）、`main` 為轉達、`last_assistant` 為交付。Codex／pi 跑 `scripts/worker-turns.py --harness <harness> --session <session_id>`（回完整 `last_assistant`）。
2. **核同意**：worker 宣稱「使用者已同意 X」須在 `human` 找到才算，否則列待拍板（Codex／pi 無 `human`，所宣稱同意一律列待拍板）。
3. 核對 commit 範圍、票檔勾選與 Verification Log、收據檔存在、worktree 乾淨；同步改動的票檔／規格複本回正本。
4. **接手 worker 交回的稽核**（Step 4 必辦，沒處理完不算收工）：讀 `last_assistant` 並對交付連到的收據目錄跑 `command grep -rn -E 'NEEDS_DELEGATION|auditor|Self-Verify|稽查|稽核' <收據目錄>`（無連結改查 `<worktree>/.scratch`）。僅寫明未執行／交 main／`NEEDS_DELEGATION`/`SKIPPED` 由 main 照各 skill Self-Verify 規格，每個 skill 各派一次補完（不同 skill 不合併、同 skill 多份合併一次）；已有 `COMPLIANT`/`FIXED_AFTER_AUDIT`/`FAILED` 不重派，結論寫狀態檔（`FAILED` 缺口列待拍板）；決定不派則列待拍板附原因。完成時每條稽核都已派出並收回結果，或已列進待拍板。
5. **關不關 worker 看有無開 PR**：同 branch 還有下一包票或 review-implement findings 要修 → 留著續派（狀態檔寫「續派中、待哪一包」不寫 idle 待命）；branch 已 push 且 PR 已開（含 Draft）→ 立刻只關本收據 worker（`herdr-core`：`hc kill <pane_id>` → `hc rm <pane_id>`；舊 `herdr`：`herdr tab close <tab_id>`；禁關 workspace／parent／hub／他席）。

## Step 5：review 與修

`review-implement` 由 main 對 worktree 跑（routing gate 須看真人回覆）。要修 findings 用同收據續接，修完回 Step 4。

接回已退出 worker 前讀 `references/herdr-notes.md`「續接」段，在原 pane／terminal 回 shell 後接回同 session 並重掛 watcher：
- **Core 送啟動指令一律寫 `env -u HC_TERMINAL_ID hc send …`**（下列各條同）：跑過 agent 的終端回到 shell 後，直接 `hc send` 會被包成 `<hc from=…>`，shell 報 parse error、沒有啟動。送出後用 `hc get <pane_id>` 看 `foreground.argv` 是該 agent 才算接回。
- **Claude Code（原生訂閱）**：`env -u HC_TERMINAL_ID hc send <pane_id> "claude <啟動參數> --resume <session_id>"`／`herdr agent start <name> --kind claude --pane <pane_id> -- <啟動參數> --resume <session_id>`（啟動參數為 `--model M --effort E`）。
- **Claude Code（配方 worker）**：`env -u HC_TERMINAL_ID hc send <pane_id> "cc-pick --recipe '<收據的 recipe JSON>' <其餘啟動參數> --resume <session_id>"`。不要用裸 `claude --resume`，也不要把 `cc-pick --dry-run` 的 args 拼到裸 `claude` 後面：互動 zsh 的 `claude` 是會清掉配方環境的 shell 函式，接回後會改走官方帳號。
- **Codex**：`env -u HC_TERMINAL_ID hc send <pane_id> "codex resume <session_id> -c check_for_update_on_startup=false --dangerously-bypass-approvals-and-sandbox"`／`herdr agent start <name> --kind codex --pane <pane_id> -- resume <session_id> -c check_for_update_on_startup=false --dangerously-bypass-approvals-and-sandbox`。
- **pi**：`env -u HC_TERMINAL_ID hc send <pane_id> "pi <配方 dry-run 的 args> --approve --session-id <session_id>"`／`herdr agent start <name> --kind pi --pane <pane_id> -- <配方 dry-run 的 args> --approve --session-id <session_id>`。

PR 開出後 reviewer 留言另派**新** worker（帶 PR 號與留言原文），不重接舊 session。

## 邊界

- worker 不 push／開 PR／rebase／amend（由 main 依專案規則問過再做）；本 skill 不決派幾個、派誰或平行。
- 例外與尚未遷移呼叫端照 `references/session-routing.md` 保留，不藉此改動 workflow／pr-review／pi-subtask 既有路由；僅操作收據識別的 Herdr worker。
