# Architecture Visual Candidate Gate — Actual-Delta 執行配方

`~/.claude/skills/implement/SKILL.md` Step 8 的回填頁共用第 3 點。如果是 `candidate` 且人類選擇 `a. 產生回填頁`，就接第 4–11 點送審。

🔌 接線點：架構圖產生與審批 — 見 WIRING.md
4. 送審前驗證 SeeCode receipt 路徑、`mode=built`、`artifacts.page.path`／存在及收據 `head_sha` 是否等於最終 `head_sha`。確認計畫與回填對應同一組 `feature_base_sha`／`head_sha`，並在目標 repo 執行 `git merge-base --is-ancestor <feature_base_sha> <head_sha>`：非 0 代表 base 已不是最終 head 的祖先（例如歷史被重寫），closeout 維持 `BLOCKED`，不得啟動 adapter。沿用 `~/.claude/plannotator-review/artifacts`，核准檢查 hook 只放行該根目錄內的收據。receipt 缺失／無效、artifact 缺失、source receipt drift、base/head/final-head mismatch 都讓 closeout 維持 `BLOCKED`，不得啟動 adapter。
5. 驗證全過才啟動唯一一支 adapter background task，執行 `Bash(run_in_background=true): node ~/.claude/scripts/plannotator-review.mjs actual-delta <seecode-receipt> <head_sha>`。記錄 `adapterTaskId`、SeeCode receipt identity 與 `head_sha`，先呈現回填頁與 SeeCode receipt。
6. Bash 回報 `running in background` 或 `moved to background` 代表 adapter task 仍在執行，不是 adapter timeout。adapter task 還是 live 時不得啟動第二支、不得讀未完成 receipt，也不得要求 top-level human 用 user shell 重跑；若收到重跑要求，回覆現有瀏覽器審閱仍在等待，繼續等同一支 task。等 harness `task-notification` 明確回報 `completed` 或 `failed`，不主動輪詢；通知後只用 Read 讀 output file 一次，接受唯一 final JSON 的 `receipt` path。task failed、final JSON 缺失／重複或 receipt path 不唯一都維持 closeout `BLOCKED`。
7. 只有 Adapter exit 0 且唯一 receipt `decision=approved`、`transition=accepted` 綁同一最終 `head_sha`，才寫 accepted outcome。保存 SeeCode receipt path、adapter receipt path、feedback、最終 `head_sha` 到 visual decision／closeout handoff。
8. 記錄 visual decision `accepted` 並允許 shipping。`Approve with Notes` 仍算 accepted，保存 notes 不阻擋。Shipping 另要求 clean tree、最新 `review-implement` terminal outcome、最新 adapter visual decision receipt 全都綁同一最終 `head_sha`。
9. Adapter exit 1 且 `decision=annotated`、`transition=classification-required` 時，保存 feedback、維持 closeout `BLOCKED`；top-level human 只分類 `artifact-inaccurate` 或 `architecture-rejected`，agent 不得猜測。classification no-answer 仍 `BLOCKED`。
10. 如果是 `artifact-inaccurate`，就用同一組 `feature_base_sha`／`head_sha`，按回饋修原計畫 JSON 的副本中的 `diagrams` 與回填 JSON。副本的 `changes` 保持原樣，以便回填 `index` 對應，原計畫檔不覆寫。重跑 SeeCode `built`（不帶交付旗標），驗收據後再重跑 adapter，不修改 code、不建立新 commit。`architecture-rejected` 回到 implement；code change 建立新 commit，使先前的 review-implement Run 與 visual decision 同時失效，兩道 gate 都重跑。
11. `dismissed`、adapter timeout、`gate-error`、無效或缺少 result、result／artifact／source-receipt／head drift 與其他 adapter／receipt 錯誤都維持 closeout `BLOCKED`；Bash 把 live task 移入 background 不算 adapter timeout。不會變成 waiver 或 `accepted`，並保留 receipt identity。整合 rollback 移除 Plannotator adapter／runtime 變更與 receipts，保留既有 Archify trial evidence。只有 `not-applicable`、`waived` 或有 evidence 的 accepted adapter outcome 才算完成，其餘維持 `BLOCKED`。
🔌 接線點：架構圖產生與審批 — 見 WIRING.md
