# `agent-dispatch` — 跨外殼終端 Worker 派工圖解

主 session 用 Herdr 開分頁，讓 worker 在獨立的 Git worktree 執行，再核對回覆。你可以分開試做一次性副本和[離線收件](#離線試收回覆)，不用先接 AI。要照圖派工，還得[自備終端和開席入口](#接回派工前的缺件)。流程規範見 [SKILL.md](/library/skills/agent-dispatch/SKILL.md)。

## 只試一次性副本

保留下面兩個檔案的相對位置，在 repo 根目錄執行。需要 Git 和 Python 3。測試會建立臨時 Git repo，用合成檔案驗證未提交的變更會進副本、被忽略的檔案不會被帶入，以及在副本提交不會改到原目錄。不會啟動終端 worker。

- [副本程式](/library/skills/agent-dispatch/scripts/seat_sandbox.py)
- [副本與派工整合測試](/library/skills/agent-dispatch/scripts/tests/seat-sandbox.test.py)

```bash
python3 -IB library/skills/agent-dispatch/scripts/tests/seat-sandbox.test.py SandboxModuleTest
```

這個範例只跑 `SandboxModuleTest`。看到 `OK` 表示副本模組通過，不能據此認定派工已接通。副本用來隔開工作目錄，不限制程序存取其他路徑。

## 離線試收回覆

只想知道「做完了」和「卡住了」怎麼分？準備 Python 3.10 以上，照原目錄擺好這 4 個檔案：

- [收件程式](/library/skills/agent-dispatch/scripts/worker-turns.py)
- [副本模組](/library/skills/agent-dispatch/scripts/seat_sandbox.py)和[訊息文字模組](/library/skills/agent-dispatch/scripts/seat_text.py)，放在收件程式旁邊
- [離線測試](/library/skills/agent-dispatch/scripts/tests/offline-reply.test.py)，放在下一層 `tests` 目錄

在含有 `skills` 的目錄執行：

```bash
python3 -IB skills/agent-dispatch/scripts/tests/offline-reply.test.py -v
```

看到 `Ran 4 tests` 和 `OK`，表示收件程式分得出這 4 種情況。測試在臨時目錄寫入虛構回覆，再用 `--harness agy --reply` 讀檔。這裡的 `agy` 是舊回覆檔格式的識別值，不會選用模型。測試不會開啟終端 worker、連網或呼叫 AI。

- 如果看到 `ModuleNotFoundError`，先檢查兩個模組是否和收件程式同層。
- 如果看到 `invalid choice: 'agy'`，請在空目錄放入同一版的 4 個檔案再試，不要覆蓋原設定。`v2026-12-05` 的收件程式即使補齊模組，`--help` 也沒有 `--reply`，只補測試和模組仍無法讀回覆檔。

下面是虛構的 AI 選單，只示範欄位，不是可用設定。離線測試不讀選單。

```json
{"seats":[{"id":"demo-reader","model_sources":["demo-model"],"effort":"high","quota_source":"範例額度"}]}
```

收件程式實際讀的是這種回覆檔：

```json
{"conversation_id":"demo-1","status":"SUCCESS","response":"做完了\n範例報告：標題清楚。"}
```

上例的首行是「做完了」，判為 `delivered`。換成「卡住了：缺原文」會得到 `stuck`，`missing` 欄位是「缺原文」。空回覆或執行失敗都算 `not_delivered`，失敗時即使寫了「做完了」也不算交件。這只驗交件格式，不驗答案對錯，也不能證明哪個模型做過審查。

上面的測試會收下程式輸出的 JSON，不會把它整份印在畫面上。如果直接用收件程式讀範例檔，輸出會包含回覆檔路徑 `reply_file` 和對話識別值 `session`。這版收件程式遇到 `account_chain` 是 JSON 物件時，還會印出整個物件、席位 `seat_id` 和要求的模型 `requested_model`，即使回覆檔標示執行失敗也一樣。請用虛構資料示範，不要直接分享真實回覆檔或輸出。

## 離線檢查派工同意

在公開 repo 根目錄執行：

```bash
bash library/skills/agent-dispatch/scripts/tests/explicit-consent-contract.test.sh
```

[派工同意測試](/library/skills/agent-dispatch/scripts/tests/explicit-consent-contract.test.sh)會載入[文字斷言工具](/library/skills/agent-dispatch/scripts/tests/contract-assertions.sh)並讀取[派工說明](/library/skills/agent-dispatch/references/session-routing.md)。私人版檢查終端選路的四個提示。公開版這四項改查[終端規則](/library/rules/common/terminal-backend-routing.md)的接線標記、[終端後端](/WIRING.md#終端後端)的操作介面與身分傳遞方式，以及讀者要自備的元件。兩版都保留主檔的派工同意與身分要求。

這是文字檢查。看到 `agent-dispatch explicit consent contract: ok` 不代表有人同意派工，也不代表已接通終端或 AI 服務。

## 接回派工前的缺件

- `SandboxSeatOpenTest` 另需同目錄下的 `scripts/open-seat.py`。公開版未附這個入口。要跑這組整合測試，自備入口須能讀席位設定、啟動測試提供的模擬終端，並回傳含 `session_id`、`cwd` 和 `sandbox` 的 JSON 收據。缺入口時，有些測例只會顯示讀不到 JSON。
- 真正派工要自備 AI 服務、席位清單與終端。上面的離線測試只讀範例檔，沒驗到終端和服務。
- **先看席位目錄和開席收據。** [派工規範](/library/skills/agent-dispatch/SKILL.md)的 `dispatch: "v2"` 席位用 `worker-turns.py` 收件。若要讀本機 session，指定 `--harness`、`--session` 與 `--turn`，Claude Code 另需 `--cwd`。本機讀取與離線範例都要保留上面的副本模組和訊息文字模組。舊式收據另需自備 `scripts/finish-seat.py`，不能拿離線收件測試代替舊流程的收席檢查。

## 運作流程圖

![agent-dispatch 跨外殼終端 Worker 派工流程](/skills/agent-dispatch/agent-dispatch-flow.svg)

<details>
<summary>展開查看 Mermaid 結構原始碼（供 Agent／文字搜尋對照）</summary>

```mermaid
flowchart LR
  subgraph S1["Stage 1 · 同意門檻與隔離工位"]
    Step0["Step 0：讀推薦表並呈現派工資訊"] --> Step1["Step 1：驗證 Herdr 身分與建 worktree"] --> Step2["Step 2A：撰寫任務 Brief 檔案"]
  end
  subgraph S2["Stage 2 · 啟動閘門與外殼分流"]
    Gate1["GATE 1：當次明確同意與配方 dry-run 驗證"] --> HClaude["Claude Code 終端 Worker（預設）"]
    Gate1 -.-> HExt["Codex CLI ／ pi Worker（選用）"]
  end
  subgraph S3["Stage 3 · 背景監看與收工對帳"]
    Watch["Step 3：agent-watch.sh 背景等待與轉達"] --> Audit["GATE 2：worker-turns.py 對帳與主幹審查"]
  end
  Step2 --> Gate1
  HClaude --> Watch
  HExt -.-> Watch
```

</details>

## 同目錄與隨附元件對照

| 檔案 | 角色 |
|---|---|
| [`SKILL.md`](/library/skills/agent-dispatch/SKILL.md) | Step 0–5 完整派工、等待、對帳與續接規範 |
| [`scripts/start-worker.sh`](/library/skills/agent-dispatch/scripts/start-worker.sh) | 驗證 Herdr 身分、依外殼（`claude`／`codex`／`pi`）開分頁、送出 brief、啟動背景監看並回傳 JSON 收據 |
| [`scripts/agent-watch.sh`](/library/skills/agent-dispatch/scripts/agent-watch.sh) | 背景等待 worker 進入 `idle`／`blocked`／`done`，只喚醒收據記載的 parent pane |
| [`scripts/worker-turns.py`](/library/skills/agent-dispatch/scripts/worker-turns.py) | 從指定 `session_id` 的紀錄檔分離 `[main]` 轉達與真人輸入，並取出最後交付訊息 |
| [`assets/brief-template.md`](/library/skills/agent-dispatch/assets/brief-template.md) | 交付給 worker 的任務 brief 範本（區分使用者原話與 main 判讀） |
| [`references/harness-recommendations.md`](/library/skills/agent-dispatch/references/harness-recommendations.md) | 模型 × 外殼推薦表骨架（供 Step 0 呈現同意訊息時參考） |
| [`references/herdr-notes.md`](/library/skills/agent-dispatch/references/herdr-notes.md) | Herdr 狀態語意、信任確認框與三種外殼續接細節筆記 |
