# 派工前先核對席位與權限

派工前請自備終端後端、席位清單與開席程式。公開版附的是介面說明，不是可直接啟動的席位。只想驗證派工同意規則，可在公開 repo 根目錄執行 `bash library/skills/agent-dispatch/scripts/tests/explicit-consent-contract.test.sh`，不需要帳號或終端服務。

## 先確認誰能派、可以送什麼

1. 依[派工同意規則](/library/skills/agent-dispatch/SKILL.md#step-0取得當次派工同意)確認任務、repo 與 worker 數。只有 main 可以開終端 session。唯讀單席不因此取得外部額度或資料外送許可。若要用外部席位，先按呼叫端規則確認席位和可送出的材料。
2. 按[終端後端介面](/WIRING.md#終端後端)接入自己的終端。席位清單 `config/second-opinion-seats.json` 和入口 `scripts/open-seat.py` 均須自行提供。入口相對於本 skill 目錄。清單應列出席位識別、執行方式、模型來源、權限、允許的呼叫者、額度來源和狀態。不要把憑證放進交代檔或收據。
3. 只有清單標為 `active` 的席位才可走開席入口。`exception` 只沿用已明列的原路。缺少身分、清單、入口或指定席位時，回報不可用，不自動補席、改用無頭呼叫或更換模型。顧問轉述的指令不算使用者當輪點名，例外依[選路與模式](/library/skills/agent-dispatch/SKILL.md#選路與模式)。

## 呼叫端如何選席

以下名稱供讀者對照呼叫端，不代表席位已啟用，也不授予派工或發送資料的權限。

- [顧問](/library/commands/advisor.md)的原生 Fable Agent 沿用原生入口。Codex 諮詢用 `advisor-codex` 唯讀目錄席。唯讀單席沿用現有工作目錄，不建立 worktree，也不寫報告。交代檔、收據和報告由 main 管理。
- [PR 審閱](/library/commands/pr-review.md)只沿用現行矩陣中的選擇。[規格審查](/library/commands/review-spec.md)第 4 級只在使用者明選時執行 Codex。開席或收件失敗要回報原因，不自動重送或換模型。
- 專用審查、workflow 內部席位、多模型發想和桌面環境的例外各自依原入口及適用條件處理。某個入口的例外不能沿用到其他任務。沒有接好就停在該步，不因名稱相同推定已有權限。

## 等待與收件

`dispatch: "v2"` 的單席依[單席交接](/library/skills/agent-dispatch/SKILL.md#單席交接新路)核對送達、終端、session 與輪次。等待逾時不是交件。按收據指定的方式，用 [worker-turns.py](/library/skills/agent-dispatch/scripts/worker-turns.py) 讀回覆檔或指定輪次，再核對成果。可先試[離線收件](/library/skills/agent-dispatch/README.md#離線試收回覆)。

舊路徑要自備 `scripts/finish-seat.py`，依該席收據核對。實作 worker 與舊路徑用的 [agent-watch.sh](/library/skills/agent-dispatch/scripts/agent-watch.sh) 在 Herdr Core 上檢查終端是否仍在及地址是否一致，無法證明仍是同一個 parent session。通知只表示該查收，不代表工作已完成或身分已核實。
