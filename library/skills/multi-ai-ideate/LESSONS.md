# multi-ai-ideate Lessons Learned

- 2026-11-02：早期實戰未讀官方工具源碼即盲想 3 個表層點子 → 落地為 Step 1 Grounding Gate 硬規則。
- 2026-11-02：平行呼叫 5 顆模型時 `gpt-6-astra` 偶發回 0 bytes → 落地進 `scripts/run-ideation-fanout.sh` 的自動重試 1 次機制。
- 2026-11-04：開放賽選題時撞上 4 種假好點子（網頁刺繡機評審無感、退訂會員跨屆爛大街、消費者手動分析廣告違反人性動線、宣稱繪圖套件把 20 畫得比 50 高違反底層數學機制） → 落地為 Step 2.3 與 Step 4.1 的「全網跨屆萬年老梗查重」與「真實痛點與工程常識三問（評審共鳴、人類動線、底層機制）」。
- 2026-11-07：實戰合成「1+2 合體版」時，因查詢綁了 `hackathon` 字樣、搜了自創代號／多詞交集且只查左半邊（`upgrade/migration`）漏查右半邊（`patch/bounty`），漏抓只寫 `"on NEAR"` 的 6 個修補賞金撞題庫 → 落地為 Step 1.4 與 Step 4.1(a) 的「不綁 `hackathon`、不搜自創代號、每次只放 1 個通用機制名詞，且合體版每半邊子機制獨立拆解查重」規則。
- 2026-11-08：`run-ideation-fanout.sh` 原本只傳 `--tools ""` 未傳 `--strict-mcp-config`，導致 5 席模型在背景各自呼叫 14～30 次全域 MCP 工具（搶用 Chrome LCU 甚至開 macOS `TextEdit.app` 想寫副檔），且 `devin-plugin/grok-4-7` 週額度 429 撞上 `CLAUDE_CODE_MAX_RETRIES=60` 空轉 20 分鐘 → 在 `run-ideation-fanout.sh` 補入 1-token 預檢探針（`probe_seat` 遇 429 1 秒內回 `skipped_probe`，保留 `grok` 席位待額度恢復）與 `--strict-mcp-config --tools "" --append-system-prompt` 強制純文字直出。
- 2026-11-08：多場實戰初版發想包在正面段落偷塞括號具體舉例（如 `SLA 違約金分攤`）或預先列舉從公開競爭者／論壇讀來的「4 點結構盲區（50.8% 孤島、FastAPI Depends、0.829 圓錐、Local Pass Global Fail）」，導致 7 席模型被 1 對 1 錨定照抄並製造「6/7 席假共識」 → 落地為 Step 2 的 Anti-Anchoring Gate（第 2 節只放純中立介面與環境規格，競爭者／論壇發現一律歸入第 3 節避開區，正面段落嚴禁塞 N 點盲區診斷與括號題目舉例）與 Step 4.2 的「真假共識檢驗（Echo-Chamber Audit）」。
- 2026-11-11：稽核開放賽發想紀錄抓出誤把「撞領域」當「撞機制」一刀封死全部 3 個得獎主戰場（AP 發票、PR 沙盒、B2B 比價），且 71 案雙軌實證與盲測顯示開放賽 `1 無卡 + 4 視角` 大勝 `5+0`（9 vs 6 機制，但須要求覆蓋最高獎金主賽道防偏科）、固定演算法賽塞抽象卡反排擠目標引擎盲區假說（`5+0` 8 條勝 `1+4` 6 條） → 落地為 `references/dual-track-lenses.md`、`run-ideation-fanout.sh --prompt-dir`、Step 2.3 `【保留高重量領域】×【僅禁一階淺層做法】` 配對格式，以及 Track A `1+4` vs Track B `5+0 + ≤1h 消融 + 合成 6 紅線對表` 分流。（盲測限制，2026-12-19 補：當時盲測包清理檢查回報 `leak_tokens: 0`，評審卻指出其中一份候選外洩題目代號，「`1+4` 大勝 `5+0`」可能受代號洩漏影響，未重跑乾淨盲測）
- 2026-12-07：`Even Realities PinGuard` 復盤顯示 Step 2.3 固定舉企業內控為高重量主戰場會把個人穿戴賽帶偏至低頻管理後台，且為防呆移除配分優先的即時讀寫互動、栽入佔逾半件數的擁擠賽道 → Step 2.3 改由步驟 1.2 官方評分權重與好作品原文導出高重量領域、新增第 5 問「配分主軸完好問」，並在獎金同級且品質相近時以當下公開可見件數較少作次要取捨。
