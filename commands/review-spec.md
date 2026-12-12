---
description: 對 spec / plan / design doc 做分層 adversarial review（T1 唱反調自審 → T2 雙席平行：架構批判＋獨立新人理解席 → T3 多 lens Opus＋Fable 雙跑 → T4 外部跨模型暗門）。補需求探索階段的自審只掃衛生、抓不到「想得對不對」的洞。另有獨立 yagni 軸審「值不值得」（來源追溯／分母／簡單版舉證），`/review-spec yagni <spec>` 單獨跑、不與 T1–T4 疊加——spec 由模型代寫、範圍源頭是一句模糊憂慮時最該跑。依當下複雜度選 Tier，手動 invoke。
argument-hint: "[tier 1-4 | yagni] [spec 路徑，省略則取最新 local spec]"
---

<!-- 本檔在契約測試底下：bash ~/.claude/commands/tests/review-spec-execution-contract.test.sh -->

# /review-spec

對 spec / plan / design doc 做**分層對抗式審查**，補齊需求探索自審抓不到的意圖偏離、架構問題與錯誤假設。

## 解析輸入

`$ARGUMENTS`：

- 第一個 token 是 `1`–`4` → 當 Tier；其餘 token（若有）當 spec 路徑
- 第一個 token 是 `yagni` → 走下方「YAGNI 軸」段；其餘 token 當 spec 路徑
- 第一個 token 不是數字 → 整串當 spec 路徑
- 都沒給 → 取 cwd 下 mtime 最新：`openspec/changes/*/design.md`、`openspec/changes/*/proposal.md` 或 `.scratch/*/spec.md`（皆無則問使用者）
- 沒給 Tier → 不等使用者回覆，main 依「Tier 選單」「什麼時候選」欄在第 1、2 級自選（自選只限第 1、2 級之間，不自己選第 3、4 級或 yagni）；開跑前寫明「選了第 N 級、依「什麼時候選」哪一句、為什麼」並直接執行
- 沒給 Tier 且符合第 3 級（動核心架構／碰生產資料／跨既有 domain model）或第 4 級（賭很大的關鍵決策）→ 照常先跑自選的第 1 或第 2 級，並在自選級別 surface 結尾附推薦：可直接貼上的 `/review-spec 3 <spec 絕對路徑>` 或可直接貼上的 `/review-spec 4 <spec 絕對路徑>`（第 4 級提醒外部席由使用者自選）。推薦不簽發 permit、不呼叫 `review-spec-dual-permit.py issue`，不把自選流程或後續裸 `3` 當授權
- to-spec 入口選單回覆選第 3 級時，回傳可直接貼上的 `/review-spec 3 <spec 絕對路徑>` 並停止本輪
- 明列級別（`1`–`4`、`yagni`）照原流程執行，不經自選

路徑無關；預設路徑為 `openspec/changes/<change>/design.md`、`openspec/changes/<change>/proposal.md`、`.scratch/<feature>/spec.md`（plan / tasks 僅收 `openspec/changes/<change>/design.md` 或 `openspec/changes/<change>/tasks.md`）。Tier 1／2／4 先 `Read` 目標 spec 全文；Tier 3 先完成可信 permit preflight 才讀 spec。

## Tier 選單（沒給 Tier 時，main 依「什麼時候選」欄自選第 1、2 級；第 3、4 級只推薦）

| Tier | 機制 | 什麼時候選 |
| ---- | ---- | ---- |
| 1 | 唱反調自審（in-context，不派 subagent） | 改 < 2 檔 / 已經很懂這塊 |
| 2 | 雙席平行：單一 architecture-critic + 獨立新人理解席（Comprehension，fresh-context） | 跨 3+ 檔 / 新模組 / 架構沒把握 |
| 3 | 多 lens Opus／Fable role 雙跑 + 獨立新人理解席（Comprehension）+ synthesize（原生或 distinct vendor mapping） | 動核心架構 / 碰生產資料 / 跨既有 domain model |
| 4 | 外部跨模型暗門（codex-rescue） | 賭很大的關鍵決策才手動升 |
| yagni | 需求定價軸（獨立跑，不與 T1–T4 疊加） | spec 是模型代寫、要審「值不值得」而非「對不對」 |

預設別逼高 Tier，避免門檻過重退回橡皮圖章；自選只到第 2 級，第 3、4 級須使用者明列。
## 貫穿守則（標準 Tier 1–4 全部適用；YAGNI 僅沿用守則 0 與 4）

0. **CLAIM 隔離**：派 critic 只給 spec 全文＋使用者需求約束，不給 main 的結論、評估或傾向；main 的判斷留待收 findings 後對照。
1. **意圖留 in-context、架構／repo 才外派**：意圖對齊依賴整段對話，由 main 在 in-context 做（或先蒸餾使用者目標 brief 再餵 subagent）；純架構批判與 repo 一致性才外派 fresh-context。
2. **Findings 必對齊使用者 mental model**：若使用者揭露 spec 前提不符實況，reframe 重評、不強推原解法；標 `dismissed by mental model correction` 是合法結果。
3. **每個 Tier 至少一路附「自洽 + 引證」兩表**（寫進既有 lens output schema，不另派 agent）：
   - **自洽表**：兩兩列出相關條文並驗證可同時成立，防多 lens 各看各的漏掉條文互撞。
   - **引證表**：對「現有 code／平台如此」的宣稱附 `檔案:行號` 或工具查詢結果；附不出則改標「未驗證的假設」。
   - Done when：兩表齊全，且引證表無「無出處之事實宣稱」。
