# WIRING

公開版拿掉了下列個人接線點。文件裡對應的位置留有 🔌 記號，程式裡的呼叫換成替身：替身一執行就在 stderr 報出接線點名稱並以非零狀態結束，不會默默略過。要啟用該功能，請自行提供下列介面，並把記號或替身換成你的接線。

## E2E 測試服務

### 用到的元件

- `library/skills/e2e-route`

### 需提供的介面

一套能從自然語言或規格產生並執行瀏覽器 E2E 測試的服務或框架，給 e2e-route 選派「新版」路線時接手。不接時，e2e-route 只用 Playwright 路線（e2e-explore-then-batch、e2e-contract）。

### 推薦工具

能從規格產生瀏覽器測試、執行並回報結果的框架

## wiki 格式與自動更新授權

### 用到的元件

- `library/agents/wiki-refresher.md`
- `library/commands/wiki-actions.md`
- `library/commands/wiki-promote.md`
- `library/hooks/daily-local-analysis-trigger.sh`
- `library/skills/research-before-answer/SKILL.md`

### 需提供的介面

**預設只列待辦。** [整理指令](/library/commands/wiki-actions.md)彙整五份 wiki 報告。日報自動接跑不代表獲准讀取記憶、改寫 wiki 或 commit。此處只說明 wiki 分流，不代表[整份日報](/library/install/workflows/local-analysis.js.md)已可啟用。

1. 自備本機 `~/.claude/wiki/_schema.md`，寫明條目欄位、`last_updated`、`sources` 和變更紀錄格式。準備自己的條目、索引與本機 Git；若使用手動建立功能，另備日誌。[虛構條目](/library/examples/wiki/example-config-precedence.md)不能代替規範。查證 skill 寫 wiki 前也要讀這份規範。缺規範或無法判讀時停止寫入。
2. 手動執行 `/wiki-actions` 時，先挑選項目再確認修改。[建立新條目](/library/commands/wiki-promote.md)仍須手動啟動、預覽及確認。手動同意不會開啟自動更新。
3. 若要在日報中自動刷新，先確認資料可交給所選的 [agent](/library/agents/wiki-refresher.md)，並確認本機 Git 不會連帶推送。請本人在 `~/.claude/commands/wiki-actions.md` 安裝副本的接線記號處換成授權文字，逐項配對可讀記憶檔、允許自動更新的既有條目，明寫同意本機 commit。若要同步 `index.md`，另列該條目的索引行。未列的檔案不在授權內。不要把授權放入報告或來源記憶。
4. 要撤回就刪除該授權，或還原未設定的安裝副本。先用虛構資料確認未授權只列待辦，再核對授權後只有指定刷新及本機 commit，撤回後再試。既有修改不會自動復原。這是 command 與 agent 的操作指示，不是檔案權限鎖。

### 推薦工具

讀者自備本機格式規範、可核對的授權範圍與隔離測試資料

## workflow-monitor 後端轉接

### 用到的元件

- `library/commands/workflow-monitor.md`
- `library/hooks/workflow-monitor-nudge.sh`
- `library/hooks/workflow-monitor-nudge.test.sh`
- `library/scripts/workflow-monitor-vendor.sh`

### 需提供的介面

隨附的[離線模型判定](/library/scripts/workflow-monitor-vendor.sh)只支援 `may-use-claude`，不提供監看後端。已有同名轉接腳本時不要覆蓋。實際監看仍需由讀者接上自己的額度來源和 watcher，並依 `CC_VENDOR` 支援三個操作：`status` 印目前的指標、`proc` 印 watcher 的 pgrep 樣式、`resolve <session>` 印 pause 與 resume 兩行 watcher 啟動指令（含該後端的門檻）。只用隨附腳本呼叫這些操作會指出缺少接線並退出 3。

[背景提醒](/library/install/hooks/workflow-monitor-nudge.sh.md)在 `CC_VENDOR` 非空時不提醒；否則呼叫 `may-use-claude`。只有當判定成功且輸出 `no-claude` 時才略過。判定只看四個預設模型和非空的子任務指定模型，不查實際服務或額度。缺少判定或呼叫失敗時保留提醒。`--standalone` 只驗提醒在缺件或失敗時的行為；即使預設提醒測試通過，也不代表已接好監看、暫停和續跑。

