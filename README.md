# claude-harness（模組化 Claude Code 治理 Plugin 市集與資料庫）

https://github.com/user-attachments/assets/0421df31-50ee-447b-a314-a471e8e156a3

這座 repo 將一套個人 Claude Code 治理系統分成兩個清楚入口：

- **[`plugins/`](/plugins/) — 可單獨安裝的 Claude Code Plugin 市集**：挑一個想解決的問題，一行指令直接安裝獨立的 hook、skill 或 command，不需整包複製，也各自獨立管理版本與開關。
- **[`library/`](/library/) — 完整參考與自行接線資料庫**：保留常駐規則（`CLAUDE.md`、`rules/`）、需要自備外部模型／終端後端的進階工作流（`pr-review`、`agent-dispatch`、`daily-local` 等）、四大制度範例與獨立 CLI 工具（`cc-session-index`、`compact-guard`、`mem-guard`、`check-upgrade.py`）。

## English summary

This repository publishes the governance half of one person's Claude Code harness in two top-level surfaces:

- **`plugins/` (installable Claude Code plugin marketplace)**: standalone safety hooks, discipline gates, workflow skills, and commands that you can install individually via `/plugin install <name> --marketplace GGGODLIN/gggodlin-cc-harness` without copying the whole repository.
- **`library/` (reference & bring-your-own-wiring library)**: always-on rules (`CLAUDE.md`, `rules/`), workflows that require your own external model/terminal/browser wiring (marked in place and listed in `WIRING.md`), format examples (`examples/`), `cc-session-index` (`ccsi`), `compact-guard`, and `mem-guard` (macOS, on trial).

**Notes before using `library/` components:** Do not install or upgrade `compact-guard` from this copy (the public version uses separate checkpoint IDs and cannot resume older checkpoints; see [offline checks and rollback](/library/install/compact-guard/bin/compact-guard.mjs.md)). Do not enable the full `daily-local` workflow yet (see [local analysis guide](/library/install/workflows/local-analysis.js.md)). Personal customisation (status line, personal tools, blog pipeline, account and browser setup) is not included.

Rules and skills are written in Traditional Chinese and are not translated. Issues are welcome, with no promise of a response. Pull requests are not accepted because this repository is regenerated from a private source on every publish; open an issue to suggest changes.

## 一分鐘單裝：獨立 Claude Code Plugin 市集（`plugins/`）

每個 plugin 都是獨立可開關的單元，帶齊必要程式碼、測試與授權檔，各自獨立追蹤版本（有異動才遞增版號，方便 `claude plugin update` 增量更新）。

共 **36 個可獨立安裝的 Claude Code Plugin**（15 支 Hook、21 個 Skill），全部通過 `claude plugin validate --strict`，不需要複製整座 repo。

```sh
# 方式 A：在 Claude Code 對話中單行直接安裝任一功能（2.1.275+）
/plugin install worktree-remove-gate --marketplace GGGODLIN/gggodlin-cc-harness

# 方式 B：在終端機先註冊一次市集，再挑要用的功能單裝
claude plugin marketplace add GGGODLIN/gggodlin-cc-harness
claude plugin install worktree-remove-gate@claude-harness --scope user
```

### 安全與防呆防護（Hook）（7）

每次工具呼叫自動把關，防誤刪工作樹、誤讀敏感檔、誤跑無界搜尋與掩蓋測試失敗。

| 想解決的問題 | Plugin | 類型 | 必要環境 | 版本 |
|---|---|---|---|---|
| 防止 AI 刪掉尚有未提交或未進主線變更的 git worktree | [`worktree-remove-gate`](/plugins/worktree-remove-gate/README.md) | Hook | Git、Python 3 | `0.1.2` |
| 攔截透過 Read 或 Bash 直接讀取 `.env` 等本機秘密檔 | [`dotenv-read-gate`](/plugins/dotenv-read-gate/README.md) | Hook | Python 3（`/usr/bin/python3`） | `0.1.1` |
| 擋下在 `/`、`~`、`~/.claude` 等過大目錄跑無界 `grep`/`rg`/`find` 造成卡死 | [`code-search-root-gate`](/plugins/code-search-root-gate/README.md) | Hook | Python 3 | `0.1.1` |
| 攔截會吃掉測試退出碼的管線寫法（`cmd | tail`）與 zsh 下誤用 `$PIPESTATUS` | [`pipestatus-zsh-gate`](/plugins/pipestatus-zsh-gate/README.md) | Hook | Python 3 | `0.1.2` |
| 執行系統或套件升級指令前檢查版本注意事項與固定 SHA 防誤升 | [`tool-upgrade-guard`](/plugins/tool-upgrade-guard/README.md) | Hook | Python 3。啟用前依包內 examples/tool-upgrade-notes/tool-upgrade-notes.json 自備共用清單，存到 `~/.claude/references/tool-upgrade-notes.json` 或用 `TOOL_UPGRADE_NOTES` 指定位置。清單缺失或無效會拒絕已辨識的升級。範例不含你的工具，請合併到原清單並自備釘版來源 | `0.1.1` |
| 阻擋程式碼搜尋 MCP 直接對家目錄或多 repo 聚合根目錄掃描 | [`semble-root-block`](/plugins/semble-root-block/README.md) | Hook | Python 3（`/usr/bin/python3`）。須自備並以 `semble` 為名接入搜尋 MCP，在 Claude Code 確認工具名稱為 `mcp__semble__search` 或 `mcp__semble__find_related`。未接入、名稱不同或直接使用 CLI 時不會觸發這項保護 | `0.1.1` |
| 寫入或修改 skill／command 檔後掃描軟注入與危險外送指示 | [`skill-install-scan`](/plugins/skill-install-scan/README.md) | Hook | Bash、jq、Git。先執行 `jq --version` 與 `git --version`，缺少工具先安裝並確認 PATH。若設定目錄不是 Git repo，無法依提交作者區分來源 | `0.1.1` |

