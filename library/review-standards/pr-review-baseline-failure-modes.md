# pr-review-baseline-failure-modes

`/pr-review` 的跨面向基準清單之一（Failure Modes）。共通說明見 `pr-review-baseline-reuse`。

## 適用

由 `/pr-review` 派出時必套：派工 prompt 寫「由 /pr-review 派出」就套用，不論語言與改動內容。其他入口派工沒有這行，不套。

## 檢查項（Failure Modes）

開審前只讀 `~/.claude/references/failure-mode-taxonomy.md` 的前段七類探針問句（以 `Read` 帶 `offset: 1, limit: 110`，讀到 `## 累犯決策紀錄` 標題前即停，**禁止整檔讀取或讀取下方案例登記區**，避免整檔載入占用過多 context）。只對本次 diff 實際觸及的表面套用對應類別——沒有第三方呼叫就跳過 F3，不為無關類別硬湊 finding；**同步長流程／批次同樣須檢查 `[F1.6]`**（快照取得與使用之間的時間或狀態變化，不因沒有 `async` 就跳過 F1）。

優先掃描順序：
- 先依該檔頂部「近 30 天最常漏」列出的高頻類別順序掃描，另固定加掃 **`[F1.6]`**（長流程／批次開頭取一次的 token、時間戳、游標或核准快照，跑到後段跨午夜或資料變動時是否過期，或同一流程前後兩次取時互相打架）。
- 其餘類別（`[F1.1]` 情境切換殘留、`[F1.8]` 多 writer 讀改寫競態、F2 空值與特殊資料形態、F3 第三方契約、F4 外部失敗與降級、F5 多入口漂移、F6 邊界與驗證假綠）依 diff 實際觸及的表面套用。

說明：本組只負責讓審查席在偵測階段主動套用探針表；事後將 admitted finding 標記為 `Acceptance-miss`／`Failure-miss: Fn` 並回流登記，仍由主 session 於 `/pr-review` Step 4.9 與 Step 6.5 執行。
