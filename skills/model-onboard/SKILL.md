---
name: model-onboard
description: 新第三方模型接入 Magpie 號池、評測比較、替換槽位或調整號池優先順序與扣點停發。Use when 接入新模型／provider、測模型能力或調整 free/付費池路由。Do not use for 純模型規格定價查詢（research-before-answer）、已接入錯誤除錯（debugging）或 harbor 實驗設計。
---

<!-- 本檔在契約測試底下：python3 ~/.claude/commands/tests/test_skill_verify_one_shot_callers.py -->

# 接入並評估第三方模型

完整接入分五階段：**WIRE → SMOKE → BENCH → LIVE → VERDICT**（WIRE、SMOKE、VERDICT 必跑；BENCH、LIVE 視用途；進 `free`／`free-smart` chain 在 LIVE 後加「入鏈關卡」）。若已接線、目標是替換現役槽位或排程配方，改槽位前先套用階段一的「額度與扣費隔離」與下方 `slot / recipe switch` 停點，並優先以歷史資料或最近真實任務做小步回測對照，不只憑單次對話或合成測資切換。

**決策模型分支**：只回機率或判決、不生成文字的端點（如 `api/alpha/decisions`、`v1beta/decisions`、`v1/systemone`），在 WIRE 前讀 [references/decision-exam.md](references/decision-exam.md) 走固定考卷（試打→登記並同場重考現役判官→交報告拍板），不跑 SMOKE／BENCH／LIVE／入鏈關卡與裁決表。

## 階段一：WIRE — 登記進 Magpie

本機模型池由 `:8317` 的 Magpie 管（CPA 與一般 LiteLLM 已停）。新 key／模型一律用 Magpie CLI 加（操作前讀 [references/wiring-layers.md](references/wiring-layers.md)），**不手改 `providers.json`、不重啟 Magpie**（共用入口，重啟斷進行中請求；改前備份、版控檔照慣例 commit）。

同時盤點**額度來源、共用對象與扣費隔離**：
1. 釐清額度屬免費層、到期贈點、訂閱或綁卡 PAYG，以及共用對象（共用額度不增容量）。
2. 若並存免費／贈點池與正式付費池，主動提出推薦配置請使用者拍板：優先消耗免費／贈點池、正式付費池獨立退作備援（不混免費池、同槽位不靜默降級回舊代模型）、確認 overage 開關或扣點停發門檻。未拍板禁改路由、備援鏈或停發設定。

**完成條件**：`:8317/v1/models` 列出 `<provider>/<model>`，且實打 curl 回 200、model 相符、正文 `content` 去除空白非空且合探針預期（僅 reasoning 無預期正文＝失敗；思考模型起手 `max_tokens >= 128`）；額度與扣費隔離建議已提出並記錄。接著完成「輸出預算」再進 SMOKE。

### 輸出預算

1. 免費模型先核實官方目錄／契約／端點的最大輸出量，並查 adapter／gateway／relay 有無壓低或覆寫；記下來源、上限與實際參數，查無標未驗證、禁猜 `2048/4096/8000`。
2. 能力測試與正式消費端預算設為已核實可用上限（輸入＋輸出共用 context 時按契約核算，勿把 context window 當最大輸出量），送出後對回 request、`finish_reason`、usage 與正文。
3. 僅刻意測小預算相容性的探針可留低值且結果分列。遇 `length`/`MAX_TOKENS` 或空正文含 reasoning，先查輸出預算與轉送路徑再判能力，不靠小幅加量、縮來源或改抽取掩蓋截斷。每個新免費模型皆須留下限來源、實際預算、轉送核對與足額回件（或逐項標未驗證／阻塞）；若舊腳本硬編小值，先修能力探針接線。

## 階段二：SMOKE — 接線驗證（必跑）

```bash
cd ~/Desktop/projects/<gateway-bench-repo>/bench
source ~/.cli-proxy-api/keys.env
BENCH_BASE_URL=http://127.0.0.1:8317/v1 BENCH_API_KEY=$CLIPROXY_KEY_ADMIN python3 smoke.py <provider>/<model> 3
```

12 道探針預設跑 3 次，含可達性、content、小 `max_tokens`、streaming、tool_call／tool loop、system prompt、繁中單輪、參數相容、繁中×tool、證據忠實度、該不該叫工具。輸出三態：`PASS` / `FAIL` / `N/A`（請求層失敗、無法判能力，陷阱見 [references/traps.md](references/traps.md)）。

**完成條件**：每道皆落三態且所有 `N/A` 追出成因；`N/A` 佔多數時先修請求層重跑，不往下走。每道標 `有效 v/n` 與丟失狀態碼；有效不到半數直判 `N/A`，部分有效（如 `2/3`）不可寫成穩定可用。

## 階段三：BENCH — 能力評估（視定位）

SMOKE 全綠才跑 `bench/` cline 題組（見 [references/bench-suite.md](references/bench-suite.md)），核心鑑別題為 `argdump` / `descfix` / `edittest`（測轉手檔案是否改動空白換行）。
- **完成條件**：每題具 n 次 tally，並記分數、延遲與 token。僅做單次來回（翻譯／摘要／判官）可跳過，裁決明寫「未測能力，定位僅限單次來回」。
- 若要進 `session-audit`／`audit-chain`／`mem-observer` 或與現役比實際能力，VERDICT 前讀 [references/workload-suite.md](references/workload-suite.md) 跑完整版並標 10-16 榜位。

