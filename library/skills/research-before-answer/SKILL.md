---
name: research-before-answer
description: Use when answering a factual question about a named repo, package, library, framework, SDK, API, version, release note, deprecation, company, product, market, or person activity, or when making a current-state claim. Do not use for pure concept explanations, trivial certain lookups, multi-source deep research reports (deep-research), or tool-vs-my-stack adoption analysis (check-my-stack). Also invokable via /research-before-answer.
---

# Research Before Answer

<!-- 本檔在契約測試底下：scripts/tests/inline-verify-contract.test.sh + evals/eval.yaml + scripts/tests/{decision-table,low-confidence}-output-contract.py — 改動後先跑 contract，再跑 `cd ~/.claude/skills/research-before-answer && skill-up-run run evals/eval.yaml --output-dir ~/.claude/logs/skill-up/eval-runs`，最後用兩個 output contract 檢查該 run 的 report.json；python3 ~/.claude/commands/tests/test_skill_verify_one_shot_callers.py -->

涉及**事實**的問題預設**先查證再回答**，不要用訓練資料編。

## 觸發與來源選路

**觸發**：具體 repo／套件／SDK／API／CLI／版本／deprecation／公司／產品／人物／市場近況，或「現狀／最新／怎麼用」題（混合題先查事實再套框架）。**不觸發**：純概念／設計模式解釋。

## 來源選路：先分最新外部題與個人歷史

0. **跨本機對照的開放式研究才問 sharpen**：僅限一兩句開放式研究且**同時對照本機設定或既有專案**、本輪未跑過 sharpen 且使用者未說直接查時，先問「要不要先跑 /sharpen（唯讀查到底，再帶發現回來對齊）？我推薦跑，因為〈一句理由〉。」同意則叫 `Skill(sharpen)`，否則直查；單純外部文章／repo／單一事實／個人歷史／明確查證點一律不問直接開查。
1. 如果是最新外部事實查核或外部探索，直接接「外部工具分流」；本機 memory、wiki、session、報告與歷史收錄不作探索入口，也不作搜尋失敗的替代。
2. 如果同時問「我能不能用」，並行讀目前帳號、設定或即時資格回應；「我的」不因此觸發個人歷史檢索，外部現況與本人資格分開舉證。
3. 如果是個人歷史、既有決策或經驗回顧，接「個人資料層」；混合題僅回顧部分查本機。

### 個人資料層（只用於歷史／決策／經驗回顧）

- 並行查 `~/.claude/wiki/` 與 `~/.claude/memory/`（用既有散文／session 檢索路由；問目前機器／setup 讀即時設定，不走本段）。
- Memory 採動態兩層索引（`MEMORY.md` → `_index_*.md` → 具體檔，1 行摘要夠判就別展開全檔；規則見 `feedback_memory_cluster_maintenance.md`）。寫／改 wiki entity 前讀 `~/.claude/wiki/_schema.md` 並 grep memory。

### 外部工具分流

