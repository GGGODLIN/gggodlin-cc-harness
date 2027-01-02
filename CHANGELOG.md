# Changelog

公開版 harness 的變更紀錄。每一節對應一次發布；「Unreleased」是已整備、尚未推上公開 repo 的候選。只記對讀者有意義的變動，不逐檔列 diff。

## 2027-01-02

### 新增
- **`library/hooks/model-mapping-notice.py`**：派工時，如果 `opus`、`sonnet` 這類模型名稱已經改接到別的模型，就提示實際會跑哪個，避免把 GPT 的意見寫成 Claude 的。只提示，不擋派工；沒有改接過的人不會看到。
- **試用到期可以少問幾題（預設關閉）**：`trial-review` 遇到只需要延期，或當初的條件全部達到的試用，可以直接處理再列表告訴你。你同意一次才會啟用，隨時能關。

### 變更
- **`auto-choice` 改成一席盲審**：原本找三家模型投票，現在由一席沒看過前情的評審檢查。比較省，也不必備齊三家模型，但少了另外兩家的意見。請自備一個唯讀評審角色；沒有時會標「未盲審」，不當成通過。
- **派工同意可以只回字母**：`agent-dispatch` 詢問時，選 `a` 就算同意這一次派工。你點名用 `claude -p` 或 `codex exec` 後，同一件工作做完前不再重問，換工作才重問。換任務、換 repo 或加人仍會重新詢問。
- **查證類 skill 只交一份改好的答案**：`research-before-answer`、`github-repo-research`、`check-my-stack` 會等稽核完成才輸出，不先貼草稿再補更正。稽核也只在會誤導你的地方判失敗。
- **`debugging`**：確認根因後，會先想能不能更早攔住這個錯。修三次都失敗時，會問你要不要請沒看過前情的模型重想。
- **`review-brainstorm`、`sharpen`**：查證有上限，只補驗足以改變方向的疑點，並分開列出已查清的事實、還沒驗證的前提和要你決定的取捨。
- **`ccsi` 更快，也比較不會互卡**：多個程式同時更新索引時，不再容易出現 `database is locked`。索引改用 SQLite 的 WAL 模式，搬移或複製索引前請先讀 README 的新段落。
- **`/self-closeout`**：收尾時可以清掉這次工作自己編譯出來、確定能重建的檔案。
- **顧問停點少問一些**：一批至少 5 條，而且其中有會改設定的，才問要不要請顧問。

### 修正
- **誤擋變少**：提交檢查不再擋下碰不到 agent 設定的指令，並附上新測試；`worktree-remove-gate` 不再把搜尋文字當成刪除；`skill-description-gate` 不再把其他欄位算進描述。
- **`library/mem-guard/`（試用中）**：寫入紀錄失敗時，不再漏掉其他通知或記憶體新高。
- **`library/compact-guard/`**：連續幾題都回「a」時，不再併成一個決定。已經停掉的背景工作不再列為進行中。
- **`mutation-testing`**：重套差異時，分得出「測試抓到錯」和「程式根本跑不起來」，並附上測試。
- **`check-my-stack`**：名稱相近的套件不再誤報成已安裝，並附上測試。

### 移除
- **`caveman`、`zoom-out`**：上游已移除，這裡也不再維護。
- **`/pr-review` 的 TypeScript 型別掃描與 `library/scripts/diff-lint/`**：已退役。需要時，請用你專案自己的 lint。

## 2026-12-27

### 新增
- **15 支 Hook Plugin 會自己說明缺什麼**：新開或恢復對話時，檢查需要的本機工具，列出缺件的影響與補法。需要另外接線、程式無法確認的部分，會給核對方法。只提示，不代裝，也不改你的設定；看到「工具齊備」不代表功能已實際觸發。
- **單裝就帶齊需要的指引**：`agent-qa` 附多角色探索驗收與派工範本，`e2e-contract` 附瀏覽器測試選路與 Playwright 流程，`to-spec` 附測試指引，`tool-upgrade-guard` 附設定範例。外部服務、獨立 agent 與操作授權仍要自備，缺少時會先說明再等你決定。
- **`deep-check` 新增第九項「行為承諾反例驗證」**：挑出註解裡可驗證的承諾，用正常對照和最小反例實跑，分辨是註解過時還是程式有錯。只交報告，不改程式。

