# `/advisor` — 跨模型單次顧問外包圖解

不切換當前 session 的主力模型，也能把一個取捨交給另一席獨立判斷。只想學怎麼問，可以直接讀 [`advisor.md`](/library/commands/advisor.md) 第 4 步的提問格式。要實際派工，先確認材料能交給哪一席。未選、取消或材料不足時不派工。

**唯讀指的是顧問的任務，不代表本機不寫檔。** 主 session 會把回答原文存成副檔。下圖以 Claude Code 的兩個選項為例，權限要分開看：

- **選項 1：Claude Fable** 的 [`advisor-seat`](/library/agents/advisor-seat.md) 仍能寫檔，靠角色指示要求它只給判斷。
- **選項 2：advisor-codex** 能查本機檔案、跑唯讀指令。沙盒限制寫入，不保證 MCP 或網路操作沒有副作用。

列出目錄席位要自備 `skills/agent-dispatch/scripts/open-seat.py`。查 Fable 額度另需 `scripts/lib/resolve-account.sh` 和[額度資料來源](/WIRING.md#額度資料來源)。讀不到表示用量未知，不是零。還沒接 AI 時，可以先[離線試收回覆](/library/skills/agent-dispatch/README.md#離線試收回覆)。

## 運作流程圖

![/advisor 跨模型單次顧問外包與差異裁決流程](/commands/advisor-flow.svg)

<details>
<summary>展開查看 Mermaid 結構原始碼（供 Agent／文字搜尋對照）</summary>

```mermaid
flowchart LR
  subgraph S1["Stage 1 · 問題、額度與選席"]
    Step0["Step 0–1：確認問題與所需材料"] --> Step2["Step 2：查額度、列出建議"] --> Step3["Step 3：由使用者選定顧問"]
  end
  subgraph S2["Stage 2 · 打包問題並交給選定的席位"]
    Step4["Step 4：問題、脈絡、角色、回答格式"] --> Seat1["選項 1：Claude Fable（唯讀靠角色自律）"]
    Step4 -.-> SeatExt["選項 2：advisor-codex（唯讀沙盒）"]
  end
  subgraph S3["Stage 3 · 對照回答與裁決"]
    Step5["Step 5：原文存副檔，列出來源和分歧"] --> Step6["Step 6：逐條核對，分歧交使用者決定"]
  end
  Step3 --> Step4
  Seat1 --> Step5
  SeatExt -.-> Step5
```

</details>

## 同目錄與隨附元件對照

| 檔案 | 角色 |
|---|---|
| [`/commands/advisor.md`](/library/commands/advisor.md) | Step 0–6 完整選席、四段式打包格式、收據核驗與裁決流程 |
| [`/agents/advisor-seat.md`](/library/agents/advisor-seat.md) | Claude Code 選項 1 的角色指示：只給判斷，不動手改檔 |
| [`/hooks/fable-gate.sh`](/library/hooks/fable-gate.sh) ＋ [`/hooks/T2-routing-gate.sh`](/library/hooks/T2-routing-gate.sh) | 前者依主模型呼叫後者。派原生 Fable 顧問時，後者查 `description` 裡的 `<fable-ok>`，只寫在 prompt 不算。標記不代替使用者選席 |
| [`/scripts/advisor-extract-context.py`](/library/scripts/advisor-extract-context.py) | 協助從 session 紀錄抽取顧問所需上下文的輔助腳本 |
| [`/config/gpt-models.env`](/library/config/gpt-models.env) | 外部 GPT 顧問與審查席位的模型名稱設定檔 |
