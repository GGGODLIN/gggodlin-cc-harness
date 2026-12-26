規則用量、摩擦與壞掉的路徑散在不同地方。`daily-local` 按日期挑出該看的項目，讓主 session 整理報告和待決事項。

**這一版暫勿整套啟用**。若已有能用的版本，請先保留原設定和程式。要試分派邏輯或控制列回顧，可以直接跑下方的離線測試，不用註冊 hook，也不用提供真實對話。

## 哪些檢查缺配套

**未接線頻道**：下列 8 個頻道預設關閉。當天到期且在選取範圍內，若讀者未啟用或缺配套，[排程表](/library/workflows/local-analysis.js)會把名稱列在 `unwired`，不派工、不列成功或失敗。`only_channels` 是篩選，不是啟用；`force_shell` 也不會啟用。

| 何時 | 名稱與用途 | 讀者提供的來源 |
| --- | --- | --- |
| 每日 | `memory-conflict` 筆記矛盾 | `memory-conflict-daily.sh` 及 `memory-conflict-check.js` 子 workflow |
| 每日 | `memory-ripple` 相關筆記受影響範圍 | `memory-ripple-daily.sh` 及 `memory-ripple-check.js` 子 workflow |
| 每日 | `memory-origin` 筆記來源 | `memory-origin-daily.sh` |
| 每日 | `memory-conflict-wide` 呈現跨批檢查報告 | `memory-conflict-wide-surface.sh`，不是單獨掃描器 |
| 每日 | `harness-ripple` 治理規則的連帶影響 | `harness-ripple-daily.sh` |
| 週二 | `habits` 習慣分析 | `habits-extract.py` |
| 週二 | `work-state-audit` 工作狀態檢查 | `work-state-audit-weekly.sh` |
| 週二 | `session-telemetry` session 用量與執行統計 | `session-telemetry-weekly.sh` |

1. 先確認資料範圍、接收模型及費用。依 `CHANNELS` 的 `src` 和各呼叫點自備相容程式。子 workflow 放在家目錄的 `.claude/workflows/`，必須與觸發 hook 同屬一份安裝；其餘放在 `~/code/social-info/scripts/local-analysis/`。四個 `shell` 頻道另須同目錄的[共用執行器](/library/social-info/scripts/local-analysis/run-shell-channel.sh)。
2. 執行 `bash ~/.claude/hooks/daily-local-analysis-trigger.sh --check-channels` 只列本機配套可讀的名稱，不會執行它們。只認非空、可讀且本身不是符號連結的一般檔案；這不驗證程式內容、服務是否可用或本次資料授權。
3. 只在安裝副本的 `ENABLED_LOCAL_CHANNELS` 列出自己願意啟用的名稱，例如 `['memory-ripple']`。移除名稱即停用。關鍵字入口提供當次檢查結果；手動入口依 command 把當次結果傳入 `available_local_channels`。不提供就不派。直接呼叫 workflow 時不要手填、沿用或從報告推算這份清單：workflow 採信入口回傳，並不自行讀檔。

另有入口已附、配套未附的情況：

- [對話回顧](/library/social-info/scripts/local-analysis/recap-daily.sh)在模型分析前就需要 `recap-user-batches.py`。缺檔會退出，不能拿舊報告補這一天。
- [規則回流檢查](/library/social-info/scripts/local-analysis/hash-reflow-daily.sh)需要讀者自己的 `hash-reflow-baseline.tsv`。缺預設基準且未另指定時，程式會報錯，並非沒有異動。
- [skill 說明檢查](/library/social-info/scripts/local-analysis/skill-desc-quality-daily.sh)要求先查 `skill-desc-quality-ignore.tsv`。這份例外表也不在公開版，不能假設你和原作者採用相同例外。

## 跨筆記矛盾檢查

當新舊筆記給出相反指示時，可單獨執行[跨批掃描器](/library/social-info/scripts/local-analysis/memory-conflict-wide.py)找出原文，再交給第二個模型複核。每日頻道用 `memory-conflict-wide-surface.sh` 讀取既有報告，這支腳本仍未附。不要直接啟用排程。

