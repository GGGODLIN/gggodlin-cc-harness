# `research-before-answer` — 回答前雙軌事實查證圖解

回答涉及具體套件、版本、API、價格、政策或最新外部動態的問題前，強制先分流題型、走第一手來源與雙軌搜尋，並在輸出前完成 R1–R3 自查，避免拿過時記憶或二手摘要當事實。完整規範見同目錄的 [`SKILL.md`](/library/skills/research-before-answer/SKILL.md)。

**社群補查由你選擇資料來源。** 查 TikTok，或在原工具失敗、缺少內容時補查 YouTube 逐字稿、留言及 Reddit 單篇留言，請先確認查詢範圍，按[接線說明](/WIRING.md#社群資料查證)自備程式與費用保護。未接好或無法確認整次報價為零時，不送出查詢，也不改用付費接口。只想驗證文字規則，直接跳到[離線檢查](#離線檢查)。

## 運作流程圖

![research-before-answer 雙軌事實查證與自查流程](/skills/research-before-answer/research-before-answer-flow.svg)

<details>
<summary>展開查看 Mermaid 結構原始碼（供 Agent／文字搜尋對照）</summary>

```mermaid
flowchart LR
  subgraph S1["Stage 1 · 題型與來源分流"]
    Trigger["識別事實查證觸發條件"] --> Ext["最新外部事實／本人即時資格"] --> Hist["個人歷史決策回顧（wiki + memory）"]
  end
  subgraph S2["Stage 2 · 雙軌搜尋與第一手抓取"]
    Gate1["GATE 1：LCU Google SERP ＋ WebSearch 配對"] --> Primary["官方文件、原始碼與公開網頁"]
    Gate1 -.-> Social["社群資料補查（選用，自備接線）"]
  end
  subgraph S3["Stage 3 · R1–R3 交付前自查"]
    Verify["R1–R3：第一手來源・同句出處・代理指標分離"] --> Output["GATE 2：決策表出處綁定與低信心標記"]
  end
  Hist --> Gate1
  Primary --> Verify
  Social -.-> Verify
```

</details>

## 同目錄與隨附元件對照

| 檔案 | 角色 |
|---|---|
| [`SKILL.md`](/library/skills/research-before-answer/SKILL.md) | 觸發條件、三路分流、雙軌搜尋、網頁抓取退路與 R1–R3 自查規則 |
| [`/rules/common/fact-check.md`](/library/rules/common/fact-check.md) | 與本 skill 配對的常駐事實查證紀律（本 skill 管流程、rule 管門檻） |
| [`references/social-checks.md`](/library/skills/research-before-answer/references/social-checks.md) | 社群補查的適用範圍、費用保護與失敗處理 |
| [`evals/eval.yaml`](/library/skills/research-before-answer/evals/eval.yaml) ＋ [`evals/cases/`](/library/skills/research-before-answer/evals/cases/) | 16 個真實查證陷阱的評估題庫（版本幻覺、免費額度變更、代理指標誤判等） |
| [`scripts/tests/inline-verify-contract.test.sh`](/library/skills/research-before-answer/scripts/tests/inline-verify-contract.test.sh) | 檢查自查條款，再依序執行下列兩支程式的離線自測 |
| [`scripts/tests/decision-table-output-contract.py`](/library/skills/research-before-answer/scripts/tests/decision-table-output-contract.py) | 核對決策表的來源欄 |
| [`scripts/tests/low-confidence-output-contract.py`](/library/skills/research-before-answer/scripts/tests/low-confidence-output-contract.py) | 核對低信心標記 |

## 離線檢查

保留 `SKILL.md` 和上表末三個檔案的相對位置。用 Bash 和 Python 3 在本頁所在目錄執行 `bash scripts/tests/inline-verify-contract.test.sh`。

第一個 `FAIL=0` 只代表自查條款通過。還要看到 `PASS decision-table-output self-test`、`PASS low-confidence-output self-test`，且整支腳本以 0 退出。若看到 `can't open file`，請先核對 `scripts/tests/` 內的兩份 Python 檔案。這項測試不會連網搜尋或派出審查 agent。
