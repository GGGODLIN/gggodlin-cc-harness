# 外部比賽後台完封核對清單（Portal Closeout Checklists）

## 1. Devpost 產品／工具黑客松（公開頁 ＋ 私密評審表單雙軌同步）

Devpost 的公開作品頁（`Project details`）與評審私密表單（`Additional info`）分開儲存；只推 GitHub 或只改公開頁會讓評審在計分後台看到舊版連結或空白欄位。

1. **公開頁（`Project details` / `Project overview`）**：
   - `DEVPOST_SUBMISSION.md` 採獨立於工程 README 的評審敘事（首屏先交代痛點、適用對象 `Who it's for` 與核心體驗，技術細節放後段），避免整份工程附錄直貼導致未渲染 LaTeX 或檔名表佔滿首屏；內所有圖片與儲存庫連結皆改用完整 `https://raw.githubusercontent.com/<owner>/<repo>/main/...` 或 `https://github.com/...`（根相對路徑 `/docs/...` 在 Devpost 渲染必回 `404`）。
   - 上傳自訂 `Thumbnail image` 與 `Image gallery` 截圖，為重要截圖填寫一句人話圖說（caption），並提供至少一種清楚展示核心互動的視覺證據（GIF、實錄影片或前後對照圖擇一）；貼上連結時以精確選擇器確認未誤蓋底部的 `#software_video_url`（演示影片須設為 Public 或無密碼 Unlisted、片長嚴守該場上限，先照主辦規則與最新公告必拍項，未指定秒數偏好時以專用測試帳號實錄完整核心流程並抽幀確認無私訊／憑證入鏡）。
2. **私密評審表單（`Additional info`）**：
   - **新舊專案與時間分界（Provenance）**：對照 `git log --reverse --format='%h %ai %s'` 的第一筆提交時間與官方徵件起算時刻。若在開門前已有原型或套用官方 starter 模板，嚴禁竄改 git 歷史隱藏日期；依規則選填對應選項並寫明 commit SHA 分界與徵件期內的新增範圍。
   - **真實平台識別碼與安裝入口**：凡要求填寫 `App ID`、市集／主控台安裝連結、`Codelab` 網址或模型清單的欄位，填入已部署上線並實測回 `HTTP 200` 的真實值，不填佔位假 UUID 或原始碼 `.tsx` 檔案連結。
   - **免設定測試指引**：提供評審免自備金鑰即可一鍵走完核心閉環的線上網址與步驟（提供評審專用通行碼或清楚標示離線重播之最小體驗入口均符合要求，具外部副作用的操作須隔離；若主要雲端免費層有冷啟動休眠，同步附上零冷啟動備援網址）。
3. **送件狀態確認**：點擊 `Save & continue` 直至最終確認頁顯示 `SUBMITTED (5/5 steps done)` 或綠色 `Project submitted!` 橫幅；若另有加分部落格（如 DEV.to）或社群貼文獎，同步檢查文章內的路徑與條款編號與最新 `main` 一致。

---

## 2. Kaggle 競賽（Writeup 論文賽 ＆ Code / Leaderboard 演算法賽）

1. **空目錄重現隔離測試**：在全新的空白暫存目錄（模擬 `/kaggle/working` 無本地儲存庫環境）單獨執行重現 Notebook，或透過 `kaggle kernels push` 推上 Kaggle Cloud 實跑完畢確認 `KernelWorkerStatus.COMPLETE`，避免因漏抓儲存庫檔案而拋出 `FileNotFoundError`。
2. **字數、統計精度與文碼一致**：
   - 若為 Writeup 賽道，在編輯器全選清空後貼上新版內文（防止富文本編輯器將新稿疊加在舊稿前面導致字數翻倍超標），確認右上角字數低於官方上限（如 `<= 3,000 Words`），並勾選提交狀態為 `Submitted!`（非 `Draft`）。
   - 小樣本檢定（如 McNemar）不用小數點後幾位 `round()` 把極小 $p$ 值截斷成 `0.0`（保留科學記號如 `3.73e-9`）；文章內引用的輔助函式名、重試參數與各實驗組數據須與圖表及 `metrics` 產物逐欄一致。
3. **規則 3.6.b 公開程式碼分享**：若賽期公開了外部 GitHub 儲存庫或重現 Notebook，同步於該賽事 `Discussion` 發布公開分享貼文（新註冊未滿 7 天的 Kaggle 帳號無法在討論區貼外部網域連結，改貼站內公開 Kaggle Notebook 網址並以純文字標註 GitHub `owner/repo`）。

---

## 3. Web3 ／ 鏈上黑客松（NEAR / EVM / Solana 等）

1. **真實上鏈與公開交易收據**：凡規則要求自有合約或鏈上互動，必須實際部署至指定網路（Testnet 或 Mainnet）並執行核心狀態轉換交易；在 `README.md` 與前端驗證器中附上區塊瀏覽器可查的真實合約帳號與交易 Hash（禁止只對 `.rs`／`.sol` 原始碼做字串 `.includes()` 假裝已驗鏈）。
2. **驗簽與機密運算誠實邊界**：密碼學驗簽必須呼叫真實曲線恢復或驗簽函式（如 `@noble/curves` / `ed25519`），不寫字串相等假驗簽；若未接上真實硬體 TEE 證明，明確標示為離線簽章樣本並移除不符實作的 `privacy` 等過度勾選賽道。
3. **主網收款錢包與單次送件紀律**：獎金收款地址須由參賽者本人提供並於截止前完成主網入金啟用（不可由代理憑空捏造未初始化之隱式空帳號）；支援單次 API 送件的平台送出前先印出完整 JSON 供使用者確認，事後修正走官方變更表單而非重複送件。