### 紀律與效能把關（Hook）（8）

控制常駐規則體積、大圖自動縮圖、失敗後提醒重跑、API 錯誤自動續接與稽核額度控管。

| 想解決的問題 | Plugin | 類型 | 必要環境 | 版本 |
|---|---|---|---|---|
| 在 macOS 上讀取大圖前自動轉成 1568px JPEG 縮圖，減少 token 消耗且不動原圖 | [`read-image-shrink`](/plugins/read-image-shrink/README.md) | Hook | macOS、Python 3、`/usr/bin/sips` | `0.1.2` |
| 限制常駐規則檔（`CLAUDE.md` 與 `rules/`）的淨增體積，防 context 越長越肥 | [`always-on-size-gate`](/plugins/always-on-size-gate/README.md) | Hook | Python 3 | `0.1.1` |
| 程式沒改又原樣重跑已成功的驗證時，提醒換角度驗證，不原地盲重跑 | [`repeat-verify-reminder`](/plugins/repeat-verify-reminder/README.md) | Hook | Bash、Python 3 | `0.1.2` |
| 遇暫時性 API 錯誤中斷回合時自動觸發有限次數的安全續接 | [`api-error-auto-continue`](/plugins/api-error-auto-continue/README.md) | Hook | Python 3。只支援互動 session；須從 Herdr 終端啟動，並備妥新版 `hc` 或舊版 `herdr`。新版另需兩項接線：① `hc get "$HC_TERMINAL_ID"` 的 `status.app` 須為 `claude-code`；若無狀態，先取消 `CLAUDE_CODE_DISABLE_TERMINAL_TITLE=1` 並重啟。② 自備終端與 session 的對照。在 `HERDR_APP_DATA_DIR`（預設 `~/.config/herdr-app/data`）下，讓 Claude Code 的 `statusLine` 將當前 `session_id` 以同名 JSON 欄位更新到 `cc-status/<終端識別>.json`，或沿用 `cc-controls/<終端識別>.json` 的 `sessionId`。終端識別取 `HC_TERMINAL_ID`，將 `/` 換成 `_`，不要寫死 session。一般終端、無頭呼叫、缺接線或身分衝突時不會自動續接，請自行確認中斷位置後決定是否繼續 | `0.1.1` |
| 強制每個 skill 的 Self-Verify 稽查每回合只派一次、禁反覆重派洗到過關 | [`skill-verify-once-gate`](/plugins/skill-verify-once-gate/README.md) | Hook | Python 3。須另行設定 `skill-verify-auditor` 角色（可參考 `library/agents/skill-verify-auditor.md`），派工時在 `description` 放一個 `skill-verify:<skill>` 標記，將 `<skill>` 換成實際名稱。只裝此包不會啟動稽核，其他角色不受這項次數限制 | `0.1.3` |
| 編輯 `SKILL.md` 後檢查 description 是否誤寫流程摘要或違反漸進揭露規則 | [`skill-description-gate`](/plugins/skill-description-gate/README.md) | Hook | Bash、jq。先執行 `jq --version`，若找不到指令請先安裝 jq 並確認 PATH，否則會略過檢查 | `0.1.2` |
| 寫入實作計畫檔時提醒檢視跨檔影響半徑與高風險改動面 | [`sem-plan-blast-radius`](/plugins/sem-plan-blast-radius/README.md) | Hook | Bash、jq、Git、Python 3、sem（Ataraxy-Labs/sem）。先執行 `command -v jq git python3 sem` 確認四個路徑，缺少哪個就先安裝並確認 PATH，否則無法提供影響範圍提醒 | `0.1.1` |
| Session 開場注入先收斂再動手、不無止盡發散的工作提醒 | [`gpt-convergence-reminder`](/plugins/gpt-convergence-reminder/README.md) | Hook | Bash、jq。先執行 `jq --version`，若找不到指令請先安裝 jq 並確認 PATH，否則 session 仍能啟動，但不會顯示提醒。只處理 GPT 主對話。若啟動事件沒有模型名，依序查對話紀錄、模型快取與 `CC_VENDOR`；請確認啟動器提供正確的後端名稱，辨識不到 GPT 就不提醒。非 Astra 的 GPT 還會讀 `~/.codex/AGENTS.md` 或 `GPT_CONVERGENCE_POLICY` 指定檔，啟用前請核對共用規則段落可交給模型 | `0.1.1` |

