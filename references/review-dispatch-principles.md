# 審查派工原則

主 session 派審查 reviewer 時讀的共用原則，不是 agent、不是 skill，也不自己派工。`/pr-review`、implement 收尾、review-implement、`/review-spec` 與主 session 自行派工都引用這一份；派工路由參考（`~/.claude/references/subagent-routing.md`）連到這裡。判準各有一份正本：必報清單在 `review-standards/must-report.md`，語言對照、security 觸發與分段門檻在 `commands/pr-review.md`，這份只管派工時怎麼組合它們。

## 審查範圍：派給內容 reviewer 一定帶三欄

內容 reviewer（code-reviewer、typescript-reviewer、python-reviewer、security-reviewer）的派工內容一定帶：

1. 審查根目錄
2. 審查對象
3. 比較範圍或目標版本

比較範圍取自派工，不取自 reviewer 的預設；PR 的 base 不是 trunk 時尤其如此。缺任何一欄，reviewer 回「範圍不明」，不自行猜預設分支，主 session 補齊後重派。

如果比較範圍是 Git 區間（`A..B`），而受派席位沒有 shell（例如 Herdr pi 審查席只有 read／grep／find／ls），就在派工前由主 session 把 `git diff A..B` 存成檔案，交代裡同時寫比較範圍與該檔絕對路徑；這類席位跑不了 git，只給區間會在第一輪卡住、要補件重問。只指定目標版本，或審文件、打包內容時，照上面兩段，不另產 diff 檔。

審文件或打包內容的三個內容 reviewer，三欄對應到各自既有的輸入，不另外要求字面三欄：architecture-critic 是派工指定的文件或 `/review-spec` 的 packet；acme-comment-sweeper 是 repo 加檔案清單或 `base..head`；upstream-pr-reviewer 是打包檔的 `BUNDLE_PATH`／`BUNDLE_TOTAL_LINES`，上游基準在打包時已寫進去。這三個角色的輸入契約照各自定義檔，不改。

## 底線：每次程式碼審查都要完成

底線只套在審程式碼正確性與品質的審查。如果這次是這類審查，就在派工前確認下面兩件事都排進去：

- 套用 `review-standards/must-report.md` 的必報清單。
- 至少一個對應改動語言的 reviewer 完整審完分到的每個檔。語言對照直接用 `commands/pr-review.md` 的「Primary Language Reviewer (recommendation only)」表：TS／JS 為主用 typescript-reviewer，Python 為主用 python-reviewer，沒有主要語言或不在表內時用該表的後備 code-reviewer。

「完成」看實際審完，不看派出。下列任一種都回報「底線未完成」，不能寫成已滿足：

- 語言 reviewer 只派出，沒有對每個分到的檔交代結果。
- 提早停審，例如遇 CI 紅燈就停。
- 方法組沒載入（reviewer 回「未完成：方法組未載入」）。
- 語言 reviewer 沒回來。

每次審查只滿足一次底線。語言 reviewer 審完後，security-reviewer、code-reviewer 等是依各自的觸發條件加派，不是再滿足一次底線；多個入口或多個席位也不重複要求。

### 窄用途審查不觸發底線

註解清掃（acme-comment-sweeper）、上游揭露審查（upstream-pr-reviewer）、正式規格條文審查（spec-compliance-reviewer）、設計文件審查（`/review-spec`、architecture-critic 審提案）都不觸發底線，也不計入底線。只派 acme-comment-sweeper 的審查，包含 push 前補上的註解收據，不能拿來宣稱底線已滿足；報告寫「只做註解清掃，沒有程式碼正確性與品質審查」。

沒有程式碼改動的審查不觸發底線，例如只改文件、只改設定說明的收尾。

### implement 收尾

implement 第 4 步屬於程式碼審查：有程式碼改動時，至少派一個語言 reviewer，即使也跑了 `/code-review`。只跑 `/code-review` 不算滿足底線，因為它不保證有語言 reviewer 對每個檔交代結果；兩者可以並用。

