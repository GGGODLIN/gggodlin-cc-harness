---
name: github-repo-research
description: Use when 使用者貼 GitHub repo URL 並要求研究 / 分析 / 評估 / 「幫我看看這個」 / 「這是什麼」。與 research-before-answer 疊加觸發（它管查證紀律，本 skill 管 repo 專屬路徑）。Do not use for：非 GitHub 的套件 / 產品研究（research-before-answer 即可）、使用者明確要「vs 我的 stack」競合分析（直接走 check-my-stack）、已評過且使用者只想回憶結論（grep memory 引舊結論即可、引用前照 Step 1a 對帳）。
---
<!-- 本檔在契約測試底下：evals/eval.yaml（skill-up-run run，包裝會剝掉 better-rm）——改完必跑再宣告完成；python3 ~/.claude/commands/tests/test_skill_verify_one_shot_callers.py -->

# GitHub Repo Research

## 流程

### 1. 並行三路起手（同一 message 內發）

a. **Memory 既評比對**：`grep -rli "<repo名與owner>" ~/.claude/memory/`——命中先讀，先標 `unchecked prior` 不當 evidence。引用前對帳三件事：(1) 跑 `~/.claude/skills/check-my-stack/scripts/reconcile.sh <tool名>`（裝機狀態 + 自家 skill 引用）(2) 提問 frame 與舊結論是否同型 (3) 不符則當場依帳本格式回寫（SSOT：`feedback_competitive_analysis_check_own_stack_first.md`）。對帳通過才引舊結論並問「要重評嗎」，未點頭不重做。
b. **元資料（固定欄位集，禁現編）**：
```bash
gh repo view <owner>/<repo> --json name,description,homepageUrl,createdAt,updatedAt,pushedAt,stargazerCount,forkCount,primaryLanguage,licenseInfo,repositoryTopics,isArchived,isFork,latestRelease
```
c. **README**：`gh api repos/<owner>/<repo>/readme --jq '.content' | base64 -d`

### 2. 按需補查

依 repo 類型自行補查必要訊號（URL 帶 `?` 必加引號防 zsh glob；社群與官方文件走 `research-before-answer` 查證與 `fetch-fallback` 階梯）。

### 3. 內部成稿（六段骨架）

完成 Step 6 定義的六項內容＝內部成稿（純 metadata 快查不進此步、免 Self-Verify）。**成稿後先跑 Step 5 Self-Verify，不要先輸出報告文字**（tool call 間中段文字會被吞掉），verify 完成後才回 Step 4 收尾問句並於 Step 6 唯一輸出點呈現。做完判準：本 session 出現 `skill-verify:github-repo-research` 的 Agent dispatch。

### 4. 條件收尾問句

- 結論值得留 → 問「要存 memory 嗎？」（不自動寫；reference/project 過 cluster check）。
- 使用者明問「跟我的 stack 比／值不值得借鑑」→ 直接 invoke `check-my-stack`（本 skill 不取代）。
- 未明問但第 3 項判定重疊大 → 只問「要升級成 check-my-stack 逐點比對嗎？」，未答不跑。

### 5. Self-Verify（mandatory — 成稿後、呈現前）

派單一 verify subagent（`Agent` tool、`subagent_type: skill-verify-auditor`）：
- `description` 固定含 marker `skill-verify:github-repo-research`（統計用，勿改字）。
- prompt 內嵌完整報告原文＋下方 template（不需 gh api 權限）。

```
你是 adversarial 合規審查員，檢查一份 GitHub repo 研究報告是否遵守 SKILL.md。偏置是「找違規」：無法從文本確認遵守就判 FAIL，不善意推定。

報告原文：
{report}

逐條檢查（每條回 PASS / FAIL / EVIDENCE-UNAVAILABLE + 一句證據引述）：
R1【狀態表完整】含 stars、created→last push 時間軸、license、fork:star 比？缺 fork:star 比 = FAIL。
R2【六段骨架】含一句話定位 / 狀態表 / 核心 thesis（主張非 feature 清單）/ 對使用者環境相關性 / 風險（維護者集中度・商業模式・供應鏈・行銷訊號至少一項）/ 建議？
R3【memory 對位】相關性段引具體 memory／wiki 條目名，或明寫「memory 無既評」？完全沒提 = FAIL。
R4【建議三擇】建議明確落在值得深入 / 記錄即可 / 跳過之一？模糊收尾 = FAIL。

EVIDENCE-UNAVAILABLE 白名單（限下列四項，不得擴充；沒做或沒寫清楚仍算 FAIL）：
1. 規則要求引既有 memory／先例，但實際 grep 0 命中
2. 規則要求貼測試輸出，但結構性不可執行且報告已具名阻塞因素
3. 規則要求對帳裝機狀態，但工具未裝且判決為不裝
4. 規則要求引行為數據，但機制建立不足一觀察週期
判 EVIDENCE-UNAVAILABLE 時須點名「白名單第 N 項」。

verdict 規則：全 PASS → COMPLIANT；非 PASS 全在白名單 → NEEDS_HUMAN_REVIEW；任一 FAIL → VIOLATIONS（列所有非 PASS 編號）。

固定輸出格式（最後一行三選一，勿並列或夾條件句）：
R1: PASS|FAIL|EVIDENCE-UNAVAILABLE — <一句證據>
R2: PASS|FAIL|EVIDENCE-UNAVAILABLE — <一句證據>
R3: PASS|FAIL|EVIDENCE-UNAVAILABLE — <一句證據>
R4: PASS|FAIL|EVIDENCE-UNAVAILABLE — <一句證據>
VERDICT: COMPLIANT
VERDICT: NEEDS_HUMAN_REVIEW: <R 編號逗號列表>
VERDICT: VIOLATIONS: <R 編號逗號列表>
```

