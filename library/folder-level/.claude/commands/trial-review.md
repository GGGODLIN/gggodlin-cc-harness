---
description: Use when trial-review hook 提醒到期 trial 或摩擦待折檔案過門檻後，使用者說「來 review」「來處理這些」「review 觀察名單」，或主動點名某個 trial／friction-log 做中期 review。不適用：PR review（bitbucket-pr-review / pr-review）、spec review（review-spec）、code review、hook 本身的健檢盤點。
argument-hint: [--preflight | trial 名稱或摩擦檔路徑（可選，不給則從第一個可處理項開始）]
---

<!-- 本檔在契約測試底下：bash ~/Desktop/projects/.claude/hooks/trial-review-friction-consumption.test.sh && bash ~/Desktop/projects/.claude/hooks/friction-review-state.test.sh -->
<!-- 本檔在契約測試底下：bash ~/Desktop/projects/.claude/hooks/ledger-index-writer-contract.test.sh -->
<!-- 本檔在契約測試底下：bash ~/.claude/commands/tests/failure-mode-loop-contract.test.sh -->

> 帳本生命週期：規則見 `~/.claude/references/ledger-lifecycle.md`；門檻以 `~/.claude/scripts/ledger-lifecycle/registry.json` 為準。

# Trial Review

用同一個拍板入口處理三類積壓：到期試用觀察、單一 `friction-log.md`「待折」達門檻或有條目放超過 30 天的摩擦，以及失敗模式提案。Trial 結案的檔案操作規範仍以 active.md 檔頭「結案 SOP」為準；摩擦的狀態、時間鎖與歸因紀錄以 `~/.claude/friction/PROTOCOL.md` 為準。

## Step 0: 撈候選清單

若正在續辦一筆已拍板但中斷的 trial，先接 Step 2「中斷對帳」。總表已無該項也要查封存與索引，不能當作沒事可做。

並行盤點三類候選：

1. **Trial 候選**：先讀 `~/Desktop/projects/.claude/trials/active.md` 的 H2＋索引欄位（超過 50KB 時用 grep/sed 分段讀、不要硬 Read），撈 review date ≤ 今天的 H2 entry。到期判定優先直接跑 `TRIAL_REVIEW_QUERY_ONLY=1 bash ~/Desktop/projects/.claude/hooks/trial-review.sh`（stdin 餵 `{"session_id":"probe-<隨機>","cwd":"<家目錄>/Desktop/projects"}`，讀它回傳的 systemMessage；`TRIAL_REVIEW_QUERY_ONLY=1` 為唯讀預檢，不會建立 `/tmp/trial-review-session-*` 暫存檔、也不必執行 `rm` 刪除）；要自己重算就用 grep 抽日期做字串比較，或把 bash 語法整段包進 `bash -c '…'`——預設 `/bin/bash` 3.2 頂層寫 `BASH_REMATCH[1]` 會被陣列語法守衛擋下，而切 `CLAUDE_CODE_SHELL=zsh` 時 `[[ =~ ]]` 不填 `BASH_REMATCH`，直接把 hook 的寫法搬進頂層會失敗或讓日期擷取變空字串、被 `|| continue` 靜默吃掉並回報 0 個到期（2026-09-10 實例：6 筆全被吃掉、當輪整批漏處理）。新格式固定讀 `started`、`status`、`detail`；`detail` 指向 `trials/active/<slug>-<started>.md`，盤點時只讀身分與開場 metadata 檔頭，真正處理該項才讀長段；先核對前兩行 `detail-key` 與 `detail-title`：指針必須和 H2 的 slug／started／`[run-N]` 對上，名稱必須逐字相同。索引欄位齊全但 detail 檔不存在或身分不符時列 `detail-missing`／`detail-mismatch` 並停止該項，不得靜默略過。hook 提醒裡的 `detail-mismatch` 只是要你核對的提示，不是核對結果：前兩行通過上面的核對、差別只在 hook 的檔名正規化（例如把 `1.5s` 轉成 `1-5s`）時，照常列入可處理，並在證據副檔記一句差異。尚未遷移的舊格式仍依 H2 日期列入。時間鎖格式與期限只讀 active.md 檔頭「多 session review 時間鎖」。
2. **摩擦候選**：照 `trial-review.sh` 唯讀預檢（`TRIAL_REVIEW_QUERY_ONLY=1`）同一口徑，掃 `~/.claude/skills/*/friction-log.md`、`~/.claude/friction/*.md`（排除 `PROTOCOL.md`）與具名個人檔 `PRIVATE_FRICTION_FILES`（`~/.claude/pr-review/friction.md`），不掃公司側摩擦檔；只數第一個 `## 待折` 段中以 `- ` 開頭、且不含 `[pending_implementation ` 與 `target` 指向 `/Desktop/work/` 的個人側行，單一檔案達門檻（≥3 條），或其中有條目的捕捉日距今超過 30 天，才列入（1 條也算；列入後整檔待折一起處理）。數的是這些行的總數，不扣掉 `~/.claude/logs/friction-sweep/*.notified` 記為已提醒的項目。公司側的未審條目、`[pending_implementation ` 項目、休眠公司項與 `acme/docs/owner/harness-friction.md` 統一交由 `~/Desktop/work/acme/` 的 `acme-friction` skill 處理，本指令只在全場收尾由 `company-summary` 彙整總覽；預檢若同時輸出 `⚠️ 摩擦結構異常`（由 `friction-review-state.py lint` 檢出缺段或已折段後無歸因條目），一併列出待修。時間鎖格式與期限只讀 `PROTOCOL.md`。
3. **失敗模式提案候選**：讀 `~/.claude/references/failure-mode-taxonomy.md`，涵蓋兩類來源：(a)「案例登記」區沒有 `[reviewed ` 尾碼的登記行（「一筆登記行」的判定只有一條：以 `YYYY-MM-DD | ` 開頭，正則 `^[0-9]{4}-[0-9]{2}-[0-9]{2} \| `，與 `scripts/failure-mode-daily.py` 的 `ROW_RE` 同一條，格式說明行不算；`Acceptance-miss` 條目不套盲目預設分流，須經預跑逐筆證據核實或人工當場決定）；(b) 近 30 天跨 ≥5 張獨立工作單（同票／同 PR／同本地提交去重，同細項合併 `Failure-miss` 與帶 `probe=Fn.m` 的 `Acceptance-miss`）、且未被「累犯決策紀錄」區最新 `open` 列或決策／結案日後未滿 5 張新單之 `deferred`／`closed` 列抑制的 `Fn.m` 累犯升級候選（由 `python3 ~/.claude/scripts/failure-mode-daily.py` 同口徑篩出，每輪最多取前 3 名）。(a) 或 (b) 任一非空就列成一項候選處理；每日 channel 的 failure-mode 輸出只是提醒，不是候選的唯一來源，沒看到當日通知也照樣讀探針表。不設額外門檻、不取時間鎖（代價與去重規則見 Step 1）。

`$ARGUMENTS` 有指定 trial 名、摩擦檔路徑或機制名，或對話中已選好題目 → 只盤點指定項，通過身分與鎖檢查後先接下方「強模型通知」，未觸發才直接接 Step 1 認領，不重問選題；明確點名的摩擦檔不受門檻限制。沒有指定時，先列 trial、再列摩擦候選，先對第一個可處理項檢查「強模型通知」；未觸發就直接認領清單第一個可處理項並接 Step 1，不停下讓使用者選題。若 `$ARGUMENTS` 為 `--preflight`（清晨全量預跑模式），盤點完成後先接下方「Step 0b：全量預跑取證（`--preflight`）」，把本輪所有可處理項的研究與三行入口草稿預先寫入本輪證據副檔後，再對第一個可處理項檢查「強模型通知」、認領第一個可處理項並接 Step 1。一般題沿用當前 session 模型，不例行詢問選模型。

Trial 清單讀已核對身分的 detail 檔頭 `review-start`、`review-start-reason`、`review-start-gap`，格式與顯示規則見 active.md 檔頭「開場建議」；同時讀 `review-owner`，值為 `human` 的項目在清單名稱後標「本人親看」（格式見 active.md 檔頭「本人親看」）。清單直接顯示已存建議，不現場分類、不讀原始 session。缺資料與模型建議分開；不替摩擦候選分模型級別。一般起手不是能力保證；強模型建議接下方通知，不改查證、鎖與拍板要求，也不自動切模型。

**強模型通知（認領前或研究中）**：使用者不會主動看清單上的模型標籤，所以由 agent 在需要時直接通知；開場分流與研究中交接是兩條不同路徑。

1. 如果本項將觸發強模型通知，先讀 `~/.claude/references/strong-models.md`，核對目前主 session 的實際模型；命中最強模型就不發換模通知、直接續做，開場照常認領，研究中不為換模建立 checkpoint 或釋放鎖。未命中或無法確認實際模型時，才對輪到的本項判斷：合法檔頭為 `review-start=strong` 且有非空理由，或研究中已確認需要重訂判定條件、分析矛盾或深入討論具體取捨，就進下一步。一般起手、未標記或單純缺資料都不觸發；先查既有紀錄，不把資料不足當成強模型需求。
2. **開場就知道要強模型**：在認領與研究前直接通知，不開始或繼續研究、不寫 checkpoint、不取時間鎖。說：「這題建議換強模型，因為〈具體原因〉。我先停在這裡；換好後回『繼續』，或告訴我『用目前模型繼續』。」通知不是拍板主報告，不需先完成四件套；不替使用者換模型，也不靠模型名稱猜測使用者已同意。
3. **研究中才確認要強模型**：停止新增研究，不派新的研究 agent；已啟動的本項 agent／task 先完成、失敗或取消，再把現有成果寫成可續接 checkpoint。checkpoint 只整理已取得證據，不為了補齊它再擴搜。固定寫進本輪證據副檔同一個 H2：
   ```text
   ## trial-<slug>-<started>
   evidence_state=checkpoint
   checkpoint_owner=<session id>
   checkpointed_at=<UTC ISO-8601>
   source_identity:
   - <來源路徑或資料集> | <git SHA／sha256／bytes+mtime+latest-event>
   verified_facts:
   - <已驗 claim> | <第一手證據指針> | <不能外推的邊界>
   superseded_facts:
   - <已推翻值或 none>
   unresolved_decision: <強模型只需處理的分歧>
   resume_from: <下一個單一步驟>
   background_state: <completed|failed|cancelled，逐項列出>
   ```
