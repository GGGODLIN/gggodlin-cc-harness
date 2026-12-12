---
description: "Use when 使用者對當前 main model 這一輪的思考品質不滿意、想把單次判斷外包給另一個模型，而不想為此把整個 session 換成更貴的 model；或明說「問一下 advisor」「找個顧問」「換顆腦袋看」「這個叫 Fable 想想」。也用於使用者只輸入 `/advisor`，或尚未決定方案、想請顧問獨立提出候選方案時。Do not use for：要外部模型實際動手改檔或跑第二次實作嘗試（實作委外走 handoff-impl、卡關救援走 codex:rescue）、spec 對抗式審查（review-spec）、事實查證（research-before-answer）。分界是顧問只回判斷、不留下任何改動；需要它動手就不是這支。"
argument-hint: "[--blind|--full] [顧問代號] <要問的問題>；空參數 = 從當前 context 整理理解並列出選項"
---

# /advisor — 外包一次思考，不動整個 session 的 model

把單次判斷派給指定模型，拿回意見後由使用者決定。顧問只出意見不動手，但唯讀保證依路徑不同（看工具清單，不看角色名）：

- 選項 3（`-s read-only`）：**機制層強制**唯讀。
- 目錄席位（第三方 Fable、Gemini）：啟動唯讀鎖加定義檔自律；收席檢查不涵蓋 Bash／MCP 副作用。
- 選項 2（ChatGPT Pro）：DevSpace 可用時走 snapshot，未連接走材料模式（只讀 prompt）；皆無一般修改工具。
- 選項 1（CC Agent `advisor-seat`）：帶全套工具，唯讀靠定義檔自律（為保留 `jq`/`git log`/`ccsi` 查證力，且 `bypassPermissions` 會壓過 `plan` mode）；Codex Desktop 獨立 Claude CLI 則停用 Write／Edit／NotebookEdit／Bash／Agent、Chrome 與 MCP（不可跑 shell 查證）。

## Step 0：入口與當前 context

主要用法是**無參數**（手動觸發，不新增自動 advisor 觸發、分類程式或 provider adapter）：先從當前 context 整理一句話理解、任務目的、材料與限制，不把空參數當沒問題，也不叫使用者重講已知內容。

- **無參數**：同輪呈現理解、材料策略、完整顧問選項與推薦，等使用者用自然語言糾正或選擇。
- **context 有關鍵缺口**：僅在理解不同會改動目標／範圍時追問；若只缺某路徑材料，仍列完整選項並標「需要補材料」，補齊前不派工、不叫重打 command。
- **帶問題或進階參數**：保留快捷入口，接 Step 1–3；同任務已明定模式／顧問時沿用（不跨任務延用授權、不靜默換模型）；推薦非授權。
- **派前核對實際模型**：先讀 `~/.claude/references/subagent-routing.md`「派工前核對實際模型」。若 `fable` 等別名被映射到 GPT，不標為原生 Fable 可用；原生 TUI 明指定模型與 effort；派出後核對實際模型，不符不算完成。

**完成條件**：已整理理解、目的、材料與限制；有關鍵缺口則追問停步，否則接 Step 1–3 同輪呈現選單等選擇。
## Step 1：整理任務目的與材料策略

任務目的由 session 依 context 寫成一句自由文字（如「獨立出方案」或「挑戰目前草案」），不逼使用者選固定分類。

- **獨立出方案**：只給原始需求、已核對事實與硬限制，不附本地答案、結論、排除項或理由。
- **挑戰目前草案**：分開標明原始問題、待審草案、我的結論、排除選項與「我希望聽到的答案（留給顧問反駁）」。
- 僅當問題離不開累積脈絡才用對話文字模式；無參數時由 session 依目的與限制自選路徑（`--blind`／`--full` 或同任務已指定才覆寫）：

| 材料路徑 | 何時用 | 顧問看到什麼 |
|---|---|---|
| **提問模式**（挑戰目前草案） | 問題清楚，要壓力測試我的結論 | 原始問題 + 待審草案 + 我的結論 + 排除選項 + 我希望聽到的答案（留給反駁），各自標明 |
| **盲審模式**（獨立出方案；`--blind`） | 要顧問獨立重走、不被我的結論錨定 | 原始任務 + 可驗證證據與約束，**不含我的結論、排除項或理由** |
| **對話文字模式**（`--full`） | 卡在累積脈絡，拎出會失真 | 機械抽取的本 session 對話**文字**（不含 `tool_use`/`tool_result`，非「完整脈絡」） |

