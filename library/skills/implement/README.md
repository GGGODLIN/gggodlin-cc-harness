# `implement` — 票券執行與收尾控制流圖解

把已拆好的票券（tickets）按依賴順序逐批實作、強制對齊測試義務，並在收尾時完成跨軸審查與架構圖核對。完整規範見同目錄的 [`SKILL.md`](/library/skills/implement/SKILL.md)。

## 收尾的兩次審查，分別要準備什麼？

**第 4 步查程式碼。** 如果改了程式碼，至少要有一位對應語言的 reviewer。只跑 `/code-review` 不夠。先依[審查派工原則](/library/references/review-dispatch-principles.md)核對主對話環境。下列兩個入口都要自備，不能只複製[模型名稱設定](/library/config/gpt-models.env)就開始派工。

- 有 Herdr Core 身分（`HC_TERMINAL_ID`）：需有 `skills/agent-dispatch/scripts/open-seat.py`、席位清單及運作中的 Herdr。開席失敗就停，不自動換到另一路。能[離線試收回覆](/library/skills/agent-dispatch/README.md#離線試收回覆)不代表能開席。
- 沒有 Herdr Core 身分且主對話用 Claude：審查角色走 `pi-subtask`。這裡不用先開 `/pi-on`，和選擇實作 worker 的規則不同。

**第 7 步查範圍和必要性。** [實作後審查](/library/skills/review-implement/SKILL.md)另有選席規則，不能用第 4 步的結果代替。主檔列出的 `scripts/tests/review-dispatch-principles-contract.test.sh` 未隨附；這項文字檢查也不能證明派工成功。

## 舊決定還適用嗎？

如果這次改動影響權限、資料或對外承諾，先按[回查原決定的說明](/library/references/decision-revalidation.md)核對原先的前提。只用你有權查閱的資料，不必提供私人對話。

## 交付前要不要讓另一位 agent 驗收？

[選配驗收](/library/skills/agent-qa/SKILL.md)需要你自備未參與實作的 agent、驗收環境和資料。涉及畫面時還要接好 [multi-qa](/library/skills/multi-qa/SKILL.md)。開工時只記錄選擇。自動模式若未指定本批範圍，就跳過 QA。只有你明確選了驗收範圍，才在交付前執行。選擇 QA 不代表同意發布。

在 repo 根目錄執行 `node --test skills/implement/scripts/tests/agent-qa-contract.test.mjs`。[這份測試](/library/skills/implement/scripts/tests/agent-qa-contract.test.mjs)只核對三份 skill 的文字，不會啟動 agent，也不能證明派工已接好。

## 運作流程圖

![implement 票券執行與收尾雙閘門流程](/skills/implement/implement-flow.svg)

<details>
<summary>展開查看 Mermaid 結構原始碼（供 Agent／文字搜尋對照）</summary>

```mermaid
flowchart LR
  subgraph S1["Stage 1 · Preflight 與 TDD 決策清單"]
    Preflight["1. Preflight 盤點無阻塞 frontier"] --> AskOnce["一次問完執行與測試路線"] --> Manifest["寫入批次 TDD 決策清單（tdd-policy.mjs）"]
  end
  subgraph S2["Stage 2 · Frontier 實作與 TDD 守門閘"]
    Gate1["GATE 1：matt-tdd-gate.sh 寫碼守門"] --> Exec["主幹票券實作與單票驗收（更新 Verification Log）"]
    Gate1 -.-> Probe["條件式安全假設探針（Closeout Step 3）"]
  end
  subgraph S3["Stage 3 · 跨軸審查與架構視覺閘"]
    Review["第 4 步：語言 reviewer；第 7 步：範圍與必要性審查"] --> VisualGate["GATE 2：架構視覺核對（intent vs actual-delta）"]
  end
  Manifest --> Gate1
  Exec --> Review
  Probe -.-> Review
```

</details>

## 同目錄與隨附元件對照

| 檔案 | 角色 |
|---|---|
| [`SKILL.md`](/library/skills/implement/SKILL.md) | 主流程定義：前置檢查、按依賴實作、收尾 |
| [`scripts/tdd-policy.mjs`](/library/skills/implement/scripts/tdd-policy.mjs) | 產生與查詢批次測試決策清單（`manifest`），供 [`/hooks/matt-tdd-gate.sh`](/library/hooks/matt-tdd-gate.sh) 在改碼前攔截未宣告 TDD 義務的寫入 |
| [`references/regression-closeout.md`](/library/skills/implement/references/regression-closeout.md) | 選擇「實作後補回歸測試」路線時的收尾檢查清單 |
| [`/skills/review-implement/SKILL.md`](/library/skills/review-implement/SKILL.md) | 收尾第 7 步的範圍與必要性審查 |
| [`/WIRING.md#架構圖產生與審批`](/WIRING.md#架構圖產生與審批) | Closeout 步驟 8 的接線點說明（SeeCode 計畫頁／回填頁與 Plannotator 核准） |