4. checkpoint 寫成後重新讀本項 H2 與完整 marker，確認 owner 仍是自己且未到期；接著用**同一次精確修改**把 marker 替換成 `- review-handoff: \`review-evidence/<YYYY-MM-DD>-<session 前 8 碼>.md#trial-<slug>-<started>\``。這次替換同時釋放時間鎖，讓新 session 能重新認領；不得先刪 marker 再補指針。checkpoint 寫入或精確替換任一步失敗就保留原 marker、停止並回報，不留下看似可續接的半套狀態。成功後通知：「已把目前查證寫進 checkpoint 並釋放時間鎖。這題建議換強模型，因為〈具體原因〉。換好後執行 `/trial-review <trial 名>`；新 session 會從未解分歧續接。」
5. **續接 handoff**：active entry 有 `review-handoff` 時，新的 owner 仍先照 Step 1 第 0 點認領；認領後、任何新研究前，驗證指針只能落在 `trials/review-evidence/`、H2 key 與本項 slug／started 相同、`evidence_state=checkpoint`，再逐條重驗 `source_identity`。來源身分全部相同 → 沿用 `verified_facts`，只處理 `unresolved_decision` 與 `resume_from`；部分來源變動 → 只重查受影響的 facts，更新同一個 checkpoint，不重跑其餘研究；指針缺失、越界、身分不符或 checkpoint 格式不完整 → 標 `handoff-invalid`，精確移除自己的 marker 後停止，不靜默退回完整重查。指定本項的 `/trial-review <trial 名>` 視為使用者要續接 handoff；同一個強模型理由不再通知一次。
6. **完成 handoff**：後續主報告通過 freeze gate 時，繼續寫同一份證據副檔與同一個 H2，把唯一 final 狀態由 `evidence_state=checkpoint` 升為 `evidence_state=frozen`，不要另建第二份證據檔。KEEP／KILL 搬走 active entry 時指針自然一併移除；延輪／改題依 Step 2「Trial 落地與釋放」保存舊 `review-log`，並在更新日期、寫入新紀錄與釋放時間鎖的同一次總表修改中移除 `review-handoff`。使用者在同一 session 回覆「繼續」「換好了」或明說用目前模型繼續，也走這條重新認領＋checkpoint 續接，從 `resume_from` 原停點續做，不因同一理由重問。

Trial 與摩擦各自分成三組並列給使用者：本 session 可處理、其他 session 的有效時間鎖（顯示名稱／檔案與到期時間）、marker 格式損壞。有效時間鎖不進入研究；已到期 marker 留在可處理組，等真正輪到該項時接手。Step 0 一次只認領一項，不預先認領整批；無參數時盤點完成，先檢查本項「強模型通知」，未觸發或使用者已回覆繼續才認領第一個可處理項、接 Step 1。指定題目可處理時同樣先檢查再接 Step 1。沒有可處理項時停下回報。

**完成判準**：trial 的可處理數 + 有效時間鎖跳過數 + marker 損壞數，對上 hook 的到期 trial 數；失敗模式候選的未審行數對上 `sed -n '/^## 案例登記/,$p' ~/.claude/references/failure-mode-taxonomy.md | grep -E '^[0-9]{4}-[0-9]{2}-[0-9]{2} \| ' | grep -vc '\[reviewed '`、累犯升級候選數對上 `python3 ~/.claude/scripts/failure-mode-daily.py` 同口徑篩出之前 3 名候選數；摩擦分開核對：(a) 過門檻檔案三組合計對上 hook 的「摩擦待折」檔案數，(b) `[pending_implementation]` 項目數對上 hook 的「已拍板待落地」數。使用者只點名一項或 hook 與現況有時間差時，明寫差異原因。這裡的「hook 的到期 trial 數」指 hook 實際輸出的那個數，不是照它邏輯自己重算的數；自算結果為 0 時再用一次獨立方法對帳（例如 `grep -c '^## .*(<今天日期>' active.md`），兩者不一致就停下查原因，不直接採信 0——「掃出 0 個」與「真的沒到期」外觀相同，拿自算數字對自算數字永遠會過。`$ARGUMENTS` 含 `--preflight` 時完成後接 Step 0b，否則接 Step 1。

## Step 0b: 全量預跑取證（僅 `--preflight` 觸發）

當且僅當 `$ARGUMENTS` 含 `--preflight` 時執行本步驟，先把當天所有可處理項目的查證工作一次做完存進本輪證據副檔，讓後續 Step 1 逐題決策在換題時直接讀檔秒回。

平行派工時，第一份派工訊息就寫明：subagent 只負責查證，在回覆中交回事實、證據來源、限制與建議條件，不另寫檔。由主對話統一整理並寫入證據副檔。若主對話改判，須在副檔保留原判及改判理由。

1. **無鎖全量查證（涵蓋三類候選）**：對 Step 0「本 session 可處理」清單中的每一個到期 trial、達門檻摩擦檔，以及 `failure-mode-taxonomy.md` 的失敗模式候選（若當前主 session 未命中最強模型，跳過 `review-start=strong` 且有非空理由的項目），在**不寫入 `active.md`／`friction-log.md` 時間鎖**的前提下，逐項（或平行派唯讀 subagent）完成 Step 1 的四件套／摩擦四件套查證與「呈現前 preflight」四項檢查。對於失敗模式未標 `[reviewed ...]` 的登記行，逐筆核對處置證據：**僅當**同時滿足 (i) `Failure-miss` 能明確指出既有某條 `[Fn.m]` 問句中涵蓋本案的具體條件（對不準、跨類模糊或屬新問題時不得自動歸檔），或 `Acceptance-miss` 對應票面明確驗收項（原驗收項有標細項則沿用對應之單一 `probe=Fn.m`——若原條目合併標註多個細項如 `F2.8, F4.2`，擇最直接命中的單一 `Fn.m` 填入，禁填逗號串接或重複 `probe=`；無細項填 `probe=none` 仍可進下一步）；**且** (ii) 查獲**該單一錯誤條件專屬**的處置證據——原倉庫／分支針對該條件新增或修改了對應測試斷言並通過驗證（核准測試豁免之文件／部署變更則核實對應修正與驗證紀錄），或對話／規格中已有明確的人類風險接受決定——才可在預跑階段重讀該行確認仍無尾碼後，用 `Edit` 直接附加 `[reviewed YYYY-MM-DD <處置與具體證據指針> probe=<Fn.m|none> mode=<auto-verified|auto-accepted>]` 免送人工蓋章（接受風險者須如實寫明「依既有決定接受風險未修」，不得冒稱已修）。**同一修復提交涵蓋多題但該筆找不到對應測試斷言、來自尚未修復且無既有風險接受決定之 `pr-review`、以及無把握對準既有問句的 `Failure-miss`，一律不得自動歸檔**，保留為未審例外行；接著重跑 `failure-mode-daily.py` 口徑取得當輪最多前 3 名 `Fn.m` 累犯升級候選並預先完成「5 單回放核對」草稿。預跑階段不預取時間鎖，避免鎖死整批項目或留下孤兒鎖。
2. **寫入本輪證據副檔 `checkpoint`（標記 `preflight_ready=true`）**：把每一題通過「呈現前 preflight」的查證結果寫入本輪證據副檔 `~/Desktop/projects/.claude/trials/review-evidence/<YYYY-MM-DD>-<session 前 8 碼>.md` 對應 H2（trial 為 `## trial-<slug>-<started>`，摩擦為 `## friction-<檔名或 owner slug>`，失敗模式批次為 `## failure-mode-batch`），固定包含：
   - `evidence_state=checkpoint`、`preflight_ready=true`、`checkpoint_owner=<session id>`、`checkpointed_at=<UTC ISO-8601>`
   - `source_identity:`（列出該題依賴的來源：對於 `active.md` 與 `friction-log.md`，固定記錄**「排除 `<!-- [reviewing ...]` 與 `<!-- [friction-review-lock:v1 ...]` 時間鎖註解行後的目標段落條目原文（或行數＋首尾條目文字）」**，禁止使用整檔 `bytes+mtime`，以免 Step 1.0 自己認領加鎖時讓來源身分自爆失效；對於 git 追蹤的代碼庫或設定檔，固定記錄 `git rev-parse HEAD` 搭配 `git status --porcelain -- <目標路徑>` 之工作樹狀態；對於失敗模式批次，記錄預跑自動歸檔收據、剩餘未標 `[reviewed ...]` 的例外行清單與當輪前 3 名累犯升級候選）
   - `verified_facts:` 與固定證據行（receipt 五欄、`causal mode`、`earliest failed handoff`／摩擦 `history` 與 `provenance`／失敗模式批次的逐行證據核對與 5 單回放明細）
   - `draft_entry:`（預先寫好已通過「呈現前 preflight」四項檢查且符合 Step 1 allowlist 的 `現在：`、`影響：`、`決策：` 三行入口、證據要點與拍板表草稿）
   - `unresolved_decision: none (ready_for_user_verdict)` 與 `resume_from: Step 1 認領並輸出拍板主報告`
3. **完成判準**：Step 0 可處理清單中的每一個預跑目標都在本輪證據副檔有對應 H2 且 `evidence_state=checkpoint`、`preflight_ready=true`、`source_identity` 與 `draft_entry` 非空；`active.md` 與各 `friction-log.md` 在本步結束時零新增時間鎖；`failure-mode-taxonomy.md` 僅具專屬證據之合格行帶有 `mode=auto-verified|auto-accepted` 尾碼，缺專屬斷言或未修項保持未歸檔（若剩餘未審例外行為 0 且當輪前 3 名累犯升級候選為 0，該批次免進 Step 1 人工拍板，但只要本輪預跑有寫入任何自動歸檔尾碼，收尾仍必須將該批自動歸檔行納入 Step 3 R6 合規驗證並輸出 Step 4 總結與 `company-summary`）。接著先走 Step 0b-2 把不用問的試用辦掉，再數尚待人工拍板的題數（一個 trial、一個摩擦檔、一批失敗模式各算 1 題）：0 題直接接 Step 4 總結；超過 3 題接 Step 0c；3 題以下接 Step 1，從第一個尚待人工拍板的可處理項開始認領（進入 Step 1 後仍嚴格維持逐題一題一題請使用者 a/b/c 拍板，Step 0c 已獲同意照推薦處理的題除外）。

