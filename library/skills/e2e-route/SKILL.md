---
name: e2e-route
description: Use when 自然語言要求探索／固化瀏覽器 E2E、擴案例、確認文件／fork 補丁行為或跑既有行為契約回歸（含已指定 Playwright／TesterArmy），或手動 /e2e-route。Do not use for 手動點名子 skill、純單測／API 測試、一次性 UI 驗收或普通紅燈除錯。
---

# E2E 工具選擇

自然語言 E2E 的自動選用先進本入口，即使已指定工具或同題續做，也由路由交入子 skill；只有使用者手動點名子 skill 可以直達。先經路由不代表每次都問：已有有效選擇就直接交入，沒有才問。路由不建立測試、啟動 app、安裝依賴或重寫兩套流程。

## 0. 辨識工作種類

1. 依文件／code 提預期給開發者確認、保護補丁行為、續做本題契約或重跑已確認案例，使用 `work-kind=contract`；普通探索／固化／擴案例維持原工具流程。只討論、研究或設計 skill 不啟動任何 E2E。
2. 同題確認／續做沿用已知工作種類與契約位置，新的獨立任務重新辨識；不要只因這次說「繼續」就沿用另一題的批准。這是本地提示內容，不是新增平台欄位。

辨識後接第 1 步；路由不替人批准案例，也不 setup／寫測試／操作 app。

## 1. 找本任務的選擇

依序看使用者這次的明示選擇、同一任務上下文已有的使用者選擇；最新明示選擇優先。手動點名子 skill 也算選擇。

- Playwright、PW、舊版、`/e2e-explore-then-batch`：走舊版。
- TesterArmy、tester-army/e2e、新版、`/e2e-tester-army`：走新版。
- `a`／`b` 只有緊接本路由選單時才代表工具；其他選單的答案不算。

「直接做」、環境已備妥、repo 已有某套依賴，都不是工具選擇。同一任務選過就沿用，不因固化、擴案例、失敗修正或重跑而再問；新的獨立任務重新選，不寫全域預設。

如果沒有明確選擇，就只問下面這題並停住，收到回答才接第 2 步：

> 這次用哪套？
> a. Playwright 舊版：原本的探索、固化與批次流程。
> b. TesterArmy e2e 新版：官方 skill＋e2e 框架。

## 2. 呼叫對應入口

如果是 `work-kind=contract`，就呼叫 `Skill(e2e-contract)`，交入原始任務、已選工具、契約位置及同題確認／續做資料，註明由 route 正式選派；然後結束路由，不直接進執行子 skill。e2e-contract 負責核對人的確認再交選定工具。

交入任一子 skill 時，在交入內容加上這句：「如果在 M5 上，第一次真正執行 e2e（`npx playwright test`、`npx e2e run`、`npx e2e explore` 等，平行探索也算）前，先用 `cloud-sandbox` 選外派目標。」子 skill 的執行步驟沒寫這點，TesterArmy 是上游原檔，不在那裡改。

如果是普通工作，保留下面原路徑：

1. 如果選舊版，就呼叫 `Skill(e2e-explore-then-batch)`，把原始任務與本次選擇一起交入，註明本次由 e2e-route 選派。
🔌 接線點：E2E 測試服務 — 見 WIRING.md
3. 子 skill 接手後結束路由；不要平行啟動另一套，也不把選新版解釋成批量遷移既有 Playwright 案例。

這是模型選用指引，不是機械攔截器；執行與產物由子 skill 負責。
