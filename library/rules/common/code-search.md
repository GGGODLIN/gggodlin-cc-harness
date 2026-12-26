# Code search

🔌 接線點：全機文件定位 — 見 WIRING.md

**定位／理解** → 本機原碼先 `mcp__code_search__search`（未載入暫用 `mcp__semble__search`），先看狀態與路徑／行號再 Read；遠端 repo 用 `mcp__semble__search`，相似碼用 `mcp__semble__find_related`。

**程式碼歷史動機**（追問為何這樣寫，或擬移除目的不明的 retry／timeout／sleep／特例 guard）→ 動手或下結論前讀 `~/.claude/references/verification-recipes-and-probes.md`「程式碼歷史動機追查」，先查 `git blame -L`／`git log -S`，不足再沿 PR／票號擴查，分報「當初為何加入」與「目前由誰保證」。

**完整枚舉**（改名前盤點、audit、所有 caller）→ 用 `command grep`（或 `/usr/bin/grep`、`find ... | xargs -0 command grep -l`），禁裸 `grep -r`（CC 的 ugrep shim 帶 `--ignore-files` 會漏 `.gitignore` 檔）；含 build 加 `--exclude-dir`。多 repo 根（`/`、`~`、`~/.claude`、`~/Desktop/projects`）先縮到目標 repo，縮不了照[枚舉範圍與逾時](/references/code-search-enumeration.md)排除產物（`~/.claude` 必排 `projects`）與 >5 GB 子目錄並列排除項。撞 120s 逾時轉背景即同輪 `TaskStop`，僅准縮範圍重跑一次，仍逾時停手回報未搜範圍。

**歷史決策／Session 檢索** → **先跑 `tri-recall "<問題或關鍵詞>" -k 8`**（預設純本機，可加 `--json`／`--no-expand`；聯查 QMD＋`ccsi --short-scan`＋`claude-mem`，優先更正結論）。讀完結果仍不足以回答時，由當前 AI 判斷：僅當問題本身確定可公開，才自行加 `--expand` 交給 Terra low 補搜一次，保留首輪證據。不得只看筆數決定。私人、公司、敏感、無法確定可公開或使用者指定純本機的查詢一律留在本機，禁外送原文、摘錄或路徑。

查原文或篩 vendor 用 `ccsi search "<query>" -k 5`（`-C 2`、`--exclude-session <UUID前綴>`、`--vendor {cc,codex,pi}`；剛發生先 `ccsi index`；純 2 字中文加 `--short-scan`；禁無界掃 `~/.claude/projects`）；跨場時間篩選或統計聚合用 `ccsi schema`＋`ccsi query "<SQL>"`（勿手寫腳本連 `index.sqlite`）；看 `tool_result` 或長全文用 `ccsi events --session <id>` 或讀單一 `.jsonl`。

🔌 接線點：程式碼搜尋 — 見 WIRING.md
