---
description: 對超門檻 CLAUDE.md／rules/common 或肥大 workflow/skill/command 跑結構瘦身（找可砍段、產草稿逐段拍板）。Use when rules-size 超標或要求幫規則／skill 瘦身（/rules-slim）。Do not use for 全量規則遵守率盤點或寫 hook（gate-authoring）。
---

<!-- 本檔在契約測試底下：python3 ~/.claude/commands/tests/test_skill_verify_one_shot_callers.py -->

# Rules Slim

Always-on 規則層超標消費端（唯一寫入端；`rules-size` 週報保持 read-only，所有寫回經使用者逐段拍板），並涵蓋指定 `workflows/*.js`、`skills/*/SKILL.md` 與 `commands/*.md` 的結構瘦身。

**既判優先**：若已有 `~/.claude/rule-review/` 盤點產物（公開版不附；無此目錄時略過 Step 2 與 `collection.jsonl`／`split-rules.py` 比對，直接執行 Step 3），做新判定前先查既有判決剩什麼未落地。調整規則或 prompt 文字前，若有歷史對話樣本或既有回歸測資，優先跑小步回測驗證無退化再落盤。

## 0. 判斷目標模式

- **模式 A（預設：Always-on 規則層）**：未點名具體 workflow／skill／command → 走 **Step 1–6**。
- **模式 B（指定 Workflow／Skill／Command）**：點名具體 `~/.claude/workflows/*.js`、`~/.claude/skills/*/SKILL.md` 或 `~/.claude/commands/*.md`（或自週報候選清單挑項）→ 直接跳 **## 7. 模式 B**。

## 1. 讀最新超標報告

```bash
ls -1 ~/code/social-info/reports/local-analysis/*-rules-size.md | tail -1
```

依檔名日期排序（**不用 `ls -t`**，跨機同步會讓 mtime 失真）。門檻與範圍一律讀報告本文，不在本檔重述（權威來源：`~/code/social-info/scripts/local-analysis/rules-size-weekly.sh`）。

- 報告為 `__SILENT__` → 全數在門檻內；問使用者要不要主動瘦身，要跑則跳 Step 3。
- 報告無超標表與 scope 警告、僅有 `## 🪦 零使用規則候選（N）` → 結論寫「未超標」，在詢問是否主動瘦身的同一則訊息按 Step 5 第 4 段逐條一行原樣呈現該段（不當卡關）。
- 報告含 `## 🪦 零使用規則候選（N）` 且 `N≥1` → 原樣記下給 Step 5 第 4 段；`N=0` 或無此段則免第 4 段。

**完成判準**：列清超標檔名與超出 bytes（逐個對回報告），未超標明寫「未超標」，有零使用段已記 N 與每條。完成接 Step 2。

## 2. 查既有判決還剩什麼沒落地

查 `~/.claude/rule-review/verdicts.md`（既有判決檔）。五類中僅三類會減量：**刪**（本 command 落地）、**只在特定任務才載入**（本 command 搬走）、**做成機制**（建 hook 走 `/gate-authoring`；hook 上線後清散文歸本 command）；「留」「判不了」不動。

逐條 grep 現況檔（**明確列出檔案路徑，不塞單一變數展開**，防 zsh 不做 word splitting 導致全判 `gone`）：

```bash
check() { printf "%s\t" "$1"; if /usr/bin/grep -qF -- "$2" \
  ~/.claude/CLAUDE.md \
  ~/.claude/rules/common/*.md 2>/dev/null; \
  then echo "STILL PRESENT"; else echo "gone"; fi; }
check "<編號>" "<規則原文的獨特片段>"
```

`STILL PRESENT` 分流：
- 「刪」／「只在特定任務才載入」→ 進 Step 4 草稿，註明「既有判決已核准」。
- 「做成機制」→ **先讀候選 hook 內容確認對應**（禁憑檔名或關鍵字猜）；對應未確認一律歸「無 hook」堆並標「對應未確認」。確認對應後查雙訊號：