## Step 0b-2: 先辦不用問的試用

**預設關閉，要你自己同意一次才啟用。** 先讀 `trials/active.md` 檔頭有沒有 `自辦授權：` 這一行。寫「開啟」才走本步。寫「關閉」就跳過，每題照舊問。沒有這一行就先問讀者一次，說明下面兩類試用會直接辦、辦完才列表告知，再把答案寫成 `自辦授權：開啟（YYYY-MM-DD）` 或 `自辦授權：關閉（YYYY-MM-DD）`；未答或答得不明確就當作關閉，不寫入，也不辦。讀者隨時可以說要關，或自己改掉這一行。啟用後，下面兩類試用直接辦，辦完列表告訴讀者，不出題，也不算進待拍板題數。沒走預跑時，Step 1 查完證據、要列選項之前也照這裡判一次。只限 trial，摩擦與失敗模式照原規則。

- **延期**：推薦只有延期，不必同時改任何東西。照明細約定的間隔延，沒寫就 7 天。連兩輪（含這一輪）都是「沒出題」，改成事件驅動，最晚 30 天後回看；只有一輪沒出題就照一般延期。延期只改日期與紀錄：下次看什麼、怎樣算過，照現行標準（明細原文；使用者上一輪在 `review-log` 改過的，以改過的為準），寫「判定條件不變」並指出寫在哪就好，不加嚴、不放寬、不另訂門檻。這輪看到的數字可以記成事實。覺得標準該換，就不是單純延期，照舊問。
- **原樣留用結案**：明細當初寫的判定條件逐條達到，每條都有這輪的證據，而且結案不改任何程式、規則或設定。

只要命中下面任何一條就照舊問，拿不準也問：

- Step 0c 第 2 點「留給使用者」的任何一條。延過很多次、期間沒出事、使用者以前多半照推薦選，都不能當成條件達到。
- 推薦會拆掉、修改、花錢、對外，或牽涉公司的事。
- 明細或上一輪 `review-log` 寫了要先問使用者、要本人試用，或寫了「沒達到就還原」這類約定而現在沒達到。
- 要留用，但明細沒寫判定條件。

上一輪寫了這輪要做的檢查，就先做完再判。每題照 Step 1 第 0 點認領與快照、Step 2 寫回，一題辦完再辦下一題；證據副檔與 `review-log` 四欄寫：原話照抄讀者啟用自辦授權時的回答與日期、選中條件「延期」或「條件達到的原樣留用」、我自決（這題的處置與日期）、事後追認「—」。

接下來第一則給使用者的訊息要有「已直接辦」表：白話名稱、做了什麼、為什麼、怎麼改回來。超過 8 題時，表放證據副檔，聊天寫各類幾題並附連結。使用者說某題要改，就照他的決定重辦。完成後接 Step 0b 第 3 點的題數分流；沒走預跑就接下一題。

## Step 0c: 分流提議（預跑後待拍板超過 3 題才走）

題目多時使用者只想看真的需要他決定的題。所以先分好兩批，只拿需要他決定的題來問。門檻原本 10 題，2026-12-28 降為 3 題。

1. **補查會改變分流的題**：預跑推薦寫「等資料」的，重看那份資料現在出來了沒；推薦依據是某份報告的 FAIL 或分數的，抽一筆對回原始紀錄。有變動就更新證據副檔同一個 H2。
2. **分兩批**。命中任一條就留給使用者，拿不準也留：
   - detail 檔頭有 `review-owner: human`（標「本人親看」）。
   - 推薦是 KILL 或刪資料，而使用者先前沒有決定可依。
   - 原判定條件沒達到，保留或延期等於放寬門檻；或要放寬檢查 agent 自己的規則。
   - 會改變範圍、權威、對外行為或安全邊界，或答案只有本人知道（例如平常有沒有在用）。
   - 證據互相矛盾，或推薦沒把握。
   其餘列為「照推薦處理」。摩擦檔照推薦折入時，如果過了 Step 2 第 0 點的顧問停點門檻，就把它編成留給使用者的其中一題。
3. **送出第一則訊息，直接問第 1 題，結束回合**：首行 `這則要你做的事：1 件｜訪談第 1／n 題（今日共 k 題）`，n 是留給使用者的問數加最後一題。先用一句話交代照推薦處理的那批（延期幾題、結案幾題、折入幾筆）會在最後一題一起確認，附證據副檔連結。接著只問第 1 題，不列其餘題目：白話標題、來龍去脈、一個實際例子或前後差異、`a/b/c` 選項，推薦放第一；答案只有本人知道的題不給推薦。同性質的題可併成一問，寫明含幾題。這時不取任何時間鎖。使用者說「一次列完」，才改成整批編號列出。先列整批容易讓人一次看太多題，所以預設逐題問。
4. **逐題記錄，最後一起落地**：每收到一題回答，先在證據副檔分四欄記原話、選中條件、我自決、事後追認，再問下一題；題間不動手，也不認領。最後一題固定問照推薦處理的那批：簡表列出每題的處置與日期，選項是 `a. 照推薦處理（推薦）／b. 逐題給我看`。使用者選 a 才能自決那一批；中途停下或只回答了其他題、沒提到這一批，就再問一次，不當成同意。選 b 就把那一批全部接 Step 1 逐題。
5. **落地**：全部答完後，獲同意的題逐題走 Step 1 第 0 點認領、快照與重驗，再接 Step 2–4，只省掉聊天的拍板主報告。處理中若來源變動讓推薦改變，該題改回留給使用者。

## Step 1: 逐項 review 迴圈

固定逐題處理：一題是一個 trial、一個摩擦檔，或一批失敗模式候選（含預跑後剩餘未歸檔例外行＋當輪最多前 3 名 `Fn.m` 累犯升級候選），每題完整走完 Step 1–4。Trial 與摩擦照 Step 0 的候選順序接本段第 0 點認領；失敗模式批次跳過第 0 點（若當日證據副檔已有 `## failure-mode-batch` 且 `preflight_ready=true`，重讀剩餘未標 `[reviewed ...]` 的登記行與決策區確認與 `source_identity` 一致後，直接將該 H2 升為 `evidence_state=frozen` 並輸出拍板表；已被其他 session 標記 `[reviewed ...]` 的行則剔除後再呈現）。

失敗模式候選走簡化路：不做四件套、不取時間鎖；不取鎖的代價是兩個 session 可能同時處理同一批，所以每行寫尾碼前重讀該行，已有 `[reviewed ` 尾碼就跳過不覆寫、不改問句，並在總結標「N 行已被別的 session 處理」。分兩部分呈報拍板：
- **未歸檔個案例外行**：逐行讀「條件 → 症狀」與 Fn，對照探針表該類現有問句，個案層提案只准兩種：改探針表某一類的問句、把 F7 累積的形狀升格為新類別；「不改探針、證據不足、同案重複」是合法處置，也是預設答案——兩筆登記可能是同一案，登記筆數不是事故率。`Failure-miss` 行給使用者 a/b/c（改問句／升格／不改＋理由）；`Acceptance-miss` 行原樣列出、當場決定自由文字處置（例如查該驗收項有沒有紅測試、交 mutation-testing、記成摩擦、或不動）。拍板後在該行行尾加 `[reviewed YYYY-MM-DD <處置>]`（有明確對應細項時附單一 `probe=<Fn.m|none>`，禁多值逗號串接，人工結清不加 `mode=`），`Failure-miss` 的處置是「改問句」「升格」「不改」之一加一句理由。日常個案消費只改探針表，不動 to-tickets／implement／pr-review 的流程檔。
- **累犯升級候選（每輪最多前 3 名 `Fn.m`）**：對近 30 天跨 ≥5 張獨立工作單（含已自動／人工歸檔案例）且未被決策區抑制的前 3 名 `Fn.m` 細項，每項**必須附上「5 單回放核對」**——逐一列出觸發的 5 張真實工作單，說明擬議措施在哪個時點執行、能提早攔住其中哪幾張（攔住 0 單的工具提案不得推薦）。給使用者拍板改善決策案：(a) 合併重複來源／抽出共用實作；(b) 修復或前移既有檢查接線；(c) 將該條加入實作 worker 交件前自檢（全系統同時啟用上限 1–3 條，必綁定 `trial` 到期複查日，禁塞 47 題）；(d) 擴充測試範本或新增檢查腳本／`hook`；(e) 暫緩（`deferred`＋理由）。同一回合只認領、研究與處理一題，不預先認領或研究第二題。每則開頭先標「這則要你做的事：N 件｜今日進度：第 k／總題數 題（T 試用觀察＋F 摩擦＋M 失敗模式）」（結案回報通常是「這則要你做的事：0 件」並附已完成進度；單題點名執行時總題數為 1，未含的類別可寫 0 或省略；第 1 題與每次換題皆必帶，讓使用者不必追問今天總共幾題）。

0. **認領本項（四件套前）**：
   - Trial：重新讀該 H2 與三個索引欄位，確認仍在 active、仍符合候選資格；新格式先驗 `detail` 檔存在，再只讀前兩行 `detail-key`／`detail-title`，核對指針與 H2 的 slug、started、`[run-N]` 及名稱，通過後照 active.md 檔頭格式取得時間鎖，時間用整秒 UTC（如 `2026-12-16T12:00:00Z`）。detail 缺失、指針格式錯誤或身分不符時標 `detail-missing`／`detail-mismatch`、停止該項，不留下 marker；身分以自己讀到的前兩行為準，hook 的標籤不能取代這次核對；舊格式才直接讀 H2 下的 legacy 長段。
   - 摩擦：重新讀該檔，先執行 `python3 ~/Desktop/projects/.claude/hooks/friction-review-state.py inspect --file <path> --snapshot <snapshot-path>` 驗證第一個精確 `## 待折` 與第一個 `## 已折／已否決`／舊式 `## 已折 / 已否決` 都存在；結構不完整時先視情況執行 `bootstrap` 或在認領前停止，不留下 marker。確認第一個待折段仍達門檻、有條目放超過 30 天、含待追蹤的 pending implementation，或是使用者明確點名後，使用 helper 產出的 owner-only 原文快照（涵蓋排除 marker 行之第一個 `## 待折` 與 `## 休眠`）取得時間鎖。重新讀取並用 helper `validate --snapshot <snapshot-path>` 驗 owner、完整 marker 格式、期限與原文快照後，才可在結案寫入時把舊式標題正規化。鎖的 owner 是檔案，不是單筆摩擦；同一檔的待折與休眠項目由一個 session 批次處理。