### 規劃、對齊與規格設計（Skill）（9）

動手寫碼前先發想、對齊理解、追問邊界、領域建模、做原型並收斂為規格。

| 想解決的問題 | Plugin | 類型 | 必要環境 | 版本 |
|---|---|---|---|---|
| 對尚未定形的方向做結構化探索與收斂，決定值不值得投入 | [`brainstorm`](/plugins/brainstorm/README.md) | Skill | 無額外依賴 | `0.1.1` |
| 動手前先回讀原話並把推測與確認分開，避免誤解需求就開工 | [`align-intent`](/plugins/align-intent/README.md) | Skill | 無額外依賴 | `0.1.0` |
| 先唯讀查第一手檔案與證據再回來對齊，把簡短需求加深而不改大 | [`sharpen`](/plugins/sharpen/README.md) | Skill | 無額外依賴 | `0.1.1` |
| 說得出感覺、講不出行話時，補齊專業術語並把需求重寫成 agent 聽得準的說法 | [`reframe`](/plugins/reframe/README.md) | Skill | 可上網查證的工具 | `0.1.0` |
| 逐分支壓力測試計畫或設計稿，把模糊決策在開工前一次問透 | [`grill-me`](/plugins/grill-me/README.md) | Skill | 無額外依賴 | `0.1.1` |
| 把超大且跨多輪的迷霧需求畫成可逐一解決的決策地圖 | [`wayfinder`](/plugins/wayfinder/README.md) | Skill | Bash。交付前的稽核需 `skill-verify-auditor`。若尚未配置，請參照本市集 library/agents/skill-verify-auditor.md 和所列 review-method 設定唯讀角色，缺少時稽核未完成 | `0.1.2` |
| 釘定模糊的領域詞彙、狀態邊界與架構決策紀錄 | [`domain-modeling`](/plugins/domain-modeling/README.md) | Skill | 無額外依賴 | `0.1.2` |
| 設計未定前快速做可拋棄式 HTML 原型驗證互動與狀態模型 | [`prototype`](/plugins/prototype/README.md) | Skill | 無額外依賴 | `0.1.1` |
| 把已收斂的討論整理成具備驗收條件與測試決策的正式規格書 | [`to-spec`](/plugins/to-spec/README.md) | Skill | 唯讀查核是選配，未安裝時無法直接呼叫；可另裝 `sharpen@claude-harness` 並重開 Claude Code，或拒絕查核繼續整理規格。需可用的 `routed-judge` 做規格矛盾快篩，若環境未配置請先設定該角色，否則標明快篩未完成。OpenSpec 專案須備妥 openspec 指令 | `0.1.3` |

### 開發、除錯與審查交付（Skill）（8）

系統化除錯、紅綠 TDD、審查接收、自決帳本、衝突解決、PR 撰寫、範圍審查與規則固化。

| 想解決的問題 | Plugin | 類型 | 必要環境 | 版本 |
|---|---|---|---|---|
| 遇 bug 或測試失敗時依四階段收斂根因、去框架假設驗證與補寫會紅測試 | [`debugging`](/plugins/debugging/README.md) | Skill | 無額外依賴 | `0.1.3` |
| 在約定公開接縫上先寫會紅的測試再做最小實作，避開空殼斷言反模式 | [`tdd`](/plugins/tdd/README.md) | Skill | 無額外依賴 | `0.1.3` |
| 收到 code review 回饋時逐條核對實碼、反駁誤報並依序修復，不盲從照改 | [`receiving-code-review`](/plugins/receiving-code-review/README.md) | Skill | 無額外依賴 | `0.1.0` |
| 實作完成或合併前，列出 AI 在規格留白處替你拍板的全部自決帳本 | [`auto-choice`](/plugins/auto-choice/README.md) | Skill | 獨立判定須依包內第 2 節自備指定的模型接線；未接時依該節揭露限制，不能視為獨立同意。交付前的稽核需 `skill-verify-auditor`。若尚未配置，請參照本市集 library/agents/skill-verify-auditor.md 和所列 review-method 設定唯讀角色，缺少時稽核未完成 | `0.1.2` |
| 實作收尾前審查範圍漂移與過度工程（Scope／YAGNI） | [`review-implement`](/plugins/review-implement/README.md) | Skill | Git、可用的 `routed-judge` 與審查模型額度。若未配置，請先依本市集 library/agents/routed-judge.md 設定角色，否則審查不能成立。回報前核對 Git 狀態，未查的前提列為未驗證，不能只憑有提交就判定工作樹乾淨 | `0.1.1` |
| 把單一專案裡反覆出現的寫碼錯固化成結構約束或自動 lint 檢查 | [`repo-guard`](/plugins/repo-guard/README.md) | Skill | 無額外依賴 | `0.1.1` |
| 處理進行中的 git merge／rebase 衝突，依兩邊意圖安全整合並驗證 | [`resolving-merge-conflicts`](/plugins/resolving-merge-conflicts/README.md) | Skill | Git、Python 3.11 以上。先執行 `python3 -c 'import tomllib'`，若缺少模組，請改用含 tomllib 的 Python 3.11 以上版本，否則無法建立合併複查材料 | `0.1.2` |
| 依實際 diff 與 commit 寫出有重點、不灌水的 PR 標題與內文草稿 | [`write-pr-description`](/plugins/write-pr-description/README.md) | Skill | 從本機變更起草需 Git，可用 `git --version` 檢查。若未安裝，請提供要說明的差異與驗證結果 | `0.1.1` |