要執行證據時，選項 1、3 與第三方 Fable、Gemini 席可直接讀 `~/.claude/projects/<專案目錄>/<CLAUDE_CODE_SESSION_ID>.jsonl`，不要由我代抽。

對話文字抽取一律用腳本（禁自己重寫，免漏純字串 user 發言或夾帶 `isMeta`；超過 `--max-bytes` 預設 190000 會保留尾段並在檔首標截斷數）：

```bash
python3 ~/.claude/scripts/advisor-extract-context.py --out /tmp/advisor-ctx.txt
```

**完成條件**：材料路徑已定；對話文字模式已跑腳本並取得實際位元組數。完成後先接「ChatGPT 工作區與材料能力預檢」，再進 Step 2。

## Step 2：讀 Fable 額度，決定推薦選項

部分高階模型共享週額配額上限（不能用 `seven_day` 反推），先解析 active 帳號讀 quota cache（禁跨帳號 glob）：

```bash
. ~/.claude/scripts/lib/resolve-account.sh
jq -r '[.data.limits[]? | select(.kind == "weekly_scoped") | .percent] | max // empty'   "$(cc_resolve_quota_file)"
```

**如果原生高階模型週額接近上限，就不推原生席**：選單把第三方 Fable 標「推薦」並說明原因，仍等待使用者選擇、不自動改走；第三方不可用時，需讀本機推選項 3，否則推選項 2。讀不到標「Fable 額度未知」（不當 0）。

**完成條件**：取得具體百分比或「未知」並定出推薦標記（推薦不算選定）。

## Step 3：呈現選單並取得選擇

無參數時同輪呈現 Step 0 摘要、Fable％與下表完整顧問選項（標狀態：`推薦`/`可選`/`需要補材料`/`當下不可用`、適用理由、條件與實際模型識別，未知明寫）。等使用者回「照推薦」、自然語言選擇或取消（有明示代號／參數且條件足則直接派）。未答、取消、材料不足或未選定均停步不派；不跨任務延用授權，失敗不靜默換模型或重跑成功席。

先跑 `python3 ~/.claude/skills/agent-dispatch/scripts/open-seat.py --list`：目錄席位列由目錄產生（`id` 對能力、`display_name` 填名、逐字顯示 `quota_source`、`model_sources` 辨模型、`status` 判啟用，不可用仍列並寫原因）。

非目錄路徑照舊列出（依 agent-dispatch「尚未遷移的呼叫端既有路徑照舊」：原生 Fable Agent、網頁 GPT Pro、Codex Desktop Fable CLI）。依「能否自查本機」選路：

| #／席位 id | 顧問 | 能自己查本機嗎 | 因此適合審 | 燒什麼 |
|---|---|---|---|---|
| **1** | **Fable 5.2 · xhigh（別名 `fable`）**（額度足預設） | ✅ 全套工具（唯讀靠定義檔自律） | 實作層（指令、參數、程式碼對帳） | 原生吃高階模型週額 |
| 3／`advisor-codex` | 該席 `display_name` | 讀檔＋跑唯讀指令（機制層強制） | 實作層＋方法層（可核對證據） | 該席 `quota_source` 原文 |
| `third-party-fable` | 該席 `display_name` | 讀檔查本機（啟動唯讀鎖強制） | 原生 Fable 第三方額度路徑 | 該席 `quota_source` 原文 |
| `ccp-gemini` | 該席 `display_name` | 能查本機（啟動唯讀鎖強制） | 另一個模型家族；對 Fable／Codex 的互補性尚未驗證 | 該席 `quota_source` 原文 |
| `ultra-gemini-pro` | 該席 `display_name` | 只能讀檔與搜尋（pi 唯讀工具由啟動參數強制），不能跑指令 | Google AI Ultra 試點的 Gemini；短問題正常，長任務已兩次跑 20 分鐘以上未收尾 | 該席 `quota_source` 原文 |

無 Herdr 身分（`HC_TERMINAL_ID` 或成對 `HERDR_PANE_ID`＋`HERDR_WORKSPACE_ID`）時，目錄席位標「當下不可用（無 Herdr 身分）」，不退 headless 或他模；外部額度席皆須明選。

**調用方式**

- 選項 1（CC）：`Agent(subagent_type:"advisor-seat", model:"fable", description:"<fable-ok> …")`；若 `fable` 被映射他模則明報並改推第三方等明選；若高階模型週額接近上限依 Step 2 標推薦不自動換席；主動指第三方接下方路徑。

