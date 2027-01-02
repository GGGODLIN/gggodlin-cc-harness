---
name: auto-choice
description: "Use when 一段實作已完成、交回或合併前，需要列出實作者在規格或 prompt 沒寫到的地方自己做了哪些決定——implement closeout 在 commit 前呼叫；使用者說「列出你替我做的決定」「auto-choice」「這段你自己拍板了什麼」，或臨時修改越改越大、/goal 或外派 worker 跑完、subagent 交件回來時也用。Do not use for 正確性 code review（/code-review）、範圍或 YAGNI 審查（review-implement）、實作前的 spec review（review-spec）、修改程式碼或修 bug。"
metadata:
  upstream: dzhng/skills
  upstream-path: skills/review/audit-decisions/SKILL.md
  upstream-pinned: e8208f78664e2af0a646c7030a223d3c45aaa454
---

<!-- 本檔在契約測試底下：python3 ~/.claude/commands/tests/test_skill_verify_one_shot_callers.py；bash ~/.claude/skills/implement/scripts/tests/review-implement-handoff-contract.test.sh（接線）；python3 ~/.claude/commands/tests/test_independent_verification_and_consensus_gates.py -->

# auto-choice

提出選項或開始審查前，先向讀者說明所需條件；未接線時，回覆須列出缺件、影響與具體補法，不代為配置或派工。獨立判定須依包內第 2 節自備指定的模型接線；未接時依該節揭露限制，不能視為獨立同意。交付前的稽核需 `skill-verify-auditor`。若尚未配置，請參照本市集 library/agents/skill-verify-auditor.md 和所列 review-method 設定唯讀角色，缺少時稽核未完成。

把實作者在規格留白處自行拍板的決定列成**帳本**供人審決定。**只審不改**（不動 code／測試／build；可讀檔、跑既有測試、寫臨時探針但交回前刪除），不擋流程。

## 1. 收集決定

1. 先問實作者（或自己）規格沒寫而自行拍板的清單，再回追證據（session 步驟、subagent 回報、diff、commit），每條附出處（`file:line`、commit 或 session 位置）。
2. 八類逐一標明「有（列條目）」或「無」（不可空）：資料形狀與格式｜存放位置與命名｜API 契約與錯誤行為｜新增相依套件（含預設行為與上限）｜並行與效能取捨（快取／容量上限／逾時／重試）｜範圍解讀（較規格寬或窄）｜測試設定改動（timeout／skip／mock／放寬斷言）｜之後程式會照抄的模式。
3. 規格明文授權自決者不列；內部命名與純外觀併為一行計數。非小改動卻掃出 0 條＝沒掃乾淨，回頭查規格留白。

完成條件：八類皆標有／無；每條具出處。若決定引用歷史資料，就在組盲審卡前讀[決策回查的「不外送」](references/decision-revalidation.md)，分開本機出處和可轉交的條件。

## 2. 判定與單席盲審

每條填兩值：**判定**（`sound`／`unsound`／`needs-user`）與**把握度**（低／中／高，決定排序）。

- **非補丁原則**：「能跑」不算合理；僅剛好蓋過失敗案例的修法（調大 timeout/buffer、特例）判 `unsound`。`unsound` 須寫該從哪個正確決定重做（必須成立的性質），不寫補丁。可客觀推導（數學／時區／協定）或與同專案規格／型別／註解矛盾卻靠自寫斷言轉綠者一律判 `unsound`，不偽裝成 `needs-user`。
- **四類紅線（不得判 `sound`）**：凡規格或提示詞未明文授權，卻改變**權限（permissions）**、**信任／驗證邊界（trust/auth boundaries）**、**資料揭露範圍（data exposure）**，或引入**破壞性／對外副作用（destructive/external side-effects，如刪資料、寫外部系統、對外請求或通知）**者，一律不得標 `sound`——違背規格／型別／安全不變量判 `unsound`，無客觀正解判 `needs-user`（交回標 `BLOCKING_CHOICE`）。
- **`needs-user`**：僅留品味、產品方向、外部成本或上述四類未明文邊界變更；每條附可撤回的暫定做法與撤回方式（無人值守可照暫定做法續行，但改變對外計算結果或命中四類紅線者仍標阻斷，見第 5 節）。

### 獨立盲審