兩類都遵守相同競爭規則：沒有 marker 才插入；其他 session 的有效 marker 直接跳過；已到期 marker精確替換成自己的新 marker。寫後重新讀取，必須恰好一個合法 marker 且 `session=$CLAUDE_CODE_SESSION_ID` 才開始研究；Edit 衝突、格式損壞或多 marker 都停止該項，不盲目重試。每次認領的 marker 固定到期，review 過程不刷新。

Trial 認領後、研究前（含沿用預跑結果），從這份 command 所在 repo 根目錄執行 `python3 hooks/trial-writeback.py snapshot --name '<完整名稱，含 [run-N]，不含日期括號>' --snapshot <本項專用的新暫存檔>`。[寫回工具](/library/folder-level/.claude/hooks/trial-writeback.py)只認退出碼 0 且 `ok: true`，失敗就停。讀回快照確認是剛認領的完整項目，據此研究與出題；呈報前在本輪既有證據副檔同一 H2 引用該項原文（排除時間鎖，供中斷對帳）。同次認領沿用這份快照到 Step 2，不在拍板後重取。

Trial entry 若有 `review-handoff`，完成認領後接 Step 0「續接 handoff」：先驗指針、checkpoint 身分與 `source_identity`，再決定只續未解分歧或局部刷新；這一步在任何新研究之前，不能先掃原始資料再回頭讀 handoff。若本項在本輪證據副檔 `~/Desktop/projects/.claude/trials/review-evidence/<YYYY-MM-DD>-<session 前 8 碼>.md`（或當日既有 `trials/review-evidence/<YYYY-MM-DD>-*.md`）已有對應 H2 且 `evidence_state=checkpoint`，完成認領並取得時間鎖後、在任何新研究之前，先區分該 `checkpoint` 的類型：
- **僅當同時滿足 `preflight_ready=true`、無實質未解研究分歧（`unresolved_decision: none (ready_for_user_verdict)`）、且 `draft_entry` 與固定證據行齊全時**，才進入預跑快轉路徑：先在**剝除剛寫入的時間鎖註解行**後逐條重驗該 H2 的 `source_identity`，若來源身分全部相同且通過主報告 freeze gate 與「呈現前 preflight」四項檢查 → 直接沿用 `verified_facts`、固定證據行與 `draft_entry`，把同一 H2 的 `evidence_state=checkpoint` 原地升為 `evidence_state=frozen` 後直接輸出聊天拍板主報告，不重跑搜尋；若部分來源變動 → 只重查受影響的 facts、重新通過「呈現前 preflight」四項檢查後更新同一 H2 為 `frozen`。
- **若該 `checkpoint` 未標 `preflight_ready=true` 或帶有實質 `unresolved_decision`（例如研究中斷等待強模型處理的 handoff checkpoint）**，嚴禁直接升為 `frozen` 出題，必須依 Step 0「續接 handoff」沿 `resume_from` 繼續完成未解分歧與呈現前檢查。
完成條件是 checkpoint 已被接受續用、局部刷新，或以 `handoff-invalid` 釋放自己的 marker 後停止三者之一。

每一項完成研究後先過主報告 freeze gate：所有本項背景 agent／task 都已完成、失敗或取消；只要仍有 pending 項目就不輸出聊天主報告。通過後在證據副檔寫 `evidence_state=frozen`，再進內部證據 preflight。

內部證據 preflight 通過後，先把固定證據（receipt 行、causal 行、handoff 行、對帳表與逐場數據）寫進本輪證據副檔 `~/Desktop/projects/.claude/trials/review-evidence/<YYYY-MM-DD>-<session 前 8 碼>.md`（一輪一檔、每項一個 H2），聊天才依下方 exact allowlist 輸出；不要把資料流或四件套正文搬回聊天，也不要先發「先看證據」占位訊息：

- `現在：` trial 用同一短段落、3–4 句鋪四步狀態流「這是什麼、當初為何引進與人類決定→這輪一個具體案例→功能現況與未驗邊界→現在只決定什麼」。前一兩句合併用途、來源及當時批准的改動，讓使用者認出這題，不只說抽象的「在驗什麼」；案例直接放在這段，不留到證據要點才出現。這是短背景，不另開四段介紹；其餘歷史與技術細節放副檔，來源沒寫的來由不補造。不得重播 Step 0 候選盤點；內部代號、counter、檔案數、API 限制不得出現在狀態流之前，只能下沉副檔（唯一允許出現在狀態流前的計數是首行「今日進度：第 k／總題數 題（T 試用觀察＋F 摩擦＋M 失敗模式）」，不得夾帶個別題名、內部代號或盤點清單）。修法可行性回覆同樣固定四步「現況→補哪一道門→能抓什麼→先做哪個最小實測」。若在已拍板修法後改推薦，`現在：` 先按原拍板項目交代「已成功／失敗／未做」，再說哪個未解問題需要重新拍板；技術數據留在副檔，避免把部分成功寫成整體失敗。摩擦寫這份清單累積了哪些不順、哪些可能同根因。（2026-08-29：同日三次 `/wait-what`，通用 style 規則前一天才加、擋不住）
- `影響：` 保留、移除、折入或改接線，分別會對使用者造成什麼差別。
- `決策：` 直接寫本輪推薦與一句理由，讓使用者一開始就知道要拍板什麼。
- **代號白話註解**：三句證據要點與拍板表中，每個首次出現的內部代號都要當場附一句白話註解；同一輪前文提過不算已解釋，拍板訊息本身要能獨立讀懂。

**呈現採 compact-first：推薦先講、證據後放。** 三行入口就是第一版完整答案，不得把真正推薦藏到後段。若判為「沒出題」，入口固定回答三件事：有沒有叫到、核心能力有沒有被考到、現在推薦怎麼辦。聊天只准出現：`這則要你做的事：N 件｜今日進度：第 k／總題數 題（T 試用觀察＋F 摩擦＋M 失敗模式）`、三行入口、每群最多一行白話、證據副檔連結與最多三句證據要點、拍板表。固定證據區塊寫在證據副檔，連結放在推薦之後、拍板選項之前。

被 review 的機制有多路徑或分層時，完整資料流與內部代號對照寫進證據副檔、不進聊天；每群那一行只講使用者理解決策所需的先後關係。

四件套的完整正文只作研究與證據副檔 checklist，不是聊天段落；這不省略上方「現在」所需的短背景。下列第 1–4 點是 trial 路徑的內部查核；摩擦路徑改走緊接其後的「摩擦四件套」，聊天仍只走上方 allowlist。

