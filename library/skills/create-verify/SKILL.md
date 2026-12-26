---
name: create-verify
description: "替產品 repo 建立專案級可重跑驗證入口（.claude/skills/verify-{app}/），讓新 session 可照實機路徑取證。Use when /create-verify、要求建立專案驗收流程，或 implement Preflight 缺可重用實機驗收配方且同意初始化。Do not use for 既有配方微調、純單測（tdd）、E2E 契約回歸（e2e-route）或一次性驗收。"
---

# Create Verify

替目標產品 repo 生成一份專案專屬的驗證 skill，讓下一個完全沒看過這專案的冷啟動 agent 能直接啟動真程式、照使用者路徑操作、核對副作用、清理環境並留下可查證據。

## Step 1: 確認授權、檢查 repo 結構並盤點五面

1. **授權與公私邊界**：
   - 使用者當輪主動呼叫 `/create-verify`、以等價自然語言明確要求建立專案驗證 skill，或已在 `implement` Preflight 同意初始化時，即具建立授權；否則寫檔前先問一次。
   - **先查 `.gitignore` 與既有 skill 擺放結構**：若目標 repo 有專屬慣例（例如真實檔放 `.agents/`、`.claude/skills/` 放相對 symlink），照該 repo 慣例；若 `.claude/*` 被 `.gitignore` 忽略，先確認此驗證入口僅留本機使用或另行調整 `.gitignore`。**公司 repo** 預設不直接寫進團隊共用版控目錄，先放本機確認跑穩，推給團隊前另問。
   - **不誤併輕量 commit-before `verify`**：先檢查 repo 是否已有實機驗收用途的 `verify-<app>`；只對**同用途**（含啟動／驅動／取證／清理）的既有驗證 skill 補強，**絕不併入名為 `verify` 的輕量 commit 前檢查 skill**。
2. **先讀 repo，不盤問使用者**：從程式碼、腳本與設定直接查出五項，只有 repo 無法觀察到的資訊（例如外部帳號權限、必測路徑優先序）才問：
   - **Surface**：使用者實際接觸的表面（Web UI／CLI／TUI／桌面 app／API／mobile）；有多個時選主表面並註明其餘。
   - **Run**：本機啟動命令、port、env var、seed data、認證前置與**允許操作的目標環境／測試帳號與資料範圍**（優先沿用 repo 既有啟動腳本）。
   - **Drive**：可程式化驅動方式（優先沿用 repo 既有 Playwright／測試腳本／PTY／curl 入口；若需全新引入瀏覽器 E2E 工具，依 `e2e-route` 由使用者決定）。
   - **Observe**：可擷取的真實證據（截圖、終端紀錄、HTTP 回應、log、exit code、DB／檔案副作用）。
   - **Isolate**：能否與開發中實例並存（獨立 port、暫存資料目錄、獨立 profile、測試後端隔離）；不可並存時明文寫入拒絕雙開，無法確認外部寫入安全範圍的功能標為阻塞或未驗證。
3. 若目前 checkout 無法建置或啟動，**精確回報阻塞並停止**，不擅自修改產品程式碼。

Done when: 已取得授權、確認落點結構與公私邊界、確認 repo 可啟動，並盤點完五項真實資訊（無佔位符）。完成後接 Step 2。

## Step 2: 生成專案驗證 `SKILL.md`

在 Step 1 確認的位置建立 `verify-<app>/SKILL.md`，必含 YAML frontmatter（`name: verify-<app>` 與寫明應用名、表面、觸發條件與反向排除的 `description`）以及下列六段（內容全以 Step 1 實查為準，無佔位符；**憑證只寫取得方式或 env var 名稱，絕不寫入明文值**）：