## 派誰：先滿足底線，再加專用角色

先派底線需要的語言 reviewer，再依各專用 agent 原有的觸發條件加派。語言對照與 security-reviewer 的觸發條件不在這裡重述，直接看 `commands/pr-review.md`：

- 語言對照：「Primary Language Reviewer (recommendation only)」。
- security-reviewer 觸發：「Parallel Domain Reviewers (selected and eligible only)」下的 `security-reviewer` 條目。

## 兩層授權

- **Claude 側席位自動選，不等使用者回覆。** 語言 reviewer、符合觸發條件的 security-reviewer、review-implement 的 Opus 席、`/review-spec` 第 1、2 級都屬此類。選完要揭露選了哪些、為什麼。
- **外部額度席要使用者明選才派。** Codex、Gemini、web GPT、Fable 都算，Fable 即使是 Claude 家族也一樣，因為它另花額度。使用者沒選就列成「推薦但未選」，不派。
- **沒人在場時**，Claude 側席位照跑，外部額度席不派；不因為沒人回覆就一個都不派。
- **例外：`/pr-review` 一律先問。** 它的配方矩陣是派工前的停點，Claude 側席位也要使用者本輪明確選定才派；沒人在場又沒有保存的選擇時一個都不派。細節在 `/pr-review` Step 2.98。review-implement 與 `/review-spec` 照上面三條。

使用者在派工前明說取消或替換某個 Claude 席，照辦；派出後才到的回覆只影響還沒派出的席位。

### 跨模型審查與驗收（Herdr Core 走席位目錄、無身分沿用 `pi-subtask`）

非 `/pr-review`、非 `/review-spec` 第 3 級、非 `review-implement` 的日常派工與 implement 第 4 步收尾，六個載入 `review-method` 的審查與驗收角色（typescript-reviewer、python-reviewer、code-reviewer、security-reviewer、architecture-critic、task-verifier）依主對話環境分流：

- **有 Herdr Core 身分（`HC_TERMINAL_ID`）**：由 main 透過 `skills/agent-dispatch/scripts/open-seat.py <role-id>` 依席位目錄開 Herdr 唯讀席（走 `agent-dispatch`「單席交接（新路）」），預設模型讀 `config/gpt-models.env` 的 `GPT_SOL`（使用者當次明講別顆時加 `--model` 蓋過預設），不再開 `pi-subtask` job；不需 `/pi-on`。如果席開不起來或 Herdr 沒在跑，就停下回報原因，不改走 pi-subtask、不退回原生 subagent、不換模型。`security-reviewer` 原定義帶寫入工具：做獨立審查時一律走本唯讀席（啟動鎖禁止寫檔）；受託實際修改程式碼算實作 worker，須依 `agent-dispatch` Step 0 取得當次同意。
- **沒有 Herdr Core 身分（且主 session 為 Claude 模型）**：照舊單點走 `pi-subtask`（讀 `GPT_SOL`，不需 `/pi-on`）；若本機轉發未啟動、額度冷卻或主 session 本身已在跑 `GPT_SOL` 而退回同模型自審，接收審查結果時只修 P0／CRITICAL 與必報清單項目，其餘建議列為已知限制、不改程式碼。

`/pr-review`、`/review-spec` 第 3 級、`review-implement` 各自的選席規則不受本節改動。

## 能力不足

reviewer 選到超出自己工具或交付能力的主題時，回報缺哪種能力，並把該主題列為未完成。主 session 可以補派現有角色處理，但不是每次的義務，也不為此新建 agent。

## 分段

分段沿用 `commands/pr-review.md`「Step 2.95」下「Chunking decision」的既有門檻，不另立。分段後如果沒有任何 reviewer 讀過被改動契約的兩側，就把整合面標為未審。

## 合併與揭露