### 目錄席位的唯讀單席入口

1. 使用者明選第三方 Fable、Gemini 或 Codex 後，讀 `~/.claude/skills/agent-dispatch/SKILL.md`「單席交接（新路）」與 `~/.claude/skills/agent-dispatch/references/session-routing.md`，不另問派工同意。無 Herdr 身分或開不起來即標該席失敗並寫原因，不換路。
2. Step 4 四段寫入 600 權限 brief（首行只寫「做完了」或「卡住了：缺什麼」），跑 `python3 ~/.claude/skills/agent-dispatch/scripts/open-seat.py <seat-id> <brief-file> <cwd> --log-dir <收據目錄>`（啟動唯讀鎖），記 `terminal`、`session_id`、`turn` 並驗 `first_message.sent` 與 `started` 為 true。
3. 背景掛 `hc wait <terminal> --timeout 1800 --json`（最多等 30 分鐘；xhigh 逐條核對常超過 5 分鐘），喚醒後跑 `python3 ~/.claude/skills/agent-dispatch/scripts/worker-turns.py --harness <harness> --session <session_id> --turn <turn>`（CC 外殼加 `--cwd <cwd>`）收件，無追問即 `hc kill <terminal>`＋`hc rm <terminal>`。僅確認本席本輪且首行「做完了」交 Step 5；空白、缺首行、卡住或開席失敗一律標失敗、不當成該席意見、不重送、不換模型。30 分鐘到時 `hc wait` 回 `reason=timeout` 且 `status=working`（各席皆同）不直接關席，停下問使用者「續等或放棄」，等回覆再處理（本條優先於新路第 3 步的逾時回報）；其餘逾時照上句標失敗。落檔由 main 寫。

### 第三方 Fable 路徑

引用目錄席位 id `third-party-fable`（啟動唯讀鎖強制），不在此維護配方；選定後接「目錄席位的唯讀單席入口」。

### Gemini 顧問席

引用目錄席位 id `ccp-gemini`，選定後接「目錄席位的唯讀單席入口」：另一個模型家族（Pro 主控、可派唯讀 Flash 子席，能查本機、啟動唯讀鎖強制、吃使用者自己的 Gemini 訂閱（經 Magpie agy 群組），選單逐字讀 `quota_source`）；對 Fable／Codex 的互補性尚未驗證。

### Codex Desktop Fable 路徑

選項 1 且環境是 Codex Desktop 時，不用 `spawn_agent`（無 Fable）；在 Step 2 確認額度充足或使用者明知仍指定後，用獨立本機 Claude CLI 跑實際 Anthropic Fable：

1. 建 600 權限暫存檔，先以 `awk 'f>=2{print} /^---$/{f++}' "$HOME/.claude/skills/review-method/SKILL.md" > <prompt-file>` 寫入方法組正文（去 frontmatter 避免 `---` 被當旗標，且 `--agent` 不預載 `skills:`），再接 Step 4 四段（確含 `載入標記：review-method/v1 loaded`）。
2. 讀入變數執行一次，不重送：

```bash
FABLE_PROMPT=$(cat <prompt-file>)
FABLE_RECEIPT=$(claude -p   --agent advisor-seat   --model fable   --effort xhigh   --permission-mode dontAsk   --permission-prompts none   --disallowedTools Write,Edit,NotebookEdit,Bash,Agent   --strict-mcp-config   --no-chrome   --output-format json   "$FABLE_PROMPT")
```

（停用 Bash／Chrome／MCP；需跑 Git／shell 改選選項 3，不先跑再補席。）

3. 僅下列檢查全過才標 Fable 回答，並回報 `canonicalModel`、`session_id` 與 `.result`；否則標失敗、不靜默換成 Astra 或他模、不重送：

```bash
printf '%s' "$FABLE_RECEIPT" | jq -e '
  .is_error == false and
  .terminal_reason == "completed" and
  ([.modelUsage[]? |
    select(.provider == "firstParty" and (.canonicalModel | startswith("claude-fable-")))] |
   length >= 1) and
  (.result | type == "string" and length > 0)
' >/dev/null
```
🔌 接線點：ChatGPT 網頁版席位 — 見 WIRING.md
- 選項 3：以席位 id `advisor-codex` 引用目錄，選定後接「目錄席位的唯讀單席入口」，以 `codex-read-only` 開席（不另組指令或走 `codex:rescue`）。模型 key 從 `config/gpt-models.env` 解析（讀不到拒絕開席）；無 Herdr 身分標「當下不可用（無 Herdr 身分）」，使用者當輪明指 headless 則依常駐規則照做並提醒映射。沙盒由 `-s read-only -a never` 機制層強制（對應 rollout 的 `model`、`effort`、`sandbox_policy`；不保證 MCP／網路無副作用），收件跑 `worker-turns.py --harness codex --session <session_id> --turn <turn>`，失敗／空白／缺「做完了」判失敗。

