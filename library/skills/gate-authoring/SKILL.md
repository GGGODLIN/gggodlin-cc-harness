---
name: gate-authoring
description: Use when 使用者要「寫 / 改 / 加一個 hook」「設計 gate / detector / tripwire」「動 settings.json hooks 段」——涵蓋全域 ~/.claude/hooks/、任一 repo 專案級 .claude/hooks/、任何 settings.json / settings.local.json 的 hooks 註冊，以及自動化 loop 控制面設計。Do not use for：一般 settings 權限 / env var 調整（update-config）、trial 到期 review（trial-review）、既有 hook 行為 debug（debugging）。
---

<!-- 本檔在契約測試底下：bash ~/.claude/skills/gate-authoring/scripts/tests/readable-time-fixtures.test.sh -->

# Gate Authoring

設計 gate 的核心在盤清「agent 會怎麼繞」與「會不會誤殺」。觀察期 KPI 見 memory `_index_hook_experiment_discipline`，mutation tool 防護見 `feedback_mutation_tool_safety_design`。

## Checklist（設計 / 修改 gate 時逐項過）

### 0. 先過真實傷害檢核，再寫 threat model 與規則

新建 hook 或加嚴既有 gate 前，先讀 `~/.claude/references/mechanism-iteration-materiality.md`（H1–H4 紅線與 N1–N4 放行條件）：
- **AI 主動提案**：僅命中 N1–N4 且未命中 H1–H4 時，不得標示為推薦新增 hook 或加嚴 gate，仍照列條目與理由（不另加停點）。
- **使用者當面點名**：實查僅命中 N1–N4（零 H1–H4）時，先簡短提醒兩句引條目與理由，請求**單次確認**後動工；命中任一 H1–H4 則直接推進，不增加額外確認停點。
- **門檻預設監控不擅加硬鎖**：設計資源、額度或花費控管時，不擅自加硬上限或停機防呆鎖，預設先採監控告警並把硬限制交由使用者拍板。

動工前第一段寫 threat model（框住規則細度，事後補寫無效）：
- **防漂移**（誠實但健忘的 agent）→ 攔常見入口即可，不必窮盡語法。
- **防主動規避** → 只認 agent 結構上做不到的事（人在場憑證、事前外部 permit）；字串比對不算。
- **字串比對型 gate**（掃 Bash／prompt／檔名）：於說明與腳本檔頭明寫「不承諾完整語意，只認常見入口，認不出來就 fail closed」；並註明會攔到「談論該指令的文字」（heredoc／測資／文件），deny 訊息須指替代路徑（Write／Edit 落檔再執行），勿把 gate 當 parser 養。
- **permit 型 gate**：明寫兩句不承諾——核可是同意執行，不證指令真在驗標題說的事；核可不遞移到被呼叫的 script／fixture／依賴。不追加內容 hash 或沒有既有消費端的替代驗證；調整綁定前讀 `~/.claude/openspec/specs/harness-trust-binding/spec.md`，沿用身分欄位與既有原文比對。

### 1. Surface 四分表

動工前把系統每個面標成四類寫入設計說明：
- **Locked**（讀得到碰不得：rubric、gate 自身）
- **Editable**（可改：草稿、待審提案）
- **Append-only**（只追加：ledger、audit log、`trials/active.md`）
- **Human-controlled**（僅人可動：merge、放行、規則核准）

**每個 Locked 面必答三條自身路徑並留稽核痕跡**（避免鎖到連自己都裝不上／改不動）：`bootstrap`（首次安裝路徑）、`update`（生效後改 gate／helper／測試路徑）、`recovery`（誤攔停用開關或外部繞道）。保護強度若會擋到自己更新，放行路徑須同批設計。

### 2. 禁 self-scored gate 修改

同一 agent 不得既改評分規則又用改後規則替自己打分；規則變更與打分必須分屬不同 agent 或隔一道 human 拍板。

### 3. Gate 改動配四件 fixture 回歸與實機核驗