### 變更
- **`wayfinder`**：幾個小決策共用同一份材料時，會提議一次連續處理。你同意才擴大，否則仍是一次一張。
- **`/pr-review`**：遇到已合併的 PR 會先推薦改看合併後的現況。審查者自己寫的重現測試若缺少預期依據或正式路徑，只列「待查證」，不建議修碼。
- **`auto-choice`、`review-implement`**：缺少獨立審查角色或模型時，會列出缺件、影響與補法，不把未完成的稽核當成通過。
- **`repo-guard`**：可以用歷史修正案例衡量防錯檢查實際多攔下幾件。
- **`library/mem-guard/`（試用中，只支援 macOS）**：提醒與終止改為分開判斷。預設仍只通知，並記下「若切到終止模式會停掉什麼」。更新前請重讀隨附說明。
- **執行環境改由讀者決定**：語言審查角色、共用驗證配方與 `mutation-testing` 不再要求使用作者的機器或外派工具，改為遵循你的資源限制與授權。
- **`library/skills/skill-creator`**：新增規則，聚合型 skill 要在適用時主動推薦做法，不能只等使用者說出子功能名稱。

### 修正
- **單裝後的檔案路徑**：修正包內引用指向包外檔案，以及安裝路徑含空格時腳本無法執行的問題。`resolving-merge-conflicts` 補上需要 Python 3.11 以上的說明。
- **`library/skills/agent-dispatch`**：說明裡的離線檢查指令可以照抄執行。補上警告：終端的自動同意不等於已核對目錄。
- **`library/scripts/failure-mode-daily.py`**：同一張票的多筆發現改算一張票。

## 2026-12-26.3