選 2 還是 3：**需核對證據走 3，只需想清楚走 2**。能自查之席位給 session jsonl 路徑；選項 2 材料模式由 main 內嵌原始證據。**同模型排除**：main 本身是 Fable 時不推選項 1，改推 2 或 3 或明示為同模型複查。選項 1 的 `<fable-ok>` 必放 `description`（T2-routing-gate 只認 description）。

**完成條件**：使用者已選定顧問（或有明示參數），材料足且非未答／取消。選項 1（CC）確認 description 含 `<fable-ok>` 且 main 非 Fable；選項 1（Codex Desktop）核對 first-party `claude-fable-*`、非空結果與 session id；第三方 Fable／Gemini／選項 3 均經 `open-seat.py` 啟動唯讀鎖、`worker-turns.py` 驗首行「做完了」並關席，回報標成第三方 Fable／Gemini（不冒充原生）；選項 2 Direct Web Pro 核齊上述全部 terminal receipt 欄位、工作區與模式（CC 確認 `--source-thread-id` 為當前 CC session id，snapshot 帶 `--sessions-root ~/.claude/projects` 且 `preflight` 為 `status=ok`），保存 `conversationId` 僅供明示 follow-up。
## Step 4：打包問題

固定四段，缺一即補（無參數沿用 Step 0 自由文字目的；ChatGPT 材料模式先完成「ChatGPT 工作區與材料能力預檢」第 3–5 點）：

1. **要判斷什麼**：一句話講清問題與目的；獨立出方案要它自提方案，挑戰草案／提問／對話文字要它找草案盲點、更小替代與我易漏角度（非重跑我的推理）。
2. **脈絡**：
   - **獨立出方案／盲審模式**：僅給原始需求、可驗證證據與硬限制，**逐字檢查零洩漏我的答案、結論、排除項與理由**（刪「我認為」「我們決定」「已排除」「比較好的做法是」等暗示）。
   - **挑戰目前草案（提問模式）**：分開標明「原始問題」、「待審草案」、「我的結論」、「我排除的選項」與「我希望聽到的答案（專門留給顧問反駁）」，不能把草案、結論、排除項和私心偏好的答案混在一起（純提問標其餘四欄）。
   - **對話文字模式**：腳本抽出的對話正文。
3. **它的角色**：逐字寫「只給判斷、不要出手改任何東西、不確定就說不確定，不要為了給答案而編；找不到問題就直說沒有，不要為了交差而製造問題」。
4. **要什麼形狀的回答**：
   - 一般提問：例如「最可能的問題，各附依據段落」。
   - 盲審／獨立出方案：「你的方案 + 排除其他做法理由 + 若存在會改變採用決定的脆弱前提，寫出該前提、目前證據與最便宜的查核方式（沒有就寫沒有，證據不足則寫未知）」。
   - **審程式碼或送出前審查**：每題另填「觸發條件」與「真實使用會不會碰到（會／偏少見／邊角＋理由）」，邊角不標擋送出；同時主動標出超出任務意圖的多餘防禦、輔助函式或測試並指明多餘處；不寫「最多 N 個」。
   - **複審**：附上輪 Step 6 裁決表（保留編號與狀態：區分「已修待驗」、「接受未修」、「待驗證」與「拒絕／已接受風險」）與版本增量（已提交用 `git diff <prev_sha>..<current_sha>`，未提交另列，非程式給前後差異）。同串 `follow-up` 預設不重複內嵌未變動的檔案全文（材料模式仍守自足契約，不因 `conversationId` 相同而自動切換；需追查呼叫端／共用狀態沿用 snapshot 模式）。只請逐條判未結案項修好與否及是否帶回歸（允追查必要呼叫端與共用狀態，不寫「刻意找修法漏洞」）；僅現版程式／測試可證「已解決」；新問題沿用兩欄並明寫與本輪因果；已拒絕／已接受風險不改標已修，無新證據不重爭。

**完成條件**：四段齊備；挑戰草案五欄分明；獨立出方案／盲審從頭複讀確認零本地結論洩漏。
## Step 5：呈現回答