第 1 節掃出 ≥1 條實質決定時自動執行；掃出 `0 條` 實質決定時直接跳過盲審，仍寫帳本並做第 4 節稽查。獨立指另開新對話、不看主判；映射到的模型和 main 相同仍要派。

1. 派前先備好一個唯讀評審角色（公開版不附，由讀者自備，只給讀取工具），查清它在目前設定下實際會用哪個模型，不憑 Opus 等別名推定。映射到哪個模型就由那個模型審，不為了等特定模型而跳過，也不改設定。沒有這個角色就照第 3 點標「未盲審（沒有評審角色）」，不拿一般角色頂替。把所有卡**去除判定與把握度**，**單一批次**只派一席獨立審查：`Agent(subagent_type: "<你的評審角色>")`，推理檔位由讀者決定。附上本節判定原則；每卡只給卡號、去識別的規格條件與擬採決定。要求只看卡面、不用工具，逐卡回 `卡號|proceed／ask-user／reject|具體理由`（保留／交本人／重做）。
2. 從執行紀錄核對本次子對話的模型與檔位，僅見群組就只記群組。帳本與呈現都寫明「盲審：<實際模型>」；和 main 同款就加註「與 main 同模型，可能有相同盲點」。逐卡在既有帳本理由欄記盲審意見。`proceed` 只可維持原本合理的 `sound`；四類紅線永遠優先於盲審。`ask-user` 或 `reject` 不得自動放行，回查原始證據，依上述原則判 `needs-user` 或 `unsound`，維持第 5 節 `BLOCKING_CHOICE` 語意。
3. 查不到有效映射、實際模型或檔位與派前查到的不符、逾時或失交時，退回主判，在帳本與呈現標「未盲審（原因）」，不算同意；若僅部分卡缺票、重號、錯碼或缺理由，僅該卡如此處理，保留其他卡的異議。派出後不補派、不換模型，不另開外部通道。全程不計算、不儲存、不比對任何**驗證用途 hash**。

完成條件：每條具判定與把握度；實質決定逐卡有盲審理由或缺口；四類紅線零標 `sound`；`unsound` 有正確決定、`needs-user` 有暫定做法與撤回方式。完成後接第 3 節。

## 3. 寫帳本

落點：openspec change → `openspec/changes/<change>/choices.md`；`.scratch/<feature>/` → `.scratch/<feature>/choices.md`；無 spec → scratchpad `choices-<主題>.md`。已存在則以本次 pass／commit 為標題 append（已記定案不重列重判）。

如果已查實的前提反轉會影響權限、資料正確性、對外承諾或難以撤回的取捨，就在原判定理由標記「AI 自決：成立前提、來源」。別把盲審意見當成使用者核准。引用其他決定時只指回原處。

每條六欄：**何時**（pass／commit）｜**決定**（一行標題＋白話情境：觸發事件、現在怎麼做、沒選的做法會怎樣；首見術語就地解釋）｜**規格缺口**｜**影響範圍**｜**判定**（值＋理由；`unsound` 附正確決定、`needs-user` 附暫定做法與撤回方式）｜**把握度**（低／中／高）。同區扎堆時於段尾建議回 spec 重切。完成後接 Step 4。

## 4. Self-Verify

帳本寫完、呈現前派 `Agent`（`subagent_type: skill-verify-auditor`，`description` 固定含 `skill-verify:auto-choice`），預設內嵌本次帳本全文（`{ledger}`）；過長改走下方 `FILE_SNAPSHOT` 模式。**本回合只有一次 auditor 額度**：不重派，不用 SendMessage 續問同 auditor。

