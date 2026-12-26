在 macOS 上，讓 `Read` 改讀大圖的 JPEG 縮圖，保留原圖。

**安裝前**：這支 hook 直接呼叫 `/usr/bin/sips`。只有 Python 圖片套件不能替代它。先確認下方命令的 Python 3 與 `sips` 都能執行，再將 `hooks/read-image-shrink.py` 複製到 `~/.claude/hooks/`。缺 Python 時無法啟動。若在受限沙盒內執行，需允許 macOS 系統暫存目錄寫入，否則 `sips` 無法產生縮圖並回退讀取原圖。縮圖失敗時照常讀原圖。

支援的圖檔至少 150 KiB 且長邊超過 1568 像素時，改讀長邊 1568 的副本。縮圖會損失細節。預設快取為 `~/.cache/read-image-shrink/`，檔名含原路徑線索。請勿與其他資料共用：縮圖時會嘗試清掉其中超過 7 天的檔案。

要檢查原圖細節時，在 `~/.local/state/read-image-shrink/` 建立空檔 `disabled`（目錄不存在就先建立）。移除該檔即可恢復。撤下註冊不會刪除快取。

**註冊**：在 `~/.claude/settings.json` 的 `hooks` 加入下列項目（與公開版 `settings.json` 相同）：
- `PreToolUse`（matcher `Read`）：`/opt/homebrew/bin/python3 -I ~/.claude/hooks/read-image-shrink.py`

**測試**：`hooks/read-image-shrink.test.py`。