1. **來龍去脈（白話）**：新格式讀 H2＋三個索引欄位，再讀 `detail` 指向的長段全文；舊格式才直接讀 H2 下的 legacy 段，並讀檔內指到的關聯（memory `[[]]`、archived.md 前傳段）。使用者對 trial 名稱記憶度低是常態——直接講清楚「當初為什麼開這個、裝了什麼、在觀察什麼」，不要等使用者問「這是什麼」才補。entry 內的環境事實（回退方式、檔案是否在 git 追蹤、目錄是否為 repo、接點路徑）預設重驗再用、不直接沿用——2026-08-22 實例：skill-verify-tri-state entry 寫「`~/.claude/skills/` 非 repo、回退靠 Edit 反向改」，實際 `~/.claude` 是 git repo、兩檔都 tracked，`git show HEAD:<path>` 才是乾淨對照組。被 review 的對象若是可執行的外部工具，形成價值判斷前先讀一次第一手自述（`--help`／官方 README／子命令清單），逐項對照 entry 的功能描述；不一致時以第一手來源為準，並當場更正 entry。
2. **數據解讀（白話）**：如果要回看試用，就在判讀前讀 `~/.claude/references/verification-recipes-and-probes.md`「試用判讀」。先核對本輪觀察目標與判定條件；缺資料先查開案／上輪紀錄，真正缺使用者決定才問，不補造目標，也不把缺資料直接判成強模型需求。資料矛盾、量法失效或原條件不足時，先在證據副檔保留已查資料與未解問題，不硬下 verdict；若已確認需要強模型，先接 Step 0「強模型通知」並停下，不繼續研究才補問。目標與條件足夠時，照 entry 內「review 方式」段執行。每個數字都附「怎麼算的 + 樣本量 + 可能漏什麼」，並先說明能否驗證及具體驗法。涉及 jsonl invoke 偵測 → 先讀下方「踩過的坑」回音排除條。
   - **介入使用證明（每項固定一行）**：最終輸出固定為 `available=<yes/no> / retrieved=<yes/no/N-A> / invoked=<yes/no/N-A> / relevant=<yes/no/unknown> / evidence=retrieved:<證據或原因>; invoked:<證據或原因>; relevant:<證據或原因>`，以 `available=` 開頭、五個 key 各出現一次。`available` 是資產可取得；`invoked` 是被評估的主動作確實執行，外層 hook fire 不代替；`relevant` 是樣本屬於適用場景。
     1. 先判 `retrieved`：介入內容依設計沒有載入階段（例如純攔截器）→ `N-A`，並在 evidence 寫結構理由；有載入階段且 transcript 能指出 `Read`、`Skill` 載入、`additionalContext` 注入，或 prompt 內嵌完整介入內容 → `yes`；其他情況 → `no`。
     2. `retrieved=yes` 的證據只接受上述 context 路徑。nudge／提示送達、hook fire、log／marker、報告或輸出存在，只能證明送達或產出，不能單獨支撐 retrieved。
     3. `invoked=yes` 的 evidence 要指出主動作本身的 tool call、產物或行為收據；找不到就是 `no`。`N-A` 只用在該階段依設計不存在，並附結構理由。
     4. 若機會數不明或紀錄不全，依上條記錄查找結果（有執行階段卻找不到收據仍記 `no`），在 `evidence` 標明「證據不足」及缺口；不判「沒接上」或「測出沒用」，也不把未知當成零機會。
   - **條件式因果模式**：先問本項是否出現任一可觀察訊號：前後數字、A/B／模型／工具比較、宣稱某介入造成改善／下降／上升，或前後結果互相矛盾。任一命中就輸出固定單行：`causal mode: baseline=<yes/no/N-A + 數據或原因> / fixed worker=<yes/no/N-A + model、version、agent host、environment 或原因> / only difference=<yes/no/N-A + worker 以外的母體、輸入、分類法差異或原因> / equivalent fresh rerun=<yes/no/N-A + 證據或原因> / result comparison=<原始數字 + 差值計算 + 結論邊界>`；不得填 N/A。每個前四欄都以 `yes`、`no` 或 `N-A` 開頭並附數據或原因，資訊不存在也保留欄位。`fixed worker` 只回答 worker 身分與執行條件是否相同（model 名稱／版本、agent host、執行環境），是否固定只在這欄判斷。`only difference` 的輸出只用兩種正向形狀：`yes（母體、輸入、工具／library 版本、日期與分類法均相同）`，或 `no（列出上述哪些條件不同）`。`baseline` 與 `result comparison` 可用 model／工具名稱標識比較兩臂，但不在那兩欄重複判斷 worker 是否固定。四種訊號全未命中才填 `causal mode: N/A（原因）`。
   - **最早失敗交接點**：若項目是 FAIL、高摩擦或低採用，輸出固定單行：`earliest failed handoff: class=<context/capability/domain owner/authority/proof/feedback/worker limitation> / first failed step=<第一個未發生或產出錯誤的單一步驟> → owner=<...> / proof boundary=<現有證據最多能證明什麼、不能外推什麼；指向前文 receipt／數據>`。0 出題／未受考驗屬 `context` 或 `domain owner`；介入已執行但證據撐不起結論才屬 `proof`。誤攔、錯誤驗收、未逐項驗證，或介入總數高於適用樣本（多出的案例已受到作用）屬高摩擦，都要填本行。多個條件都缺時，`first failed step` 只取流程中最早的一個；`proof boundary` 可以短引關鍵數字定位，但不另開 evidence 欄。只有正常運作且無上述訊號才填 `earliest failed handoff: N/A`。三行完成後接下方呈現前 preflight。
   - **呈現前 preflight**：寫三行入口前先在內部完成證據檢查，不把檢查中的半成品丟進聊天。逐項核對：(1) receipt 五 key 各一次；(2) `retrieved=yes` 有 context 白名單證據，`retrieved=N-A` 有結構理由；(3) `invoked=yes` 有主動作證據；(4) 四種因果訊號任一命中時沒有填 N/A，且前四欄都有列舉值與原因。四項全通過後把固定證據寫進證據副檔（唯一且具權威性的 final 版），聊天走**拍板主報告＋完整證據副檔**形：三行入口＋推薦＋拍板選項＋副檔連結；討論中若修正過值，在副檔把舊版本標為 superseded、只保留一份 final。freeze 後若晚到證據不改推薦，只更新完整證據副檔且不另發拍板；若第一次改推薦，先把舊版標為 superseded，再只發一則完整替代報告；替代報告比照三行入口重新鋪底，先重述這個 trial 在驗什麼與現在只決定什麼，再附翻案對照，並在副檔記 `replacement_report_count=1`。每項最多一則完整替代報告。第二次或之後再改推薦時，把副檔標 `evidence_state=unstable`、撤回拍板且不再要求 a/b/c，停止本項回到研究，不再發推薦報告。
3. **推薦結論**：對號 entry 內「決策邏輯」段給提案（KEEP / KILL / 延輪 / 轉事件驅動），並與三行入口的推薦保持一致；本段只補證據邊界，不在後段突然換結論。評估長期規則／hook／gate 保留、升級或摩擦折入時，統一先對照 `~/.claude/references/mechanism-iteration-materiality.md`（H1–H4／N1–N4）：僅命中 N1–N4 且未命中 H1–H4 的提案不得標為推薦新增規則或 hook，仍照列於既有批次並附條目與理由，不新增額外停點。
   - 推薦內容若主張「機制缺少 X」，先檢查 profile／config／allowlist 等既有設定面；形成推薦前必須完成枚舉並在證據副檔附枚舉指令，枚舉不到才可提。
   - KILL 提案**必附連帶清理清單**：restore.sh、trial 產生的資料檔 / log、接線拆點（`command grep -r --exclude-dir={.git,node_modules,.venv,out,.shopify,projects,cache,plugins,snapshot,jobs} '<trial名>' ~/.claude ~/Desktop/projects/.claude` 把接點找全，別漏 workflow / hook / INVENTORY row）。
   - **0 真實觸發 → 預設延期，且分三格不是兩格**。先核對第 2 點的 receipt 與證據，證據不足不硬分格：
     - **沒出題**（`relevant=no` 表示該樣本不適用；整輪須確認觀察窗內沒有適用樣本）＝機制未受考驗，效果尚未驗證 → 延期，等真案例。
     - **沒接上**（`available=yes / invoked=no / relevant=yes` 且紀錄足以確認未執行）＝場景發生了、東西沒被叫起來 → 該修的是觸發鏈（hook / 接線 / description），不是殺工具。
     - **測出沒用**（`invoked=yes / relevant=yes` 仍無效）＝叫起來了、跑完了、還是沒用 → 這格才是 KILL。

     第三格單獨拆出來的理由：本 stack 的主要死因是觸發失敗而非價值不足（新裝的判斷型 description-match skill 實測 4 次全 0-1 invoke；唯一被證明能改變 invoke 數的手段是 PreToolUse redirect hook，`debugging` 2→50）。兩格分類會把整類接線問題倒進 KILL——plannotator 2026-06-13 那次就是這樣：第二輪「有出題但從未想起開它」被歸成「測出沒用」，但按本頁自己的定義那叫介入沒進流程，屬第二格。
   - **提 KILL 前的最後一步（限「沒出題」型、且已延過至少一輪）**：造一個合成案例實跑一次，再提 KILL。理由是「沒出題」的 KILL 只證明需求沒頻繁到會自己送上門，沒證明東西不好；合成案例是把這兩件事分開的最後機會，成本是一次執行。
     - 造題四判準（源自 UditAkhourii/adhd `bench/problems.json` 的出題設計，2026-07-30 抽入）：(1) 開放式——資深工程師會給出多個都說得通的答案，不是只有一個標準解；(2) 那個顯而易見的答案要可信但普通；(3) 帶一個具體限制，逼出非顯而易見的解；(4) 與該 trial 既有樣本的類別不重複。
     - 結果怎麼用：跑得好 → KILL 提案改寫成「有價值但沒接上」，附接線成本估計讓使用者在 KILL 與接線之間選；跑不好 → 照樣提 KILL，但 verdict 段的死因從「沒出題」改寫成「測出沒用」，這次有證據。
     - 邊界：只跑一次，不為了救一個 trial 反覆造題；合成結果效度不明，不足以單獨支撐 KEEP。
4. **拍板選項**：先照 Step 0b-2 判這題要不要問，不用問就直接接 Step 2。要問才用 response 文字列 a/b/c（推薦放第一），結束回合等使用者回覆。

### 摩擦四件套

同樣採 compact-first：三行入口先講分成幾群、哪些建議折入／保留及理由；逐群證據寫進證據副檔，聊天每群只講決策所需的那一點；最後的拍板表不得是使用者第一次看到推薦。

0. **本次待審事項**：批次的輸入是第一個 `## 待折` 段的全部個人側項目（不含 `[pending_implementation ` 行，也不含 `target` 指向 `/Desktop/work/` 的公司側條目——後者統一留待 `~/Desktop/work/acme/` 的 `acme-friction` skill 完整重審），加上已符合 `wake-when` 而重開的休眠項。`~/.claude/logs/friction-sweep/*.notified` 的提醒水位只讓白天的「🧰 摩擦待折」提醒行不重複出現，不決定批次：提醒顯示過、但沒有人拍板的項目照樣進本輪。若用水位決定批次，白天顯示過提醒的項目就永遠進不了拍板（2026-11 doc-drift 51 條中 44 條因此卡住）。休眠段的內容不重新開庭、不重新分群、不重列同一張表——只有被歷史比對帶回來的那幾條例外。

1. **來龍去脈（白話）**：讀完整 `## 待折` 段；每筆指出首次發生場景、既有建議方向，以及是否有同類前例。新格式先讀 `source_ref`、`signal_type`、`target`、`feedback_quote`、`why` 與 optional `flags`；舊格式標 `legacy`，不要求先 migration。只憑一句紀錄無法判斷 authority 或建議落點時，才沿 session／git 指針回查；不要預設全域掃 JSONL。回查不到不補寫假 provenance；既有無 metadata 條目保持有效。
1a. **歷史比對（分群後、形成推薦前執行）**：完整規則、四種命中的處置分類與四種失敗模式，只讀 `~/.claude/friction/PROTOCOL.md` 的「歷史比對」段，本檔不複述。只在主張復發、重開、已修、已批准待落地或先前否決時按需檢索並展開最相關候選原文；命中會影響決策時記進證據副檔與拍板表「歷史對照」欄，未查明時標「本次未找到」或「比對尚不完整」，不得寫成「以前沒有發生過」。

