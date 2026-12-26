`ccsi` 能在本機搜尋 Claude Code、Codex 和 Pi 的歷史對話，找回當初的決定和修改紀錄。

**新索引可以單檔試跑。** 如果已經有舊索引，請先備份原程式和資料目錄，再用下方的測試確認升級行為。

## 先用一則虛構對話試跑

需要 Python 3.9 以上，且該 Python 連結的 SQLite 須為 3.43 以上，支援 FTS5 `trigram` 和 `contentless_delete`。在這份 repo 的根目錄執行下列範例。它只在新建的暫存目錄建立對話和索引，結束時會印出可自行移除的目錄。

```sh
(
  set -eu
  demo=$(mktemp -d "${TMPDIR:-/tmp}/ccsi-example.XXXXXXXX")
  export CLAUDE_CONFIG_DIR="$demo/claude" CODEX_HOME="$demo/codex" PI_CODING_AGENT_DIR="$demo/pi" CCSI_DB_DIR="$demo/index"
  mkdir -p "$CLAUDE_CONFIG_DIR/projects/example"
  printf '%s\n' '{"type":"user","timestamp":"2026-12-01T00:00:00Z","message":{"role":"user","content":"示範決定先保留原稿"}}' > "$CLAUDE_CONFIG_DIR/projects/example/demo.jsonl"
  python3 -I cc-session-index/ccsi index
  python3 -I cc-session-index/ccsi search '示範決定'
  printf '試跑目錄 %s\n' "$demo"
)
```

預期只掃到一個檔案，搜尋結果會標出 `>>>示範決定<<<`。如果出現 SQLite 需求提示，請先確認 `python3` 連結的版本。

## 測試舊索引升級

測試用的 `ccsi-v2.py` 與本 repo 在 commit `144abc54` 的 `cc-session-index/ccsi` 內容相同。工具的 [MIT](/library/cc-session-index/LICENSE) 授權書隨附在工具目錄內。

在 repo 根目錄執行下列[相容性測試](/library/cc-session-index/test_ccsi.py)。測試會在暫存目錄建立虛構對話，用 Python 執行[舊版程式](/library/cc-session-index/testdata/ccsi-v2.py)建立索引，再用新版確認升級前後都能搜尋舊對話。舊版只供測試，不需要加執行權限，也不要用它取代 `ccsi`。

```sh
python3 -IB cc-session-index/test_ccsi.py -v ContentlessUpgradeTest.test_v2_upgrade_keeps_searchable_old_db_until_replace
```

預期最後一行是 `OK`。這項測試只使用虛構資料，無法確認個人索引的狀態。

## 使用自己的對話

如果要索引真實對話，先閱讀[資料來源與儲存位置](/library/cc-session-index/README.zh-TW.md)。將 [ccsi](/library/cc-session-index/ccsi) 連到 `PATH` 中尚未使用的 `~/.local/bin/ccsi` 後，執行 `ccsi index`。搜尋時仍會讀取原始對話檔，索引和輸出都應保留在本機。直接執行 `ccsi search` 不需要另外安裝 `tri-recall`。

如果要停用，先停下自行設定的[排程](/library/cc-session-index/README.md#scheduled-background-refresh-optional)，再移除自己建立的連結。程式連結和索引資料分開存放，移除連結會保留資料。另見[獨立 repo](https://github.com/GGGODLIN/cc-session-index)。
