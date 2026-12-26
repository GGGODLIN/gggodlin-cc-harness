# `/review-spec` — 規格四級審查與 YAGNI 定價圖解

拆票或實作前，可以先讀 [`review-spec.md`](/library/commands/review-spec.md) 的第 1 級問題，自己檢查規格假設。沒指定級別時，主 session 只會在第 1、2 級之間選。第 3 級要先驗派工許可，各審查角度可選單席或配對。第 4 級要明選外部席位，沒回覆就不派。

第 1–4 級各至少有一路要交兩張表：**自洽表**查條文能否同時成立，**引證表**列出事實依據。若想問「這項需求值得做嗎」，請另跑 YAGNI。它只沿用排除作者自評和驗收回覆的守則，不套用兩張表或標準級別的收斂步驟。

## 接線前先核對

- **外部審查**：第 4 級只列 Codex，必須明選並自行接線。若跑 YAGNI 時需要 GPT 視角，另選第 4 級的 Codex 路徑。
- **送出前**：先確認規格可以交給所選模型。沒接好或執行失敗時，不自動改派其他模型。
- 如果要查「先撤回再重送會怎樣」這類問題，且普通測試不足，可選用**跨事件順序檢查**。本版附 [SSoT 操作說明](/library/references/review-spec-ssot.md)和[執行腳本](/library/scripts/ssot-review-run.sh)。請自備 Docker、映像與含 `source/`、`sandbox/` 的執行環境。在 repo 根目錄跑 `bash scripts/ssot-review-run.sh --help` 可查看用法。缺件時請記為工具未就緒，審查時不會代裝。
- 在 repo 根目錄跑 `bash commands/tests/review-spec-execution-contract.test.sh`，可**驗證**第 4 級的選席和自備要求、[計畫頁接線](/WIRING.md#架構圖產生與審批)、通用例外規則與選配說明。另有兩項檢查會在第 4 級和 YAGNI 段落查找已退役的網頁審查入口。私人清單、原始計畫欄位、具名例外與退役檔名由匯出端另驗，讀者無法獨立重驗。這些文字測試不啟動審查席或 Docker。

## 運作流程圖

![/review-spec 規格四級審查與 YAGNI 定價流程](/commands/review-spec-flow.svg)

<details>
<summary>展開查看 Mermaid 結構原始碼（供 Agent／文字搜尋對照）</summary>

```mermaid
flowchart LR
  subgraph S1["Stage 1 · 排除作者自評，確認審查目的"]
    Parse["解析輸入，不把自己的結論交給評審"] --> AutoTier["沿用指定級別，未指定時只選 Tier 1–2"]
    Parse -.-> Value["另選 YAGNI：需求值得做嗎？"]
  end
  subgraph S2["Stage 2 · 分級審查或獨立檢查需求"]
    Gate1["依指定級別與授權分流"] --> Low["Tier 1 自審或 Tier 2 雙席"]
    Gate1 -.-> Third["Tier 3：先驗許可，再按角度選單席或配對"]
    Gate1 -.-> Fourth["Tier 4：明選 Codex"]
    Value -.-> Yagni["YAGNI：逐條查來源、分母與最小做法"]
  end
  subgraph S3["Stage 3 · 核對證據和最後拍板"]
    Converge["Tier 1–4：核自洽表、引證表，列承重問題與第一個驗證"] --> FinalTable["需要取捨的問題集中列出"]
    Yagni -.-> FinalTable
  end
  AutoTier --> Gate1
  Low --> Converge
  Third -.-> Converge
  Fourth -.-> Converge
```

</details>

## 同目錄與隨附元件對照

| 檔案 | 角色 |
|---|---|
| [`/commands/review-spec.md`](/library/commands/review-spec.md) | Tier 1–4 與 YAGNI 軸完整流程、貫穿守則與呈現紀律 |
| [`/agents/architecture-critic.md`](/library/agents/architecture-critic.md) | Tier 2／Tier 3 派出的對抗式架構審查 subagent（套用 [`/review-standards/`](/library/review-standards/catalog.md) 架構鏡頭） |
| [`/references/failure-mode-taxonomy.md`](/library/references/failure-mode-taxonomy.md) | 補充參考：失敗模式分類，不代替標準級別的自洽表和引證表 |
| [`/hooks/review-spec-tier1-nudge.sh`](/library/hooks/review-spec-tier1-nudge.sh) | 偵測 spec 完成時提醒執行 `/review-spec` 的 hook |
| [`/commands/tests/review-spec-execution-contract.test.sh`](/library/commands/tests/review-spec-execution-contract.test.sh) | 驗證自選規則、Tier 3/4 授權邊界與 YAGNI packet 隔離的契約測試 |
