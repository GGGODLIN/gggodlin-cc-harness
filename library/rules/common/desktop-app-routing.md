# Desktop app routing

- 操作非瀏覽器 Mac app 或使用者說「computer use」：預設入口、LCU 阻塞硬停、使用者明指才改道，皆沿用 `browser-routing.md` LCU 條款。
- 先由真實回件確認目標 app／視窗與新鮮元素再操作並讀回驗證；工具成功不代替畫面或磁碟結果，Unicode 輸入須讀回確認。
- LCU 阻塞不自動改用 Peekaboo；不代點 macOS 安全與隱私權限。
- 僅使用者明指 Cua 時，依 `reference_cua_driver_macos_gui_automation_2026_09_30.md` 操作。
- **怎麼看成品**（只用來看畫面，不算繞過 LCU 硬停；截完用 Read 看圖）：
  - 網頁：LCU。
  - 本機 HTML 檔：`playwright screenshot --channel chrome --full-page "file:///絕對路徑" <暫存>/out.png`（LCU 會擋 `file://`）。