4. **席位驗收先於 surface 或 mutation**：派工前依 Tier 定義預期輸出 shape（T2／T3 架構席須有 severity-ranked findings；獨立新人理解席開頭必含 `這份規格提議做什麼` 與 `依本文件，現有系統如何運作` 兩段白話重述；YAGNI 須含完整逐條表與反方下限）。不符就帶 mismatch 做 focused retry 最多一次，再不符標 `invalid`、不上呈也不改檔。routed seat 兩次 60 秒無 final 即停該席，保留已完成席並明標單席。security finding 觸發 mutation 前先查 known credential exception（如已核准的免費層 key 不觸發跨檔止血）。Done when：每席標明 `valid`/`invalid`/`stalled`，後兩者不作 finding source。
5. **驗證設計完整性（條件式，YAGNI 軸不套本項）**：僅在 spec 以 `eval`、`benchmark`、`A/B test`、`judge`、`scorer`、`holdout`、with/without-skill 對照或多 agent 互驗當成功證據時執行。逐項記 `PASS／FAIL／N-A + spec 引證`：① 記答案代替推理；② 錯誤對照組；③ 同源互相認證；④ 評分規則與答案同構；⑤ 設計者兼裁判；⑥ 訓練與驗證共用來源；⑦ 題目框架洩漏；⑧ 受測者知道想要的結果（資料挑選或收集配方洩漏亦算 FAIL）。任何 FAIL 須把乾淨測試要求寫回 spec（凍結題目與門檻、隔離 fresh runs、隱藏 arm 標籤、拆開 designer 與 judge、分離訓練與 holdout 來源）後重跑本表，不把「之後補測」當通過。`review-spec` 只修 spec 與 review artifact，不直接建 ticket（後續由 `to-tickets` 分類 Gate／Confirmation／Contract，Gate 須獨立阻擋）。Done when：八類皆有狀態、FAIL 全轉為乾淨測試契約寫回 spec、無未揭露共享來源。
## Tier 3 — 推薦矩陣與可配置席位

`/review-spec` 專屬情境規則（不改 `architecture-critic` 全域預設）；Tier 3 支援單席或配對，不預設單席或雙跑。

- **推薦矩陣**：使用者選 Tier 3 後，以模型／執行路徑為直列，角度為橫欄列出本次適用 slug（每格標 `推薦`、`可選`、`需補材料` 或 `不可用：原因`），沿用現行設定、不建 model registry。推薦只是建議，不是授權：

  | 模型／執行路徑 | 簡化軸 | 弱點軸 | repo 軸 | 相容軸 |
  | --- | --- | --- | --- | --- |
  | Opus（`<expected_opus_model>`） | 推薦／可選／條件 | 推薦／可選／條件 | 推薦／可選／條件 | 推薦／可選／條件 |
  | Fable（`<expected_fable_model>`） | 可選／條件 | 可選／條件 | 可選／條件 | 可選／條件 |

  詢問前留同輪 top-level assistant envelope `<review-spec-recommendation:v1 permit_id=<id> seats=<lens:model,...>>`。使用者可回「照推薦」、指定換模型、同角度加席、減席、取消角度或逐格選擇，自然語言由 main 轉成明示配置，未選定不啟動（自動模式依 ADR 0012 可加 `--task <本任務 task>` finalize）。「照推薦」須與 envelope 席位集合完全相同，明示換選可不同；helper 僅核對 transcript evidence 與明示配置，不猜授權。
- **可信 preflight 與 model binding**：Tier 3 只接受原始 invocation 形狀 `/review-spec 3 <spec 路徑>`；Tier 與路徑缺一就不發 permit，且**先不要 Read spec**。spec 與上層目錄須為個人可信路徑（禁 `/tmp` 或 group/world 可寫）；遇 `untrusted-spec` 明報並先搬回 `$HOME` 底下再請重送。`CC_VENDOR` 空值走原生 Claude（resolved model 須為 `claude-opus-*`／`claude-fable-*`）；非空時讀 `ANTHROPIC_DEFAULT_OPUS_MODEL` 與 `ANTHROPIC_DEFAULT_FABLE_MODEL`（去尾端 effort 標記如 `(max)`），兩者必須非空且不同，缺失、相同或中途變更即停止。
- **Issue & Finalize**：preflight 通過且讀 spec 前執行 `python3 ~/.claude/hooks/review-spec-dual-permit.py issue --session "$CLAUDE_CODE_SESSION_ID" --spec "<目標 spec 絕對路徑>"`（失敗即停，不手動補 marker），收 `permit_id`、`snapshot_path`、`expires_at`、`vendor`、`expected_opus_model`、`expected_fable_model`（同 command UUID 重跑回傳同張 permit；後續使用者訊息會撤銷未建授權）。之後**只 `Read` `snapshot_path`**。拍板後執行 `python3 ~/.claude/hooks/review-spec-dual-permit.py finalize --session "$CLAUDE_CODE_SESSION_ID" --seats <lens:model 逗號清單> --recommendation-event <assistant event UUID>`（回「照推薦」另加 `--follow-recommendation`；`model` 僅收 `opus`/`fable`）。既有 `--lenses` 保留為雙跑快捷方式，仍須同輪 top-level user 明示配對選擇且 legacy shortcut 同樣使用 reference＋完整 Read。finalize 後明報實際席數、模型與角度。
- **Packet 與派工**：每席先跑 `python3 ~/.claude/hooks/review-spec-dual-permit.py packet --session "$CLAUDE_CODE_SESSION_ID" --lens <slug> --model <opus|fable> --reference`（slug：`simplify`/`failure`/`repo`/`compat`）。將 stdout 逐字置於 prompt 最前，緊接「第一個動作必須用 Read 完整讀取 `REVIEW_SPEC_PACKET_PATH`，不可指定 offset／limit」，再接 lens 指示與約束：
  - Opus 席：`subagent_type: architecture-critic`、`model: opus`
  - Fable 席：`subagent_type: architecture-critic`、`model: fable`、`description: <review-spec-dual:v1 permit_id=<issue 回傳值> lens=<slug>>`