### 新增
- **`library/mem-guard/`（試用中，只支援 macOS）**：agent 開的程式失控、快把記憶體吃光時，通知開它的那個 agent，並要求它不要原樣重跑。看門狗預設只通知，切到 `kill` 模式才會終止程式。附 launchd 安裝與移除腳本、通知 hook 與測試。演練與測試都通過，但還沒有抓到過真實的失控事件。
- **`memcap`（隨 `mem-guard` 附上）**：包住單次指令，超過 4 GB 或 300 秒就連同它開出來的子孫程序一起終止。只設逾時停不掉子孫程序。
- **Plugin `reframe`**：說得出感覺、講不出行話時，補齊專業術語並把需求重寫成 agent 聽得準的說法。只能手動啟動，全程不改檔。改編自 [cursor/plugins pstack](https://github.com/cursor/plugins/tree/9e278fe4d4ecd8bfe98b1b79bf4be662efb338cc/pstack/skills/reframe)（MIT）。

### 變更
- **`library/settings.json`**：新增三條 `mem-guard-notice.py` 註冊。沒有安裝看門狗時不會有任何輸出。

### 修正
- **`THIRD_PARTY_NOTICES.md`**：補上路徑基準（相對於 `library/`），並修好 `to-questionnaire` 授權書的連結。

## 2026-12-26.2

### 新增
- **共用的對話清單模組**：新增 `library/scripts/lib/ccsi_transcripts.py`。收尾歸屬、回傳量稽核、輸出長度與兩支 hook 延遲腳本改由 `ccsi` 列出對話檔。**升級前請先安裝同版附帶的 `library/cc-session-index`**，沒有 `ccsi` 時這 5 支會直接報錯，不會改為自行掃描。

### 變更
- **`pipestatus-zsh-gate` 減少誤擋**：測試名稱只出現在搜尋樣式或純文字裡、失敗碼已累加並以它結束、內層 shell 已開 `set -e` 時不再攔下；`測試; echo "exit=$?"` 照舊攔。
- **`/pr-review`**：審查工作樹改為複製 `node_modules`，不再建立捷徑，避免套件工具清掉原資料夾。
- **`/review-spec`**：第 3 級席位由使用者選單席或配對；需求定價軸在使用者沒回覆時會繼續等，不自動開跑。
- **`compact-guard`**：保留 agent 忙碌時送出的使用者訊息，支援 Codex 0.177 起的新紀錄格式；補回內容總長控制在 Claude Code 內嵌上限內，並趕在 hook 逾時前送出。
- **`ccsi`**：可從設定檔加入額外的對話來源、列出已索引的對話檔，並收錄 agent 忙碌時送出的提問；只掃到部分資料時會明說。
- **`agent-dispatch`**：審查席有自己的一份 `node_modules`；監看逾時時回報仍在執行，不寫成未驗證。
- **`github-repo-research`**：聊天只給簡短結論，完整報告另存副檔。
- **直譯器路徑**：`read-image-shrink` 等 hook 的註冊改用 `python3`，不再寫死 Homebrew 路徑。

### 移除
- **`repeat-verify-reminder` 的失敗重跑提醒**：試用 3 次有 2 次其實是在等外部狀態，不再註冊 `PostToolUseFailure`。手動安裝的人請移除該條；成功後原樣重跑的提醒保留。
- **退役項目**：移除 `library/skills/handoff-impl`（改用 `agent-dispatch`）、`library/agents/semble-search.md` 與 `library/rules/common/performance.md`。

## 2026-12-26

### 新增
- **模組化 Claude Code Plugin 市集（35 個主力獨立安裝包）**：依近 90 天真實使用紀錄篩選，於 `.claude-plugin/marketplace.json`（市集名 `claude-harness`）與 `plugins/` 提供 **15 支獨立 Hook**（`worktree-remove-gate`、`dotenv-read-gate`、`code-search-root-gate`、`pipestatus-zsh-gate`、`tool-upgrade-guard`、`semble-root-block`、`skill-install-scan`、`read-image-shrink`、`always-on-size-gate`、`repeat-verify-reminder`、`api-error-auto-continue`、`skill-verify-once-gate`、`skill-description-gate`、`sem-plan-blast-radius`、`gpt-convergence-reminder`）與 **20 個高頻獨立 Skill**（`brainstorm`、`align-intent`、`sharpen`、`grill-me`、`wayfinder`、`domain-modeling`、`prototype`、`to-spec`、`debugging`、`tdd`、`receiving-code-review`、`auto-choice`、`review-implement`、`repo-guard`、`resolving-merge-conflicts`、`write-pr-description`、`agent-qa`、`e2e-contract`、`deep-check`、`hillclimb`）。全部通過 `claude plugin validate --strict`，各包獨立追蹤語意化版本號（`0.1.0` 起跳，後續週更有異動才自動遞增）。
- **頂層雙入口結構（`plugins/` ＋ `library/`）與問題導向首頁**：頂層收斂為 8 個清楚項目；`plugins/` 供讀者逐項單裝，`library/` 保留原有 `~/.claude` 相對結構作為常駐規則、自備接線進階工作流與獨立 CLI 資料庫。
- **通用唯讀升級檢查工具**：`library/scripts/check-upgrade.py` 支援核對全部 15 支單／多事件 Hook Plugin 與舊版手動 `settings.json` 的註冊衝突（唯讀不改讀者環境）。
- **新公開技能、角色與治理參考**：納入 `library/skills/agent-qa`、`library/skills/chaos-loop`、`library/review-standards/typescript-react-rules.md`、四個通用查證角色與 `library/folder-level/.claude/hooks/trial-writeback.py`。

### 變更
- **讀者安全預設**：`library/rules/common/git-workflow.md` 與 `library/commands/git-closeout.md` 預設只列計畫，提交／推送／合併各自獨立授權；`library/commands/session-monitor.md` 改用 `TaskStop` 移除 `pkill`；`library/skills/check-my-stack/SKILL.md` 試裝前須先同意並驗證 `safe-trial` 快照；`library/social-info/scripts/local-analysis/cc-tool-updates-daily.sh` 區分查詢失敗與無更新；修正 `library/review-standards/pr-review-baseline-failure-modes.md` 檔案大小敘述漂移。

### 移除
- **私人專用與退役項目**：自公開版移除 `skills/hackathon`、`skills/model-onboard`、舊版 `model-routing.*`、`pr-review-gemini-web.*` 與 `monid-opt-in.md`，所有需讀者自備的接線集中於 `WIRING.md`。

## 2026-12-12

### 新增
- **兩支防資料遺失／外洩的 hook**：`hooks/worktree-remove-gate.py`（`git worktree remove` 前比對會遺失的未 commit／未進主線檔案，有差異就擋並指出 `stash`／開 branch 的保存方式）與 `hooks/credential-context-grep-gate.py`（擋下帶前後文搜尋憑證設定檔，避免相鄰金鑰行進入 context），各附契約測試與 `install/` 安裝說明。
- **`skills/mutation-testing` 補充**：新增 `references/python-mutmut.md` 與 `scripts/reapply_mutant_diffs.py`。

### 變更
- **多模型發想加第六席**：`skills/multi-ai-ideate/` 加入 Muse Wonder 零工具席（effort 鉗制為 `high`），評分改由官方配分導出高重量領域。
- **研究備援路線**：`skills/research-before-answer/` 補充 TikTok 的查證方式，以及 YouTube 和 Reddit 抓取失敗時的補查條件。
- **審查與派工規則**：`commands/advisor.md` 目錄席最長等 30 分鐘；`commands/pr-review.md` 建立審查 worktree 前先不帶 `--force` 移除；`references/review-dispatch-principles.md` 補上游 PR 送出前的雙層把關與顧問順序。
- **hook 修補**：`repeat-verify-reminder` 擴及失敗後原樣重跑、`pipestatus-zsh-gate` 放行只當 sed 腳本文字的 timeout、`code-search-root-gate`／`lcu-browser-routing-gate` 補回歸測例。
- **其他**：Astra 槽位改 `gpt-6.3-astra`；`skill-creator` 擋空白 name／description；`multi-qa` 斷點角色成對測試。

## 2026-12-05

### 新增
- **兩支競賽與點子發想技能**：新增 `skills/multi-ai-ideate/`（先查第一手規則與 SDK 再平行派多模型發想點子，依開放／固定命題賽分軌，含 `references/dual-track-lenses.md` 與接線化的 `scripts/run-ideation-fanout.sh`）與 `skills/hackathon/`（黑客松與競賽 Stage 0–5 全程總控，含真環境探針票、`references/portal-checklists.md`、`scripts/pre-submit-hygiene.py` 與契約測試）。
- **審查席本機沙盒副本模組**：`skills/agent-dispatch/` 新增 `scripts/seat_sandbox.py`（與測試 `scripts/tests/seat-sandbox.test.py`），以本機複製加 `git clone --shared` 提供具 bash 權限審查席的一次性 repo 副本與路徑回映清理。
- **`cc-session-index` 結構化查詢介面**：`ccsi` 新增 `schema` 與唯讀 SQL `query` 子命令，搜尋結果於 stderr 標註命中為文字比對筆數，並修復 property-based testing 抓出的 18 處邊界 bug。

### 變更
- **代理派工與審查規則補強**：`skills/agent-dispatch/` 改用真實 `claude` binary 啟動 recipe worker、`references/review-dispatch-principles.md` 與 `rules/common/terminal-backend-routing.md` 同步審查席副本與權限規範，`hooks/herdr-worker-stop-gate.sh` 補入各階段等待歸因紀錄。
- **多裝置 QA 與規格審查更新**：`skills/multi-qa/` 新增慢網速冷啟動角色與畫面跳動探測；`commands/review-spec.md` 將 YAGNI 報告落檔納入正常步驟並區分第三方報告前綴；`review-standards/pr-review-baseline-quality.md` 與 `skills/tdd/tests.md` 補入 session 依賴與刪實作測試檢查。
- **守門員與本機檢查修補**：`hooks/code-search-root-gate.py` 要求遞迴搜尋 `~/.claude` 根目錄須帶 `-D skip` 防具名管道卡死；`hooks/workflow-monitor-nudge.sh` 在全槽位走第三方模型時跳過額度提醒；`hooks/skill-verify-once-gate.py` 修正結構化 Agent 回傳觸發；`scripts/memory-wired-audit.sh` 排除腳本純註解行誤保活；`workflows/local-analysis.js` 每日浮出記憶衝突週報。
- **規則與設定清理**：`CLAUDE.md`、`rules/common/browser-routing.md`、`rules/common/code-search.md`、`config/gpt-models.env` 與 `settings.json` 精簡過時條款，並將跨模型槽位切換為無版本號命名。

## 2026-12-02

### 新增
- **五支通用流程技能**：新增 `skills/create-verify/`（建立專案級可重跑實機驗證入口）、`skills/multi-qa/`（多裝置多角色平行探索式 QA，含背景 daemon 與預設人物檔）、`skills/repo-guard/`（把單一 repo 重複寫碼錯固化成結構約束）、`skills/review-brainstorm/`（六席早期構想對抗審查與契約測試）與 `skills/sharpen/`（先唯讀查第一手材料再回來對齊需求）。
- **增量型別檢查與自動模式 Stop 守門員**：新增 `scripts/diff-lint/diff-lint-new.mjs`（含 `package.json`／`package-lock.json`，只回報本次改動新引入的 TypeScript 型別違規，已接進 `/self-closeout` 與 `/pr-review`）、`hooks/auto-mode-stop.py`（搭配安裝說明與測試，於 Stop 階段核對自動模式停點），以及 `scripts/daily-local-pending-write.py` 與 `social-info/scripts/local-analysis/session_jsonl.py`（共用 session JSONL 探索與時間解析模組）。
- **`/pr-review` 模組化參考檔與失敗模式基準**：新增 `references/pr-review/` 下 9 份按需載入子規範（CC／Codex／Gemini・Web 派工、跨軸複查、Formal Spec Gate、多目標準備與報告範本）、`references/codex-rescue.md`、`review-standards/pr-review-baseline-failure-modes.md` 與對應 3 支模組契約測試。

### 變更
- **大規模規則與提示詞消融瘦身**：對常駐規則、核心 commands（`pr-review`、`review-spec`、`advisor`、`self-closeout`、`git-closeout`、`memory-audit`、`rules-slim`、`save-session`、`workflow-monitor`）、高頻 skills 與 50+ 則常駐 description 進行行為驗證後的消融壓縮，大幅降低日常 context 負擔，同時維持既有契約測試通過。
- **守門員與腳本加固與加速**：修復 property tests 抓出的 13 處腳本邊界 bug、修補 `hooks/dotenv-read-gate.py` 漏網與 `hooks/always-on-size-gate.py` 編輯抑制邏輯、加速熱路徑 `PreToolUse` hook 與 `scripts/closeout-provenance.py`，並要求 `hooks/ticket-yagni.py` 裁剪票據前逐項填寫去處。
- **本機分析與上游技能同步**：將公開發布候選檢查自 `/daily-local` 獨立拆出，更新 `workflows/local-analysis.js` 與 `hooks/daily-local-analysis-trigger.sh`，並同步 9 支上游 skill 同時保留既有在地補丁。

## 2026-11-25

### 新增
- **規則體積與自動模式守門員（3 支）**：新增 `hooks/always-on-size-gate.py`（防止修改常駐規則檔超過字數上限）、`hooks/auto-mode-write-guard.py` 與 `hooks/auto-mode-inject.py`（搭配 `scripts/auto-mode/`，保護人控自動模式開關並在啟用時注入決策與停手規範），均附測試與 `install/hooks/*.md`。
- **契約測試與日常防錯守門員（7 支）**：公開已穩定常駐的 `hooks/contract-test-preflight-gate.sh`、`hooks/contract-test-receipt-gate.sh`、`hooks/agent-contract-validator-gate.sh`（修改受控檔與提交前強制核對契約測試）、`hooks/read-image-shrink.py`（讀大圖前自動縮圖省用量）、`hooks/opus-chinese-nudge.py`（背景通知喚醒後維持繁中提醒）、`hooks/gpt-convergence-reminder.sh`（GPT 主模型收斂提醒）與 `hooks/herdr-worker-stop-gate.sh`（防止 Herdr 主控漏收背景子代理），均附測試與安裝說明。
- **三支成熟流程技能**：新增 `skills/deep-check/`（全專案深度健檢單一入口）、`skills/hillclimb/`（單指標多輪爬山調優）與 `skills/software-factory/`（無人值守軟體工廠設計流程與自動化盤點腳本）。

### 變更
- **審查與實作流程強化**：更新 `commands/pr-review.md`、`commands/review-spec.md`、`commands/advisor.md`、`skills/implement/SKILL.md` 與 `skills/agent-dispatch/`，包含多目標審查容量預檢、唯讀單席開收席規範、交付段補第一步操作指引，以及統一的開席權限與失敗不自動退路規則。
- **收尾與共用帳本分工**：更新 `commands/self-closeout.md`、`commands/git-closeout.md` 與 `scripts/closeout-provenance.py`，優先採點名直交（`git commit --only`）避免干擾並行工作樹，共用帳本統一交由 `/git-closeout` 處理。
- **既有守門員與本機分析加固**：強化 `hooks/pipestatus-zsh-gate.py`、`hooks/code-search-root-gate.py`、`hooks/lcu-browser-routing-gate.py`、`hooks/auto-memory-jev.py`、`cc-session-index` 與 `workflows/local-analysis.js`（含工作習慣週報與多支每日檢查腳本回歸測試）。

### 移除
- 移除已退役的 `hooks/question-tool-conflict-gate.py`（含測試與安裝說明）及 11 支已停用的舊版輔助與審計腳本（`distill-index.sh`、`friction-outcome-packet.py`、`semble-adoption.py`、`severity-baseline.py`、`skill-verify-adoption-review.sh`、`validate-doc-claims.py` 等）。

## 2026-11-10

### 新增
- `hooks/question-tool-conflict-gate.py`（含測試與 `install/hooks/question-tool-conflict-gate.py.md`）：模型在同一回合列出待拍板問題、又接著呼叫工具時，擋下這次工具呼叫，讓回合停下來等使用者回答；同一題最多擋 2 次。仍在觀察期，之後可能改動或移除。
- `hooks/dotenv-read-gate.py`、`hooks/code-search-root-gate.py`、`hooks/lcu-browser-routing-gate.py`（含測試與 `install/hooks/*.md`）：新增三支 PreToolUse 防護 gate——攔截直接讀取 `.env`／`.dev.env` 印出秘密、攔截對家目錄或 `~/.claude` 未排除 `projects/` 的無限制遞迴搜尋、以及攔截 `mcp__lcu__js` 呼叫不支援的 Playwright 方法或單次呼叫連點多個數字索引。
- `skills/implement/references/architecture-visual-gate.md`、`skills/research-before-answer/references/pitfalls-history.md`：skill 入口精簡後搬出的架構圖關卡步驟與踩坑紀錄。

### 變更
- `hooks/pipestatus-zsh-gate.py`：另外擋下測試或建置指令後面用分號接 `ls`、`echo`、`true` 等指令、把失敗的退出碼蓋成 0 的寫法。
- `skills/implement/SKILL.md`、`skills/research-before-answer/SKILL.md`、`commands/self-closeout.md`：精簡 skill 入口，細節搬到同目錄的 `references/`。
- `skills/tdd/`、`skills/to-spec/SKILL.md`、`skills/to-tickets/SKILL.md`、`skills/implement/references/regression-closeout.md`：條件式性質測試（PBT）的規則收斂到 `tdd/tests.md` 一處，並新增「空讀」反模式。
- `commands/pr-review.md`、`scripts/pr-review-gemini-web.py`：多目標審查時，Gemini 與網頁版 GPT 的材料附上 spec 脈絡、Argon 改讀逐目標的差異檔，並請審查者評估每個目標單獨先合併的後果。
- `skills/grill-me/SKILL.md`、`commands/review-spec.md`：吸收 `grill-with-docs` 與 `explain-diff` 的做法；`skills/grill-with-docs` 移除。
- `CLAUDE.md`、`settings.json`、`skills/brainstorm/SKILL.md`：低觸發 skill 改用條件式提示，並支援只寫名稱的覆寫。
- `references/review-dispatch-principles.md`、`references/subagent-routing.md`：載入審查方法的審查與驗收角色，改經單發 pi 子任務派給 `gpt-6.1-sol`。
- `skills/agent-dispatch/`：Herdr Core 的 worker 改成 main 終端機的子終端機。
- `hooks/api-error-auto-continue.py`：Herdr App 回報錯誤狀態時也會自動續跑。
- `hooks/opus-chinese-stop.py`：Markdown 連結被反引號包住時提醒一次。
- `hooks/daily-local-analysis-trigger.sh`、`workflows/local-analysis.js`、`social-info/scripts/local-analysis/`：每日本機分析加入 skill 觸發健康度的節奏提醒與 deep-check 提名、帳本對帳先收進 findings 再推進游標、規則大小週報附大型 workflow 與 skill 候選表、追蹤更多工具的版本，並修正 workflow 游標與 channel 數。
- `commands/rules-slim.md`：新增 workflow 與 skill 的結構瘦身模式。
- `rules/common/dispatch-and-verify.md`、`references/verification-recipes-and-probes.md`：派工規則精簡到大小上限內；縮小 deep-check 提示的觸發條件。
- `output-styles/Explanatory.md`：結論、狀態流與待拍板改放在回覆最底。
- `skills/wizard/`：套用上游模板的修正。
- `skills/INVENTORY.md`、`references/failure-mode-taxonomy.md`：清單與失效模式分類隨上述變動更新。

## 2026-11-03

### 新增
- `references/final-gate-materiality.md`、`review-standards/change-integrity.md`：最後一關重要性標準（M1–M6 可判成立但不重要之條目與 G1–G4 防線，接入 `/pr-review`、`/advisor`、`/review-spec` 與 `receiving-code-review` 的最終裁決階段）與變更完整性審查標準（舊行為清點、新舊並存、成對契約與 `OPEN_QUESTION` 規範）。

### 變更
- `commands/pr-review.md`、`scripts/pr-review-gemini-web.py`：Gemini Pro 審查軸新增先走 Argon 相容端點（headless 唯讀 agent）、失敗才退回 `agy` 的雙階路由，並支援多目標整組材料與 `--merged` 範圍審查模式。
- `commands/self-closeout.md`、`scripts/closeout-provenance.py`：補齊記憶回看第 0 步、`--plan` 同步預檢與分段獨立 git 呼叫規範。
- `skills/`（`auto-choice`、`grill-me`、`wayfinder`、`sepia`、`to-questionnaire` 等）：完成上游對賬與 `upstream-pinned` 推進，低頻工具改設 `disable-model-invocation: true` 減少常駐清單 token。
- `settings.json` 與匯出過濾：同步精簡 `settings.json` 預設匯出範圍與去識別化規則。

## 2026-10-19

### 新增
- `cc-session-index/`、`install/cc-session-index/ccsi.md`：納入單一 Python 檔的 SQLite FTS5（`trigram`）跨工具（Claude Code／Codex／Pi）對話索引與正規化事件流工具 `ccsi`（支援 append-only 位元組增量游標、`message_refs` 定位表、工具檔案參數抽取、`-C <N>` 同檔上下文展開與 `<3` 字元短詞防護），並於 `rules/common/code-search.md` 直接保留 `ccsi` 檢索規則（移除原 `session 歷史檢索` 的 `🔌` 替換）。
- `skills/resolving-merge-conflicts/scripts/prepare_merge_review.py` 與對應測試：新增 3-way 合併衝突差異審查打包器與基於檔案內容的機械檢查。
- `examples/memory/feedback_memory_cluster_maintenance.md`、`examples/memory/_index_example_cluster.md`：補齊兩層記憶索引維護規範範例（含 `## Tier 1:` 動態注入段落）與子索引範例，並在 `README.md` 元件分類地圖補上跨 session 記憶提醒入口。

### 變更
- `skills/check-my-stack/SKILL.md`：Step 7 自檢模板補齊 `AUDIT_INPUT_MODE: FILE_SNAPSHOT` 三行標頭契約。
- `hooks/auto-memory-jev.py`、`install/hooks/auto-memory-jev.py.md`：試用期 KEEP 結案後移除目錄白名單與公司字樣限制、放寬為整機主對話適用；補齊安裝說明中的 `hooks/memory_reminder_common.py`、兩層記憶規範檔與 Keychain 金鑰依賴。
- `skills/deep-research`：移除試用期 KILL 結案的 `hyperresearch` 選項 4 接線。

## 2026-10-18

### 新增
- `references/failure-mode-taxonomy.md`：失敗模式探針表（F1–F7 問句與登記區格式骨架，補齊回流機制樞紐檔）。
- `hooks/claim-detect-keywords.json`：`T1-claim-detect-local-first.sh` 的宣稱詞正規式與計分規則表。
- `skills/review-method`、`review-standards/`、`references/review-dispatch-principles.md`：審查 subagent 共用方法原則、必報清單（must-report）與審查派工原則。
- `skills/agent-dispatch/references/harness-recommendations.md`：模型 × 外殼推薦表。

### 修正
- 匯出路徑與去識別化：修正 `.sh` 預設值 `${VAR:-...}` 產生 `/Users/you/...` 與 Node.js／Python 未展開 `'~/...'` 的問題；隨附測試改用同庫相對路徑定位。
- 公開版契約測試對齊：移除依賴私人歷史 commit 的 `hooks/taskoutput-settings-contract.test.py`，將 `review-spec`、`implement`、`e2e`、`write-pr-description`、`ledger-bootstrap`、`local-analysis` 等契約測試對齊公開版 `🔌` 接線點與白名單範圍，並修正 `scripts/failure-mode-daily.test.py` 的固定日期過期問題。
- `install/hooks/*.md`：補齊 `T1-claim-detect-local-first`、`T1-evidence-level-detect`、`T2-routing-gate`、`checkpoint-judge`、`ledger-bootstrap`、`matt-tdd-gate` 六份安裝說明的必備隨附檔案與測試段落。
- `commands/rules-slim.md`、`scripts/recall-before-answer-leakage.py`、`config/gpt-models.env`、`openspec/specs/harness-trust-binding/spec.md`：補註歷史盤點目錄 `rule-review/` 缺省行為、移除未匯出檔案註解並補齊 spec `Purpose` 與中性化描述。

### 變更
- `skills/agent-dispatch`：支援依任務指定 worker 外殼（預設 Claude Code，可選 Codex CLI 或 pi），派工同意門檻一併涵蓋外殼與配方。
- `commands/pr-review.md`、`commands/review-spec.md`：審查席位推薦與選席規則更新（`review-spec` 未給級別時於 Tier 1/2 間自選，Tier 3/4 只推薦不自動簽發 permit）。
- `rules/common/fact-check.md`、`skills/research-before-answer`：公開 HTML 研究頁與直接交付的 X 研究連結讀取流程更新。

### 移除
- `hooks/recall-before-answer-jev.py`：`recall-before-answer.sh` 簡化為關鍵字直接提醒，移除 Jev 判官依賴。
- `skills/implement` 的 `material-preparation` 試用元件（`references/material-preparation.md`、`scripts/compose-materials.mjs` 與對應測試，試用期結案移除）。

## 2026-10-13

### 新增
- 接線點「全機文件定位」：不知道東西在哪個 repo／目錄時用描述找原始檔。公開版只定義介面並推薦 DigUp，不是強依賴；規則其餘路由不靠它。見 WIRING.md。
- `skills/implement`：派工材料接點（`references/material-preparation.md`＋`scripts/compose-materials.mjs`，試用中）：同任務會多次派工時用 `materials.json` 組材料區，只交付一次時沿原路。
- `skills/research-before-answer`：補查社群評價前先確認使用意願，查價後再確認支出上限，不自動改用付費服務。
- `rules/common/fact-check.md` 第 17 條：最新外部事實直接查外部來源，本機 memory、wiki、session 紀錄不作探索入口，也不作搜尋失敗的替代。
- `hooks/T1-evidence-level-detect.sh`：判官鏈加第三順位備援（Drex），Jev 與 Groq 都失敗時補判；端點可由 `T1_EV_*` 環境變數覆寫，API key 從 Keychain 讀、項目名寫在檔頭。

### 修正
- `skills/debugging/SKILL.md`：分層排錯範例原本會把 secret 值印進輸出（`${VAR:-UNSET}` 有值時會展開成值），改成只印存在性；與上游 superpowers v7.0.0 同一修法。
- `rules/common/browser-routing.md`：退役瀏覽器工具的還原路徑改成純文字描述，不再指向公開版沒有的目錄。
- `social-info/scripts/local-analysis/skill-upstream-check-weekly.sh`：capability delta 的提示行不再被撈進「巡邏警告升級」段，避免每週假警報。

### 變更
- `skills/implement`、`to-tickets`、`wayfinder`：上游對賬完成，`upstream-pinned` 推進到 mattpocock/skills `49dd158`；本輪不吸收上游內容（tracker 相關改動本地用不到）。
- `skills/model-onboard`：免費模型的輸出上限改用實測值。
- `skills/research-before-answer`：抓取退路說明對齊目前的 fetch 行為（HTML 階先抽正文再換下一階）。
- `skills/review-implement`：授權範圍內、不改驗收的審查意見由主 session 自行裁決，只把會動到需求的取捨交給使用者。
- `skills/workflow-hardening`：瀏覽器讀頁改派 `chrome-fetcher`（vendor 版 workflow 用 `chrome-devtools-fetcher`），經 LCU 讀日常 Chrome，不再走 Open Browser Use／Agent Chrome adapter。
- `hooks/T1-warning-check.sh`：啟動警告對齊目前實際存在的檢查。
- `scripts/plugin_hook_drift.py`、`skill-changes-daily.py`：plugin 可能裝在多個位置，比對時全部檢查；安裝位置或 hook 內容與批准基準不同就列為「未審」，直到重新批准。只比對 manifest 與受追蹤模組的檔案特徵，不是完整的行為稽核。
- `folder-level/.claude/commands/trial-review.md`：決策報告的「現在」段改成 3–4 句短背景（用途與來源、當時批准的改動、本輪一個案例、現在只決定什麼），不另開四段介紹。
- `settings.json`：hook 註冊對齊目前私人版（公開版照例剪掉私人 hook）。
- `commands/advisor.md`：審查分級格式的「為什麼」只留結論，不帶案例。
- `openspec/specs/harness-trust-binding/spec.md`：hash 例外新增一條有限條款：不在公開版的私人發布 skill 可用 SHA-256 核對下載的 app archive 與發布者同一版 checksum；不涵蓋其他檔案、收據、manifest 或 permit 綁定。

### 移除
- `hooks/better-rm-env.sh` 與其測試、安裝說明：better-rm 已全機移除，這支 hook 沒有對象。

## 2026-10-10

### 變更
- README：加介紹影片；拿掉多帳號設定段（該機制留在私人版）。

## 2026-10-09

### 新增
- 首次公開匯出：治理層（rules／hooks／skills／commands／agents／workflows）、WIRING.md 接線點清單、安裝說明、第三方授權聲明。
- README 依「你想做什麼」重排入口。

### 修正
- 匯出契約補洞：recovery 摘錄的結尾保留、匯出前後置檢查缺口補齊。