```
你是 adversarial 合規審查員，檢查一份「實作決定帳本」是否遵守規矩。偏置是找違規：無法從帳本文本確認有遵守就判 FAIL。

帳本原文（若上方已宣告 AUDIT_INPUT_MODE: FILE_SNAPSHOT，請依 SNAPSHOT_PATH 與 SNAPSHOT_TOTAL_LINES 分段 Read 完整快照檔並於首行輸出 READ_RANGE）：
{ledger}

逐條檢查（每條回 PASS / FAIL + 一句證據引述）：

R1【八類掃描】帳本是否對八類（資料形狀與格式／存放位置與命名／API 契約與錯誤行為／新增相依套件／並行與效能取捨／範圍解讀／測試設定改動／會被照抄的模式）逐一寫了「有」或「無」？缺任一類 = FAIL。

R2【判定、把握度與邊界紅線】每條是否都有判定（sound／unsound／needs-user）與把握度（低／中／高）？凡規格未明文授權卻改變權限、信任／驗證邊界、資料揭露範圍，或引入破壞性／對外副作用的決定，是否皆未標為 sound（須判 unsound 或 needs-user）？將此類決定標為 sound = FAIL。

R3【可行動】每條 unsound 是否寫了該重做成的正確決定（不是補丁）？每條 needs-user 是否有暫定做法與撤回方式？沒有這兩類條目 = PASS。

R4【白話情境】每條「決定」欄是否有觸發事件、現在怎麼做、沒選的做法會怎樣三件事？只有一行標題 = FAIL。

R5【出處】每條是否附出處（file:line、commit 或 session 位置）？

輸出格式（最後一行必須是 verdict 行，二選一照抄，保留意見寫進該條證據句）：
R1: PASS|FAIL — <一句證據>
R2: PASS|FAIL — <一句證據>
R3: PASS|FAIL — <一句證據>
R4: PASS|FAIL — <一句證據>
R5: PASS|FAIL — <一句證據>
VERDICT: COMPLIANT
VERDICT: VIOLATIONS: <R 編號逗號列表>
```

**檔案模式（帳本過長時）**：合成單一唯讀一般檔非 symlink 快照（例 `cp <帳本檔> <scratchpad>/auto-choice-audit-snapshot.md && chmod a-w <scratchpad>/auto-choice-audit-snapshot.md && wc -l <scratchpad>/auto-choice-audit-snapshot.md`），prompt 開頭置以下三行並全文內嵌 rubric（省 `{ledger}`；缺行／多檔／相對路徑會被 gate 擋或全判 FAIL）：
```
AUDIT_INPUT_MODE: FILE_SNAPSHOT
SNAPSHOT_PATH: <唯一一個快照檔的絕對路徑>
SNAPSHOT_TOTAL_LINES: <快照檔總行數>
```

**收尾四態**（呈現末行）：
- 全 PASS → `🔎 self-verify: COMPLIANT (5/5)`
- 有 FAIL 且已修帳本 → `🔎 self-verify: FIXED_AFTER_AUDIT — R#（…）`，同句寫「未經第二次獨立稽查」
- 有 FAIL 且修不掉 → `🔎 self-verify: FAILED — R#（缺口）`，撐不住條目刪除或降級為「未完成：缺 <欄位>」
- auditor timeout／空輸出／格式錯 → `🔎 self-verify: SKIPPED (agent error)`
- 沒讀到交付物（首行 `READ_RANGE: 未讀` 或逐條稱未拿到）→ `🔎 self-verify: SKIPPED (稽查員沒讀到交付物)`（不標 `FAILED`、同回合不重派；交上一層 main 或下回合用單一快照重派一次落定）

完成後接 Step 5。

## 5. 呈現

獨立稽核未完成時，在末行狀態前附上缺件、影響與補法：獨立判定須依包內第 2 節自備指定的模型接線；未接時依該節揭露限制，不能視為獨立同意。交付前的稽核需 `skill-verify-auditor`。若尚未配置，請參照本市集 library/agents/skill-verify-auditor.md 和所列 review-method 設定唯讀角色，缺少時稽核未完成。

1. 開頭一行「先看這幾條」：把握度最低的 2–3 條（不分判定）。若有難以撤回的決定，在同一行末尾用 **【！難以撤回】** 點名，不擠掉原清單。
2. 分組排序：`needs-user` → `unsound` → `sound`（組內把握度由低到高；`sound` 照列）。若退版仍難消除實際影響（如已寄出的通知收不回），不論把握度，在該項前原樣加 **【！難以撤回】**，簡述留下的後果、已驗與未驗。標記不改排序、判定或停點。
3. 附帳本 `file://` 連結與 Step 4 收尾行。
4. 被 implement 呼叫時交回此段供 handback 引用（不重寫）；若含未修 `unsound` 或會改對外計算結果、權限、信任／驗證邊界、資料揭露範圍或破壞性／對外副作用之 `needs-user`，段首標 `BLOCKING_CHOICE` 交 main 停下裁決。