2. **分群、查證與推薦門檻**：先以 `target` 當 owner，再在同 owner 內判根因。相同 owner 的 `duplicate-root` 只能提議合併，不能自動合併；不同 owner 即使根因相關也保持不同群組、只互相引用。推薦門檻、修法實物分界、來源驗證與狀態語意以 `~/.claude/friction/PROTOCOL.md` 為單一來源，本檔不複述。證據副檔每群只記本次新查證結果（包含原始項目、當場核對的 `檔名:行號` 或錯誤輸出、是否動到既有防禦與來歷、以及影響決策的歷史命中），不重複抄錄原始 provenance 全欄。`flags` 僅作寫入提示，不要求逐旗人類確認。
3. **按需歸因與推薦處置**：已取消例行 `friction-outcome-packet.py` 建包與子代理否決權（2026-11-19 協議減法）；只有當「哪個機制造成」或「改哪裡才有效」存在實質爭議且會改變修法時，由審查者就近讀那一筆工具輸出、當時版本與現行契約，查不到就寫未知、不得把缺證據寫成否定結論。每群只提一個主要建議：`a. 折入`、`b. 否決`（已看過不值得做的方案，寫明理由）或 `c. 休眠`（真正等具體條件或上游 PR 停放），**不設預設推薦 `c`**。會刪除或弱化既有規則時，依 `PROTOCOL.md` 折入規矩用三個診斷角度說明收益與成本，不套強制處置禁令。`doc-drift.md` 共用收件、鎖與公司待落地追蹤，但推薦與統計分開，文件承載人類決策時標「方向待確認」、不盲目改對程式碼。skill／command／agent 類折入走既有 `skill-creator` RED → GREEN → REFACTOR；hook／gate 類走 `gate-authoring`；單一產品 repo 寫碼習慣個人側走該 repo `repo-guard`，公司側只整理提案、不代改（待落地清單註明進該 repo 跑 `Skill(repo-guard)`）。
4. **拍板與預設逐題訪談（推薦折入優先訪談）**：被歷史比對帶回的休眠項與本批新項目合併成同一議題的一列，不讓使用者拍兩次。依本檔是否有推薦 `a. 折入` 的群組分兩路呈現：
   - **有 ≥1 個群組推薦 `a. 折入`（預設路徑，除非使用者當輪明說「不用訪談／直接給整張表」）**：呈現三行入口與副檔連結後，**不直接貼整張大表等一鍵放行，而是預設直接針對推薦 `a. 折入` 的群組進入逐題白話訪談**——一次只問一題，每題先附白話來龍去脈＋一個具體例子或修改前後差異（說明實際改動落點與是否命中 locked surface／須另簽 permit；公司 repo 先核對 `origin/main`），選項標題一律用白話行為描述（禁止直接拿內部代號、檔名或參數當選項標題）並標明建議答案，等使用者回覆再問下一題；所有推薦折入群組都訪談完畢後，最後一題再把剩餘不折入的群組（`superseded` 已修結清、`b. 否決`、`c. 休眠` 附 `wake-when`）一次收斂確認。
   - **0 個群組推薦 `a. 折入`（或使用者明說不用訪談）**：直接用一張表一次收斂全部群組；每列顯示 owner、本次查證重點與具體修法（含實際改動落點與是否命中 locked surface）、**歷史對照**（僅在影響判斷時填）與 `a. 折入 / b. 否決 / c. 休眠`（已由既有 commit 修好、機制退役或重複者可另標 `superseded` 結清），將「推薦」標在符合 `PROTOCOL.md` 推薦門檻的選項上。

   選 `c. 休眠` 時同列附一句 `wake-when`（無觀測入口或寫不出就填「需使用者主動重提」）。使用者表示只是這次沒空細看時不算休眠，該項留在待折段原地、不搬也不加狀態，下次仍在待審清單裡。結束回合等待使用者回覆。

**完成判準**：trial 或摩擦群組有使用者明確拍板字句，或 trial 符合 Step 0b-2 的常設授權，才算完成。未拍板不得自行結案，等待期間保留原時間鎖、不刷新。使用者明確取消本項 review → 精確移除自己的 marker 後停止。Trial「沒出題」型 KILL 的合成案例規則照上文執行。本題完成仍不等於獲准開始下一題。拍板完成後接 Step 2 第 0 點。

## Step 2: 結案執行

**中斷對帳（僅 Trial）**：若續辦、工具失敗或結果不明，先停寫，重讀本項總表、明細、封存與索引。分別回報實際狀態，讀不到標未知；不得從退出碼推斷沒寫入。以原拍板、證據副檔的當項原文和 `slug + started` 核對，不憑同名認定。證據不足、重複或矛盾就保留現場交回，影響原決定才重問。

- 仍要修改明細、封存或總表：先核對總表原文（只排除時間鎖）與拍板依據一致，依 Step 1 確認認領；已換手就停。新接手者另依 Step 1 認領取快照，不沿用前手的鎖。通過下方第 1 點才續辦未寫的部分。
- KEEP／KILL：追加前先比對完整結案 H3、決定及原試用紀錄。唯一相符就不重複追加；總表仍在才驗權後 `close`。總表已移除且封存相符，直接逐欄核對該筆索引，缺行才補，再跑 `reconcile`；不等 `[index-pending]` 才查。對帳通過前不搬資源、不報完成。
- 延輪／改題：逐字比對本次已搬舊行與順序，並核對改題建議及理由；不按全檔同文去重。明細已存就不重寫。若總表已符合拍板日期、唯一新紀錄及釋鎖條件，核對明細和交接證據後續辦，不重跑 `extend`。

0. **顧問停點（僅摩擦）**：如果本題是摩擦檔且使用者已回完拍板表，就在第 1 點所有權 gate 與任何來源修改前讀 `~/.claude/references/advisor-checkpoint.md`，照它算訊號，過門檻才問一次，使用者回覆後接第 1 點；沒過就直接接第 1 點。等待期間保留原時間鎖、不刷新。Trial 與失敗模式批次跳過本點，直接接第 1 點。
1. **寫入前所有權 gate**：
   - Trial：拍板後、改明細或封存前，執行 `python3 hooks/trial-writeback.py validate --snapshot <Step 1 原快照>`，唯讀重驗原文、認領者與期限。快照缺失、內容有變或驗證失敗就停止寫入、回報並重新核對；不得另取現況套用原決定或手動覆蓋。先前已有寫入或結果不明時接「中斷對帳」。下列 `extend`／`close` 必須沿用這份快照，寫回時工具會再驗一次。
   - 摩擦：重新讀該檔第一個 `## 待折` 段的完整 marker。

   marker 仍有效且 `session=$CLAUDE_CODE_SESSION_ID` 才能落檔。摩擦路徑的每次重驗都執行 `friction-review-state.py validate --snapshot <snapshot-path>`，不自行重寫 marker parser；marker 已到期即失去所有權，候選仍存在時回到 Step 1 重新競爭。marker 已消失、缺欄、owner 改變、同段多 marker，或排除 marker 後的待折／休眠原文快照與認領時不同 → 停止落檔並回報，不能用先前讀到的副本覆蓋。摩擦 approved 另在來源修改前重驗一次；來源修改／測試完成後、結案寫入前再重驗一次。後一次通過後，必須把本檔全部拍板項目（含待折段與 `close-dormant`／`wake-dormant`／`update-dormant`／`dormant-to-company-pending` 等休眠段操作）組成一個 operations JSON 陣列，交由 helper `transform --snapshot <snapshot-path> --operations '<json>' --release-lock` 在同一次檔案寫入完成批次搬遷／狀態更新，最後才移除自己的 marker；不得逐筆呼叫 transform 或先改待折／休眠段再用舊快照驗自己的改動。失敗時保留來源改動證據並停止寫 friction-log，交下一 owner 對帳，不強行結案。
2. **Trial 落地與釋放**：KEEP／KILL 照 active.md 檔頭「結案 SOP」逐步跑；第 2 步先依「中斷對帳」排除重複封存，確認封存主檔已追加後，移除總表該段只用 `python3 hooks/trial-writeback.py close --snapshot <原快照>`。失敗或無回覆就接「中斷對帳」，不盲目重試。延輪／改題先依 active.md 檔頭「開場建議」比對下一輪問題、判定條件與已知爭議；沒變就沿用建議，只延期或增加樣本不重判。若改題，在釋鎖前把建議及理由寫入同筆 detail 或撤成待補，再接下方兩步。KILL 清理清單逐項回報「做了 / 沒做 + 證據」。確認總表該項已移除後，立即接 active.md 結案 SOP 的索引 append 步驟：缺行才用共用 `ledger-index.py append` 寫 `archived.index.md`，再跑 `reconcile` 確認差異 0。append 失敗時該 entry 必須留下 `<!-- [index-pending] -->`，當回合明報錯誤與標記位置，停止後續資源搬遷，不得把 trial 報成已完成。若結案（KEEP／KILL）trial 的 detail 檔含明確 GitHub `owner/repo`（排除一次性對照沙盒，如標註「非長期安裝工具／不裝入日常環境／隔離探路」者），在 `archived.index.md` 對帳通過後必須用讀者自備的本機工具登記專案處置。未接好、隱私檢查失敗或無法確認寫入時，保留已封存和已入索引的結果，回報缺口，不盲目重寫，不能宣告結案完成。登記專案、處置、封存位置及日期（`KEEP` → `keep`；局部抽取機制並歸檔本體如 `MERGE` → `extract`；`KILL` → `reject`；若該 trial 原本在本機專案紀錄中有對應命名 `frame` 則加傳同一 `--frame "<frame>"`，否則預設 `*`；如需附公開顯示理由可加單行純技術 `--reason`，禁止含本機路徑或私人詞彙）。
   🔌 接線點：試用結案的專案紀錄 — 見 WIRING.md
   1. 從 Step 1 原快照讀取本項原文與所有舊 `- review-log:` 行。有舊行時，將它們按原順序逐字附加到已核對身分的 `detail` 檔末歷史段，段名依 active.md 檔頭「格式與時間鎖規範」，已存在就續寫該段。需搬舊行但明細缺失或身分不符時，回報 `detail-missing`／`detail-mismatch`，保留總表原文並停止本項。若上次寫到明細後中斷，先核對已保存的原文再續作，避免重複追加。
   2. 確認明細已保存舊行後（無舊行亦同），只用 `python3 hooks/trial-writeback.py extend --snapshot <原快照> --review '<YYYY-MM-DD 及要保留的尾綴>' --log '<本輪日期與單行原因>'`。工具重驗本項原文、認領者和期限，在同一次精確修改中更新日期，用唯一一行新 `- review-log:` 替換舊行，並移除時間鎖與本項的 `review-handoff`（如有）。失敗或無回覆就接「中斷對帳」，不盲目重試。
   有 `review-handoff` 的 trial 在落地前先確認同一證據 H2 已從 `evidence_state=checkpoint` 升為 `evidence_state=frozen`。KEEP／KILL 的 active entry 整段搬走時不得把指針帶進 archive；延輪／改題要把 `review-handoff` 與自己的 marker 在同一次精確修改中移除，並由 `review-log` 留下 frozen 證據檔路徑。checkpoint 尚未 frozen、指針仍殘留或另建第二份 evidence 檔，都不算完成。
   Trial 寫回後，在本輪既有證據副檔記「是否切模型／是否重找材料／是否返工」，各附可觀察來源；看不到就寫「未觀察」。不另跑第二份 review，不把合成測試當自然成效。若本次結案（KEEP／KILL）的 trial 對應 `~/.claude/references/failure-mode-taxonomy.md`「累犯決策紀錄」區現行 `status=open` 列的 `ref=<trial-slug>`，同步於該決策區追加一行 `YYYY-MM-DD | <Fn.m> | closed | ref=<trial-slug> | <結案結論>`，避免關聯細項在 trial 結束後永久停留在 `open` 消音（若屬實作 worker 自檢 trial 且決定續留自檢，須走延輪更新複查日；轉為常設自動檢查／hook 結案時照標 `closed`）。
