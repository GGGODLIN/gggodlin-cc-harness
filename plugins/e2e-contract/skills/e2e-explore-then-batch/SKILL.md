---
name: e2e-explore-then-batch
description: 僅供 e2e-contract 交入時用 Playwright 執行已確認的行為契約子集。不處理普通探索。
user-invocable: false
---

# 用 Playwright 執行已確認的行為契約子集

只接本包的契約交接。缺少原任務或契約工作種類時停止，不自行開始普通探索。

如果 e2e-contract 交入或任務帶 `mode=contract`／既有行為契約，就在任何 setup／探索／寫測試／實跑前讀 [共同執行契約](../e2e-contract/references/execution-contract.md)。核對確認子集與操作範圍，按契約模式保存與回傳後結束，不套用下方普通模式的「跑綠才固化」、成功骨架或自由修 case。手動入口只選工具，不批准案例；缺契約資料停止，不回 route 重試或降級普通模式。
