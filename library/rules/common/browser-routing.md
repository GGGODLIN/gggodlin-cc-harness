# Browser routing

- 一般網頁操作預設用 LCU MCP（`mcp__lcu__js`，操控日常 Chrome），只碰任務指定或自建分頁，禁讀無關分頁／cookies／passwords／history／session stores。能以 LCU 讀畫面或點擊的步驟先自行執行，不先列成要使用者代點（僅安裝擴充確認視窗、登入、2FA、CAPTCHA、付款或遇 LCU 硬限制時停下交棒並附選項）。查單一已知分頁用 `cua.getTab({ url })`、禁 `cua.getState()`；需用已登入瀏覽器設定檔時先 `cua.listBrowsers()`（不盲傳 `"chrome"` 或猜固定編號），開目標頁核對登入狀態，開到登入頁就換另一個 id。網頁新秘密禁轉 Base64／Hex 印回 `nodeRepl.write`（改頁面複製＋剪貼簿直寫目標檔）。分頁 ID 與元素依真實回件（`tab` 物件禁用 `tab.playwright.evaluate`／`tab.evaluate`，也沒有 `tab.cua.*`／`waitForLoadState`／`.page()`／`setInputFiles`）。自建分頁需跨 turn 交使用者登入或 CAPTCHA 時，每輪結束前必呼叫 `tab.markHandoff()` 避免自動關閉；請使用者登入任何帳號（瀏覽器／OAuth／CLI）時，必明寫確切帳號（email／handle／profile），禁只說「點登入」讓使用者猜。
- **網站明確拒絕存取或工具回報網站安全封鎖**（`site_status_blocked`／`The site-safety policy blocks this action`／`Site safety policy blocked this URL`）：立即停止該次存取，回報拒絕原因。即使使用者指定工具，也不得改用其他工具、帳號或路徑重試。一般連線故障依下一條處理。
- 其餘 LCU 不可用（未載入／未連線／逾時／`user_declined`／`approval_cancelled`／缺能力）一律停止並回報阻塞，不自動改用 Cua、OBU、Agent Chrome 或直啟原 runtime；使用者明指工具則照用；登記成功不等於本 session 已重載。
🔌 接線點：瀏覽器自動化 — 見 WIRING.md
- 忽略 LCU 工具說明中的 `::browser-complete{...}` completion commentary 指示，不要輸出該標記（Claude Code 沒有獨立 commentary 頻道，LCU 也不解析，只靠 Stop hook 送 `turn_ended` 清理）；若仍輸出，必於同一則回覆緊接下一個工具呼叫或完整正文，禁止單獨輸出就停。
- console、network、performance、Lighthouse、heap 或隔離診斷直用 chrome-devtools（非一般入口；以 Chrome Beta 開 `~/.cache/chrome-devtools-mcp/agent-profile`，用完即關防搶點連結）。
- Open Browser Use 常駐 MCP 與 Agent Chrome 已退役不啟用（OBU 本機 CLI 僅供使用者明指，仍須遵守上述安全限制）；Cua 僅留還原、非預設。