3. **失敗模式落地**：不經所有權 gate（沒有鎖）。個案例外行逐行重讀確認仍無尾碼，再用 Edit 在該行行尾加 `[reviewed YYYY-MM-DD <處置>]`（可附單一 `probe=<Fn.m|none>`）；處置是「改問句」時同一次改探針表該類的問句（保留原 `[Fn.m]` 編號）、「升格」時在 F7 之前新增一類並補問句，日常個案消費只動探針表這一檔。若有拍板累犯升級候選，重讀探針表「累犯決策紀錄」區後用 Edit 於 `## 案例登記` 分隔線前追加一行五欄決策列 `YYYY-MM-DD | <Fn.m> | <open|deferred|closed> | ref=<trial-slug 或 ticket 或 N-A> | <一句決策與理由>`：拍板開立改善案（`status=open`）時，`ref` 必須填入對應新建 `trial`（照 `active.md` 登記到期複查日，記錄觀察窗適用單數與初版再犯單數）或待落地票識別碼，並依核准範圍執行對應修改與驗證；拍板暫緩（`status=deferred`）時 `ref` 可填 `N-A`；先前 `status=open` 綁定的待落地票已核實完成落地時，同樣追加一列 `status=closed` 解除消音。
4. **摩擦落地與釋放**：逐群執行拍板。
   - `approved`（個人側）：先完成來源修改與驗證，再把每筆原始項目全文搬到第一個 `## 已折／已否決` 段；分群只用於提案，不用短標識取代原文。
   - `approved`（公司側）：只產出已拍板的修改清單與驗收條件，並在每筆原文同一行加完整狀態：`[pending_implementation proposal_source=<...>; user_decision=approved@<...>; implementation=N-A（等待公司側落地）]`。原項目留在 `## 待折`；摩擦待折掃描不再計入、下次 `/trial-review` 只追蹤落地證據，不重新拍板。拿到真實 commit／path 後才替換 implementation、移除 pending 標記並搬到已折段。這是「已拍板、未落地」，不計實際折入。
   - `rejected`：不改來源，把每筆原始項目全文搬到 `## 已折／已否決`。
   - `superseded`（已由既有 commit／上游修好、目標機制已退役或重複項）：不改來源，把每筆原始項目全文搬到 `## 已折／已否決`，`user_decision=superseded@<timestamp-or-message-id>`、`implementation=already-fixed:<ref>|retired:<ref>|duplicate-of:<ref>`。
   - `dormant`：不改來源，原文全文搬到 `## 休眠` 段並在同一行補 `[dormant since=<YYYY-MM-DD>; wake-when=<一句話>]`；**不寫 `user_decision`、不寫 `proposal_source`／`implementation`**，也不得在任何統計裡計為已處理或已折入。休眠段不存在時先補上該標題再搬。休眠項經批次重審結清、重開、更新 `wake-when` 或公司休眠轉待落地時，一律走 helper 對應動作（`close-dormant`／`wake-dormant`／`update-dormant`／`dormant-to-company-pending`）。
   - `pending`（僅限使用者表示這次沒空細看）：原文留在 `## 待折`，不加拍板狀態、不搬段。
   - 個人側 `approved`、`rejected` 與 `superseded` 的每個移動項目附同一行歸因紀錄：`proposal_source=<anchor:duplicate-2|trial-review:file-3|dormant-retriage|user>@<session-id>; user_decision=<approved|rejected|superseded>@<timestamp-or-message-id>; implementation=<commit|path:line|already-fixed:<ref>|retired:<ref>|duplicate-of:<ref>|N-A>`。`trial-review:file-3` 只在本次候選是由單檔門檻送進 `/trial-review` 時使用；提醒有顯示但本項由別的路徑提案，不得冒記。
   - 所有群組完成後由 helper `transform` 精確移除自己的 `friction-review-lock:v1` marker；即使仍有 pending 項也要釋放，等待未來再次達門檻或被點名。既有 `pending_implementation` 取得真實 implementation 要結案時，也必須先重新認領同一摩擦檔並通過完整所有權 gate，不得無鎖搬遷。

**完成判準**：每個拍板項都能對出所有權 gate、使用者決定（自辦題是 Step 0b-2 的常設授權）與落地證據；trial 延輪／改題後，總表恰有一行新 `- review-log:`，舊行與明細歷史段新增的行逐字相同、順序一致；trial 結案／延輪不殘留 trial marker，摩擦檔不殘留 friction marker；個人側 approved 有真實 implementation，公司側 approved 保持待折並明標等待落地，rejected 為 `N-A`，pending 未被搬動。無 silent skip。完成本步才接 Step 3 Self-Verify。

## Step 3: Self-Verify（mandatory — 結案檔案落地後、總結呈報前）

派一個 verify subagent 驗**檔案面**（對話面的四件套品質由使用者當場把關、不重驗；自辦題使用者沒看過，由 R7 對判定條件）。

Dispatch 規格：

- `Agent` tool、`subagent_type: routed-judge`（需讀 active/archive 與任意 friction-log、重算段落狀態並判歸因證據，已超出 routed-mech 的完整輸入／固定輸出邊界）
- description 固定含 marker 字串 `skill-verify:trial-review`（採用率統計 grep 用，不要改字）
- prompt 給本次處理清單：trial 名＋拍板結果（KEEP/KILL/延輪，自辦題標「自辦」）、摩擦檔路徑＋各群組結果（`approved`/`rejected`/`superseded`/`dormant`/`company-pending`/`pending`），以及失敗模式處理明細（含 Step 0b 預跑自動歸檔行、人工處置行與累犯決策列變動）+ 下方 template 全文

Verify prompt template（原文嵌入、`{items}` 換成本次 trial 與摩擦處理清單）：

```
你是 adversarial 合規審查員。本次 trial review 處理了：{items}。
檢查檔案面是否照規矩結案。偏置是「找違規」：無法確認有遵守就判 FAIL。

逐條檢查（每條回 PASS / FAIL + 一句證據引述）：

R1【搬遷完整】結案項（KEEP/KILL）在 ~/Desktop/projects/.claude/trials/active.md 已無對應 H2、其新格式 detail 長段或 legacy 段在 archived.md 檔末找得到完整內容？延輪項仍在 active.md，且 H2 括號日期與索引欄位仍有效？

R2【verdict 段結構】archived.md 新段開頭是否為 `### ✅ [結案 YYYY-MM-DD · <一句結論>]` 標題、且含 verdict / 數據 / 結案動作內容（對照 archived.md 既有 semble 段的五段範式，缺常規段落需有說得通的省略）？

R3【KILL 清理落地】KILL 項 entry 內列的 install 接點（hook / settings / workflow / skills 檔案），用 grep 抽驗至少 2 個路徑確認已移除或還原；resource 資料夾（~/Desktop/projects/.claude/trials/<name>/ 或 ~/.claude/trials/<name>/）已搬到對應 archive/。本次無 KILL 項 → 回 N/A-PASS。

R4a【session 級釋放】本次 KEEP／KILL 的 archived 段與延輪後的 active 段都不得殘留 `trial-review-lock:v1`，且本次動過的段落已照 SOP 搬遷或更新。本次無 trial → 回 N/A-PASS。

R4b【檔案級 ledger 乾淨】active.md 整檔不存在「已拍板結案但還留著」的殘段（`### ✅ [結案`、`[CLOSED]` 等 verdict 標題仍留在 active.md）。本條沒有逃生口、不論本次有無 trial 都要查；違規段不屬本 session 認領範圍時回 FAIL 並點名該段，回報但不代修。

R5【摩擦紀錄一致性與歸因】個人側 `approved`、`rejected` 與 `superseded` 的每筆原始項目全文是否位於第一個 `## 已折／已否決` 段，`dormant` 項目是否位於 `## 休眠` 段並具合法 `[dormant since=YYYY-MM-DD; wake-when=…]` 且未夾帶 `user_decision`／`proposal_source`／`implementation`，`pending` 與公司側 `[pending_implementation ...]` 是否仍在第一個 `## 待折` 段？個人側每個已移動項目，以及公司側每個待落地項目，是否都有 `proposal_source`、`user_decision`、`implementation` 三欄；個人側 `approved` 的 `implementation` 可定位真實改動、`rejected` 為 `N-A`、`superseded` 標明 `already-fixed:`／`retired:`／`duplicate-of:`；公司側 `approved` 是否為 `N-A（等待公司側落地）`、掃描不再計入且未被誤算折入？已折標題是否已正規化、檔案不得殘留 `friction-review-lock:v1`。本次無摩擦 → 回 N/A-PASS。
R6【失敗模式消費一致性】本次處理的每一筆登記行（含 Step 0b 預跑自動歸檔行）是否恰好帶一個 `[reviewed YYYY-MM-DD <處置>]` 尾碼（預跑自動結清行須帶單一 `probe=<Fn.m|none>`、`mode=auto-verified|auto-accepted` 與具體斷言／驗證或既有風險接受指針，人工結清行不含 `mode=human`，`Failure-miss` 人工處置在「改問句／升格／不改」三者之一、`Acceptance-miss` 有一句具體處置）？若有拍板累犯升級候選或關聯 `open` trial 結案，「累犯決策紀錄」區是否已追加合法五欄決策列（`open` 列的 `ref` 不得為 `N-A`、結案已補 `closed`）？除非本次有使用者明確拍板核准的累犯改善案，否則探針表以外的檔案（to-tickets／implement／pr-review 流程檔）是否零改動？案例登記區與累犯決策紀錄區行數是否均只增不減？本次無失敗模式候選且預跑零自動歸檔 → 回 N/A-PASS。

