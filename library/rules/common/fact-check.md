# Fact-check 紀律

觸發面：涉及具體 repo／套件／library／SDK／API／版本／政策／公司／市場／人物動態，先跑 `/research-before-answer` 再答（案例見 [[fact-check-protocol]]）。

1. **二手衍生產物不當第一手事實**：NotebookLM／舊 session／subagent 摘要皆非第一手，具體 framework／API／feature 必進官方 doc／原碼／實測，「記得／上次查過」無效。
2. **逐一事實點查證**：不得只查主論點而放過順口附帶句（例：順帶提工具底層技術亦須核實）。
3. **CC feature 禁只 `strings` binary**：僅證 identifier 存在，行為證據必為 jsonl 實測或官方 changelog／release note，否則標「未實測」。
4. **官方文件禁信搜尋排序**：改用 `site:<domain>` 或 LCU Google SERP。
5. **WebSearch 必配 LCU 的 Google SERP（ticket model）**：同 query 先讀回搜尋頁再 call WebSearch，不因換入口取消查證。
6. **禁拿退役工具當未來選項**：舉例前查 gh releases／官網／維護狀態。
7. **SaaS 政策以官方 UI 或最新官方 blog 為準**：不只信舊文件或第三方文章。
🔌 接線點：非官方內容抓取 — 見 WIRING.md
9. **對話換 topic 即重新查證**，舊主題事實不延用。
10. **個人歷史回顧並行查 `~/.claude/wiki/`＋`~/.claude/memory/`**；問本人目前資格／能否用新功能則查即時帳號與設定，不啟動歷史檢索。
11. **自動路徑卡住就換來源類型、不推給使用者**：腳本掛升 LCU；LCU 不可用不換他牌 browser，改走官方非瀏覽器管道（`gh CLI` → local clone），用盡來源類型才宣告不可得。
12. **Repo API probe 先釘 repo 版本**：先讀 version constant／設定／lock，未釘版本才用官方預設；版本差造成的失敗不宣稱 spec 與 code 矛盾。
13. **多線索研究中間盤點主動標狀態**：`✓` 已驗證附據、`?` 未查（不作前提）、`✗` 已證偽附據、`??` 承重未知（未標預設 `?`）；結案仍依 CLAUDE.md 證據對位。
14. 判環境查 remote／設定／安裝，同期多份記憶不算獨立佐證；解讀規格片語先讀完整對比句與來源，缺來源不宣稱衝突；公開數字標範圍與日期，無法重現舊數明示撤回。
15. **最新外部題直查外部來源**：用搜尋／第一手／外部查詢工具，不以本機 memory／wiki／session／歷史報告當探索入口或失敗替代（混合題僅歷史部分查本機）。
16. **比較前先對齊口徑**：逐一核對兩邊實際測了什麼、計量單位及對照組。任一項不一致或無法核實，就分開陳述結果與差異，不宣稱重現或等價。