- **TTL、容量與防呆**：派工前算 `REVIEW_SPEC_EXPIRES_AT` 剩餘 TTL，不足 45 分鐘不派並請重送 `/review-spec 3 <spec>`。逐席確認啟動；遇容量拒絕即停止尚未派出的席位並請重送（已耗席位不沿用、未選席不派）。單輪上限 4 lens／8 席，finding 不得觸發遞迴派工。Fable 席由 gate 原子消耗一次，固定 marker、裸 `<fable-ok>`、錯 ID、跨 session、重複、竄改 packet 或過期均 fail-closed。runtime 失敗回報先寫三句「review 有沒有開始／卡在哪一層／現在只決定什麼」，再附技術細節。
- **Verify、Close 與合成**：收齊 agent ID 後，合成前跑 `python3 ~/.claude/hooks/review-spec-dual-verify.py --session "$CLAUDE_CODE_SESSION_ID" --permit-id <permit_id> --expires-at <expires_at> --snapshot <snapshot_path> --seat <slug>:<opus|fable>:<agent-id> ...`（配對快捷可用 `--pair <slug>:<opus-agent-id>:<fable-agent-id>`）。單席只驗該席，只有選定配對才要求兩席都完成，並驗 JSONL、packet、TTL、`architecture-critic` 歸屬、exact resolved model、`end_turn`、非空報告與未續跑。僅 `valid:true` 建一次性 receipt，再跑 `python3 ~/.claude/hooks/review-spec-dual-permit.py close --session "$CLAUDE_CODE_SESSION_ID" --permit-id <permit_id> --receipt <receipt_path>`（內含 `--check-only` 複驗並清 state／snapshot）。缺席、模型漂移或未完成均標「選定席位未完成」，呈現現況由使用者決定重送、接受不完整或停止，不得拿舊記錄、單支、偽造 receipt 或未選席位冒充完成。合成採聯集去重並標 `兩者皆有`／`僅 Opus`／`僅 Fable`／`互相衝突`。
## Tier 1 — 唱反調自審（in-context，預設地板）

不派 subagent，main 對 spec 直接對抗式自問並先答能自答者、一次列完，不軟化、不先辯護：

- 我做了哪 **3 個你可能不同意的決策**？（各附「選它理由」＋「反方理由」）
- 對關鍵變數／範圍／依賴**假設了什麼**？哪些沒確認過？
- 哪裡**偷工／含糊／留未解問題**？
- （若有跳 lens）跳過是否**真 grep 過**而非憑印象？被判「不算對外契約」的變更真的無消費端？

完成後接「標準 Tier 1–4 共用收斂」，再照「呈現紀律」surface。

## Tier 2 — 雙席平行：單一 architecture-critic + 獨立新人理解席（fresh-context）

在同一則訊息平行派出 **2 隻獨立零記憶 subagent**（皆 `subagent_type: architecture-critic`、`model: opus`，職責分離防錨定）。`CC_VENDOR` 或 `ANTHROPIC_DEFAULT_OPUS_MODEL` 非空時，報告必標出實際 resolved model，不誤標原生 Opus：

1. **席位 A — 架構批判席（architecture-proposal lens）**：

```
這是一份 SPEC / design 文件的 review，不是 code migration。
套用 architecture-proposal lens：service/module 邊界是否對應真實 domain seam、最簡設計、遺漏的 NFR（latency/throughput/consistency）、單點失效 end-to-end trace，
並以「下一個改碼 agent 只看單一檔案與最近範例」為前提，檢查是否造成同一狀態多處寫入（split ownership）或需人工同步的雙份清單。
忽略 transformed-code / COBOL / JOBOL lens。Default stance: skeptical，找 over-engineering、漏需求、更簡替代。

輸出：findings ranked Blocker / High / Medium / Nit（每條：what / spec 哪段 / why it matters / 具體建議改法）。
結尾一句：If I could only change one thing, it would be ___。

Spec:
[spec 全文]
```

2. **席位 B — 獨立新人理解席（Comprehension Goldfish，Paraphrase First）**：

```
你是剛加入專案的新工程師（Comprehension Reviewer），沒有先前對話脈絡或未寫出的默契。
不要挑架構好壞或簡化機會，只測試這份 SPEC 是否自給自足、無理解斷裂：

1. Paraphrase First（先重述再審，必填）：
   列任何 finding 前，先用自己的話在兩標題下各寫 2–5 句白話重述：
   - ### 1. 這份規格提議做什麼（What this proposes）
   - ### 2. 依本文件，現有系統如何運作（How the existing system works, per this document）
   某段過於含糊或前後接不上導致無法重述 → 直接列 Blocker。
2. Comprehension Gaps：
   - 未定義且無連結的專案專屬名詞、自創代號或內部組件（通用工程術語不挑）
   - 假設讀者已知卻未寫出的前置條件或隱含副作用
   - 含糊帶過的機制描述（如只寫「系統自動處理」）

輸出：先兩段白話重述，再列 findings ranked Blocker / High / Medium / Nit（每條：what / spec 哪段 / 理解斷裂點 / 需補說明）。

Spec:
[spec 全文]
```

