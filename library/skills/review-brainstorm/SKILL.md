---
name: review-brainstorm
description: "對剛收斂出的 2–3 句初步構想平行派 6 席獨立打槍審查（涉及他人資料、對外用戶或公司共用資產時加派第 7 席沉默第三方）。Use when 初步方向已定、進 to-spec 前想多視角打槍構想，或 /review-brainstorm。Do not use for 未定形發散（brainstorm）、逐題拷問（grill-me）或完整規格審查（/review-spec）。"
---

<!-- 本檔在契約測試底下：bash ~/.claude/skills/review-brainstorm/scripts/tests/review-brainstorm-contract.test.sh -->

# Review Brainstorm

在同一個主 session 裡討論構想，模型看過完整對話過程，容易順著使用者的偏好自我合理化；而把多個打槍角度塞給同一隻 subagent，它在同一個視窗裡前面寫的字又會錨定後面的判斷。本 skill 在「初步構想剛成形、還沒花時間寫長篇 spec 前」，把 2–3 句構想假設交給 **6 隻彼此獨立、零對話記憶的 subagent**，每隻鎖死單一視角平行攻擊，活下來才進 `to-spec`。

## When to Use / Do Not Use

- **Use when**：`brainstorm` 或 `grill-me` 已收斂出 2–3 句初步構想假設，準備進 `to-spec` 寫完整規格前，使用者要求「跑 review-brainstorm」「進 to-spec 前先打槍一下這個構想」「對剛聊出來的方向做多視角打槍審查」，或手動輸入 `/review-brainstorm`。
- **Do not use for**：題目還沒定形的初期發散探索（`brainstorm`）、一問一答決策樹拷問（`grill-me`）、已寫成完整 spec／design doc 的規格審查（`/review-spec`）、或已寫好程式碼的 PR／diff 審查（`/pr-review`）。

## Process

### 1. Anchor the Hypothesis Packet（CLAIM 隔離）

從對話或使用者輸入整理出受測的 `HypothesisPacket`，只放以下四欄：

1. **Observed pain（觀察到的痛點事實）**：實際發生過什麼問題、頻率與成本（剝除理論推測）。
2. **Anchored hypothesis（2–3 句初步構想假設）**：打算做什麼機制、誰在什麼時機觸發。
3. **Target scope（目標路徑）**：相關的 repo、目錄或設定範圍。
4. **Hard constraints（使用者已拍板的硬限制）**：使用者明確要求保留或排除的邊界。

**CLAIM 隔離限制**：`HypothesisPacket` 不放入任何來源（含主 session、使用者本人或團隊背書）的正面評價、傾向、信心宣稱或辯護理由（例如「這設計很乾淨」「團隊討論三天一致認同最完美」），避免污染零記憶 subagent 的獨立判斷。如果對話還停在一句模糊題目、連 2–3 句構想假設都湊不齊，就先停下並提示先用 `brainstorm` 或 `grill-me` 收斂出構想假設再跑本流程。

Done when：`HypothesisPacket` 四欄齊備、不含任何主 session、使用者或團隊的正面評價與辯護詞，且已先依步驟 2 的「條件式第 7 席判準」判定本輪為 `6 席` 或 `7 席`（附一句可觀察依據）。完成後接步驟 2。

### 2. Spawn 6 Isolated Zero-Context Subagents in Parallel（條件加派第 7 席）

預設派出 6 隻彼此獨立、零對話記憶的 `Agent` tool（固定使用 `subagent_type: architecture-critic`、`model: opus`；不設 `inherit` 以固定審查模型基準、避免隨主對話模型浮動）；若命中下方「條件式第 7 席判準」，則本輪納入 Seat 7（共 7 席）。**派發前分批與隔離規則**：先在首批送出前一次**事前定稿全部 6 席（或 7 席）的獨立 prompt**（不得等前批回傳結果後才撰寫補派 prompt，避免主 session 看過前批意見而破壞零記憶隔離）；再依 `~/.claude/references/subagent-routing.md`「背景 subagent 並發上限」現場讀取 `CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS`（未設時沿執行期回報上限）並**扣除既有在途（in-flight）背景 agent 數**，於剩餘可用槽位內平行派出首批，超出槽位的席次待任一在途完成通知釋出槽位後立即補派（若可用槽位足夠容納全部席次，則在同一則訊息平行派出）。每隻 subagent 只收到 `HypothesisPacket` 與自己那 1 個專屬視角的指令，並明確禁止評論其他視角。**禁止合併席次**：即使遇到趕時間或省成本要求，也不得將 6 個視角合併塞進 1–2 隻 subagent，也不得將 Seat 7 塞進前 6 席之中（平行派出的牆鐘時間取決於最慢單席，合併成單席反而更慢且會在同一視窗自我錨定；若不願花多席成本，應直接停止本流程、不派半套合併席）：