### 驗收、健檢與調優（Skill）（4）

獨立探索式 QA、E2E 行為契約測試、全庫設計健檢與多輪指標爬山調優。

| 想解決的問題 | Plugin | 類型 | 必要環境 | 版本 |
|---|---|---|---|---|
| 交付前按需啟動獨立探索式 QA，從真實使用角度驗收前端、後端或背景任務 | [`agent-qa`](/plugins/agent-qa/README.md) | Skill | 自備獨立驗收 agent 及授權的測試環境。畫面驗收另需 Node.js 20 以上、Playwright 與 `routed-judge`，缺少時請先備妥再驗，該部分列為未驗 | `0.1.3` |
| 以行為契約形式管理與重跑既有 E2E 測試回歸，不綁死單一框架 | [`e2e-contract`](/plugins/e2e-contract/README.md) | Skill | 契約回歸需可測的應用程式。Playwright 路線需專案測試環境。TesterArmy 未接線時不可用，須自備服務與相容的 `e2e-tester-army` skill，不自動改選。依讀者的環境政策與資源限制選擇執行位置，實跑前確認測試目標、資料去向和操作授權。若有缺口，先說明補法並暫停，未經授權不外送資料 | `0.1.1` |
| 對全 repo 做深度設計健檢、單模組隱含狀態機掃描與重複結構清查 | [`deep-check`](/plugins/deep-check/README.md) | Skill | 交付前的稽核需 `skill-verify-auditor`。若尚未配置，請參照本市集 library/agents/skill-verify-auditor.md 和所列 review-method 設定唯讀角色，缺少時稽核未完成。突變測試另需專案適用的工具 | `0.1.3` |
| 針對可量測單一指標（延遲、記憶體、準確率）跑多輪先預測再驗證的爬山調優 | [`hillclimb`](/plugins/hillclimb/README.md) | Skill | 無額外依賴 | `0.1.3` |

### 推薦搭配指南（按情境自由組合）

必要配套已經收在各自 plugin 裡；下面只列出「搭在一起用特別順手」的建議組合，全部都可個別停用或移除：

- **剛想防 AI 亂搞本機環境**：`worktree-remove-gate` ＋ `dotenv-read-gate` ＋ `code-search-root-gate` ＋ `pipestatus-zsh-gate`
- **省 token 兼控管規則與重跑紀律（macOS）**：`read-image-shrink` ＋ `always-on-size-gate` ＋ `repeat-verify-reminder`
- **動手寫程式前先把需求想透並落成規格**：`brainstorm` ＋ `align-intent` ＋ `sharpen` ＋ `grill-me` ＋ `to-spec`
- **系統除錯、紅綠 TDD 與交付前審查**：`debugging` ＋ `tdd` ＋ `receiving-code-review` ＋ `auto-choice` ＋ `review-implement` ＋ `write-pr-description`

> **舊版手動設定升級**：如果你以前手動複製過 `settings.json` 裡的 hook 註冊，先用唯讀檢查工具 [`library/scripts/check-upgrade.py`](/library/scripts/check-upgrade.py) 比對衝突位置，再依各包 `README.md` 移除舊註冊、避免觸發兩次。

## 進階資料庫與自備接線（`library/`）

`library/` 保留原作者完整的治理參考庫與需自行接線的進階套件（內部維持與 `~/.claude` 相同的相對結構，方便對照移植）：

| 類別 | 適合誰 | 位置與說明 |
|---|---|---|
| **常駐治理規則與制度範例** | 想讀懂常駐規則、觀察期與記憶制度設計 | [`library/CLAUDE.md`](/library/CLAUDE.md)、[`library/rules/`](/library/rules/)、[`library/output-styles/`](/library/output-styles/)、[`library/examples/`](/library/examples/)、[`library/friction/`](/library/friction/) |
| **需自行接線的進階工作流** | 願自備外部模型、終端或瀏覽器後端者 | [`WIRING.md`](/WIRING.md) 總表＋[`library/commands/pr-review.overview.md`](/library/commands/pr-review.overview.md)、[`library/skills/agent-dispatch/`](/library/skills/agent-dispatch/README.md)、[`library/skills/implement/`](/library/skills/implement/README.md)、[`library/skills/multi-ai-ideate/`](/library/skills/multi-ai-ideate/SKILL.md)、[`library/social-info/`](/library/social-info/) |
| **獨立 CLI 與升級工具** | 要離線查歷史對話、壓縮保護或核對舊手動設定 | [`library/cc-session-index/`](/library/cc-session-index/README.zh-TW.md)、[`library/compact-guard/`](/library/compact-guard/README.md)、[`library/scripts/check-upgrade.py`](/library/scripts/check-upgrade.py)、[`library/install/`](/library/install/) |