兩席先過守則 4 席位驗收，完成後接「標準 Tier 1–4 共用收斂」，再 surface。

## Tier 3 — 多 lens 平行 + synthesize

### 前置：lens 派/跳裁剪

派工前逐支標「派／跳＋一句理由」：

- **跳過必附機械證據**（例：跳相容 lens 須同時滿足 `grep` spec 對介面／schema／config 變更零命中 **且** spec 明寫純內部重構，缺一就派）
- **跳單非空** → 在回覆列出 lens＋理由＋原始 grep 證據，**結束回合等拍板**；**跳單為空（全派）** → 直接跑
- 裁剪不降 severity，亦不以「spec 很小」跳 lens（spec 小應選低 Tier）

裁剪拍板後告知實際席位並派出各選定 lens／model：

- **架構批判（簡化軸）**：同 Tier 2 席位 A framing，偏 YAGNI 找 over-engineering 與更簡替代。
- **弱點批判（強度軸）**：`architecture-critic` fresh-context，與簡化軸構成 polarity pair：

  ```
  你是「找漏掉什麼」的 critic，不找 over-engineering 或簡化機會。
  Default stance: 假設這份 spec 會在某些情境裂開，找：
  - 遺漏的 edge case / failure mode / tail risk
  - 隱含假設（列出並標「成立前提」）
  - 操作面盲點：rollback / 並發 / 競態 / 部分失敗 / 半路掛掉
  - 誤用與惡意輸入；規模放大時先崩處
  紀律：findings 須可操作、可驗證；不收純理論 paranoia。
  ```
- **既有 repo 一致性**：用 `Read`/`Grep` 查 `CONTEXT.md`、`docs/adr/`、glossary，抓與既有 domain model、決策、術語衝突。
- **相容／演進（契約軸）**：用 `Read`/`Grep` 對照現有 code 與 spec，只答三問：(a) 改動哪些已上線契約（API／DB schema／事件／config）及前後差異 (b) 各消費端遷移路徑與未跟上時壞法 (c) 哪些須 expand/contract 分段（不找 over-engineering 或一般 edge case）。
- **意圖對齊**：依守則 1 由 main 在 in-context 做，或蒸餾目標 brief 連同 spec 餵 critic。
- **獨立新人理解席（Comprehension，固定隨 T3 平行派出 1 席 Opus）**：同輪另派 1 隻 `subagent_type: architecture-critic`、`model: opus`（讀同一 `snapshot_path`，不消耗 4-lens Fable permit），套用 Tier 2 席位 B prompt。

所有選定席位完成並過模型驗收後 synthesize：聯集去重、依 severity 排序、標模型與 lens 來源；**polarity contested 標註**（只有兩個對立席位都被選定時才適用，main in-context 做）：簡化軸主張刪 X 而弱點軸列為防禦標 `[contested by 弱點 lens]`，反向標 `[contested by 架構 lens]`，surface 時單獨分段交使用者決策。

合成完成後接「標準 Tier 1–4 共用收斂」，再 surface；報告開頭固定列「本輪跳過的 lens + 理由」（無則寫「無」）。要互動拷問改走 `grill-me`（專案有 `openspec/glossary.md` 或 `openspec/decisions/` 時會叫 `domain-modeling`），不在此自動跑。
## Tier 4 — 外部跨模型暗門（手動，高風險 spec 才用）

先列可用外部席位與推薦，只派使用者明選席位，不預設雙路；AFK 或無回應維持未選、不派任何外部席位，亦不標 PASS。

**派工前先問**：「派工擇一：T4 外部 lens（可複選）— a. codex b. Gemini Flash（`review-spec-gemini-flash`） c. web GPT Pro d. Gemini Ultra Pro（`review-spec-gemini-ultra-pro`）」。先跑 `python3 ~/.claude/skills/agent-dispatch/scripts/open-seat.py --list` 取 Gemini `quota_source`（d 的型號照 `~/.claude/config/ultra-models.env` 的 `ULTRA_PRO_MODEL` 顯示）；無可用 Herdr App／Core 身分與後端則標 Gemini 不可用並附原因。選 Gemini 才接下方「Gemini 開席與收席」。

🔌 接線點：ChatGPT 網頁版席位 — 見 WIRING.md

- **codex-rescue**：單 job、prompt 硬禁外查（WebSearch／WebFetch／開 URL）；長 spec 照 `~/.claude/commands/pr-review.md` canonical Run 走 `subshell + nohup detach + rollout jsonl poll`（不用 companion background、Agent subagent 或 Bash `run_in_background` 直包），沿用 `~/.codex/config.toml` `GPT_SOL`＋`xhigh` 設定。
### Gemini 開席與收席

- Gemini Flash 為推薦第二路（仍須明選）；`review-spec-gemini-pro` 為 **opt-in、預設不跑**，僅使用者點名才開；`review-spec-gemini-ultra-pro`（d）列在清單上，勾了才開。

1. 僅為已選 Gemini 席執行；先讀 `~/.claude/skills/agent-dispatch/SKILL.md`「唯讀單席」，將已選席位 id 填入 `SEAT_ID`，並把守則 0 的原樣材料（禁外查 adversarial 評審 prompt + spec 全文與輸出要求）寫到獨立 owner-only `SEAT_LOG_DIR` 內的 `BRIEF_FILE`：

   ```bash
   SEAT_SCRIPTS="$HOME/.claude/skills/agent-dispatch/scripts"
   python3 "$SEAT_SCRIPTS/open-seat.py" "$SEAT_ID" "$BRIEF_FILE" "$PWD"      --log-dir "$SEAT_LOG_DIR" > "$SEAT_LOG_DIR/receipt.json" 2> "$SEAT_LOG_DIR/open.err"
   ```