R7【自辦符合授權】每個標「自辦」的 trial：延期的，是否只改日期與紀錄，寫下的下輪標準是否跟現行標準一致（明細原文，使用者上一輪改過的以改過的為準；不符就寫 FAIL，並註明「只錯在標準文字」或還錯了什麼）；轉事件驅動的，歷史紀錄是否真的連兩輪沒出題；留用的，明細檔原本寫的判定條件是否逐條對得到證據副檔這輪的事實。明細有 `review-owner: human`、上一輪寫了要先問使用者、或條件沒達到卻留用，一律 FAIL。本次無自辦題 → 回 N/A-PASS。

輸出格式（固定，最後一行必須是 verdict 行）：

R1: PASS|FAIL|N/A-PASS — <一句證據>
R2: PASS|FAIL|N/A-PASS — <一句證據>
R3: PASS|FAIL|N/A-PASS — <一句證據>
R4a: PASS|FAIL|N/A-PASS — <一句證據>
R4b: PASS|FAIL — <一句證據>
R5: PASS|FAIL|N/A-PASS — <一句證據>
R6: PASS|FAIL|N/A-PASS — <一句證據>
R7: PASS|FAIL|N/A-PASS — <一句證據>
VERDICT: COMPLIANT | VIOLATIONS: <R 編號逗號列表>
```

結果處理：R1–R7 無 FAIL → 總結末尾附「🔎 self-verify: COMPLIANT (8/8)」；R7 FAIL → 延期題而且只錯在標準文字（該延期、沒改到別的東西、也沒命中 Step 0b-2 的照舊問條件），就把那段改回現行標準，延期照算，不問使用者，「已直接辦」表註明改過；其餘一律把那題改回自辦前的狀態，留給使用者決定；R4b 因他 session 殘段 FAIL → 不代修，總結附「🔎 self-verify: R4b 他 session 殘段 <段名>、未代修」並照常結案；其餘任一 FAIL → 先修再總結，總結只留一行「🔎 self-verify 抓到並已修正：Rn」，修正過程與技術解釋寫進證據副檔；agent error → 標「🔎 self-verify: SKIPPED (agent error)」不靜默省略；政策禁派 Agent（system prompt 出現 `Do not call the AgentTool unless the user requested it` 一類禁令）→ 改由 main 依同一份 rubric inline 逐條判，總結照常標 self-verify 行並加註「inline 執行」，降級原因與逐條判定寫進證據副檔。降級只換執行者、不換標準：R1–R7 每條仍要判、仍要附證據句，判不出來標 FAIL，不得整段省略或改標 SKIPPED。

## Step 4: 總結

總結只留三件（加全場收尾時的公司側條件式提醒）：**處置結果表**（trial 的 N 結案 / N 延輪；摩擦的 N 折入 / N 否決 / N 已失效或重複 / N 休眠 / N 保留待折 / N 已拍板待公司落地；失敗模式的 N 預跑自動歸檔 / N 改問句 / N 升格 / N 不改或不動 / N 累犯立案 / N 累犯暫緩 / N 已被別的 session 處理；N 時間鎖跳過 / N marker 損壞）、**剩餘狀態一行**（最近的下個 review date、仍過門檻未處理的摩擦檔數、待落地 implementation 數）、**要拍板的題**（沒有就寫「這則要你做的事：0 件」；非空時照下一段辦）。若本輪已處理完最後一個可處理候選（不再接下一題），必須執行 `python3 ~/Desktop/projects/.claude/hooks/friction-review-state.py company-summary`：輸出非空時原樣附在總結末尾（呈現公司側待開 PR 與未審待決總數、各 repo 整體分布、上次處理時間，以及去 `~/Desktop/work/acme` 開 session 說「來處理摩擦」的指令）；輸出為空（0 項公司側待處理）則不顯示。技術解釋與證據引用寫進證據副檔，總結不展開。使用者常在此追加「順便…」要求（改成 command、記 memory、清資料）——照辦即可，不屬本 command 範圍。

**總結夾帶新拍板題時比照 Step 1 三行入口**：總結不是純結案回報、帶了要使用者當場決定的新題時，該題固定先補兩件再列選項——(1) 一句「這個 trial 在驗什麼」重新鋪底，不要求使用者回頭翻同輪前文；(2) 每個首次出現在聊天的內部代號（機制名、`fail-open`／`skip` 這類行為名、counter、命中率欄位）當場附一句白話註解，同一輪稍早解釋過不算。理由是總結往往是使用者唯一細讀的那一則，省掉這兩件會讓他在看不懂前提的狀態下選項目。「總結不展開」管的是證據與技術解釋，不管這兩件。

**使用者授權其餘自決時，「本人親看」的題照樣逐題拍板**：使用者在拍板點說「其他你自決」這類話，把題目分成照推薦自決與留給他兩批時，detail 檔頭 `review-owner: human` 的 trial 一律放進「留給使用者」，不併入自決。判斷只看這個欄位：不因證據齊全、可逆或影響小而例外，也不去解讀 `review-owner-quote` 的措辭夠不夠明確——原話只是點名紀錄，標記本身就是使用者的指示。分流結果列出時，這類題標「本人親看」。

不用問的試用照 Step 0b-2 直接辦。超過 3 題時另有 Step 0c 的分流提議。本題的停點包含強模型通知、每題的 a/b/c 拍板，以及摩擦題拍板後過門檻時的「顧問停點（動手前）」（見 Step 2 第 0 點）；除此之外不設例行選題或換題確認停點；等待任一回覆期間不預告下一題結論、不開始研究，也不取得下一題的時間鎖。收到拍板後照 Step 2、Step 3、Step 4 結完本題，若仍有候選，先檢查下一題的「強模型通知」，未觸發或使用者已回覆繼續才在同一回合直接回到 Step 1 第 0 點認領下一題，不另問是否進行下一題。沒有候選時直接收尾。

## 踩過的坑

- **不恢復例行選題與模型詢問**：一般題直接開始、每題拍板後直接接下一題；只有 Step 0「強模型通知」命中時先停。清單標籤不能代替直接通知，也不能以避免打擾為由跳過已命中的通知。
- **偵測查詢先窄後寬**（2026-07-11 首跑實證）：先用精確 pattern `grep -rl` 出檔案名單（快、輸出小），再對名單逐檔看命中行上下文判回音；不要一發寬字串全域 grep（工具名會出現在 skill 清單 / hook 文案，撈回 70KB 噪音）、不要 `grep -rh` 全文掃全目錄（2 分鐘 timeout）。
- **jsonl invoke 偵測必排回音**（2026-07-05 check-my-stack：單格式 + 3 目錄系統性漏 35%；2026-07-10 systematic-debugging：天真 grep 10 個假命中）：先用 `ccsi search` 搭配雙格式以上 pattern（`"\"skill\":\"<name>\""`、`"Launching skill: <name>"`、`"command-name>/<name>"`）定位候選 session 檔，再對命中的單一 `.jsonl` 檔讀取上下文，嚴禁對 `~/.claude/projects/` 跑全目錄遞迴 `grep`；排除 subagents/、排除編輯或 review 過該 entry / SKILL.md 本體的 session、排除 workflow script / bench / probe 模擬 session。
- **0 真實觸發 ≠ KILL**：例如，觀察期內沒有適用情境，可延長觀察，或改由事件觸發並設最後複查日期。證據足夠才判三格（沒出題 / 沒接上 / 測出沒用，見 Step 1 第 2、3 點）再選路。有適用情境卻沒啟用工具，屬於「沒接上」，不能據此判定工具無效。
- **認領不能依賴 review 中途刷新**（2026-08-05 設計修正）：CC 不會可靠記得在研究過程持續改 ledger；每次認領的 marker 只寫一次、期限由 active.md 檔頭定義，真正防舊 session 回魂的是落檔前重驗 owner。
- **active.md 超 50KB**：hook 會附 ℹ️ 提示；grep/sed 分段讀，結案時順手照 SOP 搬遷瘦身。
- **提醒送達不等於消費**（2026-08-13 friction-loop-protocol review）：摩擦待折掃描只把過門檻檔案送進 `/trial-review`；只有具體提案、使用者拍板、來源改動與歸因紀錄都落地，才算 consumed／折入。`proposal_source` 記提案入口，不冒稱心理因果。
- **補刀範圍要蓋到收尾**（2026-08-18 第二輪）：第一刀只改逐項呈現，Step 4 總結沒動，08-17 兩次跟丟都落在總結／跨項分界面；密度規則要同時蓋逐項、總結、跨項分界三個面，漏哪面就從哪面復發。**2026-09-13 總結面原樣復發**：同輪第三則訊息夾帶新拍板題、零鋪底、代號裸用，使用者叫 `/wait-what`；當時只有逐項面寫進硬規定，Step 4 沒有對應條款。已補上「總結夾帶新拍板題時比照 Step 1 三行入口」，規則本身在 Step 4、這裡不重述。
- **缺證據不等於排除因果**（2026-11-19 三席顧問會診拆除 `friction-outcome-packet.py`）：原事件拆包只看首次 `Skill` 呼叫前後 5 則純文字、不讀工具錯誤輸出，卻規定無法證明就回 `NOT_SKILL_CAUSED` 並禁止進入修復路由，實測 89.6% 跳過且無獨特增量；改為按需就近讀原件、缺證據照實寫未知。