合併各 reviewer 結果沿用 `/pr-review` 既有的去重與來源標記。回報審查結果時主動列明各席實際執行的模型名稱與帳號／通道。當使用者已啟用外部額度席進行多模型審查或雙盲聚合時，優先選跨家族異質搭配（避免僅用同家族如 Sol＋Terra 互審）；此原則不覆寫寫死單一家族的固定配方（如 `review-brainstorm` 的 6 席 Opus、`/review-spec` 第 2／3 級的 Claude 席），也不繞過上方「外部額度席要使用者明選才派」。最後的「這次審查範圍」要寫出：底線是否已滿足、沒滿足的原因、列為未完成的主題、標為未審的整合面，以及推薦但未選的外部額度席。

## 上游開源 PR 送出前雙層把關與顧問優先順序

對非本人／非所屬組織的外部開源 repo 首次公開送出 PR 前，在執行 `upstream-pr-bundle.sh` 揭露審查之前，針對最終待送 commit 依改動大小分級把關並修妥阻擋項：

| 改動 | 把關 |
|---|---|
| 純錯字或 ≤10 行無邏輯之純文件微調 | 單席抽查＋揭露審查 |
| 只改測試，或幾行無狀態的小修正 | 語言審查席 → 裁決修妥 → `/advisor` 顧問最後把關 |
| 有邏輯改動（一般 bug 修正、功能） | 本地層：語言審查席＋盲測 Codex 對抗審查席並行 → 裁決修妥 → `/advisor` 顧問最後把關 |

- **Codex 對抗審查席**：在最終待送 commit 的隔離 worktree 跑 `node <openai-codex plugin>/scripts/codex-companion.mjs adversarial-review --wait --base <base SHA>`，不附任何提示或我方結論；跑完移除 worktree。
- **顧問最後把關**：用挑戰草案模式，材料含最終 diff、本地層收據與裁決表；個人 Pro 且 DevSpace 可用時走 snapshot 模式，否則材料模式。
- **宣稱「舊行為不變」時**（品牌分支、開關預設、相容層等），另用真實函式在改動前後兩版跑組合對照，舊路徑結果須逐格相同。
- **為何分層**：2026-12-06 botmux 三個被維護者補修的 PR，語言席與 Pro 皆 0/3 抓到順序／組合類漏洞，盲測 Codex 對抗席 2/3；顧問排最後可複核本地層的裁決，不重複從頭審。每個 PR 記下各席命中與維護者是否補修；約 10 個 PR 後回看，Codex 在 botmux 以外持續零命中就降回只在 botmux 用。

自動模式開啟時（或使用者已授權外部 PR 自動送審時），最後把關的 `/advisor` 顧問依可用性按下列優先順序**擇一跑通即停**（前序預檢不通或受限時自動降級下一順位，不原地停問，但必須在最終放行摘要如實寫明實際審核席位與前序跳過原因，絕不冒充）：

1. **ChatGPT Pro（Direct Web Pro）**：先跑網頁版席位的預檢（見 WIRING.md「ChatGPT 網頁版席位」）；`status=ok`時直接送審；預檢不通、429 冷卻或逾時轉第 2 順位。
2. **原生 Fable 5.2 · `xhigh`**：僅限當前為原生官方訂閱 session（`fable` 未被映射他模、主對話非 Fable）且 Fable 週額 `< 95%` 時派 `advisor-seat`（`<fable-ok>`）；第三方配方 session 或週額 `>= 95%` 轉第 3 順位（不自動開壓低清單之 `third-party-fable`）。
3. **`advisor-codex`（Codex 顧問 `GPT_ASTRA` · `xhigh`）**：以 `open-seat.py advisor-codex` 啟動唯讀沙盒席查本機 repo 與呼叫端；無 Herdr 身分或號池不可用轉第 4 順位。
4. **前三席都不可用時停下問**：不自動改派 `ccp-gemini`。停下回報顧問缺口與前序跳過原因，由使用者決定是否點名 `ccp-gemini`（僅主對話非 Gemini 模型時可選）或其他處置，不以主對話自審充數。