2. 依「單席交接（新路）」掛背景等待 `hc wait <terminal> --timeout 1800 --json`（最多 30 分鐘）；喚醒後跑 `python3 "$SEAT_SCRIPTS/worker-turns.py" --harness <收據 harness> --session <session_id> --cwd "$PWD" --turn 1 > "$SEAT_LOG_DIR/reply.json"` 收件（Flash／Pro 是 `claude`，Ultra Pro 是 `pi`）。零工具席啟動時下 `--tools ""` 鎖（Ultra Pro 是 pi 的 `--no-tools`）；收件後用 `hc kill <terminal>` 與 `hc rm <terminal>` 關席。
3. 如果回件讀取器回 `delivered=true`（首行「做完了」），取 `.reply` 當原 findings 回覆並沿用同一格式。保留標籤 `[agy-Flash]`／`[agy-Pro]`／`[Ultra-Pro]` 並記通道與 session 檔之 observed model；未交付或空白不納入合成，不影響他席。
4. 如果席位開不起來、執行出錯、逾時或回件未交付，就保留原因並標該軸 `FAILED`，不自動重送、不改跑 `agy` 或其他無頭指令。
5. Ultra Pro 失敗時寫出原因（開席報 `cannot list models`＝pi 列不出清單，請使用者先跑 `pi auth check --provider google-ai-ultra`；`is not in ... list`＝這次的型號不在清單，檢查單次 `--model` 或 `ultra-models.env`；認證失敗＝可請使用者在自己的終端機重跑 `pi auth login google-ai-ultra`；429 提到月額度＝試點月額度用完），並在同一輪問使用者要不要改選 b 或其他外部席補跑，等回覆才派、不自動改派；AFK 只記 `FAILED`。

各路徑回齊後做 diff 標出單方獨有 blindspot，與 T2/T3 合成時標來源模型。完成後接「標準 Tier 1–4 共用收斂」。

## 標準 Tier 1–4 共用收斂：root / first_nail

各 Tier 完成證據核對、去重與 sanity-check 後，保留完整 findings，於呈現前壓出兩欄：

- `root`：唯一承重問題（它不成立則其餘失去理由或降級）；多問題獨立時寫「無單一承重問題」，不硬湊假 root。
- `first_nail`：針對 root 的最便宜可證偽檢查（含輸入／樣本、動作、PASS／FAIL 訊號與時間／成本上限，小於完整實作）。無單一承重問題時逐個獨立 root 配一個 first_nail 並標可平行項。

**SSoT 選配入口。** first_nail 有具體跨事件順序疑問且普通檢查不足，或同題已選用／已有 SSoT 回件時，先讀 `~/.claude/references/review-spec-ssot.md` 執行後回本段呈現。普通檢查已足夠時沿原 first_nail，未選用或已拒絕模型時不啟動；已完成的同題結果直接回收，不重跑（不新增 Tier、YAGNI 路徑或必跑關卡）。

單一 root 時，主報告先用兩行交付：

```text
承重問題：<root>
第一個驗證：<first_nail>
```

無單一承重問題時，`第一個驗證` 按每個獨立 root 逐行展開 `- <root>：<first_nail>` 並標可平行項。

Done when：完整 findings 可追溯、root（或「無單一承重問題」時的每個獨立 root）能解釋為何它承重、各 first_nail 可直接執行決策。YAGNI 軸已有分母檢查與最簡版舉證，暫不套本段。
## YAGNI 軸 — 需求定價（獨立呼叫）

觸發：`/review-spec yagni <spec 路徑>`，或 to-spec 落檔選單（末行 `<review-spec-entry-menu:v1>`，由 `review-spec-tier1-nudge.sh` 注入）回 `f` 或中途改口切跑 YAGNI。與 T1–T4 正交：審「值不值得」，預設答案是「不做」。

1. **席位（預設單席 c；平鋪選單自由單選或搭配）**：未明示不得逕跑；組好 packet 後附 packet 字元數呈現平鋪席位選單，使用者可單選任一席（含單跑 web GPT Pro）或自由組合（如 `1`、`1+4`、`2+4`、`3+4`、`4` 或自然語言）：
   ```
   派工選席（平鋪自由搭配，可單選或多選，例如 1、1+4、3+4、4；回「不跑」取消）：
   - 1. c 席・fable 級（原生 subagent）→ <Fable 實際值>
   - 2. c 席・opus 級（原生 subagent）→ <Opus 實際值>
   - 3. c 席・第三方 Fable（Herdr 唯讀席）→ <quota_source><推薦或不可用標記>
   - 4. web GPT Pro 席（耗時較長、消耗獨立網頁額度）
   ```
   呈現前跑 `python3 ~/.claude/skills/agent-dispatch/scripts/open-seat.py --list`，取 `third-party-fable` 的 `quota_source` 原文填選項 3（不在目錄、未啟用或無 Herdr 身分標不可用並附原因）。沿用 `/advisor` Step 2 讀 active 額度：原生高階模型週額接近上限且第三方端點可用時將選項 3 標「推薦」並說明原因，等使用者明選（未知明標，不當 0；推薦／「照推薦」／沉默皆不授權第三方或原生 Fable）。指令已明示席位（如 `yagni b+c <spec>`）不重問；AFK／無回應走選項 2（單席 c＋opus 級，不掛 `<fable-ok>`）。席位定義：
   - a. headless 原生 Claude：`bash ~/.claude/scripts/review-spec-yagni-native.sh <packet檔>`（清 vendor env、以 `opus` alias 一次執行；開始證據是真正 request，不是 `claude auth status`；同族自審替補）
