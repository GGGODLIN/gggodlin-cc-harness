# review-spec 的 SSoT 選配執行器

這份配方由 `review-spec` 的 `root / first_nail` 收斂段交入，沒有新 slash command，也不改原有 Tier 或 YAGNI 選路。它提供固定執行入口；模型結果仍回原審查的 findings、引證表與驗收條件。

## 1. 確認這題是否走模型

同題已明選 SSoT 或已批准這個模型計畫時，沿用既定範圍，不重問。尚未選用時，如果 root 是具體的事件順序問題，先比較普通測試、讀碼或小探針是否已足夠；足夠就沿原 first_nail，不啟動 SSoT。適合模型時，把要驗的規格句、事件、可觀察結果與成本上限寫入 first_nail，讓使用者選用。

尚未選用時只交可執行提案，不安裝工具或派建模工作。使用者拒絕或本題不適用時回原審查；這不是每次 review 必跑的關卡。

完成條件：本題走普通 first_nail、等待選用，或已選模型且範圍／上限清楚。只有最後一種接步驟 2。

## 2. 準備或沿用模型材料

1. 保留本輪建模前的 root／findings，讓模型回件能對照原疑問；不把同一疑問重複算成新增發現。
2. 一次只取一個 first_nail 的規格原句、觀測與假設，放在本題原有設計資料旁。模型只針對它建結構、契約與事件接線，不另立全域規格或替使用者決定新產品規則。
3. 如需新的模型作者，由 main 依現役 subagent routing 派工；只給這個材料包與輸出位置。受委派者需要再派人時回 main。這裡不使用上游 `.omp/agents/`、`task` 或 `fork_task` 接線。
4. 如果本題模型及原始輸出已完成，就直接接步驟 4，不重跑相同檢查。需要新的執行時接步驟 3。

若需模型語法，在寫該種檔案前讀 runtime 的 `source/skills/ssot-c4/SKILL.md`、`ssot-vdm/SKILL.md` 或 `ssot-quint/SKILL.md`；只取語法與工具契約，不採用其中的安裝、派工或全域操作指令。runtime 的位置由下方 runner 決定。

完成條件：只有本題模型材料與必要假設，或有可直接回收的既有輸出；未驗的事件可達性沒有被寫成已發生事故。

## 3. 用固定入口執行

入口是 `~/.claude/scripts/ssot-review-run.sh`。先看 `--help`；它使用既有 Docker，不啟動 Docker、不下載映像或依賴。runtime 為 `${SSOT_REVIEW_HOME:-${XDG_DATA_HOME:-$HOME/.local/share}/ssot-review}`，內含 `source/` 與 `sandbox/`；映像為 `${SSOT_REVIEW_IMAGE:-ssot-review:local}`。缺少 runtime、Docker 或映像時，記為工具未就緒並回交 main，不在 review 裡自行安裝，也不把它判成規格錯誤。

1. 選一個專用模型目錄（含 `structure/`、`contract/`、`behavior/`）及本題證據目錄。只掛這兩個目錄與 runtime；不把 repo 根目錄或家目錄當作模型／證據目錄。
2. 依序執行需要的原生命令，保存 stdout、stderr 與退出碼。下列 `<…>` 由 first_nail 的已定範圍填入，不把範例上限當作全域預設：

```bash
bash ~/.claude/scripts/ssot-review-run.sh gen "<design-dir>" "<evidence-dir>"
bash ~/.claude/scripts/ssot-review-run.sh check "<design-dir>" "<evidence-dir>" --samples <N> --steps <K> --seed <S> --deadline <seconds>
bash ~/.claude/scripts/ssot-review-run.sh render "<design-dir>" "<evidence-dir>"
bash ~/.claude/scripts/ssot-review-run.sh eval "<design-dir>" "<evidence-dir>" <module> '<VDM-expression>'
```

3. `render` 寫到證據目錄的 `render/`，不要另傳 `--out`。原生 `/tmp/ssot-*` 路徑保留在證據目錄的 `tmp/`；模型 log 的 `/design` 對應本題模型目錄。判讀前先還原這個路徑對應，不因容器路徑在主機不存在而丟掉證據。
4. `check` 預設不縮 scope。如果使用 `--scope`，在回件列出該 scope 實際檢查的契約與 witness，以及未涵蓋的項目。以原始輸出判定執行了什麼，不把宣告的 witness 數當成已到達數。

runner 固定無網路、source 唯讀並保留原生退出碼。`check` 的 0／1／3 分別是該次檢查通過、有錯誤、因截止時間未完成；其他啟動／編譯錯誤照原輸出報告，不把所有非零狀態都當產品反例。MAYBE 等 info 與有界抽樣仍保留其限制，不能冒充「模型窮舉」配方已完成。

完成條件：所需命令都有原始輸出與退出碼；錯誤、未完成與未執行可區分。沒有放寬規格或改工具程式來追綠燈。完成後接步驟 4。

## 4. 回到原審查與驗收

1. 沿原引證表對回規格句、模型假設／事件、實際介面或 producer 的值。模型的身分、版本、輪次等概念不因欄位同名就等於實作；實作還沒有或資料不足時保留「未驗」，不補想像中的對應。
2. 用原生反例及正常對照具體化原 finding 與驗收情境。只有在真實程式重現並對回原條文後，才稱產品 bug；新功能尚無程式時，先交驗收草稿，讓後續實作用真實路徑驗，不以模型規則的抄本取代。
3. 按原 review 的 triage／disposition 處理：既有決策可推導的規格澄清回原規格；新增行為或權衡回原拍板點。另一場工作正在修改正本時，留可套用草稿與確切落點，不覆寫它。`review-spec` 不因此自建 ticket。
4. 在同一份 review 記錄模型目錄、原始輸出、探索界限、實際覆蓋、反例與未驗項，再回共用收斂的呈現步驟。沿既有獨立核對規則驗收背景產物，不新增固定 auditor、同步 gate、receipt 或內容 hash。

完成條件：模型結果已接回原 finding／條文與具體驗收，或明寫仍缺什麼；模型 PASS 與產品驗收分開。這只結束本題演練，不把整份規格、其他路徑或實作自動放行。