1. **Launch**：完整啟動命令與「真正可用」的就緒訊號（含 migration／seed 完成）；短生命週期 CLI／TUI 寫建置指令與獨立 PTY／tmux 執行方式。
2. **Doctor**：優先沿用 repo 既有健康檢查或版本指令作為單一唯讀檢查（不另造多餘 doctor 工具），回答「眼前實例值不值得測」（程序存活、建置版本、port 歸屬、認證有效——均依表面**適用時**檢查；短生命週期 CLI 改驗建置身分、必要輸入與退出碼）。
3. **Drive**：使用本 repo 真實穩定選擇器或 CLI 旗標（ARIA label、data attribute、route path、旗標），不用座標與 Tab 順序。
4. **Evidence**：寫明位於 **repo 外或已 `.gitignore` 目錄**的持久證據路徑與核對標準——走真實使用者路徑、同時記錄動作與結果狀態、核對畫面外副作用；dry-run 必實測它實際跳過了什麼。
5. **Cleanup**：只清本輪自己啟動的程序與暫存資料（記 PID 精確終止，不按程序名盲殺）；清理絕不可刪掉 `Evidence` 產物。
6. **Helpers**：若有隨附輔助腳本，設為可執行並在內文列出精確呼叫方式。

Done when: `verify-<app>/SKILL.md` 已建立、無明文憑證且六段依表面填實。完成後接 Step 3。

## Step 3: 依來源建立功能地圖

如果對功能地圖格式需要範例，就在建立檔案前讀 `references/feature-map-example.md`。

- **從 `implement` Preflight 進入（最小版）**：只建立本票實機驗收所需的 **1 條完整路徑**（索引表僅列此 1 項即可），不盤點其他無關功能；完成 Step 4 後於記錄 `feature_base_sha` 前單獨 commit（個人 repo；公司 repo 依 Step 1 邊界處理），避免混入第一張票 diff。
- **手動 `/create-verify`（專案完整版）**：建立 `features/README.md`（索引表必含「驗證狀態」欄，明標哪些已實跑＋證據指針、其餘標「未驗證」）與依專案規模挑選的 **1–5 個**核心功能檔。
- 每個功能檔固定使用四個 H2：`## Sub-features`、`## How to get to it (user POV)`、`## Driving it with <harness>`、`## Gotchas`（缺少前置 seed data 時誠實記失敗原因，不弱化步驟湊綠燈）。

Done when: 已依呼叫來源建立對應規模的功能檔與含驗證狀態欄的索引。完成後接 Step 4。

## Step 4: 交付前必實跑一輪、驗清理留證據並登錄

沒親自跑過的驗證 skill 只是草稿，不得宣稱完成（本步驟的真實端到端實跑即取代 `skill-creator` 的合成行為壓測，完成本步驟不需再跑 `skill-creator`）：

1. 跑 `python3 ~/.claude/skills/skill-creator/scripts/quick_validate.py <生成的 verify-<app> 目錄>` 確認結構合法。
2. 嚴格照剛寫好的 `SKILL.md` 從頭跑完一輪：`Launch` → `Doctor` → `Drive` 其中 **1 個**已建檔功能 → 捕獲 `Evidence` → 執行 `Cleanup`。
3. **清理後實測**：確認本輪啟動程序已退出、port 已釋放（適用時），且 **`Evidence` 檔案在指定持久路徑仍存在且可讀**；在功能索引表標記已實跑功能與證據指針、其餘標為「未驗證」。
4. 若任一步失敗，先補跑 Cleanup；若該步驟涉及外部寫入或送出副作用，先查動作是否已完成再決定是否安全重跑，避免重複送出。
5. 若在替代環境完成驗證，明列替代環境與真實目標環境的差異步驟並標為未驗證；同步更新 `~/.claude/skills/INVENTORY.md` 對應專案段（若該 skill 僅放本機則註記本機限定），並提醒後續改碼沿用 `~/.claude/references/verification-recipes-and-probes.md` 的「驗證配方維護」保持同步。

Done when: `quick_validate.py` 通過、實跑通過、清理無殘留、證據檔案仍可讀、索引驗證狀態與 INVENTORY 已更新。