1. **四件基本 fixture**（常駐 `*.test.sh`，須實跑通過）：**known-good**（防誤殺）、**known-bad**（防漏攔）、**邊界案例**（鎖線位置）、**自身生命週期**（把 gate／helper／測試本身送過 bootstrap／update／recovery）。
2. **加嚴跑歷史回放**：新增或擴大 `~/.claude/hooks/` 下僅看 `tool_input` 的 PreToolUse deny／ask 條件時，commit 前跑 `python3 ~/.claude/scripts/hook-replay.py --hook <檔名> --old HEAD --new WORKTREE`（已 commit 用 `--old <c>^ --new <c>`，未註冊新 hook 加 `--tools <工具名>`）。sandbox-exec 下重播近 14 天真實 tool call；讀結果 JSON（0600 勿外貼）的 `changed_items` 逐條或抽樣核對誤擋（誤擋先補 known-good 再修）；判讀 `fidelity_errors` 與同範圍警告。依賴 git／票／permit／session／transcript／網路的 hook 不適用（exit 3 照實寫不適用，僅確認只看 `tool_input` 才加 `--no-preflight`）。
3. **寫檔 gate 必加兩件**：**旁路未受影響**（逐字斷言不該碰的檔沒變）；**log／state 病態**（換 symlink／hard link／FIFO 斷言拒寫、沒寫到別處、不卡死）。
4. **按性質挑用**：**正反配對**（同測資同時驗該重置的重置、不該重置的沒重置）；**回合邊界** gate 寫 matcher 前先枚舉真實 transcript 的 `origin／turnOrigin／promptSource`，成對證明 human／sdk 該 reset 而 `task-notification／peer／tool result／meta` 不該 reset（未知 origin 依型別 fail closed）；**read-only 反證**（有輸出且目標未動）；**控制字元／bidi 注入**（含終端控制碼與雙向覆寫字元）；**反向斷言**（修 bug 後加斷言鎖舊寫法不重現）。
5. **fixture 之外再做一次真實環境 known-bad 實測**：安全型 gate 上線前，在真實機器與真實 repo 跑一個應 DENY 情境並親眼看到 DENY（防 `CLAUDE_CONFIG_DIR`／symlink／worktree 差異讓 fixture 全綠卻實機失效）。
6. **時間測資紀律**：fixture 內含 epoch／Unix timestamp 時不裸寫手算常數，優先由含完整時間與時區的 ISO-8601 字串轉換；若須留數字常數，常數旁保留等價 ISO-8601 並驗一致。macOS shell 不要只用 `date -j -f "%Y-%m-%d"`（會繼承執行當下的時分秒導致測資漂移）。

### 4. 新 gate 先列繞行場景表

上線前列 3–5 條繞行場景與預期攔截點，檢查經典形狀：改自己核准規則、滿足格式內容空洞、走未覆蓋旁路、LLM 自報數字未由 validator 重算、**授權由受檢對象自證**（prompt 反解析／commit message 字樣／固定 marker 當憑證）、**helper 掛掉靜默放行**（import 失敗／缺檔／逾時／非 0／非法 JSON）。

- **permit 綁定**：必須事前建立、外部保管、依契約綁定當次 session、permit 身分、期限與單次消耗狀態（輸入 marker 僅是參照）；需要確認內容相等時沿用已有的原文比對，不增加內容 hash 或替代欄位。跨 session 授權外洩不一定在單 session 測試裡現形——簽發記 session_id、gate 比對 payload `session_id` 不符即拒，並配跨 session 盜用 fixture。放行指令的 permit 另綁執行環境（resolved cwd、shell、PATH、platform）。
- **fail 方向由型別決定**：**安全型**（授權／locked surface／破壞性指令）判不出來一律 **deny**，每個錯誤分支都要有 fixture；**提示型**（nudge／reminder／統計）判不出來可放行。切忌把提示型的 `exit 0` 抄進安全型。

### 5. Stop gate 的放行條件綁狀態、不綁次數

會 `block` 的 Stop gate 須有側放行防卡死，但不得只綁「擋了 N 次」，應綁**受檢狀態指紋**（如未收齊收據的 skill 集合；不含行號／時間戳／路徑 hash），指紋連 N 次未變才放行，另留 total 上限保險與內部錯誤放行。安全型 Stop gate 一旦加 total 上限等於降成偏安全提示型——要降須明寫於檔頭，或改以指紋計數升級 block 訊息、明寫正路與人控出口。