🔌 接線點：ChatGPT 網頁版席位 — 見 WIRING.md
   - c. 本 session fresh subagent（`routed-judge`），**派工前先問模型級別、不代選**：級別列於平鋪選單選項 1（`fable 級 → <實際值>`）與 2（`opus 級 → <實際值>`），並明註「c 席拆 stories 與 decisions 兩批屬範圍拆分，非不同模型視角」。**無論 `CC_VENDOR` 是否為空，一律先檢查環境變數 `ANTHROPIC_DEFAULT_FABLE_MODEL` 與 `ANTHROPIC_DEFAULT_OPUS_MODEL`（去尾端 effort 標記）**，非空直接顯示；僅皆未設且 `CC_VENDOR` 空值才走原生 Claude 解析（`opus` 取 `~/.claude/logs/model-drift-watch.jsonl` 最新非 `-fast` 結尾的 `claude-opus-*`，查不到寫 `opus（解析值未確認）`）。opus 落 free 池則標 `⚠️ free 池`。AFK、無回應或未明選選項 1（原生 Fable）一律走 opus 級；`CC_VENDOR` 非空或同族映射時警告同族自審（可改選 a 或單跑 4）。**c 席走 deterministic 分批契約**：拆 stories／decisions 兩批各派一席，第一步先 Write sentinel `~/.claude/.scratch/yagni-c-<batch>-<session-id>-r<round>.started`（`<round>` 同步驟 2），第二步 `Read` 完整讀取當輪 packet，將逐條表 Write 至 `~/.claude/.scratch/yagni-c-<batch>-<session-id>-r<round>.report.md`（首行固定 `resolved_model: <值>`，取不到寫 `unknown`）；寫成就 final 只回計數與路徑，沒寫報告檔就在 final 交完整逐條表（首行同樣 `resolved_model:`）由 main 落檔——映射到 GPT 等模型的席位常依 Claude Code 子代理附註只在回覆交付，自寫報告則能在 final 被中斷時保住結果；起跑 60 秒無 sentinel 即標該批 `invalid`、不重試，保留另一批與他席。
     **原生 Fable 輕量放行接線（僅明選選項 1 時走）**：
     1. 不再呼叫 `review-spec-yagni-permit.py`，不建 snapshot。
     2. 僅使用者明選選項 1 後，對 `stories`/`decisions` 兩批各派 `subagent_type: routed-judge`、`model: fable`，`description` 帶 `<fable-ok> yagni-c:<stories|decisions>`（不放 `<review-spec-yagni:v1 ...>`）；未明選、選 2 或 AFK 嚴禁掛 `<fable-ok>`。
     3. 兩批直接完整 `Read` 當輪 packet，完成後接步驟 3 與 main 落檔。
     **第三方 Fable（Herdr）分支（選到選項 3 時走）**：
     1. 平鋪選單選到選項 3 後先讀 `~/.claude/skills/agent-dispatch/SKILL.md`「單席交接（新路）」與 `~/.claude/skills/agent-dispatch/references/session-routing.md`，不另問派工同意；缺少 Herdr 身分時明報並等改選。本分支**不呼叫** `review-spec-yagni-permit.py`，亦不走 sentinel 分批。
     2. 在 `<scratchpad>` 建 600 權限 brief：只 `Read` 當輪 packet、不讀他檔、不外查、不寫任何檔，最終回覆第一行只寫 `做完了`（或 `卡住了：缺什麼`），其後依序交 stories、decisions 完整逐條表，以獨立一行 `<!-- YAGNI:stories -->` 與 `<!-- YAGNI:decisions -->` 分隔（不包 code fence）。開席跑 `python3 ~/.claude/skills/agent-dispatch/scripts/open-seat.py third-party-fable <brief-file> <cwd> --log-dir <收據目錄>`，確認 `first_message.sent` 與 `started` 為 true。
     3. 掛 `hc wait <terminal> --timeout 1800 --json`（最多 30 分鐘），喚醒後跑 `python3 ~/.claude/skills/agent-dispatch/scripts/worker-turns.py --harness claude --session <session_id> --cwd <cwd> --turn 1` 收件並用 `hc kill <terminal>` 與 `hc rm <terminal>` 關席。開席失敗、逾時或 `delivered` 非 true（首行非 `做完了`）即標 c 席 invalid、說明原因、不重送、不換模型。`hc wait` 回 `reason=timeout` 且 `status=working` 時不算逾時：背景再掛同一指令，最多重掛 2 次；第 3 次等待仍回 `working` 就停下問使用者「續等或放棄」，等回覆再處理（本步優先於新路第 3 步的逾時回報）。
     4. main 剝除 `reply` 首行 `做完了`，依兩段首拆成兩份（缺漏、重複、錯序或空段即標 invalid、不寫檔、不重送、不換模型），以 Write 存 `~/.claude/.scratch/yagni-c-tpf-stories-<session-id>-r<round>.report.md` 與 `~/.claude/.scratch/yagni-c-tpf-decisions-<session-id>-r<round>.report.md`（`tpf-` 前綴讓同輪同時選原生 c 席時不互相覆蓋），首行 `resolved_model:` 取該席本地 session 紀錄檔 `type=="assistant"` 之 `message.model`（讀不到寫 `unknown`）。
     5. 兩檔通過步驟 3 的條目枚舉與反方下限檢查（未過標 invalid、不重送），通過後接步驟 4 並標「第三方 Fable（<紀錄檔模型名>）」。
   - d. 這次不跑
   Done when: 席位組合確定。
