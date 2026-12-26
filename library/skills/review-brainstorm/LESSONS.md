# review-brainstorm Lessons

- 2026-11-01 建立：借鑑 `google/elephant-goldfish-model`（EGM）的 `/egm-brainstorm` 6-lens Goldfish shootdown 設計。保留「一視角一隻獨立零記憶 subagent（共 6 席平行）」的視角隔離結構，避免單一 subagent 內部自我錨定；模型固定綁 `architecture-critic`（`model: opus`），不設 `model: inherit` 以固定審查模型基準、避免隨主對話模型浮動。不加常駐 `skill-verify-auditor`（單次執行已平行派出 6 隻 opus subagent，再加第 7 隻 auditor 延遲與額外呼叫開銷不成比例；改由 Step 3 固定檢查 6 席狀態表與落檔存在）。