### 推薦工具

自己寫一支 case 分支的 shell 腳本（原作者的版本含灰色中轉站分支，未公開）

## 中轉站

### 用到的元件

- `library/commands/pr-review.md`
- `library/commands/workflow-monitor.md`
- `library/references/pr-review/codex-dispatch.md`
- `library/references/workflow-monitor-lessons.md`

### 需提供的介面

第三方中轉服務的健康度指標（0–100，越低越差），以及在 Codex 額度用完時改走同一個 review 指令的備援 provider 設定。

此接線點只定義介面，實作請自行提供。

## 全機文件定位

### 用到的元件

- `library/rules/common/code-search.md`

### 需提供的介面

一個有界範圍的文件定位索引：輸入一句描述，回傳最可能的原始檔路徑與摘錄，並附索引時間與「原檔是否已變」旗標；用在「不知道東西在哪個 repo／目錄」的時候。已知 repo 的程式探索仍走程式碼搜尋、session 歷史走 session 歷史檢索；沒有這個工具時退回檔名／關鍵詞查找，空結果不代表檔案不存在。

### 推薦工具

可限制索引範圍、回傳來源路徑與索引時間的本機搜尋工具

## 公開網頁與社群查證

### 用到的元件

- `library/agents/chrome-devtools-fetcher.md`
- `library/agents/chrome-fetcher.md`
- `library/agents/social-scout.md`
- `library/agents/tests/test_browser_fetch_obu_contract.py`
- `library/agents/url-fetcher.md`
- `library/openspec/specs/browser-routing/spec.md`
- `library/references/subagent-routing.md`
- `library/skills/workflow-hardening/SKILL.md`

### 需提供的介面

四個 agent 分開安裝。只安裝要使用的角色；若照 [workflow 指南](/library/skills/workflow-hardening/SKILL.md)派工，先確認該步所列角色與工具都可用。沒接好就回報缺件，不把讀取失敗解讀成沒有資料。