## 遇到這些狀況，先看這裡

挑一列最像你遇到的狀況。中間的文章講來龍去脈，右邊直接指向可單裝的 plugin 或 `library/` 參考入口。

| 你遇到的狀況 | 案例與做法 | 實作入口 |
|---|---|---|
| 只想做一個功能，最後卻多了一大套要維護的東西 | [GPT-5.6 Sol 沒做錯，卻做了 7,700 行我不需要的東西](https://blog.gggodlin.com/blog/sol-overimplementation/) | [`library/commands/review-spec.md`](/library/commands/review-spec.md)（YAGNI 審查）、[`dispatch-and-verify.md` 範圍差額](/library/rules/common/dispatch-and-verify.md#main-scope-差額檢查) |
| 審查一輪接一輪，總在修根本碰不到的邊角 | [多輪 AI 審查為什麼停不下來](https://blog.gggodlin.com/blog/review-materiality-gate/) | [`library/references/final-gate-materiality.md`](/library/references/final-gate-materiality.md) |
| 只是討論一個選項，AI 就把它寫成已定案 | [我還沒點頭，AI 就寫進文件當結論](https://blog.gggodlin.com/blog/consent-provenance/) | Plugin [`review-implement`](/plugins/review-implement/README.md)、Plugin [`auto-choice`](/plugins/auto-choice/README.md) |
| AI 說做完了，其實沒做完，或結果是編的 | [為什麼我不再相信 Explore Agent 說他做完了](https://blog.gggodlin.com/blog/exit-0-illusion/) | [`dispatch-and-verify.md` 完成驗證](/library/rules/common/dispatch-and-verify.md#verify--show-expected-ask-if-matches)、[`library/agents/task-verifier.md`](/library/agents/task-verifier.md) |
| 審過了，還是一直漏同一類問題 | [一個模型不夠：五軸交叉審的 code review 工作流](https://blog.gggodlin.com/blog/one-model-not-enough/) | [`library/commands/pr-review.overview.md`](/library/commands/pr-review.overview.md) |
| AI 說查過文件，卻拿不出原文依據 | [AI 說它查過官方文件，但它沒有](https://blog.gggodlin.com/blog/websearch-misses-official-docs/) | [`library/skills/research-before-answer/`](/library/skills/research-before-answer/README.md) |
| agent 開的測試失控，逾時停不掉子程序，整台 Mac 被吃到當機 | 試用中：通知開它的 agent，並用 `memcap` 限制單次指令 | [`library/mem-guard/README.md`](/library/mem-guard/README.md) |
| 對話一壓縮，先前的關鍵結論又忘了 | [最危險的不是 AI 忘了，是你不知道它忘了](https://blog.gggodlin.com/blog/compact-guard/) | [Compact Guard 資料位置與離線檢查](/library/install/compact-guard/bin/compact-guard.mjs.md) |
| 上次才解過的問題，換個對話又從頭重查 | [「我記得上次解過這個問題」](https://blog.gggodlin.com/blog/cc-session-index/) | [`library/cc-session-index/README.zh-TW.md`](/library/cc-session-index/README.zh-TW.md) |

### 什麼時候值得請第二個模型看？

[顧問審查的判斷規則與問法](/library/references/advisor-checkpoint.md)列出兩個時機：一次決定多項修改後、動手前；以及改完後仍有沒審過的新風險時。它只提醒你做決定，不會自行送審。若要請 GPT 顧問，先看 [`/advisor` 的 `advisor-codex` 選項](/library/commands/advisor.md#codex-顧問席)和[接線限制](/library/commands/advisor.overview.md)，確認哪些材料可交給對方及用量成本。

## 核心機制與大型 Skill 圖解導覽（`library/`）

下表列出附有流程圖與元件對照表的大型機制。Skill 的圖解放在該目錄的 `README.md`，Command 的圖解放在同層的 `.overview.md`：

| 機制／Skill | 解決什麼問題 | 圖解導覽（含 SVG 流程圖） | 規範正本 |
|---|---|---|---|
| **`/pr-review`** | 需自行接線。初審只派你明選的席位，Claude 也一樣。若 Claude 有待複查的發現，後續仍可能用到 Codex 額度。圖解附離線試跑範例 | [`library/commands/pr-review.overview.md`](/library/commands/pr-review.overview.md) | [`library/commands/pr-review.md`](/library/commands/pr-review.md) |
| **`implement`** | 按依賴圖逐批跑完票券、強制對齊 TDD 決策清單（`matt-tdd-gate`），收尾串起全套測試、跨軸審查與架構視覺核對 | [`library/skills/implement/README.md`](/library/skills/implement/README.md) | [`library/skills/implement/SKILL.md`](/library/skills/implement/SKILL.md) |
| **`agent-dispatch`** | 用 Herdr 分派終端工作。公開版的開席與收件有缺件，圖解附兩個檔案就能試的一次性副本範例 | [`library/skills/agent-dispatch/README.md`](/library/skills/agent-dispatch/README.md) | [`library/skills/agent-dispatch/SKILL.md`](/library/skills/agent-dispatch/SKILL.md) |
| **`research-before-answer`** | 回答前先分流最新外部事實與個人歷史，強制雙軌搜尋與第一手查證，並在交付前通過 R1–R3 自查 | [`library/skills/research-before-answer/README.md`](/library/skills/research-before-answer/README.md) | [`library/skills/research-before-answer/SKILL.md`](/library/skills/research-before-answer/SKILL.md) |
| **`skill-creator`** | 撰寫與修改 skill／command 的單一規範來源：三層漸進揭露設計，加上新鮮 subagent 的 `RED → GREEN → REFACTOR` 行為實測 | [`library/skills/skill-creator/README.md`](/library/skills/skill-creator/README.md) | [`library/skills/skill-creator/SKILL.md`](/library/skills/skill-creator/SKILL.md) |
| **`/review-spec`** | 先用第 1 級問題檢查規格。外部審查要自備接線，跨事件順序檢查缺配套，文字測試仍有失敗 | [`library/commands/review-spec.overview.md`](/library/commands/review-spec.overview.md) | [`library/commands/review-spec.md`](/library/commands/review-spec.md) |
| **`/advisor`** | 把一個取捨交給另一席判斷。可先讀提問格式，實際派工與收件缺配套。送出前先核對材料和讀取權限 | [`library/commands/advisor.overview.md`](/library/commands/advisor.overview.md) | [`library/commands/advisor.md`](/library/commands/advisor.md) |
| **`/trial-review`** | 查看到期試用與累積的卡關紀錄。可用虛構帳本離線試提醒與寫回。正式延期、結案會改自己的總表，需先確認；指定 GitHub repo 的結案另需自備[本機專案紀錄](/WIRING.md#試用結案的專案紀錄) | [`library/folder-level/.claude/commands/trial-review.overview.md`](/library/folder-level/.claude/commands/trial-review.overview.md) | [`library/folder-level/.claude/commands/trial-review.md`](/library/folder-level/.claude/commands/trial-review.md) |
| **`local-analysis`（`/daily-local`）** | 部分頻道缺程式，先用離線測試看分派。控制列每週回顧需自備事件與回饋資料。 | [`library/install/workflows/local-analysis.js.md`](/library/install/workflows/local-analysis.js.md) | [`library/workflows/local-analysis.js`](/library/workflows/local-analysis.js) |

### 離線試跑：多模型發想會交給哪些模型？

[`multi-ai-ideate`](/library/skills/multi-ai-ideate/SKILL.md) 可以把同一份 prompt 交給多個模型，也可以讓各席各讀一份。只想看預設分工，從 repo 根目錄執行下面這段（需 Bash、[發想腳本](/library/skills/multi-ai-ideate/scripts/run-ideation-fanout.sh)與[模型表](/library/config/gpt-models.env)；腳本會載入模型表當 shell 指令，請先看過內容）：

```bash
(
  set -eu
  demo=$(mktemp -d "${TMPDIR:-$HOME}/ideation.XXXXXXXX")
  mkdir "$demo/.claude" "$demo/.claude/config"
  cp library/config/gpt-models.env "$demo/.claude/config/"
  printf '%s\n' '列出三種整理讀書筆記的方法' > "$demo/example.md"
  HOME="$demo" bash library/skills/multi-ai-ideate/scripts/run-ideation-fanout.sh \
    --prompt-file "$demo/example.md" --out-dir "$demo/results" --dry-run
  printf '試跑目錄：%s\n' "$demo"
)
```

預期印出 6 行 `SEAT_RESULT`，每席狀態都是 `dry_run`，包含 Wonder，不會外送 prompt 或消耗額度；想只用原本五席可加 `--seats opus,fable,astra,sol,grok`。正式發想請先照 [WIRING.md 的跨模型後端](/WIRING.md) 設定 `MODEL_LAUNCHER_BIN` 與金鑰檔（`KURA_PROBE_KEY_FILE`），並逐席確認 `completed`／`skipped_probe`／`failed` 狀態。

## 設計原則

- **決策歸使用者，觸發歸機制。** 該不該做由人拍板；什麼時候提醒、什麼時候擋下，交給 hook 與排程，不靠模型記得。
- **宣稱要附證據。** 說「做完了」「全部」「會擋」時，同一句附上指令與輸出；附不出來就把話縮小到實際驗過的範圍。
- **能用機制強制的，不靠自律。** 規則寫在文字裡容易被忽略，重要的會配一支 hook；hook 擋不住的情況也寫明。
- **先查再問，問就一次問完。** 查得到的事實自己查；只有會改變範圍、權威、對外行為或風險的事才停下來問。
- **新東西先進觀察期。** 新工具、新 hook 先登記 trial 並排 review 日，到期用真實使用紀錄決定留或撤；摩擦事件先記下來，累積到門檻再一起處理。

## 採用前要知道的與已知風險

- **不保證 `library/` 整套直接能跑**：想單用請優先從上方 `plugins/` 安裝；移植 `library/` 內元件時先讀對應的 [`library/install/`](/library/install/)，勿用整份 `library/settings.json` 覆蓋自己的設定。
- **授權**：自寫內容用 MIT（見 [`LICENSE`](/LICENSE)）；第三方檔案保留原授權與署名，列在 [`THIRD_PARTY_NOTICES.md`](/THIRD_PARTY_NOTICES.md)。`library/skills/mutation-testing` 含 Business Source License 1.1 的內容，不屬 MIT（刻意不列入 MIT plugin 市集）。
- **本版特殊狀態**：
  - `compact-guard`：**暫勿安裝或升級**，見[資料位置與離線檢查](/library/install/compact-guard/bin/compact-guard.mjs.md)。
  - `daily-local`：**暫勿整套啟用**，部分頻道與對話回顧缺配套，見[缺件與離線測試](/library/install/workflows/local-analysis.js.md)。
  - [審查目錄](/library/review-standards/catalog.md)含公開版[六類 React 審查規則](/library/review-standards/typescript-react-rules.md)；使用前先[檢查共用審查檔](/library/commands/pr-review.overview.md#先確認共用審查檔)。
  - [多角色畫面驗收](/library/skills/multi-qa/SKILL.md)：自備 Playwright，`--setup-module` 會執行本機程式，非本機目標預設限制寫入。

### 已知風險：移植 `library/` 前先讀

- `/pr-review`：初審選席不授權[第 4.2 步](/library/references/pr-review/cross-axis-verification.md)的額外外送。先核對本批材料、接收方、模型和額度，再另取同意。每個 Codex 入口都要用[讀者自備的隔離設定](/library/references/pr-review/codex-dispatch.md)，無法確認隔離就不派。未複查的發現保留並標明未驗。
- [審查收尾](/library/commands/pr-review.md)：一般移除失敗就保留 worktree 並報告位置，讀者可能需要自行保存檔案及清理。
- JSX／TSX 掃描只用你信任的本機 react-doctor。下載前須另外確認來源和版本，缺件標示未掃描。已合併的範圍模式不跑這一步。
- [Git 收尾](/library/rules/common/git-workflow.md)：預設只列計畫。先指定 repo、檔案及提交權；另准推送時列出遠端、唯一推送位置和分支。路徑不代表同意。拒絕後停止，合併或改目標要另行確認。移植時請連同[共用程式](/library/scripts/lib/closeout_repos.py)一起複製並調整 `WORK_PARENTS`。
- [對話額度監看](/library/commands/session-monitor.md)：停止監看改以 `TaskStop` 處理本 session 記錄的背景任務 ID，不使用 `pkill`。辨識不到所屬任務 ID 時會保留該程序並提醒使用者自行處理，避免誤停其他 session 的監看；讀者仍可能需要手動清理孤立的背景程序。
- [暫停與續跑](/library/commands/workflow-monitor.md)：每次暫停另存一組進度和對話紀錄。缺件或無法確認配對時要保留失敗現場，不自行拼湊。備份會占用空間，也含對話內容，請限制存取。
- [工具評估與試裝](/library/skills/check-my-stack/SKILL.md)：需安裝或執行陌生套件時，會先列出套件、來源、版本、完整指令與 `safe-trial` 快照計畫等待明確同意；取得同意後須先完成並驗證安裝前快照再執行（快照失敗則停止並標記 `untested — snapshot failed`，拒絕則交文件分析並標記 `untested — user declined`）。請先確認信任來源再同意執行第三方程式。
- [對話回顧](/library/social-info/scripts/local-analysis/recap-daily.sh)的分析提示要求將每個目錄名當成資料，分別交給 Git。只授權需要的資料夾。這項提示無法限制自備 agent 的其他操作。
- [agnix 檢查](/library/social-info/scripts/local-analysis/agnix-daily.sh)沿用你的 npm 安裝腳本設定。啟用前請確認你信任指定版本，`npx -y` 仍可能下載與執行套件。若沒有取得有效報告，不能當成檢查通過。
- [skill 觸發統計](/library/social-info/scripts/local-analysis/skill-trigger-health.py)讀取既有登記檔失敗或解析不到 JSON 物件時，只用暫時預設值分析，並保留磁碟原檔。請先處理警告再採用報告中的分類。
- [規則週報](/library/social-info/scripts/local-analysis/rules-size-weekly.sh)的「零使用規則候選」要自備統計程式。用 `RULES_SIZE_ZERO_USE_SCRIPT` 指定相容程式。缺件會標為未接線，其他段落仍會產生。

## 被拿掉的接線（🔌）

原作者的私人接線在 `library/` 對應位置留有「🔌 接線點」記號，程式呼叫換成非零退出的替身。標「僅定義介面」的是灰色路徑，只寫介面不推薦工具。完整規格見 [`WIRING.md`](/WIRING.md)：

- 🔌 [E2E 測試服務](WIRING.md#e2e-測試服務) — 推薦工具：能從規格產生瀏覽器測試、執行並回報結果的框架
- 🔌 [wiki 格式與自動更新授權](WIRING.md#wiki-格式與自動更新授權) — 推薦工具：讀者自備本機格式規範、可核對的授權範圍與隔離測試資料
- 🔌 [workflow-monitor 後端轉接](WIRING.md#workflow-monitor-後端轉接) — 推薦工具：自己寫一支 case 分支的 shell 腳本（原作者的版本含灰色中轉站分支，未公開）
- 🔌 [中轉站](WIRING.md#中轉站) — 僅定義介面（interface only），實作請自行提供
- 🔌 [全機文件定位](WIRING.md#全機文件定位) — 推薦工具：可限制索引範圍、回傳來源路徑與索引時間的本機搜尋工具
- 🔌 [公開網頁與社群查證](WIRING.md#公開網頁與社群查證) — 推薦工具：讀者自備可核對原文及失敗狀態的唯讀瀏覽器和搜尋工具
- 🔌 [即時文件查詢](WIRING.md#即時文件查詢) — 推薦工具：讀者自備能查詢原文、回報版本和出處的唯讀文件服務
- 🔌 [單一模型判讀](WIRING.md#單一模型判讀) — 推薦工具：自備可限制用途、資料去向和費用的本機判讀程式
- 🔌 [多帳號與帳號判定](WIRING.md#多帳號與帳號判定) — 推薦工具：自己寫一支小 shell 函式庫
- 🔌 [對話回顧的驗收與提示擷取](WIRING.md#對話回顧的驗收與提示擷取) — 推薦工具：自備可信的回顧主程式、合成測資與隔離執行環境
- 🔌 [後端標記 CC_VENDOR](WIRING.md#後端標記-cc_vendor) — 推薦工具：自己的 shell launcher（原作者用一組 `ccp-*` 函式，未公開）
- 🔌 [控制列每週回顧](WIRING.md#控制列每週回顧) — 推薦工具：使用自己的事件來源與回饋紀錄，格式可對照 scripts/daily-local-control-bar.test.py 的合成範例。使用其他格式時，先自行轉接再啟用。這裡不附控制列、對話或回饋紀錄。
- 🔌 [搜尋保護的設定檔位置](WIRING.md#搜尋保護的設定檔位置) — 推薦工具：使用隨附 hook 的位置清單，安裝前由讀者設定及驗證
- 🔌 [架構圖產生與審批](WIRING.md#架構圖產生與審批) — 推薦工具：符合接線說明所列版本與收據格式的產圖及審批工具
- 🔌 [瀏覽器自動化](WIRING.md#瀏覽器自動化) — 推薦工具：能回傳頁面證據、支援回合清理並相容既有 hook 介面的瀏覽器 MCP；診斷另接開發者工具
- 🔌 [社群資料查證](WIRING.md#社群資料查證) — 推薦工具：自備能限制查詢範圍、核對報價和實扣的本機工具
- 🔌 [程式碼搜尋](WIRING.md#程式碼搜尋) — 推薦工具：支援自然語言搜尋、按位置找相似程式及查詢 Markdown 的本機索引
- 🔌 [終端後端](WIRING.md#終端後端) — 推薦工具：支援分窗、定址與回報工作區身分的終端工具
- 🔌 [自主改善的執行環境與派工](WIRING.md#自主改善的執行環境與派工) — 推薦工具：讀者自備可計量、隔離、查停及回收的執行環境與派工工具
- 🔌 [試用結案的專案紀錄](WIRING.md#試用結案的專案紀錄) — 推薦工具：讀者自備可查回紀錄、可檢查私人詞彙的本機決策帳本
- 🔌 [跨模型後端](WIRING.md#跨模型後端) — 推薦工具：讀者信任、能核對模型和用量的本機代理；第二意見另接相容的 CLI
- 🔌 [跨筆記矛盾檢查](WIRING.md#跨筆記矛盾檢查) — 推薦工具：自備明確限制資料範圍與用量、可拒絕傳送的本機 Python 接線
- 🔌 [非官方內容抓取](WIRING.md#非官方內容抓取) — 僅定義介面（interface only），實作請自行提供
- 🔌 [額度資料來源](WIRING.md#額度資料來源) — 僅定義介面（interface only），實作請自行提供

## 頂層目錄總覽

- [`.claude-plugin/`](.claude-plugin/) — 1 個檔案；內含 `marketplace.json`
- [`CHANGELOG.md`](CHANGELOG.md)
- [`LICENSE`](LICENSE)
- [`README.md`](README.md)
- [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)
- [`WIRING.md`](WIRING.md)
- [`library/`](library/) — 880 個檔案；內含 `CLAUDE.md`、`agents/`、`cc-session-index/`、`cc-skill-doctor/`、`commands/`、`compact-guard/`、`config/`、`examples/`…（共 23 項）
- [`plugins/`](plugins/) — 264 個檔案；內含 `agent-qa/`、`align-intent/`、`always-on-size-gate/`、`api-error-auto-continue/`、`auto-choice/`、`brainstorm/`、`code-search-root-gate/`、`debugging/`…（共 36 項）