先在 repo 根目錄用 Python 3.10 以上跑[合成測試](/library/social-info/scripts/local-analysis/memory-conflict-wide.test.py)：

```bash
python3 -IB social-info/scripts/local-analysis/memory-conflict-wide.test.py -v
```

預期退出 0 且最後一行為 `OK`。測試使用臨時筆記、合成的 Git 新增紀錄和模型回件，不會載入你的接線。這不能證明你的模型可用、帳單正確或實際停發有效。

實際使用前，依[接線說明](/WIRING.md#跨筆記矛盾檢查)自備可信的 Python 接線與 Git。只選願意讓兩個模型處理的筆記。**每次掃描會交出清單內所有筆記的絕對路徑和全文**，不只是新增的筆記。調小 `--cap` 只減少焦點數，不縮小背景。工作目錄內有原文、路徑、模型回件及費用紀錄，留在本機私人位置，不要放進筆記目錄、公開 repo 或同步資料夾。

如果已驗證接線，將 `ADAPTER` 設為接線檔絕對路徑，`RUN` 設為本輪專用的新目錄，`CURSOR` 設為同一範圍的進度檔。每步核對結果再執行下一步，不能多人同時使用同一工作目錄。

```bash
scanner=social-info/scripts/local-analysis/memory-conflict-wide.py
python3 -IB "$scanner" select --adapter "$ADAPTER" --run-dir "$RUN" --cursor "$CURSOR"
python3 -IB "$scanner" scan --adapter "$ADAPTER" --run-dir "$RUN"
python3 -IB "$scanner" judge --adapter "$ADAPTER" --run-dir "$RUN"
python3 -IB "$scanner" report --adapter "$ADAPTER" --run-dir "$RUN" --out "$RUN/report.md"
python3 -IB "$scanner" commit-cursor --adapter "$ADAPTER" --run-dir "$RUN" --cursor "$CURSOR"
```

`select` 只取 Git 新增且仍在清單的筆記作焦點。`scan` 可能重試，已成功的焦點會略過。`judge` 在引文核對和去重後複核，重跑會重新送出候選並預留費用。若中斷，先核對已送出的請求與餘額。改變資料範圍、規則、模型、接線或費用設定時改用新目錄，範圍不同也要換進度檔。程式核對接線檔路徑，無法辨識同一路徑的內容變更。

**執行最後一步前，先查報告的略過、失敗、未問和複核錯誤。** 只要掃描走完且目錄內已有 `report.md`，即使有失敗也可能推進進度。若要補查，先保留原進度。最後一步只更新本機進度，不會建立 Git commit。

停止使用時不再執行這五步即可，無需解除註冊。若曾複製程式與測試，可移除這兩份副本。要復原就從同一版本取回兩檔，配回相同範圍的接線與進度。私人快照、報告和進度檔由你另行保管或清除。

## skill 說明檢查會讀哪些檔案？

[清單讀取程式](/library/scripts/skill-inventory-paths.sh)依[維護清單](/library/skills/INVENTORY.md)的 `Audit` 欄挑出 `yes` 和 `yes (patched)`，跳過標成 `(command)` 的列。從 repo 根目錄指定隨附的清單，就能單獨看它挑了哪些路徑：

```bash
bash scripts/skill-inventory-paths.sh --counts skills/INVENTORY.md
bash scripts/skill-inventory-paths.sh --paths skills/INVENTORY.md
```

這兩行只讀清單，不跑分析。列出的是預計安裝位置，不會檢查檔案是否存在。省略最後的檔名會改讀你自己的 `~/.claude/skills/INVENTORY.md`。啟用前請用自己的清單比對實際安裝位置，別把 `total` 當成已檢查的數量。

如果另跑[批次檢查](/library/scripts/skill-batch-audit.py)，`--inventory` 只換清單，全域 skill 仍從 `$HOME/.claude/skills/` 讀取，不會改查目前的 repo。請分開看兩種錯誤：

- `SKILL.md not found`：清單列了這個 skill，但指定位置沒有主檔。隨附清單也列了本版未附的 skill。
- `Unexpected key(s)`：檔案在，但[隨附檢查器](/library/skills/skill-creator/scripts/quick_validate.py)不接受某個欄位，例如 [review-method](/library/skills/review-method/SKILL.md) 的 `user-invocable`。這是檢查器的限制，不能據此判斷 Claude Code 是否支援該欄位。

## 入口與資料位置

[`/daily-local`](/library/commands/daily-local.md) 和[關鍵字觸發 hook](/library/install/hooks/daily-local-analysis-trigger.sh.md) 都要求分開啟動對話回顧與其他分析。模型可能讀取本機對話與筆記，請先核對讀取範圍與資料去向。

**`shell` 不代表離線。** [排程程式](/library/workflows/local-analysis.js)的 `runDueChannel` 一般會請 agent 執行腳本，成功後讀取報告。即使只回傳狀態，模型也可能已收到報告。依 `channelAgentOptions` 查 `agentType` 的角色設定；未指定角色就查 `model`，再看 `shell` 預設群組。無法確認實際接收服務就別啟用。

[分析程式](/library/social-info/scripts/local-analysis/)預設在 `~/code/social-info/scripts/local-analysis/`，報告在該 repo 的 `reports/local-analysis/`。搬移時核對 workflow 的 `SI` 和腳本路徑。

**待寫報告目錄**：只適用於 `pending_reports`。先備妥可信任、可寫入的目錄。預設不必傳參數；[報告寫回程式](/library/scripts/daily-local-pending-write.py)會把 `~/code/social-info/reports/local-analysis` 的 `~` 展開為本機家目錄，不再寫進工作目錄下名叫 `~` 的資料夾。舊報告不會搬移。

- 自選位置時，在 workflow 的 `args` 加入 `"pending_report_dir":"/data/local reports"`，並為寫回命令加上 `--out-dir "/data/local reports"`。把範例換成自己事前選定的同一絕對目錄。兩端會去掉結尾斜線，目錄中間不能含空段、`.` 或 `..`。該位置也會傳給需要報告路徑的子 workflow。不要照抄回傳資料來決定寫入位置。兩端都移除自訂參數就回復預設；其他頻道、帳本及進度檔仍走原路。
- 先用 `--dry-run` 核對完整結果檔；這不會寫檔或確認可寫性。目錄、日期或本輪頻道不符，或報告檔本身是符號連結，都不寫入該筆。正式寫入會取代同名檔，讀回內容相同才回報 `written: true`。請一併檢查收據上的位置。
- [重複錯誤](/library/social-info/scripts/local-analysis/recurring-errors-extract.py)和[工具可靠性](/library/social-info/scripts/local-analysis/tool-reliability-extract.py)都需要同目錄的 [session_jsonl.py](/library/social-info/scripts/local-analysis/session_jsonl.py)。請先用 `command -v python3` 確認週報會用哪支程式，再用 `python3 --version` 看版本。Python 3.9.6 缺 `sys.flags.safe_path`；3.14.8 只以合成資料驗過兩支解析程式。看到「版本不合」或「未接線」時，先備妥相依，再執行該步驟；這次不能當作沒有錯誤。
- 兩者預設掃 `~/.claude/projects`，也會讀取 `.jsonl` 符號連結指向的目錄外檔案。只換 `CLAUDE_CONFIG_DIR` 無法隔離。試跑請用獨立 `HOME` 和無連結的合成資料，別讓測試繼承工具可靠性的輸入、輸出設定 `TOOL_RELIABILITY_PROJECTS_DIR` 和 `TOOL_RELIABILITY_DATA_FILE`。

## 規則回流檢查會讀哪些檔案？

用 `HASH_REFLOW_REPOS` 指定檢查目錄，例如 `demo=/path/to/repo`，多筆用分號隔開。留空時只檢查 `~/.claude` 和 `~/code/social-info`，不帶作者的監看專案。用 `HASH_REFLOW_BASELINE` 指定基準檔。

帳本管理保留觀察期總表、明細、封存索引及通用專案規則，不附作者的專案名冊和部落格專用設定。可用[虛構觀察期帳本](/library/examples/trials/active.md)練習，正式使用時改用自己的資料。

若 Git 列檔失敗，腳本改走訪目錄，可能讀到未追蹤檔案。新命中或命中數上升時，agent 可能從報告讀到相對路徑和每檔前 3 個命中行，每行最多 120 個字元。

換設定後請確認有重跑。報告和完成標記都非空時，[執行腳本](/library/social-info/scripts/local-analysis/run-shell-channel.sh)預設沿用舊報告。紀錄中 `scanned` 為 `None` 的目錄未受檢，即使報告寫 `__SILENT__`。

## 每日工具更新會連網

[工具更新腳本](/library/social-info/scripts/local-analysis/cc-tool-updates-daily.sh)會盤點本機工具，並依[追蹤清單](/library/social-info/scripts/local-analysis/cc-tool-manifest.json)查詢上游。清單不是安裝指示。先核對工具名稱、來源和路徑，再用 `CCTOOL_MANIFEST` 指向自己的清單。例如 `github-release` 會在本機執行清單所列命令的 `--version`；`uv-tool` 找到已安裝版本後，會用套件名向 PyPI 查版本。[忽略清單](/library/social-info/scripts/local-analysis/cc-tool-ignore.txt)只過濾新發現，不能阻止追蹤清單裡的查詢。`--json` 只改輸出方式，不是離線模式。

**先看「未檢查」或 JSON 的 `errors`。** 請先備妥追蹤清單、忽略清單及[共用升級注意事項](/library/install/hooks/tool-upgrade-guard.py.md)。日報讀不到清單，或清單不符合日報所需格式時，會標出問題，不會把它當成空清單。已追蹤的工具查不到新版號時，請依錯誤項目核對本機與上游版本。沒有其他待列項時，只有暫緩項仍會輸出 `__SILENT__`，請另看 JSON 的 `held`。靜默不保證本機工具都被找到。

### 追蹤自己維護的本機 repo

請用自己的追蹤清單，不必建立跟作者一樣的目錄。若要保留隨附的其他追蹤項目，先複製清單，再把下列虛構範例改成你的資料，加進副本的 JSON 陣列。不要直接修改隨附清單，測試會檢查預設清單未帶個人 repo。

```json
{"name":"reader-project","manager":"git-fork","path":"~/src/reader-project","source":"example/reader-project"}
```

`name` 是本機辨識名稱，`path` 指向含 `.git` 的目錄，`source` 填要追蹤的 GitHub 上游 `擁有者/repo`。用 `CCTOOL_MANIFEST` 指定副本的絕對路徑。這項檢查讀本機 Git 歷史，透過 `gh` 向 GitHub 查上游版本和發行說明。路徑不存在時，`--json` 的 `errors` 會列出 `not a git repo`。要停止追蹤就從副本移除該列；取消環境變數會改回隨附清單。

## 單獨試跑每週 skill 健檢

把[週報腳本](/library/cc-skill-doctor/scripts/skill-doctor-weekly.sh)和[檢查程式](/library/cc-skill-doctor/scripts/skill-doctor.ts)放在同一目錄。需要 Bash 和支援 `--experimental-strip-types` 的 Node.js。以下用 Node.js 24.22.1 在公開 repo 根目錄試跑。範例只讀臨時設定和合成 skill，不註冊排程。

```bash
(
  set -eu
  demo=$(mktemp -d "${TMPDIR:-$HOME}/skill-doctor.XXXXXXXX")
  mkdir -p "$demo/.claude/skills/sample"
  printf '%s\n' '---' 'name: sample' 'description: An offline example for checking a missing guide.' '---' '[guide](references/demo.md)' > "$demo/.claude/skills/sample/SKILL.md"
  env -i PATH="$PATH" HOME="$demo" CLAUDE_CONFIG_DIR="$demo/.claude" \
    SKILL_DOCTOR_REPO_DIR="$demo/output" LOCAL_ANALYSIS_DATE=2026-12-15 \
    bash cc-skill-doctor/scripts/skill-doctor-weekly.sh
  grep -F "dead link 'references/demo.md' not found" "$demo/output/reports/local-analysis/2026-12-15-skill-doctor.md"
  printf '試跑目錄：%s\n' "$demo"
)
```

看到 `dead link` 才表示檢查找到了刻意漏掉的檔案。診斷紀錄在試跑目錄的 `output/logs/`。看完只需移除這次印出的試跑目錄。換成自己的環境後，程式會讀取本機設定、skill、command、plugin 和 session 用量紀錄。請先確認允許讀取，再把 `SKILL_DOCTOR_REPO_DIR` 設成絕對路徑。若另設 `SKILL_DOCTOR_OUT_DIR` 或 `SKILL_DOCTOR_LOG_DIR`，兩者會分別取代報告與紀錄目錄。同一天重跑會替換該日報告。不要依賴腳本的預設 `~`：在 macOS Bash 3.2 下，腳本切到 `/` 後仍把它當字面路徑。

報告第 6 節只比對設計類 skill 的設定與啟用狀態。即使顯示 `correctly routed via design-router`，也不代表已安裝或測過 `design-router`。公開版未附這個入口；如果你沒有其他入口，別照提示把設計 skill 改成 `name-only`。

## 每週二回顧提醒品質（需自備接線）

`control-bar-review` 核對台北時間週二零時以前七天的提醒、合作觀察和結案查漏。先用[合成案例](/library/scripts/daily-local-control-bar.test.py)看資料格式。從公開 repo 根目錄可執行 `python3 -IB scripts/daily-local-control-bar.test.py`，不需要接入真實對話。

若要啟用，先準備 Python 3、[本機對話索引 ccsi](/library/install/cc-session-index/ccsi.md) 和自己的事件、回饋及規則。把[週報程式](/library/scripts/daily-local-control-bar.py)放到 workflow 指向的 `~/.claude/scripts/`，依 [WIRING.md 的控制列每週回顧](/WIRING.md#控制列每週回顧) 補上自己的規則位置。未接上時，無法從空結果判斷是否有誤報；索引查詢失敗、資料缺漏或輪替要在報告標出，勿沿用舊週報。

程式只列本機索引位置、回覆行號、爭議標記、投票和警告，不產生判決。週二的分析交給 `routed-judge` 回查原文、回饋、上週報告及生效規則，依你設定的模型通道消耗用量。啟用前須先確認該通道可讀這些資料。報告只留去識別摘要；已修且未復發或已否決的提案不要重提，改規則前仍須本人確認。不附控制列本體或個人資料。

## 先接上自己的模型，再啟用腳本頻道

公開版保留派工方式，不附原作者的模型群組。`reader-shell` 只是範例名稱，不會建立通道，也不會阻止誤送。只跑下方離線測試不必接模型。

如果要沿用既有接線，請先備份本機副本，把[排程程式](/library/workflows/local-analysis.js)與[路由測試](/library/workflows/tests/local-analysis-routing.test.mjs)中的 `reader-shell` 一起換成你已確認的模型名稱。也可以在自己的通道設定同名對應。只有未另指定角色或模型的 `shell` 頻道會用這項預設。

啟用前，請確認實際接收報告的服務、模型、資料權限和費用。沒有對應時，請求可能失敗或送往非預期的服務。下方測試只核對派工選擇，不驗證服務端；不確定就不要啟用。若要撤回，還原備份和原有接線。其他頻道的缺件仍須分別處理。

**腳本資料授權**：啟動分析、點名頻道、備齊配套和強制重跑都不是授權。公開版的 `SHELL_APPROVALS` 預設為空，未授權時不派任何 `kind: 'shell'` 頻道。這項檢查不涵蓋其他類型的頻道、另外啟動的對話回顧，或自行執行腳本。

1. 先核對腳本實際讀取的資料、報告、接收服務與模型，含腳本內部轉送。只在自己的安裝副本把同意的項目寫入 `SHELL_APPROVALS`，每個頻道一筆。`src` 用排程表展開後的來源路徑，`model` 是派工名稱，`recipient` 指實際接收服務與具體模型，`scope` 要能區分資料來源、範圍及報告用途。不要放正文或憑證。
2. 手動或關鍵字啟動時，由 main 從讀者目前的設定獨立確認這次的條件，將 `shell_context` 加入 workflow 的 `args`。不能以核准表、提問、過去的回件或模型別名猜測現況。無法確認就不傳該項。下例只示範格式，假設規則回流已限定在測試 repo，且只使用合成報告。這些文字不會替你設定資料來源或模型。

```js
const SHELL_APPROVALS = [
  { key: 'hash-reflow', src: '~/code/social-info/scripts/local-analysis/hash-reflow-daily.sh', model: 'reader-shell', scope: 'demo 的合成程式與測試報告', recipient: '測試服務/模型甲' },
]
```

```json
{"shell_context":[{"key":"hash-reflow","scope":"demo 的合成程式與測試報告","recipient":"測試服務/模型甲"}]}
```

3. 授權和當次條件都唯一且相符才派工。換日不必重問。缺配套的選配頻道先列「未接線」；已接線但缺授權、資料或模型改變時列 `unapproved_shell`（未授權），不算成功或失敗，也不拿舊報告補。撤回時刪掉授權那一筆。資料、腳本用途、接線或模型變更要重新確認；不要只把授權表中的舊名稱批次換掉。若同日舊報告不在新範圍內，別沿用它，先隔離舊報告再啟動。

workflow 只比對給定條件，不能查證服務背後的實際模型、同名腳本的內容或資料來源是否暗中改變，也不能限制腳本自行讀檔或連網。不確定就保持停用。

## 模型分析也要先授權

**模型頻道與獨立回顧授權**：其餘 17 個模型頻道也預設不執行，包括到期判斷和子 workflow。腳本授權不跨用。只有讀者事前確認資料與各接收模型後才可加入授權；同條件跨日可沿用。移除該筆即可撤回。

**由 workflow 派工**：在自己的安裝副本填 `MODEL_APPROVALS`，欄位同上。本輪從目前設定獨立核對，傳入 `model_context`，每項只有 `key`、`scope`、`recipient`。未接線先列 `unwired`，未授權另列 `unapproved_models`。直接呼叫也一樣。以下只示範已確認使用合成資料的環境，不會替你隔離家目錄或更改模型。

```js
const MODEL_APPROVALS = [
  { key: 'memory', src: '~/.claude/commands/memory-audit.md', model: 'sonnet', scope: '隔離的合成筆記與檢查報告', recipient: '測試服務/模型甲' },
]
```

```json
{"model_context":[{"key":"memory","scope":"隔離的合成筆記與檢查報告","recipient":"測試服務/模型甲"}]}
```

`model` 是 `modelRoute` 判定的派工名稱。一般頻道用 `channelAgentOptions` 的模型；控制列回顧是 `agent:routed-judge`，記憶子流程為 `workflow:memory-conflict-check` 或 `workflow:memory-ripple-check`。習慣分析用 `sonnet+opus`，查證用 `opus+sonnet`，證據檢查用 `sonnet+agent:evidence-level-auditor`。`recipient` 要能識別**整條路**實際使用的服務和模型，包含預檢、重試、複查及子流程。無法核實就省略該項。若換接收方、資料範圍或腳本用途，須重新確認。流程不能驗證別名背後的服務或阻止自行改程式的人。

**獨立回顧**：兩個一般入口仍以 `external_recap: true` 略過內建回顧。外部宣告不代表已授權或成功。未授權不啟動外部腳本，也不改走內建回顧。單獨執行[回顧腳本](/library/social-info/scripts/local-analysis/recap-daily.sh)也會在整理訊息之前核對。它仍需要讀者自備的整理程式。

- 只在安裝副本的 `approved_recap` 清單登記同意的條件。每筆包含 `scope`（含對話、repo、設定、筆記及報告的範圍）、`recipient`（實際服務與主備模型）、`projects`（實際對話根目錄）、`route`、`primary` 和 `fallback`。例如只有合成資料的獨立環境：

```python
approved_recap = [dict(scope='四種合成來源', recipient='測試服務/模型乙', projects='/data/demo/projects', route='native', primary='opus', fallback='')]
```

- 當次需獨立確認 `RECAP_DATA_SCOPE`、`RECAP_RECIPIENT`，對話位置依 `RECAP_PROJECTS_ROOT` 或預設家目錄下的 `.claude/projects`。只傳非敏感識別文字，不從授權表回填。**單改對話位置不會隔離其他資料來源**。原生路線是 `native`；轉送是 `relay`，填選模後的主模型及可能接手的備援名稱（含原有檔位與視窗標示），無備援則填空字串。主備未一併核准就不預收。條件缺漏、重複或不符時回報 `recap: 未授權`、退出 77；此時不讀舊檔、不記成功或失敗、不入帳。已授權仍須按原規則驗證結果與證據。

## 驗證公開排程

從 repo 根目錄執行 `node workflows/tests/local-analysis-routing.test.mjs`。先看「公開版路由」：在未自行編輯的副本驗預設、缺件、只接一個頻道、兩類授權與條件不符。原路由案例在記憶體模擬八項已啟用且有配套，派工使用合成授權，保留原本的行為與失敗檢查；即使指名未註冊的稽核頻道也不應啟動。再看「週六模擬」：測試在記憶體加入合成頻道，核對星期、失敗順序和錯誤摘要。兩組都使用模擬的 agent 和子 workflow；任一組失敗都會以非零狀態結束。這不會安裝稽核、讀取個人對話或改寫排程。

## 舊版流程示意

下圖與文字圖保留早期流程。隨附的 hook 看提問關鍵字，不看 session 啟動時間。每週發布候選也已從本機分析分開。請以[目前的排程表](/library/workflows/local-analysis.js)核對頻道，圖中的項目不代表已隨附。

![早期 local-analysis 本機治理分析流程示意](/workflows/local-analysis-flow.svg)

<details>
<summary>展開查看 Mermaid 結構原始碼（供 Agent／文字搜尋對照）</summary>

```mermaid
flowchart LR
  subgraph S1["Stage 1 · 觸發與 Shell 頻道掃描"]
    Trigger["Session 啟動或手動 /daily-local"] --> Phase1["Phase 1：依頻率篩選當日到期頻道"] --> ShellCh["平行執行確定性 Shell 掃描頻道"]
  end
  subgraph S2["Stage 2 · LLM 頻道與證據審計"]
    Gate1["GATE 1：Phase 2 宣稱證據層級抽樣審計"] --> LlmCh["執行高判斷力 LLM 分析頻道"]
    Gate1 -.-> Weekly["每週發布候選與上游漂移巡檢"]
  end
  subgraph S3["Stage 3 · 帳本對帳與 Digest"]
    Reconcile["ledger-reconcile.py 待辦帳本對帳升級"] --> Digest["GATE 2：主 Session 落檔與 Top 拍板摘要"]
  end
  ShellCh --> Gate1
  LlmCh --> Reconcile
  Weekly -.-> Reconcile
```

</details>

## 核心隨附檔案

| 檔案 | 角色 |
|---|---|
| [`/workflows/local-analysis.js`](/library/workflows/local-analysis.js) | 各頻道排程條件、模型路由與兩階段（`Scan` → `EvidenceBatchAudit`）編排腳本，以 `CHANNELS` 為準 |
| [`/scripts/daily-local-control-bar.py`](/library/scripts/daily-local-control-bar.py) | 每週回顧的核對方法與本機資料索引；需自備控制列事件與回饋 |
| [`/commands/daily-local.md`](/library/commands/daily-local.md) ／ [`/hooks/daily-local-analysis-trigger.sh`](/library/hooks/daily-local-analysis-trigger.sh) | 手動與自動觸發入口、落檔後的帳本對帳與 Digest 合成規則 |
| [`/social-info/scripts/local-analysis/`](/library/social-info/scripts/local-analysis/) | 各頻道實作腳本（含 `recap-daily.sh`、`distill-weekly.sh`、`rules-size-weekly.sh`、`ledger-reconcile.py` 等） |
| [`/cc-skill-doctor/scripts/skill-doctor-weekly.sh`](/library/cc-skill-doctor/scripts/skill-doctor-weekly.sh) | 每週掃描 skill 健檢與觸發健康度的子頻道腳本 |