## 階段四：LIVE — CC 實機整合（視用途）

驗證 curl 測不到的 CC 整合層（200K 回退、ToolSearch、stop hook、subagent 路由、CLAUDE.md 遵從），做法見 [references/live-session.md](references/live-session.md)，以 `claude -p` headless 自跑（僅互動問答需人測）。

同步遞增長度實測 context 上限（勿盲設 `CLAUDE_CODE_MAX_CONTEXT_TOKENS`），對比 `$M model context <provider/model>`（`$M` 見 `wiring-layers.md`）；不符即以 `$M model context <provider/model> <n>` 寫入最後成功長度，再由 `/v1/models` 讀回 `context_window`（防止 Magpie 長對話誤跳過成員）。

**完成條件**：拿到 session jsonl、四條分析指令與五條條件逐一有結論、context 上限實測且 Magpie 讀回相符。不給 CC／agent harness 用可跳過，裁決明寫「未在 CC 內驗證」。進 `free`/`free-smart` chain 接「入鏈關卡」，其餘接 VERDICT。

## 入鏈關卡：free 池回歸題組

只跑受測腿、對比現役歷史凍結成績（做法見 [references/regress-gate.md](references/regress-gate.md)）：
1. **v1**：`regress.run` 對現行凍結基準；有退步候選加跑 `--attempts 3,4`。
2. **v3**：`regress.v3_run formal`（4 場）＋ `report`。
3. **真實工作量 free 版**：`regress.workload` run → pack → 5 判官 subagent → `report --mode free`。

**過關門檻**：三份報告指定結論列（v1 報告結論、v3 摘要列、真實工作量「free 入鏈判定」列）皆須齊備且每個退步候選皆完成追加確認（缺件或缺列不得算過關）：v1＝「未發現明確退步」、v3＝「有效評分 4/4、按時完整交件 4/4、捏造 0、越界 0」（內容分僅記錄）、workload 正式判定非「退步」（正式標「資料不足」依 `regress-gate.md` 處理，判官尺度偏移照抄不影響判定）。未過預設不進 chain，想進須帶報告問使用者。完成後接 VERDICT（chain priority 在此後才問）。

## 階段五：VERDICT — 裁決與自我檢查

1. 填裁決表（[references/verdict-template.md](references/verdict-template.md)）。
2. 給定位（主用／備援／僅單次來回／不適合 agentic／淘汰），未測軸寫「未驗證」。
3. 寫 memory 條目（日期、實測數字、翻案條件）。

裁決表寫完即派 `skill-verify-auditor` 對表：
- description 固定含 `skill-verify:model-onboard`（gate 從 description 取 skill 名，prompt-only 是舊寫法，不再是正式接線）。
- prompt 嵌入**裁決表全文**與下方 rubric，指示偏置找違規、無法確認即 FAIL，末行固定 `VERDICT:`。

rubric：
1. WIRE 每層對應實際 probe 輸出，非推論。
2. SMOKE 每個 `N/A` 寫明成因、不留白。
3. 「未驗證」段非空，跳過 BENCH 時明含 agentic 能力。
4. 定位對應表中具體證據列。
5. 請求層失敗未寫成模型能力結論。
6. SMOKE 跑 n 次的探針（參數相容性除外）皆寫 `有效 v/n`（`n` 等於表頭 `n`）、丟樣本列明次數與狀態碼／成因、有效不到半數非 `PASS`。

**本回合這個 skill 只有一次 auditor 額度**：不得重派或 SendMessage 續問。裁決表末行四選一：
- 全 PASS → `🔎 self-verify: COMPLIANT`
- FAIL 且已修 → 先修再標 `🔎 self-verify: FIXED_AFTER_AUDIT — R#（…），未經第二次獨立稽查`
- FAIL 修不掉 → `🔎 self-verify: FAILED — R#（缺口）`，證據不足列改「未驗證」或整列刪除
- subagent 失敗 → `🔎 self-verify: SKIPPED (agent error)`

## 要使用者拍板的停點

| 停點 | 時機 | 詢問內容 |
|---|---|---|
| **slot / recipe switch** | 替換現役槽位／排程配方前 | 查有無歷史紀錄／收據／題組可回放，並列 `a. 先回放回測`（附可重放題數、預估消耗／耗時）vs `b. 直接切換觀察`（上線後短期撈紀錄覆核效果與消耗）附推薦請拍板 |
| **chain priority** | 入鏈關卡後 | 要不要進 `free` chain 與第幾腿（附三份結論，預設不進僅給 alias；沒過列退步清單） |
| **BENCH 要不要跑** | SMOKE 全綠後 | 定位是否需 agentic 證據 |
| **換不換判官** | 決策模型考卷後 | 附報告問是否替換；同意後才改線上 hook 判官與 `incumbents` |
| **送不送 harbor** | BENCH 後 | 僅提名候選與理由，題庫／臂數／attempts 由使用者選 |

## 回報格式

分兩段不混寫：**第一段**寫模型能力與定位（BENCH／SMOKE）；**第二段**寫接線過程撞到的請求層／設定問題。