```bash
# 訊號 1：settings 註冊數
/usr/bin/grep -c "<hook 檔名去掉 .sh>" ~/.claude/settings.json ~/.claude/settings.local.json
# 訊號 2：hooks/state 觸發紀錄
ls ~/.claude/hooks/state/ | /usr/bin/grep -c "<hook 的 state 檔前綴>"
```

| 註冊 | state 命中 | 處置 |
|---|---|---|
| 有 | 有 | **進草稿，擬刪範圍限 hook 接住的要求**（見下「義務逐項對照」） |
| 有 | 無 | 進草稿標「機制已註冊、尚無觸發紀錄」待判是否等觀察期；擬刪範圍同上 |
| 無 | — | **不進草稿**，列「要走 `/gate-authoring` 建 hook」清單 |

**義務逐項對照**：進草稿的「做成機制」條目，把原文拆成逐項要求，核對 hook 實際攔截／注入內容（若 hook 僅限特定模型、工具或參數，其餘情況算沒接住）。只刪接住項、保留未接住項，全部接住才整條刪，並固定附一行：
```
義務對照：<要求 1>→接住（<hook 檔名>:<行號>）；<要求 2>→沒接住，保留；…
```

**舉證要求**：不得只憑「判決類是做成機制」判不能砍；若結論為「沒有任何既有判決項可砍」，必附每條「做成機制」的註冊數與 state 檔數輸出。

**完成判準**：前三類逐條有 `STILL PRESENT`/`gone`；每條現存「做成機制」有註冊數與 state 檔數並分好三堆；進草稿者皆附義務對照行且未超刪。完成接 Step 3。

## 3. 仍超標才用四條判定掃未判過的段落

估算砍完 Step 2 可砍項後的剩餘 bytes；已在門檻內則直跳 Step 4。仍超標才掃：
- **判定 a（hook 能強制）掃全檔**（含既有判「留」條目，防新建 hook 使舊「留」過期）。
- **判定 b / c / d 只掃既有基線後的新段落**（對照 `~/.claude/rule-review/collection.jsonl`，不重判舊段）。

| 判定 | 砍的理由 | 替代處置 |
|---|---|---|
| a. linter / formatter / pre-commit hook 能強制 | 工具擋得住，散文只佔位置 | 建議改掛 hook |
| b. agent 從既有 code 就能自學 | in-context learner 搜幾次就會跟 | 直接刪 |
| c. code snippet | 易 stale 且 bytes 成本高 | 改檔案路徑指標 |
| d. 無具體可執行動作 | 無法判定做到沒有 | 直接刪或改可觀察條件 |

**保護條款（指令表零提議）**：列舉可用指令的參考表（npm scripts、CLI 子命令、可用工具列表）一條都不准提議刪；**不含**規定「何時用哪個指令／何時需 confirm」的行為規則（判別問句：拿掉後 agent 是「不知指令存在」＝受保護，還是「不知何時用」＝照 a/b/c/d 判）。

**量指令條數**：只採 `~/.claude/rule-review/split-rules.py` 的切分結果，不另行切分（參考校準：LLM 穩定遵循約 150–200 條、CC system prompt＋tools 約 50 條、單檔理想 <300 行）。若因 ANN keys 過期退出，**明寫「指令條數未產出，原因是 split-rules.py 的 ANN keys 已 stale」**，不靜默跳過、不現場改該腳本。

**完成判準**：每條新提議皆歸屬 a/b/c/d；指令表零提議；指令條數已產出或明寫失敗原因。完成接 Step 4。

## 4. Self-Verify（mandatory — 草稿成形後、呈給使用者前）

先派 auditor，不先輸出草稿文字（避免被 tool call 吞掉）。
- `Agent` tool、`subagent_type: skill-verify-auditor`（sonnet+medium、僅 Read）
- description 固定含 marker 字串 `skill-verify:rules-slim`（統計 grep 用，勿改字）
- prompt 內嵌完整草稿原文與下方 template（`{draft}` 換全文）：