2. **組 packet**：盤點 `~/.claude/.scratch/review-spec-yagni-packet-<session-id>-r*.md` 取下一 `<round>`（1、2…），用 Write tool 寫至中性路徑 `~/.claude/.scratch/review-spec-yagni-packet-<session-id>-r<round>.md`（防覆寫舊無後綴 `review-spec-yagni-packet-<session-id>.md`；不得帶 spec／工具名，不得用 shell redirect 寫 packet）。內容＝spec 全文＋使用者原話附錄（含 `[user: …]` 或對話原話；指涉型短答如 `a`/`可以` 必**逐字收入**被回答那段含決策語義的提問／選項原文並標問答，不得以摘要替代；若本輪判斷依據前一份規格的人類已定條文，附該條含適用邊界與限定條件的完整原句，不強制搬整份前規格）＋引用之研究數字、wayfinder 拍板、repo 規則／ADR／測試基建原文＋步驟 3 rubric 全文；依守則 0 不放作者或 main 結論辯護。**性質測試規則原文（依 spec 的 `## Testing Decisions` 判斷）**：該段寫明要做性質測試（`P1..Pn` 不變量、`fc.property`／Hypothesis，或直接寫「性質測試／屬性測試／property-based」都算，不看格式）→ 另附 `~/.claude/skills/tdd/tests.md` 的 `## Conditional Property-Based Testing (PBT)` 整段原文（該標題起到下一個 `## ` 標題或檔尾，不節錄），小標寫「spec 性質測試依據的規則原文」；審查員看不到這段，會把照規則寫的不變量、獨立參考模型與校準當成多餘而砍掉。該段寫明不採用（如「不適用 Conditional PBT」「不寫屬性測試」）或完全沒提 → 不附這段，也不附節錄。Done when: packet 存在且無作者結論字樣；spec 寫明採用性質測試時 packet 含上述整段，寫明不採用或沒提時不含。
3. **派席執行三檢查**，輸出 `# | 條目 | 來源類 | verdict | 一句理由`：
   - **來源追溯**：分類 (a) 使用者原話（核真偽）／(b) 量測證據（附出處）／(c) 模型推導。(a)(b) 保護不砍；(c) 答不出具體損失則 `demote-v2` 或 `kill`。
   - **分母檢查**：未回答過去發生次數與每次損失 → 標「未定價」，以最簡版為上限。
   - **簡單版舉證**：先寫一頁最簡版，舉證責任在 spec 方；有可核實既有契約時指出原文、觸發情境與移除違約結果，只對最小必要行為判 `keep`，既有做法已承接者判 `kill`。
   - **反方下限**：0 個 `demote-v2`／`kill` 時必逐條證明每項模型推導砍掉的具體損失，缺一即回守則 4 focused retry。
   Done when: 每條 requirement 皆在表中且過守則 4 驗收。c 席 `resolved_model` 只作紀錄、不作驗收條件（僅選了 fable 級卻跑出別的級別判不可信；free 池內任何一顆都算相符；`unknown` 照記）。**main 落檔（正式步驟，不是異常）**：c 席回傳後若缺 `.report.md`，先看 final 有沒有完整逐條表——有才由 main 當場 Write 落檔（首行 `resolved_model:`），這是預期路徑，摩擦盤點不記；final 沒有完整逐條表（例如只回計數摘要）就不落檔，依守則 4 帶 mismatch focused retry 一次，仍無表即標該批 `invalid`。兩批皆有報告檔才進步驟 4。
4. **主報告三句再 dispute 上呈**：先講三句「這輪在審值不值得做／兩席一致認為哪裡太早／你現在只決定要不要縮 scope」，逐條表與統計下沉至 yagni-review 檔。作者逐條填 `accept`（改 spec）或 `dispute`（原文上呈使用者拍板，作者不得自行關閉或以完備性留 (c) 類）。Done when: 零懸置。
5. 落檔照「落檔」段，檔名 `<YYYY-MM-DD>-<topic>-r<round>-yagni-review.md`（依同目錄既有數 + 1 取 `<round>`），接摩擦盤點。
## 呈現紀律

收到 raw report 後 **DON'T**：整份 verbatim 倒進聊天室、軟化 severity 與措辭、在 finding 旁自判對錯、主動提幫改 code（code 改動屬另一次明示請求）。

**DO**：