顧問完整原文一律先寫本機可點副檔（scratchpad 或 `.scratch/`），**不整篇貼進聊天室**（使用者點名才貼）。聊天室控在 **800 字內**用白話交代三件事：

1. **副檔連結與來源條件**：逐席附 `[檔名](file:///絕對路徑)`；ChatGPT 材料模式附工作區與「僅依提供材料判斷，未自行查本機」；選項 2 receipt 帶 `snapshotProof` 時，`mismatch` 寫「Pro 只讀到快照第 `snapshotLinesReached` 行（共 `snapshotLineCount` 行），之後的對話它沒看到」，`missing` 寫「Pro 沒回報讀到第幾行」，`verified` 免寫（僅告示，不影響收件判定）。
2. **核心立場與分歧**：白話說明各席主張與我方具體分歧，不護航、不濾掉質疑整體方向的批評，衝突交使用者判。
3. **進 Step 6 裁決**：完整裁決表寫入同副檔；總條目 ≤5 且不超字數直貼聊天室，>5 僅列有分歧／拒絕／待驗證／質疑方向者，其餘以「其餘 N 條全數接受，完整裁決表見副檔」收攏。

**完成條件**：原文落檔附連結、明報一致或分歧、`snapshotProof` 異常已加註，**接著進 Step 6 不停步**。

## Step 6：逐條裁決

表格列數等於顧問條目數。若某條成立但不打算採納，填表前先讀 `~/.claude/references/final-gate-materiality.md` 判能否裁「成立但不採納」：

| 顧問的意見 | 裁決 | 依據 |
|---|---|---|
| （一句濃縮不改原意） | 接受／拒絕／待驗證／成立但不採納 | 接受 → 具體做法；拒絕 → **反證**；待驗證 → 驗法與時機；成立但不採納 → 條目編號＋一句理由 |

- **拒絕必附反證**（只說不適用／不同意不算）。
- **不准挑軟的打**：質疑整體方向不得略過，也不能用「成立但不採納」。
- **待驗證非拖延**：寫不出驗法與時機就改裁接受或拒絕。
- **成立但不採納**：寫不出條目編號與理由就回另外三類。
- **多方案盲審落選亮點嫁接（條件式）**：選定主幹方案後，回頭檢查落選方案有無 1–2 個可低成本融入且不破主幹一致性的亮點（0 個合法，不另開輪）。

**完成條件**：表格列數等於顧問條目數，每條均有合規依據、零靜默略過，接「顧問回來之後」。
## 資料流向

依所選路徑揭露：原生 Fable → Anthropic（含 Codex Desktop Fable CLI）；第三方 Fable → 使用者自備第三方端點（見 WIRING.md）；Gemini → Magpie Gemini 群組；Ultra 試點 Gemini（`ultra-gemini-pro`）→ Google（Gemini API 免費服務條款，資料可能用於改進模型）；ChatGPT → OpenAI；Codex → OpenAI（目錄席模型與額度來源以當次目錄為準；不另加派工同意，外部席仍守 Step 3 明選）。

## 顧問回來之後

意見無強制力但必全數回應；真正改碼走原本實作路徑。後續修改與複審遵守三條邊界：

1. **同等契約下優先減法**：滿足驗收與 severity／scope 政策下，優先刪減、縮窄或重用現有機制；非新增狀態／同步／重試不可時，說明它維護的契約與較小方案不足處。
2. **邊角防禦引回歸先比撤回**：新回歸出自上輪邊角防禦時，先比較撤回該防禦與最小更正；撤回仍符合原核心契約時優先撤回。新問題按觸發、後果與恢復裁決，明確接受殘餘風險才記已知限制；停輪不等於接受新回歸。
3. **有證據的停輪建議與授權分離**：依剩餘實質問題、修改語義（非行為改動不動指令／契約／測試斷言）與本地驗證判停輪（LOW 與單點轉綠不單獨結案）。無新證據僵持兩次，或複審達兩輪（含初審三輪建議預算）時停止重述、並列分歧交使用者取捨。停輪條件與三輪預算只決定主 session 是否建議再審，不授予自動 `follow-up` 權限；使用者明確要求再送時照原路徑執行，停輪或耗盡預算不代表問題已修或版本獲批。

## 踩過的坑

- **`<fable-ok>` 必放 `description`**（放 prompt 內文會被 T2-routing-gate 擋下；Codex Desktop Fable CLI 不用）：
  ```
  Agent(subagent_type:"advisor-seat", model:"fable",
        description:"<fable-ok> <一句話說明這次要顧問判斷什麼>")
  ```