### 6. 呈現（唯一輸出點 — verify 完成後）

分兩份交付：完整報告進副檔，聊天只給短答。

**聊天短答**（verify 後的回合最終訊息，650 字內，不用六個小標題）依序講：建議哪一擇與一句理由；它是什麼，附一個生活比喻；在使用者這裡對應哪個現有工具、多或少什麼；最大的代價或風險；下一步；**收尾問句**。收尾問句逐條對 Step 4：條件成立的每條各問一句，已經存在 memory 的改寫一句「已在 memory」，不能整段省略。末尾放副檔 `file://` 連結。短答裡的每個判斷都要在副檔找得到依據，副檔標「未驗證」的，短答也照標。

**副檔** `~/Desktop/projects/.scratch/github-repo-research-<owner>-<repo>-<YYYY-MM-DD>.md`（session scratchpad 會被清掉，重評時就沒有證據可對照）依序用下列六個小標題，先講對使用者的意義再講技術，術語首次出現附白話：

1. **結論**：一句話，開頭字面寫「建議：」接三擇之一（值得深入／記錄即可／跳過）＋一句理由。
2. **它是什麼**：白話說明用途並點名「在你這裡對應的是 X」（無則寫「你手上沒有同類工具」）；續接兩行字面標籤（不改畫表格）：`狀態表：stars …／created→last push …／license …／fork:star 比 …`（fork:star 比異常低＋帳號新須明寫 star inflate 嫌疑）與 `核心 thesis：`（主張而非功能清單）。
3. **跟你現有的差在哪**：對照第 2 項的 X 寫多／少什麼並帶 memory 對位（引條目名或「memory 無既評」）；只用 Step 1–2 已查資料，未查寫「未驗證」。點名既有工具 X 涵蓋或可替代時，不能只憑 `reconcile.sh` 裝機或 hook／檔案引用就當成現行有效——須確認實際非空產出（近期執行紀錄或實跑結果）；未核對則明寫「已安裝，實際非空產出未驗證」，不得據此下「已有替代故記錄即可／跳過」的結論。
4. **用了會得到什麼**：適用場景與使用者是否遇過該問題；要寫「看不出你遇過」前先用 `ccsi search` 以相鄰實作詞做有界檢索，未命中明寫本次檢索範圍未命中。
5. **代價**：對設定／repo 的影響、流程衝突、費用／token／API key／訂閱，加上最多三條風險（維護者集中度、license、供應鏈、行銷訊號）。
6. **依結論二選一**：值得深入 → 最多三步最小試用；記錄即可／跳過 → 不裝也能拿走的部分（無則寫「沒有」）。若要提具體借鑑／接線／試用，須第 3 項已實查現有同類工具／金鑰／規則；若第 3 項為「未驗證」，本項只標「未核對現有環境，待進 check-my-stack 確認」。

六段之後接完整狀態表、查證指令、issue 清單、衝突細節、thesis 展開與 self-verify 逐條。

**本回合這個 skill 只有一次 auditor 額度**：不得重派，也不得用 SendMessage 續問同一個 auditor。等它回件、改完報告才輸出短答，等待期間不先貼草稿；更正直接改進內文，不另發補充。下列狀態行寫在**副檔**末尾，聊天不寫狀態代碼、規則編號或 `self-verify`：
- 全 PASS → `🔎 self-verify: COMPLIANT (4/4)`
- NEEDS_HUMAN_REVIEW（全在白名單）→ 照發並標 `🔎 self-verify: COMPLIANT — NEEDS_HUMAN_REVIEW R#（白名單第 N 項：<一句話>）`，禁止為消掉此項而硬掰取不到的內容。
- 任一 FAIL 且已修正 → 先修報告再發，不重驗，標 `🔎 self-verify: FIXED_AFTER_AUDIT — R#（…）` 並明寫「未經第二次獨立稽查」。
- 任一 FAIL 且修不掉 → 標 `🔎 self-verify: FAILED — R#（缺口）`，並將受影響的建議從三擇整段移除或收窄為「證據不足、不建議下判斷」；聊天用一句白話說哪一點沒查到。
- auditor 失敗（timeout／空輸出／格式錯／error）→ 照發並標 `🔎 self-verify: SKIPPED (agent error)`；聊天結尾一句「這份沒經過第二次檢查」，不靜默省略。

## 追問回合規則

第二輪追問「有沒有可借鑑」時：先一句「原判／新判」，每條借鑑附一句「對應你現有的哪條」，清單不超過兩層。