- **先驗「獨立新人理解席（Comprehension）」兩段白話重述（即使該席回傳 0 條 finding 也必驗）**：重述偏離真實意圖或系統現況時，該錯誤重述本身即自動構成一條成立的 `題目誤讀（misread）` finding；嚴禁以「它只是沒看過前面對話／它自己讀錯」為由拒絕修改 spec，必先補寫 spec 該段說明。
- 呈現前先把每條 finding 分類、first-match 優先序：**題目誤讀**（先核對「獨立新人理解席 Comprehension」開頭寫出的兩段白話重述與他席誤解 → 補 spec 並重審）→ **immaterial**（成立但不重要：僅限原本判 actionable 且不動 scope／行為／風險承擔者；判前讀 `~/.claude/references/final-gate-materiality.md`，寫得出條目編號與一句理由才判 immaterial、記理由不寫進 spec，寫不出照 actionable；動 scope 者進 trade-off）→ **actionable** → **trade-off**（留使用者裁）→ **noise**（反問缺什麼 context 導致誤報，答得出就補）。
- **橡皮圖章訊號**：**派 critic 前**先讀回同目錄既有 review 檔 `grep -h '^- disposition:' <spec 同目錄>/*-review.md`，數出前 N 輪 substantive finding 與 actionable 數並印出（`immaterial` 算 substantive、不算 actionable）。**連續 2+ 輪有 substantive findings 而 0 條 actionable** 即停下攤開分類理由或升 Tier；**查無前輪**紀錄時明寫「查無前輪紀錄」，不當乾淨。
- 按 severity 排（Blocker → High → Medium → Nit），每條附 spec 原文核心句＋1–2 句重點，結論強度不變。
- **跨元件／多分支 trade-off 先畫目前流程**：拍板表前用 call tree／pseudocode 畫目前怎麼走；本輪翻案緊接 `之前／現在` diff（只標唯一翻案）；不改核心決策者另列「旁支發現」附預設建議。
- **先 triage 完才開口、真衝突集中至最後一輪拍板表**：題目誤讀補 spec 重審；不動 scope／行為／風險承擔之 actionable 與事實更正直接改 spec 並記錄依據；immaterial 記編號與理由、不改 spec，回覆列一行「本輪 immaterial N 條：F?（M?）…」；noise 記理由。剩餘 trade-off（scope／行為／風險／polarity 衝突）彙總成**最後一輪拍板表**（一列一題、a／b／c、推薦放第一、先講選後效果），不逐條停問。
- **開工前計畫頁 decision nudge（trial）**：僅當 spec 改動 domain／deployment／trust／data-ownership boundary 或跨元件 cross-boundary edge，**且你判斷先看圖確實有助於核對架構意圖（推薦生成）**時，才在最後一輪拍板表追加「此 spec 適合先看開工前計畫頁（改動清單＋圖）：a. 生成（推薦）  b. 跳過」（無其他拍板項但同時滿足兩條件時可單獨問）。單純新增、修改或刪除畫面、互動流程、API、資料欄位、純內部重構、config／retry／lifecycle 調整，或你判斷不需要生成時一律不問、直接交棒。
🔌 接線點：架構圖產生與審批 — 見 WIRING.md
  - 只有 seecode-intent wrapper 成功且 intent artifact 與 wrapper receipt validation 通過，才啟動唯一背景 task：`Bash(run_in_background=true): node ~/.claude/scripts/plannotator-review.mjs intent <wrapper-receipt>`；記 `adapterTaskId` 與 wrapper receipt identity，同 identity 限一支 live task。
  - `running in background`／`moved to background` 代表仍在執行、不是 adapter timeout；adapter task 為 live 時不得啟動第二支、不得讀未完成 receipt、不得要求 top-level human 用 user shell 重跑。
  - 等 `task-notification` 回報 `completed` 或 `failed`（不輪詢），通知後僅 Read output file 一次、取唯一 final JSON 的 `receipt` path；失敗或 receipt 不唯一維持 `BLOCKED`。
  - 只有 exit0 且 `decision=approved`、`transition=intent-accepted` 才放行 review-spec completion／to-tickets／implement（僅放行這三階段）；`approved with notes` 亦回 `decision=approved`、`transition=intent-accepted`，須持久化 notes／feedback 與 adapter receipt path 至 review artifact／handoff 作 downstream implementation inputs。
  - exit1 且 `decision=annotated`、`transition=classification-required` 時持久化 feedback 並維持 `BLOCKED`，僅向 top-level human 要求分類 `artifact-inaccurate` 或 `architecture-rejected`（agent 不得自行猜測）：`artifact-inaccurate` 針對同一份已接受的 spec 與同一個 intent source 重生圖並重跑 adapter；`architecture-rejected` 回 spec revision 並使舊 artifact／adapter decision 同時失效。
  - `dismissed`、timeout、gate-error、invalid result、receipt/artifact drift 及 classification no answer 皆維持 `BLOCKED`，不得轉 waiver。
  - 選 b 或不回答為 0 次產圖、0 次 Plannotator，不阻塞 to-tickets／implement，亦不取代 post-implement actual delta。
  - `/wait-what` 互動圖接線已退役；Figma 與 native PlanMode 行為不變。
- 使用者隨時可要 `show all` 或反駁任一條；拍板收齊回覆（或使用者說夠了）必進「落檔」段寫 review.md。
## 落檔

寫至 `<spec 同目錄>/<YYYY-MM-DD>-<topic>-r<round>-review.md`（`date +%F`；`<round>` 依同目錄既有非 YAGNI `*-review.md` 數 + 1 取 `1、2…`）；非 gitignored 目錄照 `git-workflow.md` 自動 commit。每條給穩定 ID（`F1`、`F2`…），檔末 `## Dispositions` 逐條固定寫（與 `review-implement` 共用格式；無上呈輪次全填 `user=n/a` 仍必寫）：

```text
- disposition: <ID> | <class> | main=<verdict> | user=<verdict> | <一行理由>
```

- `<class>`／`main=`：`misread`／`immaterial`／`actionable`／`tradeoff`／`noise`（如 `main=immaterial`；`immaterial` 理由以條目編號開頭，如 `M4：既有單元測試已會變紅`）
- `user=`：`accepted`／`dismissed`／`deferred`／`n/a`（自決沒上呈填 `n/a`）

落檔後盤點本次摩擦：有則用 Edit 插入所屬機制 `friction-log.md`（無主落 `~/.claude/friction/workflow-general.md`）的 `## 待折` 段（禁 `>>` 檔尾追加，見 `~/.claude/friction/PROTOCOL.md`）；無摩擦不記。