1. **Seat 1 — Contrarian / YAGNI & Codebase Reuse（反方減法與重用席）**
   - **唯一任務**：質疑這個構想現在是否真的需要存在，並用 `Read`/`Grep`/`Glob` 搜尋目標 repo 與本機設定，找出能解決 90% 問題的既有腳本、skill、hook、CLI 或成熟套件。
   - **禁止**：不評論細節格式、不空口說「也許有現成工具」（必須給出實際搜到的檔案路徑或套件名）。
2. **Seat 2 — Cost, Quota & Token Economics（成本與配額經濟席）**
   - **唯一任務**：計算這個構想在日常運作與最壞情況（邊界放大 10 倍）下的 LLM token 消耗、API 呼叫次數、配額上限（如 429 限流與速率上限）、執行延遲與儲存負擔，抓出單點瓶頸。
   - **禁止**：不評論程式碼風格或命名。
3. **Seat 3 — UX & Developer Ergonomics（操作體驗與認知負擔席）**
   - **唯一任務**：扮演實際使用的開發者，檢查觸發時機是否自然（會不會變成設計很漂亮但 0 次呼叫的死庫存）、是否要求使用者多記參數或多點確認、報錯訊息是否一眼看懂下一步怎麼修。
   - **禁止**：不討論底層資料結構或效能優化。
4. **Seat 4 — Migration, Compatibility & Rollback Safety（遷移、相容與回退安全席）**
   - **唯一任務**：檢查這個構想上線時會動到哪些既有設定、資料格式或共用流程；如果執行到一半中斷或試用後決定拔除，如何一鍵乾淨回退（rollback）而不留下孤兒程序、殘留設定或髒狀態。
   - **禁止**：不找簡化機會或體驗問題。
5. **Seat 5 — Observability & 3 AM Debuggability（可觀測性與除錯席）**
   - **唯一任務**：檢查當這個機制無聲失敗、漏觸發或誤攔截時，靠哪個 log、receipt 或狀態檔能證明它有沒有跑；出事時執行哪一條具體指令能在 3 分鐘內定位根因。
   - **禁止**：不要求建立過度複雜的監控面板，只抓「壞掉時瞎掉」的缺口。
6. **Seat 6 — Long-Term Tech Debt & Coupling（長期耦合與維護債席）**
   - **唯一任務**：檢查這個構想是否會製造「同一狀態寫在兩處（split ownership）」、「需人工同步的雙份清單」或綁死易變的內部結構，導致半年後改不動。
   - **禁止**：不重複前面 5 席的配額或 UX 議題。

**條件式第 7 席判準（命中任一即納入本輪共 7 席，事前定稿 prompt 並依上方並發上限分批派發；個人本機單人工具全未命中則維持 6 席，報告標 `skipped (not applicable)`）**：
- 提案會讀取、收集、轉送或儲存**非操作者本人的訊息、個資、帳號資料或外部終端用戶資料**（例：群組機器人接收全群發言、對外服務接收用戶內容）。
- 提案涉及**公司共用倉庫、跨團隊協作資產、共用資料流或公開輸出／收據**，會波及未參與本輪試用或決策的同事、維護者或交易對象（例：將公司內部碼摘要載入外部模型、對外公開含識別雜湊的收據）。
- 提案會發送對外通知、變更共用權限／釘選／公告，影響**未在決策桌上的下游或晚加入成員**。

7. **Seat 7 — Silent Third-Party & Unintended Blast Radius（條件加派：沉默第三方與非預期波及席）**
   - **唯一任務**：先區分操作者與決策者之外，哪些「沒坐這張談判桌、未獲告知或無話語權，卻會被資料流或副作用捲入的第三方」，逐項檢查四個具體面向：(a) 未獲告知被收集或外送到未核准模型的資料邊界、(b) 改版／到期／停用後仍留在共用介面的過期資訊（讓晚來成員誤信）、(c) 未參與試用的同事或維護者被迫承擔的延後代價、(d) 公開輸出或收據是否意外揭露第三方關係；每條必附具體可執行護欄與可逆性判斷。
   - **禁止**：不重複前 6 席的成本、操作者體驗、單機回退或維護債；禁止空泛道德說教或脫離專案實際規模的遠期假想（如 50 年後世代、抽象社會衝擊）；實查無具體沉默第三方風險時直接回 `0 findings`，不硬湊。