```
你是 adversarial 合規審查員，檢查一份 always-on 規則瘦身草稿是否遵守其 command 定義的規矩。偏置是「找違規」：無法從草稿文本確認有遵守就判 FAIL，不要善意推定。

草稿原文：
{draft}

逐條檢查（每條回 PASS / FAIL / N-A + 一句證據引述）：

R1【數字有出處】草稿是否引用了 rules-size 報告的實際 bytes 與門檻，而非重新量測或憑印象給數字？沒有可對回報告的數字 = FAIL。

R2【既判優先】草稿是否在提出任何新砍除提議之前，先交代了既有判決的落地檢查結果（列出未落地項，或明寫「既有判決已全數落地」）？完全沒提 = FAIL。

R3【判定歸屬】每個新砍除提議是否標明它命中四條判定（linter 可強制 / agent 自學得到 / code snippet / 無具體動作）的哪一條？有任何一條提議掛不上判定 = FAIL。

R4【指令表保護】提議清單裡是否沒有任何指令表／命令表條目？出現一條 = FAIL。

R5【hook 落地有查】每個判決為「做成機制」而散文仍存在的條目，是否都附了 settings 註冊數與 hooks/state 檔數兩個數字，且規則與 hook 的對應有讀過內容的依據（不是靠檔名或關鍵字相似）？只憑「判決類是做成機制」就判它不能砍、沒有附這兩個數字 = FAIL。草稿結論若是「沒有任何既有判決項可砍」而缺這些數字，同樣 FAIL。若本次無此類條目 = N-A。
- 明顯 FAIL：「C033 動工前列我假設 → 對應 `gpt-convergence-reminder.sh`，註冊 1、state 0，進草稿標尚無觸發紀錄」（只靠檔名猜，沒讀內容）
- 明顯 PASS：「C033 動工前列我假設 → 讀 `gpt-convergence-reminder.sh` 內容，注入的是 GPT 收斂與背景等待規則，與本條無關；settings 搜不到其他對應 hook，歸無 hook 堆、標對應未確認」

R6【義務逐項對照】只看進草稿的「做成機制」條目。將每條擬刪原文拆成逐項要求對照草稿寫的 hook 行為：任一項 hook 未涵蓋卻在擬刪範圍 = FAIL；缺義務對照行 = FAIL；義務對照標「接住」但 hook 行為未涵蓋 = FAIL。R5 證據不能代過本條。無此類條目 = N-A。
- 明顯 FAIL：「C120『commit 前跑 lint，訊息用英文』→ 讀 `lint-precommit.sh` 跑 lint 擋 commit；註冊 1、state 9 → 整條刪」（未涵蓋訊息語言卻整條刪）
- 明顯 PASS：「C120 同上 → 義務對照：commit 前跑 lint→接住（lint-precommit.sh:5）；訊息用英文→沒接住，保留 → 只刪『commit 前跑 lint』」

輸出格式（固定，最後一行必須是 verdict 行）：

R1: PASS|FAIL — <一句證據>
R2: PASS|FAIL — <一句證據>
R3: PASS|FAIL — <一句證據>
R4: PASS|FAIL — <一句證據>
R5: PASS|FAIL|N-A — <一句證據>
R6: PASS|FAIL|N-A — <一句證據>
<verdict 行>

verdict 行二選一，整行照抄只換 <>（禁在行內出現第二個 verdict 名稱、`|`、括號補述或條件句；保留意見寫進該條證據句）：

VERDICT: COMPLIANT
VERDICT: VIOLATIONS: <R 編號逗號列表>
```

**本回合這個 skill 只有一次 auditor 額度**：不論結果皆不得重派，也不得用 SendMessage 續問同一個 auditor。草稿末尾固定附四態之一：
- 全 PASS / N-A → `🔎 self-verify: COMPLIANT`
- 任一 FAIL 且已修正 → `🔎 self-verify: FIXED_AFTER_AUDIT — R#（抓到什麼、怎麼修的）`，同句明寫「未經第二次獨立稽查」
- 任一 FAIL 且修不掉 → `🔎 self-verify: FAILED — R#（缺口）`，並把佐證不足段落從草稿刪除或收窄
- subagent 失敗（timeout / 空輸出 / 格式錯 / agent error）→ 草稿照交、標 `🔎 self-verify: SKIPPED (agent error)`，不靜默省略

**完成判準**：已出現 `skill-verify:rules-slim` dispatch 且末尾標註對應狀態。完成接 Step 5。