| 問題類型 | 工具 |
|---|---|
| SDK／library | [即時文件查詢](/WIRING.md#即時文件查詢)。若 `DOCS_RESOLVE` 或 `DOCS_QUERY` 仍是安裝標記或工具不可用，回報未接線，不送出。接好後只用公開問題，先查套件與發行者，再用取得的識別碼查文件。核對指定版本和原文版本，附出處與適用範例。版本不符或資料不足就標明未驗項目。 |
| GitHub repo／issue／PR | `gh` CLI |
| 套件／市場／人物／公司 | registry search、WebSearch、讀者自備的搜尋服務 |
| X／Twitter 熱點或帳號探索 | 🔌 接線點：非官方內容抓取 — 見 WIRING.md |
| 深度多輪研究 | `Skill(deep-research)` 或 `Workflow({name:"deep-research-paced"})` |

如果需要 TikTok 資料，或 YouTube 逐字稿／留言、Reddit 單篇留言的既有路徑失敗，就先讀[社群資料查證](references/social-checks.md)。僅使用讀者已同意的接線，未接好或無法確認報價為零就不送出，不改用付費接口。

### 搜尋 layer：同 query 配對 LCU Google SERP + WebSearch

main 與 `parallel-search` 受 `~/.claude/hooks/websearch-parallel-enforce.sh` 強制（其餘 fan-out subagent 豁免）：
1. 先用 `mcp__lcu__js` 建分頁導航 `https://www.google.com/search?q=<URL-encoded query>` 並讀回真實結果（只印 URL 不算；失敗停止回報，不自動啟動 OBU、Cua 或 Agent Chrome）。
2. 確認無 `isError` 後，在**下一則訊息**以相同 query 呼叫 `WebSearch`（1 次 nav 給 1 張同 query ticket；被擋不扣 ticket；同 query 重跑 WS 需補新 nav）。
3. 比對兩邊結果並只關自建分頁。

派單筆配對搜尋可用 `Agent(subagent_type:'parallel-search')`（並列回原始結果不合成）；若當前 runtime 無 `WebSearch` 則改由呼叫者以現有搜尋 API 配正式 LCU，後端無正式 LCU 時用原生 subagent 或停報，禁 Bash shared-client 假造。

### URL 內容抓取

`WebFetch` 經小模型改寫非原文，**只做導航**（找連結／確認頁面在），要讀正文或引用數字／日期／原句必抓原件存檔再 Read（長文先 `grep -n '^#'` 分段讀）。4xx/5xx、403、亂碼、`<200` 字或 JS 殼頁**強制 fallback**，禁直接回「抓不到」。

按頁面類型走唯一路線：
🔌 接線點：非官方內容抓取 — 見 WIRING.md
- **需登入／視覺／互動／SPA 或上述皆不足**：升 `mcp__lcu__js` 建任務分頁導航（SPA 先等實質內容就緒再讀回）；遇 CAPTCHA／登入／核准照權限邊界回報。LCU 不可用即停報，不改走 OBU／Agent Chrome，不把連線失敗當不存在。官方原生 Markdown 直讀；既有日報／workflow 批次腳本維持原路。

### 執行模式

- **淺題**：搜尋只找候選 URL，找到後必接「URL 內容抓取」讀原頁；瀏覽器不可用改走替代抓取工具／`gh`／registry，禁退成只剩 WebSearch 摘要。
- **深題**：派背景 subagent（`run_in_background: true`）等通知再 merge，禁 `sleep` 輪詢或讀未完成輸出檔。
- **外部搜尋受阻或沒答案**：已有 URL 接抓取，否則換外部來源類型；仍受阻報缺口，不改查本機歷史收錄，不把未找到當不存在。
- **混合題**：外部現況、本人資格與個人歷史分開查並分開標出處。
- **事實與解讀分層**：回答同時包含查證事實與概念說明／推估建議時，用段落或明確標示（如「以下為概念說明／建議」）區分，不把無來源解讀與帶連結事實混寫在同句，也不把官方連結直接掛在個人判斷上偽裝成文件背書。
- **「對你的意義」（研究工具／文章時）**：具體答 (1) 借鑑哪點、落在使用者現有哪個具名機制；(2) 過去是否遇過該問題（查了附出處、沒查標「未查」）。
- **多步研究結尾（≥2 次第一手查證或比較／推薦）**：末段加「行家還會看的」1–2 條（每條一句為什麼），只提示不擴查；單一事實不加。

成稿後接「交付前 inline 自查（R1–R3）」。

## 交付前 inline 自查（R1–R3）

送出前對**每個**決策級主張逐條自查：

- **R1 有真的查**：本回合至少一次第一手查證 tool call（網頁原件抓取／瀏覽器／`gh`／registry／即時取得的文件原文，個人或本地現況可用權威檔案的 Read、git／CLI 原始輸出）。**WebSearch、SERP 與 `x-search.sh` 預設 Grok 只算找候選 URL，不算原件**，僅有摘要時前置 ⚠️ 並註「僅搜尋摘要（來源：<URL>）」。nested agent 須帶回真實 tool evidence，禁憑訓練資料作答。
- **R2 答案附出處**：每個改變決策的主張（推薦、排除、排序、decision table 每一列、取捨句）須於同句或緊鄰行附可追溯指針（文末清單僅補充），無指針者刪除或標「未驗證」，且不得拿來推薦或排除方案；總結句若僅重述同篇正文或決策表已逐項舉證的同一結論，且未擴張範圍、推薦強度、條件或新增理由，免重複附指針（價格、版本、日期、數字等硬事實與正文首次提出之依據仍須就近舉證）；結尾純提示不擴查的「行家還會看的」不屬決策級主張，免附出處；基於已舉證前提提出的推薦或概念解讀，不要求來源原文逐字說過該推薦，但須明標為推估／建議且只依附已驗證前提。memory／文件對環境、執行或採用狀態的轉述僅支持「曾記載 X；現況未驗證」，讀權威檔支持配置現況但不自動證成已載入／採用，缺哪層標哪層未驗證，僅引記憶或狀態轉述宣稱現況已接入／已採用者 R2 判 FAIL。比較題先算頁內可算值再明說缺邊。anchor：❌「發布了…（文末）來源：MacRumors」／✅「gpt-6-sol 2026-09-22 發布（⚠️ 僅第三方轉述：MacRumors https://…）」。
- **Decision table 固定形狀**：凡推薦或排除方案的表格必含欄名逐字為 `來源` 的獨立欄，每列在 `來源` 欄用「取捨 claim → URL／文件／指令輸出」逐項對應（本機檔案連結須帶 `file://` 前綴，禁寫裸路徑）；含未驗證項原位標「未驗證（不得影響判斷）」；任一決策列 `來源` 空白不得交付推薦。
- **未知不是反證**：無證據不能改寫成「因此不選 X」，僅原位標「未驗證（不得影響判斷）」；混合句拆開，判斷只引用已驗證部分。
- **R3 查答一致**：僅核查決策級主張與實質事實是否對齊實查、未覆蓋區間不作推薦理由、跨來源合併身分須有共同 identifier。事實前提須有據，推薦推理與預期效果可自已驗證前提推估但須明標推估、不得冒充實測或拿未查證限制排除方案；單純交代本輪工作範圍、未承擔授權約定、驗收、正式狀態或無副作用保證的句子，不要求額外前後狀態快照（與材料矛盾仍判 FAIL）。機制／trial 判定對照 `observed metric → target outcome → attribution`（僅 proxy metric 寫「目前無法判定」）。nested agent 的「找不到／只適用 X」原樣保留進最終答案。
- **R4 信心標記**：數字、倍數、比較語或是非判斷若僅來自第三方轉述、4xx／截斷、SERP、對象自稱無方法論，或官方頁未明示提問指定的地區／幣別適用範圍（例如問美國價卻僅顯示裸 `$`、未標地區或 `USD`）→ 當場前置 ⚠️ 並同行註「未經官方確認（來源：<可點 URL 或指令>）」（未明示地區／幣別一併點明，不靜默改寫成 `US$` 等確定值；第一手 CLI 輸出免補 ⚠️）。anchor：❌「（宣稱 60–80%）」／✅「（⚠️ 60–80%，未經官方確認，來源：README https://…）」。
- **高危句行內抽驗（送出前精簡自檢）**：送出最終回覆前，額外把稿內兩類高危句逐句抽出對照本回合實際讀過的原件（`Read`／抓取檔／工具 schema）：(1) **排除理由句**（宣稱「不選 X／無法做 Y，因為需要某權限／綁定某條件／工具只支援 Z」），確認原件真有該限制，未把「保證錄取／支援」過度外推為「僅限／綁定」；(2) **具體數字與檔案行號句**（檔案 `:N`、條目 `#N`、金額／額度／覆蓋率），確認條目編號未混寫成行號且數字與原件一致。對不上的句子當場補查、收窄或刪掉，不得留作排除理由。
- 任一條不過即補查／補指針／收斂宣稱，修不了明寫「未驗證」「低信心」。
- **寫給人看**：R2、R4 要的是使用者看得出「這點有根據」或「這點是對方自己說的」，固定字樣不是目的。同一來源在一段裡附一次連結就夠；廠商自稱可以寫成「官方自稱 5 分鐘開好」，不必每句掛 ⚠️。完成後接「抽樣 dispatch verify」。

### 抽樣 dispatch verify（決策級輸出才跑）

答案含決策級 verdict（KILL／採用／重啟／值得否／列選項拍板）且命中任一高風險形狀時觸發：

1. 本回合 ≥3 次第一手查證（含權威 Read 與 nested agent 真實 tool evidence）
2. decision table／兩個以上替代方案比較，要推薦或排除其中一項
3. 用 proxy metric 判斷機制／trial 的 target outcome
4. 用未直接量測的成本、風險、cleanup、延遲等定性理由排除方案

按回覆內容判斷是否屬決策級 verdict：單純回報進度數據、確認是否續跑既定下一步或挑選下一道試題免派；若在過程中已建議採用／淘汰工具、改變選型或停止原路線，且命中任一高風險形狀，仍須派。

成立 → 交付前派 `Agent(subagent_type: skill-verify-auditor)`（description 含 `skill-verify:research-before-answer`）：prompt 內嵌完整 draft＋逐字照抄當次讀取的 R1–R4 原文與下方「FAIL 門檻」（禁自行縮寫遺漏例外或邊界），並確保草稿所引證據檔均列入允讀清單，CLI 證據必先落成副檔並附可 `Read` 的路徑，行號有就附、缺了不算違規（查證時 `tee` 落檔，事後才由 caller 投影該筆 `tool_result` 存檔；禁只貼自述摘要或只說「本場指令輸出」）；draft 過長改走快照檔（`chmod 400`＋三行標頭 `AUDIT_INPUT_MODE: FILE_SNAPSHOT`／`SNAPSHOT_PATH`／`SNAPSHOT_TOTAL_LINES`＋內嵌 R1–R4，收件核對 `READ_RANGE: 1..<N>`）。要求逐條 R1–R4 單行 PASS/FAIL＋引述，最後一行只能是 `VERDICT: COMPLIANT` 或 `VERDICT: VIOLATIONS: <R 編號>`（任一 FAIL 時，即使最後一行誤寫 COMPLIANT 也按 VIOLATIONS 處理）。**本回合只有一次 auditor 額度**，不得重派，也不得用 SendMessage 續問同一個 auditor。四態收尾：

- `COMPLIANT`：全 PASS → 直接交稿。
- `FIXED_AFTER_AUDIT（R#）`：任一 FAIL 且已修 → 逐處對材料，成立的才改，把 draft 改好再交（auditor 指錯的不照改，也不為此加註解）；證據副檔有的話，在裡面記這個狀態並寫「未經第二次獨立稽查」。
- `FAILED（R#）`：任一 FAIL 且修不掉 → 停止推薦，**把不實或佐證不足的主張從 draft 刪除或收窄**，僅交已驗證事實，並用一句白話說哪一點沒查到。
- `SKIPPED (agent error)`：auditor 錯誤／逾時／格式錯 → 照發，結尾一句「這份沒經過第二次檢查」。

**使用者只收一份改好的完整答案**：等 auditor 回件、改完 draft 才輸出，等待期間不先貼草稿、也不貼「稽核中」。更正直接改進內文，不另發補充或「之前說／現在說」（那是更正使用者已經看過的內容時才用）。聊天不寫狀態代碼、規則編號、`self-verify` 或「稽核後」；使用者看不懂，也不能拿它做什麼。

**FAIL 門檻**（跟 R1–R4 一起逐字照抄給 auditor；兩者衝突時以這段為準）：
> 只有會讓使用者相信錯的事、或做錯決定的，才判 FAIL：
> (a) 跟來源矛盾：數字、對象、狀態、日期寫錯，或把來源沒有的寫成有。
> (b) 說過頭：沒查過的當事實寫，漏掉關鍵限制或樣本範圍，因果或適用範圍外推，而結論或推薦用得到它。
> (c) 推薦或排除所靠的事實，在允讀材料裡找不到支持。
> 內容在材料裡有依據，只是缺連結、連結放得遠或指錯行、沒用 ⚠️ 或固定字樣、建議沒加「推估」二字 → 判 PASS，句尾寫「格式：…」，不列入 VIOLATIONS。
> 拿不準時想一件事：使用者照這句話去做，會不會吃虧，或會不會記住一件錯的事？會就 FAIL。
> **每一處都列出來**：先把草稿裡的數字（連同它在數什麼、樣本範圍）、「沒有／只有／全部／已經」這類斷言、因果句、推薦與排除理由逐句對材料，再下判定。同一條規則有多處就寫在同一行、用「；」隔開，不只挑一處，也不因為已經找到一處就停。

audit 後不得新增或改寫推薦理由（可依 finding 刪除、收窄原理由或撤回推薦，禁止引入未審過的新理由維持原推薦）。未觸發則停在上段 inline 自查。

## 記憶升級與歷史參照

- **寧可多搜一次，不要編**；學到 non-obvious pattern 主動提議升級 wiki entity（點頭才寫）；可隨時手動 `/research-before-answer`。
- 修改本 skill 規則前讀 [references/pitfalls-history.md](references/pitfalls-history.md)。