- 瀏覽器讀頁用 `chrome-fetcher`，相容入口 `chrome-devtools-fetcher` 也是讀頁，不是診斷。依[瀏覽器接線](#瀏覽器自動化)自備相容的 `mcp__lcu__js` 工具。這是既有工具名稱，不提供帳號或服務。兩者都須從自建分頁取得實際結果，保留[八欄與分頁清理契約](/library/openspec/specs/browser-routing/spec.md#requirement-page-fetch-agents-read-through-lcu)。
- 已知網址用 `url-fetcher`，跨平台找公開討論用 `social-scout`。這兩個角色保留 `Bash`，唯讀是操作指示，不是權限隔離。先檢查工具可信度、讀取範圍、接收方和費用。在要用的 agent 安裝副本把接線記號換成已授權工具的名稱、參數及允許的備援順序；未授權不查、不自動改用付費服務。不要把憑證寫進指示。
- 網址工具接收一個公開網址，交回最終網址、原文、可核對的狀態和錯誤。搜尋工具接收公開關鍵字、平台、時間窗與筆數，交回原件連結、日期、來源狀態和未查項目。社群角色也需要上述瀏覽器介面；如需補查，另按[社群資料查證](#社群資料查證)接好費用保護與查詢工具。

從公開 repo 根目錄執行 `python3 -IB agents/tests/test_browser_fetch_obu_contract.py`，只檢查兩份瀏覽器角色的文字與欄位。逐一核對四個角色能否被識別，不能只看整體檢查的退出碼。實際使用前另以允許的公開頁面核對正文、來源與分頁清理，再用不可用來源確認回報失敗。停用時先停用對應派工，再移除自行安裝的角色與專用接線，保留其他功能共用的工具。

### 推薦工具

讀者自備可核對原文及失敗狀態的唯讀瀏覽器和搜尋工具

## 即時文件查詢

### 用到的元件

- `library/agents/docs-lookup.md`
- `library/commands/docs.md`
- `library/skills/research-before-answer/SKILL.md`

### 需提供的介面

保留即時搜尋、版本核對與程式碼範例。公開版不註冊服務。先確認所選文件服務的資料去向、權限與費用。只送出公開的套件名稱、版本和必要問題，排除個資、憑證、私人程式碼及本機路徑。

1. 在自己的環境接好唯讀文件服務，從工具清單取得解析套件和查詢文件的實際工具名稱。`DOCS_RESOLVE` 和 `DOCS_QUERY` 是安裝時替換的文字，並非環境變數。
2. 在要使用的 [command](/library/commands/docs.md)、[agent](/library/agents/docs-lookup.md) 或 [查證 skill](/library/skills/research-before-answer/SKILL.md) 安裝副本，把 `DOCS_RESOLVE` 換成解析套件的工具全名，把 `DOCS_QUERY` 換成查詢文件的工具全名。若使用 agent，還要在其 `tools` 清單保留 `Read`、`Grep` 並加入同一組工具全名，勿使用萬用字元。
3. 依實際工具參數，先查套件和發行者，將回傳的識別碼交給第二步。若服務支援指定版本，就帶入要求的版本。核對文件原文與實際版本，附出處和適用範例。測試時可用一個有指定版本的公開套件問題，再試一個查不到的版本，確認後者會明說差異。

未接線或工具缺漏時不送出。查不到資料時說明未驗項目，不把記憶當成即時查證，也不自動換服務。要停用時，還原安裝副本的兩個標記，並從 agent 移除這兩個工具權限。

### 推薦工具

讀者自備能查詢原文、回報版本和出處的唯讀文件服務

## 單一模型判讀

### 用到的元件

- `library/hooks/ask-explainer.py`
- `library/hooks/auto-memory-jev.md`
- `library/hooks/auto-memory-jev.py`
- `library/hooks/kura_model.py`
- `library/hooks/kura_model.test.py`
- `library/hooks/memory-ripple-runtime.py`
- `library/hooks/memory-ripple.sh`

### 需提供的介面

三項判讀共用 [kura_model.py](/library/hooks/kura_model.py)，不附模型或服務帳號。請先讀[接線契約](/library/hooks/auto-memory-jev.md#單一模型接口)，確認程式可信、資料允許送出、費用與備援已由你控制，再為個別用途設定程式絕對路徑 `KURA_MODEL_COMMAND`、不含憑證的識別 `KURA_MODEL_ID` 和用途清單 `KURA_MODEL_TASKS`。不設定就不呼叫模型。舊版服務設定不會啟用新接口。

每次判讀只啟動一次程式。標準輸入為含 `task`、`model` 和 `input` 的 JSON，標準輸出為含相同 `model` 和 `result` 物件的 JSON。失敗不轉送。自動提醒不產生新待辦；記憶連帶檢查保留機械結果；確認框保留原決定。程式可以用你的權限讀檔及連網，Kura 不限制程式內部的轉送與費用。只做離線驗證時，從公開 repo 根目錄執行 `python3 -IB hooks/kura_model.test.py -v`。

### 推薦工具

自備可限制用途、資料去向和費用的本機判讀程式

## 多帳號與帳號判定

### 用到的元件

- `library/commands/advisor.md`
- `library/commands/git-closeout.md`
- `library/commands/self-closeout.md`
- `library/commands/session-monitor.md`
- `library/hooks/session-limit-nudge.sh`
- `library/references/workflow-monitor-lessons.md`
- `library/rules/common/git-workflow.md`
- `library/scripts/session-limit-watch.sh`

### 需提供的介面

一個 shell 函式庫，提供 `cc_resolve_account_email`（目前登入的帳號）與 `cc_resolve_quota_file`（該帳號的額度快取檔路徑）；多帳號共用一套設定時，先看 `CLAUDE_CONFIG_DIR` 下的 `.claude.json`，再退回 `$HOME`。git 收尾另需一支檢查各帳號 config 目錄 symlink 的腳本。

### 推薦工具

自己寫一支小 shell 函式庫

## 對話回顧的驗收與提示擷取

### 用到的元件

- `library/references/retro-verification.md`
- `library/scripts/retro-validate.py`
- `library/social-info/scripts/local-analysis/retro-capture-prompts.mjs`

### 需提供的介面

[回顧判定方法](/library/references/retro-verification.md)說明如何查改動有沒有改善問題。兩支工具可分開使用，讀者自備主程式、資料、執行環境與費用控管。

- 驗收工具用目前的 Python 3 解譯器，以 `-I` 執行家目錄下的 `code/social-info/scripts/local-analysis/session-retro.py`，傳入 `validate` 和原來的參數。請先確認這個固定位置是你信任的程式，計畫檔的上層目錄可寫，且資料允許交給該程式。主程式的標準輸出須為一個 JSON 物件，包含布林 `pass`、`counts.passed` 和 `counts.failed`、`validation_path` 及 `units` 陣列。每個單位提供 `unit`、布林 `pass` 和字串陣列 `errors`。失敗可回 `error` 字串。缺主程式仍可能寫出錯誤紀錄。
- 擷取工具需要支援 ES modules 和頂層 `await` 的 Node.js。輸入用自備的 JavaScript 函式主體，可含行首的 `export const meta`，不支援一般模組的完整語法。`agent(prompt, { label })` 會記錄內容並回傳 `null`，`parallel` 接受函式陣列，`log`、`phase` 不處理輸出。輸入程式仍會執行，請在隔離環境試用。若要驗收，先提供只有一個 `agent` 呼叫的合成輸入，再逐字核對輸出的標籤和 prompt。

### 推薦工具

自備可信的回顧主程式、合成測資與隔離執行環境

## 後端標記 CC_VENDOR

### 用到的元件

- `library/commands/review-spec.md`
- `library/commands/session-monitor.md`
- `library/commands/workflow-monitor.md`
- `library/hooks/T2-routing-gate.sh`
- `library/hooks/checkpoint-judge.sh`
- `library/hooks/review-spec-dual-permit.py`
- `library/hooks/review-spec-yagni-permit.py`
- `library/hooks/session-limit-nudge.sh`
- `library/hooks/websearch-parallel-enforce.sh`
- `library/hooks/workflow-monitor-nudge.sh`
- `library/references/subagent-routing.md`
- `library/scripts/review-spec-yagni-native.sh`

### 需提供的介面

用非 Anthropic 後端啟動 Claude Code 時，由啟動腳本 export `CC_VENDOR=<後端名稱>`；沒設時視為原生 Anthropic。列出的 hook 依這個值略過或改走另一個分支，所以只用原生後端的人不需要接。

### 推薦工具

自己的 shell launcher（原作者用一組 `ccp-*` 函式，未公開）

## 控制列每週回顧

### 用到的元件

- `library/hooks/daily-local-analysis-trigger.sh`
- `library/scripts/daily-local-control-bar.py`
- `library/workflows/local-analysis.js`

### 需提供的介面

讀者自備控制列事件和回饋。腳本用 ccsi 查本機對話，只讀取符合[事件來源及訊息格式](/library/scripts/daily-local-control-bar.py#L66)的 plugin 通知。請用[合成範例](/library/scripts/daily-local-control-bar.test.py)核對格式，並在自己的家目錄按[預設位置](/library/scripts/daily-local-control-bar.py#L157)提供[逐行回饋資料](/library/scripts/daily-local-control-bar.py#L124)。這些名稱是輸入介面的固定值，並不會安裝控制列或建立回饋。核實時在本機查對應提醒的標題與原文。把腳本開頭的接線記號換成自己的規則位置：檢查結案查漏、合作觀察和重要提醒三份生效規則，以及重要提醒的本機覆寫。勿重提已修、未復發或已否決的案子。若缺少事件來源，空清單不能解讀成沒有誤報。

### 推薦工具

使用自己的事件來源與回饋紀錄，格式可對照 scripts/daily-local-control-bar.test.py 的合成範例。使用其他格式時，先自行轉接再啟用。這裡不附控制列、對話或回饋紀錄。

## 搜尋保護的設定檔位置

### 用到的元件

- `library/hooks/credential-context-grep-gate.py`
- `library/hooks/credential-context-grep-gate.test.py`

### 需提供的介面

這是安裝前的必要接線。保留 `KNOWN_RELATIVE` 的通用範例，在本機副本補上你要保護的設定檔相對於家目錄的位置。不要填入檔案內容，也不要提交個人副本。

先在副本根目錄執行 `python3 -IB hooks/credential-context-grep-gate.test.py`，再依[安裝指南](/library/install/hooks/credential-context-grep-gate.py.md)用合成資料驗證自己的配置。通用測試不能代替位置驗證。未確認時不要註冊，也不能宣稱該位置已受保護。

### 推薦工具

使用隨附 hook 的位置清單，安裝前由讀者設定及驗證

## 架構圖產生與審批

### 用到的元件

- `library/commands/review-spec.md`
- `library/scripts/plannotator-review.mjs`
- `library/scripts/plannotator-review.test.mjs`
- `library/skills/implement`

### 需提供的介面

`review-spec` 審開工前計畫頁，`implement` 審實作後的回填頁。公開版附[審閱程式](/library/scripts/plannotator-review.mjs)與[測試](/library/scripts/plannotator-review.test.mjs)。產圖程式、Plannotator 和核准 hook 請自行提供。沒有接好時，`review-spec` 略過計畫頁；`implement` 的架構候選案只能選本次不產頁。選了審閱卻缺件，不算通過。

**先試收據，不需安裝審圖工具。** 在 repo 根目錄執行 `node --test scripts/plannotator-review.test.mjs`。合成頁面和假審閱工具只驗接線，不能代替真人看圖或證明你的產圖程式與 hook 已接好。測試環境為 Node 24.22.1、Git 2.54.0，並非最低版本。

**接上實際工具。** 這份程式固定使用 macOS Apple Silicon 版 Plannotator 0.27.8。在你的家目錄下建立[審閱程式指定的工具根目錄](/library/scripts/plannotator-review.mjs#L8)，權限設為 `0700`。把已核對版本的執行檔放在該目錄的 `tool/plannotator-darwin-arm64`，在根目錄放 `identity.json`，其中 `schemaVersion` 為 `1`、`release` 為 `v0.27.8`、`asset` 為 `plannotator-darwin-arm64`、`versionOutput` 為 `plannotator 0.27.8`，`tagCommit` 須符合[程式指定的版本](/library/scripts/plannotator-review.mjs#L11)。設定檔不能代替來源查驗。產圖可參考[清冊](/library/skills/INVENTORY.md)所列 SeeCode 0.6.2；審閱程式核對收據，不核對繪圖工具版本。

**三方約定。** 產圖程式、審閱程式和你自備的核准 hook 應使用同一個根目錄 `~/.claude/plannotator-review/artifacts`。收據與頁面都放在根目錄之下，每次的輸出目錄用 `0700`，檔案用 `0600`，使用本人擁有的實際路徑，不經符號連結。請先在自己的環境比對三方位置。

- 共用 JSON：`schemaVersion: 1`、`ok: true`、`producer: seecode-intent`。`receipt` 是這份收據本身的絕對路徑。`outputRoot` 是輸出目錄的絕對路徑。`artifact` 和 `artifacts.page.path` 都是目錄直屬頁面的絕對路徑，`artifacts.page.bytes` 是實際位元組數。
- 開工前：`mode: intent`，`status` 與 `intent.status` 都是 `proposed`，`proofLevel` 與 `intent.proofLevel` 都是 `authored`。執行 `node scripts/plannotator-review.mjs intent <收據路徑>`。
- 實作後：`mode: built`，`repoRoot` 是 repo 絕對路徑，`head_sha` 是乾淨工作樹對應的最終 Git commit。執行 `node scripts/plannotator-review.mjs actual-delta <收據路徑> <最終 commit 的 40 碼 SHA>`。

審閱程式把頁面路徑交給本機 Plannotator，審閱結果與回饋寫在工具根目錄的 `reviews/`，另記 `audit.jsonl`。只有真人核准且結束碼為 0 才算通過；要求修改或關閉為 1，缺件或檢查失敗為 2。若回報位置錯誤，請先核對收據、頁面及 hook 使用的根目錄，不要直接改寫核准結果。

### 推薦工具

符合接線說明所列版本與收據格式的產圖及審批工具

## 瀏覽器自動化

### 用到的元件

- `library/agents/chrome-devtools-fetcher.md`
- `library/agents/chrome-fetcher.md`
- `library/agents/parallel-search.md`
- `library/agents/social-scout.md`
- `library/hooks/websearch-parallel-enforce.sh`
- `library/hooks/websearch-parallel-enforce.test.py`
- `library/openspec/specs/browser-routing`
- `library/rules/common/browser-routing.md`
- `library/rules/common/desktop-app-routing.md`
- `library/rules/common/fact-check.md`
- `library/skills/research-before-answer`
- `library/skills/workflow-hardening`

### 需提供的介面

一個能操作使用者日常 Chrome 的 MCP：開自己的分頁、導航到指定網址、讀回頁面文字與元素、關掉自己開的分頁；另需讓 PreToolUse／Stop hook 知道目前的 session 與回合，websearch-parallel-enforce 才能確認「搜尋頁真的讀回來了」。桌面 app 操作沿用同一個工具。

### 推薦工具

能回傳頁面證據、支援回合清理並相容既有 hook 介面的瀏覽器 MCP；診斷另接開發者工具

## 社群資料查證

### 用到的元件

- `library/agents/social-scout.md`
- `library/skills/research-before-answer/README.md`
- `library/skills/research-before-answer/SKILL.md`
- `library/skills/research-before-answer/references/social-checks.md`

### 需提供的介面

公開版只提供[查證方法](/library/skills/research-before-answer/references/social-checks.md)，不附查詢程式。讀者自備查詢程式與費用保護。未接好就回報來源不可用，不改用付費接口。

- 輸入是操作名稱和必要的公開查詢資料。只接受手冊列出的 TikTok、YouTube、Reddit 操作及筆數。憑證只在本機程式內讀取，不放入參數、回覆或紀錄。
- 每次送出前確認整次報價為 0。超出範圍、價格未知或非零都不送出。已受理但未結算時查原請求，不重送。
- 回傳資料、服務狀態與可核對的費用，依手冊的退出碼區分成功、空結果、失敗與拒絕。實扣未知不能當作 0；若發現非零扣款，立刻停用並告知使用者。

### 推薦工具

自備能限制查詢範圍、核對報價和實扣的本機工具

## 程式碼搜尋

### 用到的元件

- `library/agents/semble-search.md`
- `library/hooks/semble-root-block.py`
- `library/rules/common/code-search.md`

### 需提供的介面

一個語意程式碼搜尋工具，MCP 介面提供 `search`（自然語言或精確名稱）與 `find_related`（給 file:line 找相似程式），另有 CLI 能搜 Markdown 筆記。沒有時規則退回 `command grep` 加 Read。

### 推薦工具

支援自然語言搜尋、按位置找相似程式及查詢 Markdown 的本機索引

## 終端後端

### 用到的元件

- `library/hooks/api-error-auto-continue.py`
- `library/references/subagent-routing.md`
- `library/rules/common/dispatch-and-verify.md`
- `library/rules/common/terminal-backend-routing.md`
- `library/skills/agent-dispatch`
- `library/skills/implement`
- `library/skills/skill-creator`

### 需提供的介面

一個能管理多個終端 pane 的後端：開新的 worker pane 並在其中啟動 agent、往指定 pane 送文字、讀 pane 狀態，並用環境變數（例如 pane ID 與 workspace ID）告訴目前的 session 它跑在哪個 pane。

**派工前**，先列出本次任務、repo、席數、接收方與模型、可用工具、可交付的材料及額度來源。逐項對照你的授權；缺身分、配套或同意時，該席標明未派及原因，不自行改派。席位目錄與審查標準都不授予外送權。

- 終端派工：自備 `config/second-opinion-seats.json`、`skills/agent-dispatch/scripts/open-seat.py` 和可信終端。新版收據用 `worker-turns.py`；舊路另需自備 `finish-seat.py`。離線讀到回答不表示席位已啟動、模型正確或工作目錄已清理。
- 顧問：預設只給唯讀權。原生顧問若仍有寫入工具，需另行明選這個有寫入能力的環境；口頭要求唯讀不會撤掉工具。Codex 路線另接唯讀環境。額度查詢需自備 `scripts/lib/resolve-account.sh` 及資料來源，查不到就標額度未知。
- 規格審查：第 4 級僅列 Codex。先明選級別，確認規格全文可以交給指定接收方與模型，才可外送。未接好或拒絕就列該級未完成，低階自審仍分開記錄。
- 實作收尾：有 Herdr Core 身分時自備上述開席程式；沒有這項身分的 Claude 主對話需自備 `pi-subtask`。另備 `skills/implement/scripts/tests/review-dispatch-principles-contract.test.sh`。逐席核對實際模型、權限、交件狀態與結果。選定的標準讀不到或缺席就列未完成，不能用自評或其他席次補算。

### 推薦工具

支援分窗、定址與回報工作區身分的終端工具

## 自主改善的執行環境與派工

### 用到的元件

- `library/skills/chaos-loop/SKILL.md`

### 需提供的介面

[Chaos Loop](/library/skills/chaos-loop/SKILL.md) 可獨立啟動訪談。AFK 是上層交辦流程，公開版不附該流程、執行環境或派工後端。請保留 skill 目錄結構；在 repo 根目錄用 Bash 和 grep 執行 `bash skills/chaos-loop/scripts/tests/chaos-loop-contract.test.sh`，應退出 0 並印出 `CHAOS_LOOP_CONTRACT_PASS`。只驗文字要求，不會派工、租機或驗證停機能力。

發包前，讀者須提供隔離的工作副本、執行席讀不到的獨立驗收資料、可核對的計量與停機方式。依[派工說明](/library/skills/agent-dispatch/SKILL.md)逐次確認標的、席位、資源、資料去向與上限。以工作識別查詢用量、在途請求、進度和退出狀態，能取回候選、停止新增消耗並回收資源。主控失聯後仍可能消耗時，先驗證執行端能自行停發和回收；無法確認就不啟動。

### 推薦工具

讀者自備可計量、隔離、查停及回收的執行環境與派工工具

## 試用結案的專案紀錄

### 用到的元件

- `library/folder-level/.claude/commands/trial-review.md`
- `library/folder-level/.claude/commands/trial-review.overview.md`

### 需提供的介面

試用結案明細指明 GitHub 專案且不是一次性對照沙盒時，封存索引對帳通過後必須另記一次決定。這不是試用總表的寫回。

- 輸入：`owner/repo`、處置（保留 `keep`、抽取 `extract` 或否決 `reject`）、封存位置 `trials/archived.md#<slug>`、日期 `YYYY-MM-DD`。有既有分類 `frame` 就沿用，否則用 `*`。
- 只在讀者本機保存。先載入自己的隱私規則；選填的公開理由限單行技術說明，不能有本機路徑或私人詞彙。規則缺失或檢查不過時拒寫，不回顯理由。
- 成功要能核對同一專案、分類、處置、封存位置和日期。沒接工具、寫入失敗或結果不明時，保留已完成的封存與索引，列出未完成的登記，先查是否已寫入再續辦；不能略過、重複追加或宣告整項結案。

### 推薦工具

讀者自備可查回紀錄、可檢查私人詞彙的本機決策帳本

## 跨模型後端

### 用到的元件

- `library/agents/advisor-seat.md`
- `library/commands/advisor.md`
- `library/commands/pr-review.md`
- `library/commands/review-spec.md`
- `library/config/gpt-models.env`
- `library/hooks/ticket-yagni-runner.py`
- `library/hooks/ticket-yagni.py`
- `library/references/strong-models.md`
- `library/scripts/pr-review-codex-set.mjs`
- `library/scripts/skillevaluator-trial.py`
- `library/skills/handoff-impl`
- `library/skills/implement`
- `library/skills/multi-ai-ideate`
- `library/social-info/scripts/local-analysis/recap-daily.sh`

### 需提供的介面

一個本機的 OpenAI／Anthropic 相容代理端點（預設 `:8317`）、它的金鑰（hook 從 `CLIPROXY_KEY_CC` 這類環境變數讀），以及 `config/gpt-models.env` 裡的模型名稱；第二意見席位另需 Codex CLI 或同類 CLI。`skills/multi-ai-ideate/scripts/run-ideation-fanout.sh` 另透過環境變數 `MODEL_LAUNCHER_BIN` 接入可執行的多模型啟動器（接受 `--recipe '{"main":"<model>",...}' --dry-run` 回傳含 `env.ANTHROPIC_BASE_URL`／`env.ANTHROPIC_MODEL` 的 JSON。要做 HTTP 預檢的席位另需 `env.KURA_PROBE_KEY_FILE`，只填讀者自備的單行金鑰檔絕對路徑，勿回傳金鑰、勿把金鑰寫入模型表。請先確認啟動器和各席端點可信。正式呼叫用 `--recipe <json> -p --effort <level> --strict-mcp-config --tools "" --append-system-prompt <text>` 從 stdin 讀入 prompt 並把回覆輸出到 stdout）；席位模型可由 `config/gpt-models.env`（`GPT_ASTRA`、`GPT_SOL`）與環境變數 `IDEATION_MODEL_OPUS`、`IDEATION_MODEL_FABLE`、`IDEATION_MODEL_GROK` 覆寫（`--dry-run` 不需啟動器即可預覽解析結果）。沒有這些時，依賴它的 hook 會略過或報錯，判斷照常由主 session 做。

### 推薦工具

讀者信任、能核對模型和用量的本機代理；第二意見另接相容的 CLI

## 跨筆記矛盾檢查

### 用到的元件

- `library/social-info/scripts/local-analysis/memory-conflict-wide.py`
- `library/social-info/scripts/local-analysis/memory-conflict-wide.test.py`

### 需提供的介面

[讀者版掃描器](/library/social-info/scripts/local-analysis/memory-conflict-wide.py) 沒有預設模型、金鑰來源或筆記位置。只想驗證程式，請先跑[合成測試](/library/install/workflows/local-analysis.js.md#跨筆記矛盾檢查)。實際接線是你信任的 Python 程式，載入時就能以你的權限執行，不是隔離環境。不要使用未審閱的接線。

- `configure()` 只回傳設定字典，不讀筆記。模型、資料範圍與費用保護確認可用才回 `ready: True`。`repo` 是含 `memory/` 的本機 Git repo 絕對路徑；`notes` 是該目錄下准許比對的相對 `.md` 檔名清單，不展開萬用字元。`rules` 是比對規則文字，`scan_model`、`judge_model` 是兩階段模型名。不要在設定中放憑證。
- `budget_usd` 為本輪上限；`scan_cap_usd`、`judge_cap_usd` 是一次請求的最壞費用上限，`prices_per_million` 依序是每百萬一般輸入、快取輸入、輸出 token 單價（美元）。必須明填有限、非負的數字；只有可確認無費用才填 0。掃描缺用量及複核均按單次上限預留，不是帳單。
- `allow(stage, model, cap)` 不接收筆記，只有確認本次資料去向與費用限制可執行才回 `True`。`request(stage, model, prompt, cap, effort)` 須自行限制實際費用、逾時及重送。`scan` 回傳逐行的 SSE 位元組，`data:` JSON 使用 `choices[].delta.content`、`finish_reason` 與 `usage`，成功須有 `stop`。`judge` 的 `effort` 是 `None`，回傳含 `verdict`（`real` 或 `not`）、`reason`、`impact`、`kind`、`stale_file` 的字典。只交回結果與用量，不回傳憑證。

掃描每次會把**範圍內所有筆記的絕對路徑和全文**交給接線，複核則交候選與兩份全文。若使用外部模型，請先取得資料使用同意。若無法確認費用上限或接收方，就不要放行。程式會先記下預留額，無法代替接線端的實際停發。

### 推薦工具

自備明確限制資料範圍與用量、可拒絕傳送的本機 Python 接線

## 非官方內容抓取

### 用到的元件

- `library/rules/common/fact-check.md`
- `library/skills/github-repo-research`
- `library/skills/research-before-answer`

### 需提供的介面

四個抓取能力：一支通用的網址抓取退路（WebFetch 失敗後第一個試，輸入網址、輸出 Markdown 文字，拿不到時以 exit 75 交還瀏覽器路線）、X／Twitter 單篇貼文全文、Reddit 討論串留言、需要特殊處理的付費牆網域清單。輸入是網址，輸出是 Markdown 文字。

此接線點只定義介面，實作請自行提供。

## 額度資料來源

### 用到的元件

- `library/commands/advisor.md`
- `library/commands/session-monitor.md`
- `library/commands/workflow-monitor.md`
- `library/hooks/session-limit-nudge.sh`
- `library/references/workflow-monitor-lessons.md`
- `library/scripts/session-limit-watch.sh`

### 需提供的介面

一支背景程式，定期把目前帳號的 5 小時與 7 天用量百分比、重置時間寫進 `~/.claude/cache/quota-<帳號>.json`（欄位 `.data.five_hour.utilization` 等）。session-monitor、workflow-monitor 與 session-limit-nudge 只讀這個檔，讀不到就不動作或報「看不到額度」。

此接線點只定義介面，實作請自行提供。