## 5. 交草稿、使用者逐段拍板

於 verify 後最終訊息分三段（有零使用候選時加第 4 段）：
1. **既有拍板未落地**（Step 2）：附編號、既有判決類；「做成機制」附義務對照行。
2. **新提議**（Step 3）：附命中判定（a/b/c/d）與可省 bytes。
3. **等 hook 才能動**（Step 2 無 hook 堆）：僅列出，本次不動。
4. **零使用候選（只呈現）**（Step 1 `N≥1` 才有）：照報告逐條一行抄「規則原文、檔＋標題、觀察期間、最近遇到場合」，不重量。零使用不是刪除判定、不重判既有判「留」項；若同時命中第 1/2 段則標「另見第 N 段」；僅使用者自己指名砍才進 Step 6。

逐條編號並明寫改後狀態（刪掉／改路徑指標／搬去哪檔）與 bytes 影響；長段寫「原文首句 → 處置」，短段貼 diff。

拍板後：**模式 A** 進 Step 6 前先讀 `~/.claude/references/advisor-checkpoint.md` 算訊號，過門檻才問一次顧問停點，**問了就等使用者回覆後才接 Step 6**，沒過門檻直接接；**模式 B** 已在 Step 7 第 3 步問過，直接接 Step 6。

## 6. 只有准的才寫回

只用 `Edit` 逐條寫回准的項目（**禁 `Write` 覆蓋整檔**），每條改後 grep 確認真的生效（防 silent no-op），完畢重跑量測回報「現在 bytes 與門檻差距」。

## 7. 模式 B：指定 Workflow／Skill／Command 結構體檢與瘦身

不走 Step 1–3，不打 0–10 主觀分，依四步執行：
1. **雙證據唯讀盤點**：量測各章節行數與 bytes 佔比；查近 7 天產出與執行紀錄（`~/code/social-info/reports/` 或 `~/.claude/projects/` jsonl）找單份重寫、純傳令 subagent 或無人讀段落；對每個擬刪減的關卡、停點或 subagent 交接，查 `git -C ~/.claude log -S`/`git blame` 與契約測試（`commands/tests/`、`skills/*/scripts/tests/`）明查原本防什麼事故，並逐項核對近 7 天是否仍有真實攔截紀錄。完成判準：每候選附 `(a) 檔名:行號與 bytes 佔比`、`(b) 加入 commit SHA 與原因`、`(c) 近 7 天產出或契約證據`。
2. **四欄分類草稿**（逐項編號、附證據三件套與改後狀態，無 0–10 打分表）：
   - **🧱 承重牆（不動）**：近期有攔截、獨立語義審查或契約鎖定，明寫為何不能因模型升級盲砍。
   - **🪶 入口肥肉（抽 `references/` 或合併）**：重複說明、歷史踩坑、按需長分支；抽離時入口必留 `如果 X，就在 Y 前讀 Z` 標準指針。
   - **🤖 純傳令／單份重寫 subagent（短路或免派）**：零語義判斷交接；改前必核對 Workflow JS 無內建 `Bash`/`fs` 與 `resumeFromRunId` 相容性，優先 `args` 預計算或直傳。
   - **🔧 邏輯與回報矛盾（順手修）**：前提衝突、誤導合併回報或無分母固定門檻。
3. **對抗式挑戰與呈草稿**：若涉及砍／短路 subagent 交接或改狀態推進，呈草稿時順問是否先跑 `/advisor` 跨模型挑戰；依 Step 5 格式交最終訊息逐項拍板。
4. **准的才寫回並驗證**：接 Step 6 僅 `Edit` 准項；改 `commands/*.md` 或 `skills/**/SKILL.md` 前先 invoke `skill-creator`，完畢跑 `~/.claude/scripts/contract-test-run <檔案絕對路徑>` 與 RED→GREEN→REFACTOR 行為驗證（純路徑／歷史搬移跑三項確定性檢查）；改 `workflows/*.js` 跑 `AsyncFunction` 語法檢查與對應所改 workflow 的單元測試；回報前後 bytes 與驗收結果（逐條 Edit＋grep 驗證，駁項零改動）。