### 6. 驗收 oracle 與綠燈保鮮期

靠跑指令判 PASS 須同時滿足 **exit 0 且輸出含專用全過 token**（不用 `ok`/`done`/`passed`；排除 `echo ok`/`true`/`exit 0`）。「已通過」記錄沿用路徑、指令與完成時間，不記內容 hash 或替代欄位；僅輸入／目標版本／結果／依賴改變時重驗，直接核對仍正確者不因記錄缺失或過期重做。

### 7. Hook 輸出擺位

穩定文字放前、動態值（日期／計數／session id）放尾端以保 prompt cache。

### 8. 型別、guard 判準與歸因（指針，規則正本在 wiki `cc-hook-mechanism-deep-dive-2026`）

- 掛 Stop 或需乾淨 `additionalContext` → 選 `type:prompt` 前讀 wiki §4（`type:prompt` 100% fire 且灌入 user message；production 用 `type:command`＋shell early-exit）。
- hook 要叫模型 → 選型前讀 wiki §9，cooldown 讀 §8（§7 是已退役的舊架構）（`claude -p` 撞高 cache_creation；改 `type:command`＋本機／第三方免費 API＋cascade cooldown）。
- security／policy／guard 類 → 寫規則前過 wiki §15 三判準（fail-closed、self-protection、AI 不可自授權）並配 labeled corpus 迴歸。
- trial review 寫「deny rate 降到 0」→ 下歸因前讀 wiki §16（hook 是 guard 不是 trainer，勿稱「已內化」，應量擋下後當 turn 是否補對）。

## 收尾接線

- 新 gate 屬 trial → 登 `~/Desktop/projects/.claude/trials/active.md`（+7 天 review；`## <name> (YYYY-MM-DD)` 下只留 `started`／`status`／`detail`，長段寫 `trials/active/<slug>-<started>.md`，缺 detail 停並回報）；KPI 讀 `_index_hook_experiment_discipline`。
- 摩擦盤點 → 有摩擦才 append 所屬 `friction-log.md` 或 `~/.claude/friction/workflow-general.md`（格式見 `PROTOCOL.md`）。
- 帳本盤點 → 新增會被 append 且供未來 agent 讀的檔／目錄才登記 registry 或標 pure-log。
- 改到 harness 或 ≥3 檔 → 交回報前讀 `~/.claude/references/advisor-checkpoint.md`「4. 改檔入口」，僅命中未覆蓋新風險並發問時暫停。
- Codex 屬副線 → 新掛或改 matcher 預設不同步 `~/.codex/hooks/cc-hooks.json` 或補 Codex 測試，使用者明說才寫。

## 踩過的坑（技術硬規）

- **hook 叫模型先抄既有 relay 接法**：先 `grep -l '8317\|urllib' ~/.claude/hooks/`（如直呼 `127.0.0.1:8317`），有 audit log 先讀實測延遲再派測試。
- **symlink 目錄與 JSONL**：`O_NOFOLLOW` 逐段開目錄會誤判 `/tmp`、`/var` 為 unsafe；`jq` 讀多行 JSONL 取 `.[0]` 必加 `-s`。
- **強制測 firing 分支**：hook 每個 early-exit／debounce／`pgrep` 短路之後若有程式碼，smoke test 必用環境變數／參數強制壓過門檻走到底，只測陰性路徑不算測過。
- **macOS `sed` 位元組淨化**：處理 byte-level pattern 必加 `LC_ALL=C`，且每道淨化濾網必配「濾後非空／長度 ≥ 濾前 90%」斷言，fixture 須帶真檔勿只靠 fallback。
- **bash 3.2 變數插值**：`$VAR` 後緊貼全形或任何非 ASCII 字元一律寫 `${VAR}`，否則 `set -u` 在 firing 分支炸 unbound variable。
- **LLM 判官定性與換模**：payload 必設 `temperature:0`；判官換模型須重驗 fixture 基準，不得為求變綠弱化 fixture。