**每席輸出格式與驗收**：
- 每隻 subagent 回傳 findings 按 `Blocker / High / Medium / Nit` 排序，每條包含：`[Severity] 問題描述 / 查到的檔案或量化依據 / 具體緩解要求或替代方案`。
- 若任一席逾時、失敗或回傳空內容，最多針對該席重試 1 次；第二次仍失敗則在狀態表標記 `not run`，不得把失敗席位當成「0 個問題通過」。**並發上限例外**：若錯誤為 `Concurrent subagent limit reached`，**不計為失敗、亦不適用同回合重試 1 次**，嚴禁在同回合立刻重試或逕行標記 `not run`，須依 `subagent-routing.md` 等待在途背景 agent 完成通知釋出槽位後，以事前定稿的原 prompt 補派。

Done when：6 隻（或命中第 7 席判準時為 7 隻）獨立 subagent 已依可用並發槽位平行／分批派出並收回結果，每席皆有明確的 `completed`、`not run` 或 `skipped (not applicable)`（僅限 Seat 7 未命中判準時）狀態。完成後接步驟 3。

### 3. Triage, Deduplicate & Land Concept Brief

主 session 收齊 6 席報告後，不將 6 份原始文字直接傾倒進聊天室，先執行去重與四類分流：

1. **題目誤讀（misread）**：某席因 `HypothesisPacket` 漏寫既定背景而誤判 → 將該背景補進構想說明，不列為缺陷。
2. **既有可重用方案（reuse hit）**：Seat 1 在 codebase 或環境中搜到可直接重用的現成機制 → 置頂列出檔案路徑與替代方式。
3. **實質衝突與致命風險（actionable / trade-off）**：需要修改方向、縮小範圍或補護欄的問題。若 Seat 1（減法席）主張砍掉某設計，而 Seat 4／Seat 5（回退／除錯席）主張必須保留該防禦，標註 `[contested: Seat 1 vs Seat N]` 留給使用者裁決。
4. **雜訊（noise）**：無具體機制或本機證據支撐的空泛擔憂 → 剔除並於落檔報告記一句理由。

分流後，由主 session 追問一次，不加派席位：「假設三個月後，你非常後悔當初沒有做這個方案。為什麼？有什麼現有證據可以支持這個推論？」把不做的代價與依據寫入報告第 4 節；若證據不足，就標明「證據不足」，不硬湊代價。

將完整結果寫入 `.scratch/<topic-slug>/brainstorm-review-<YYYY-MM-DD>.md`（若目標 repo 有既有暫存慣例則依其慣例），包含：
- `## 1. Anchored Hypothesis`（補齊誤讀背景後的 2–3 句構想）
- `## 2. 6-Lens Reviewer Status`（前 6 席與條件式 Seat 7 各自的 `completed / not run / skipped (not applicable)`、Seat 7 判準命中與否依據，以及找到的最高 severity）
- `## 3. Existing Reuse Candidates`（Seat 1 找到的現成可重用方案）
- `## 4. Prioritized Objections & Contested Trade-offs`（按 Blocker → High → Medium 排序）
- `## 5. Key Decisions Needed Before /to-spec`

Done when：報告檔已寫入磁碟，6 席狀態與所有去重後 findings 均已分類落檔。完成後接步驟 4。

### 4. Surface & Handoff Gate

在聊天室呈現精簡決策摘要：

1. **先用 2–3 句白話講結論**：這個初步構想有沒有致命死因、Seat 1 有沒有找到現成工具可以直接抵掉 90% 的工作、以及最關鍵的 1–2 個風險。
2. **列出待拍板表**：只把真正的方向取捨與 `[contested]` 對撞項列成編號問題（每題給 `a / b / c` 選項，把推薦項放第一個），附上報告檔的 `[檔名](file:///絕對路徑)` 可點連結。
3. **固定提供三個下一步交棒出口**：
   - **a. 帶著拍板後的修正邊界，進 `to-spec` 寫正式規格**
   - **b. 退回調整構想方向（或直接改用 Seat 1 找到的現成方案）**
   - **c. 到此為止（不實作，保留本次打槍報告）**

Done when：聊天室已輸出白話結論、報告檔可點連結、待拍板表與 a/b/c 三個交棒出口。
