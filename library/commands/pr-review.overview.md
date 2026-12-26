# `/pr-review` — 多軸對抗式 PR 審查與雙閘門圖解

在隔離的 Git worktree 裡審查單一 PR、多個 PR 或已合併的變更範圍。這套流程需要自行接線，單搬 [`pr-review.md`](/library/commands/pr-review.md) 跑不起來。

**初審只派你明確選定的席位，Claude 也一樣。** 可以直接點名，或看過建議再選。無人值守且沒有保存的選擇時，不派初審席。

若曾保存選擇，先看[主檔第 2.98 步](/library/commands/pr-review.md#step-298-review-selection-matrix)。只沿用選單上仍有的組合，已退役的席位略過並在報告註明。舊設定不會自動改派其他模型。

初審選席不授權[第 4.2 步](/library/references/pr-review/cross-axis-verification.md)外送。符合複查條件時，先核准這批材料、接收方、模型及額度，並備妥隔離設定。未同意就保留初審發現，標明未複查。[首頁](/README.md)另列了 JSX／TSX 掃描工具與清理失敗時保留 worktree 的條件。

## 只想先看懂流程，該搬哪些檔案？

先在空目錄試讀，不必改自己的 Claude Code 設定。保留 [主檔](/library/commands/pr-review.md) 和下列 8 份說明的相對位置。主檔按情境載入，離線檢查則會讀齊 8 份，確認不同路線都能展開。

| 想看什麼 | 主檔會讀哪些說明 |
|---|---|
| 審一個一般 PR | [找出適用規格](/library/references/pr-review/formal-spec-gate.md)、[交叉複查](/library/references/pr-review/cross-axis-verification.md)、[整理報告](/library/references/pr-review/report-template.md) |
| 選了哪些初審席位 | [Claude](/library/references/pr-review/cc-dispatch.md) 與 [Codex](/library/references/pr-review/codex-dispatch.md)，按選擇讀取 |
| 一次審多個目標，或用 `--merged` 審已合併的範圍 | 另讀[準備目標](/library/references/pr-review/multi-target-prep.md)、[整組選席與確認](/library/references/pr-review/multi-target-finalize.md)、[彙整各目標的報告](/library/references/pr-review/multi-target-group-report.md) |

再放入[結構測試](/library/commands/tests/test_pr_review_modular_structure_contract.py)和[測試用載入程式](/library/commands/tests/_pr_review_contract_loader.py)。保留[根目錄授權](/LICENSE)、[來源聲明](/THIRD_PARTY_NOTICES.md)及主檔旁的兩份授權：[addyosmani](/library/commands/pr-review.md.LICENSE-addyosmani-agent-skills)、[mattpocock](/library/commands/pr-review.md.LICENSE-mattpocock-skills)。

在 `commands/` 和 `references/` 的上一層執行。下面兩個路徑只套用這次測試，避免讀到別份副本。

```bash
PR_REVIEW_COMMAND_PATH="$PWD/commands/pr-review.md" \
PR_REVIEW_REF_DIR="$PWD/references/pr-review" \
python3 -IB commands/tests/test_pr_review_modular_structure_contract.py -v
```

看到 `Ran 6 tests`，最後一行是 `OK`，才表示文件結構和順序符合這版測試。若出現 `Missing pr-review module`，依錯誤中的路徑補回同版說明。若找不到 `_pr_review_contract_loader`，確認載入程式和測試放在同一層。這一步不會讀取 PR 或派出 agent，通過也不代表完整審查已接通。

### 為什麼選席測試通過，整份測試卻失敗？

[派工契約測試](/library/commands/tests/test_pr_review_c4_dispatch_contract.py)同時檢查選席規則和規格審查角色。除了上面的試讀檔案，還要保留[角色定義](/library/agents/spec-compliance-reviewer.md)。從同一個根目錄執行：

```bash
python3 -IB commands/tests/test_pr_review_c4_dispatch_contract.py -v
```

這版應看到 `Ran 24 tests` 和 `OK`。若只看到 11 項選席測試通過，另有 `setUpClass` 報錯，先看缺的是不是 `agents/spec-compliance-reviewer.md`。這只驗文件，沒有建立派工許可。

[規格傳遞測試](/library/commands/tests/test_pr_review_spec_transport_contract.py)的 4 項檢查只驗規格內容如何交給審查者。要核對 Codex 執行入口及已退役席位不回到選單，另跑 `python3 -IB commands/tests/test_pr_review_channels_contract.py -v`。這些都是文字檢查，不會啟動模型。

### 為什麼測 PR 會說缺別的 skill？

主檔開頭列的[單次稽查測試](/library/commands/tests/test_skill_verify_one_shot_callers.py)是共用的。若只想確認 PR 的報告規則，保留主檔和這份測試的相對位置，從 repo 根目錄執行：

```bash
python3 -IB commands/tests/test_skill_verify_one_shot_callers.py DownstreamDifferencesSurvive.test_pr_review_keeps_advisory_skip_and_per_rule_consistency
```

看到 `Ran 1 test` 和 `OK`，只表示主檔寫明稽查結果互相矛盾時怎麼判讀，以及稽查出錯時標 `SKIPPED`、仍照常發布報告。測試本身不會派工或發布。

若要跑整份測試，請在同一版的完整副本執行。它還會讀 `CALLERS` 列出的其他入口、[skill 範本](/library/skills/skill-creator/SKILL.md)、[稽查角色](/library/agents/skill-verify-auditor.md)和[設定](/library/settings.json)，並檢查[單次稽查 hook](/library/hooks/skill-verify-once-gate.py) 是否存在。不必把這些設定裝進日常環境。單項通過不代表共用測試通過。

## 先離線試一次派工檢查

想看同一份派工許可能不能用兩次，不必連 GitHub、啟動 agent 或註冊 hook。準備能匯入 `jsonschema.Draft202012Validator` 的 Python 3，在支援 `fcntl` 的環境保留這 4 個檔案的相對位置：

- `hooks/`：[規格審查派工 hook](/library/hooks/pr-review-c4-dispatch-gate.py)、[派工測試](/library/hooks/pr-review-c4-dispatch-gate.test.py)
- `scripts/`：[派工許可程式](/library/scripts/pr-review-c4.py)、[測試用規格與派工資料](/library/scripts/test_pr_review_c4.py)

在這兩個目錄的上一層執行：

```bash
python3 hooks/pr-review-c4-dispatch-gate.test.py -v \
  C4DispatchGateTest.test_consumes_permit_exactly_once \
  C4DispatchGateTest.test_leaves_other_agents_unchanged
```

預期看到 `Ran 2 tests` 和 `OK`。第一個測例把同一份許可交給 hook 兩次，第一次放行、第二次拒絕。第二個測例改派一般程式審查 agent，hook 不介入。這支 hook 只核對規格審查席 `spec-compliance-reviewer`，其他席位的選擇要看 command 的第 2.98 步。

## 先確認共用審查檔

以 [TypeScript 審查 agent](/library/agents/typescript-reviewer.md) 為例。它先檢查有沒有預先載入[共用方法](/library/skills/review-method/SKILL.md)，再按[標準目錄](/library/review-standards/catalog.md)挑規則。只複製 agent 定義不夠。標準根目錄預設是 `~/.claude/`，也可以在派工 prompt 指定。目錄裡的相對位置從這個根目錄算，不是從 `review-standards/` 算。

**別漏了目錄以外的[失敗模式分類表](/library/references/failure-mode-taxonomy.md)。** 派工 prompt 有「由 /pr-review 派出」這一行時，內容審查席要套用[失敗模式基準](/library/review-standards/pr-review-baseline-failure-modes.md)，讀分類表開頭的七類，在「累犯決策紀錄」前停下。前六類列出檢查問題，第七類說明其餘主路徑錯誤，不另列問題。基準寫的是 `~/.claude/references/failure-mode-taxonomy.md`，另指定標準根目錄不會改寫這個位置。

[主檔第 6.5 步](/library/commands/pr-review.md#step-65-回流登記append-到探針表)也用這個位置。報告發布成功且有標記的發現時，主 session 會把 repo、PR 編號或目標識別、條件與症狀追加到「案例登記」。若已有自己的分類表，先備份，別用這份副本覆蓋。移除時也要保留自己的紀錄。

在這份 repo 的根目錄用 Bash 檢查目錄列出的檔案和分類表。這段只查副本，不讀取家目錄裡的紀錄，也不啟動 agent。缺檔時會列出路徑並回傳非零狀態：

```bash
(
  missing=0
  check_file() {
    if [ ! -f "$1" ]; then
      printf '缺檔：%s\n' "$1"
      missing=1
    fi
  }
  check_file references/failure-mode-taxonomy.md
  while IFS='|' read -r _ name condition location required _; do
    case "$location" in
      ' `'*'` ')
        path=${location#*\`}
        check_file "${path%\`*}"
        ;;
    esac
  done < review-standards/catalog.md || exit 1
  exit "$missing"
)
```

公開目錄的 `typescript-react-rules` 指向[六類 React 審查規則](/library/review-standards/typescript-react-rules.md)。例如，改動讓清單可以排序時，先看第二項，核對排序後的輸入是否仍跟著同一筆資料。這份標準按需閱讀，不必安裝成常駐規則。

另附的[React 與效能標準](/library/review-standards/typescript-react-and-performance.md)限 TypeScript 審查角色，不能代替通用規則。其中的全域匯入規範是例子，請以受審專案的明文要求和建置證據為準。若審查選中但讀不到，就把這一項記為「沒完成」。上面的指令只檢查檔案是否存在，空檔也可能通過，不代表方法已載入或審查已執行。移除前先查其他 agent 是否仍共用這些檔案。

## 要接到自己的 PR 時

- **取資料**：GitHub 用 `gh` 讀 PR、差異與分頁檔案清單。Bitbucket 要自備能讀 PR、固定版本差異與留言的介面。公開版沒附 `bitbucket-pr-review`；即使審的是 GitHub PR，[報告範本](/library/references/pr-review/report-template.md)的嚴重度分級也引用這份規則的第 6c、6d 節，只附摘要。
- **接入本機**：讀 repo 設定與產生報告的 Python 程式分別要能匯入 `yaml`、`markdown_it`。要啟用檢查時，只合併[規格審查派工](/library/install/hooks/pr-review-c4-dispatch-gate.py.md)和[報告寫入](/library/install/hooks/pr-review-report-write-gate.py.md)中需要的註冊，不要覆蓋整份設定。若要停用，先移除自己加的註冊，再移走沒有其他功能共用的檔案。

## 運作流程圖

![/pr-review 多軸對抗式審查與雙閘門流程](/commands/pr-review-flow.svg)

<details>
<summary>展開查看 Mermaid 結構原始碼（供 Agent／文字搜尋對照）</summary>

```mermaid
flowchart LR
  subgraph S1["Stage 1 · 前置隔離與標準挑選"]
    Prep["Step 1–2.06：目標解析與分頁抓檔"] --> Worktree["Step 2.5：建立隔離審查 Worktree"] --> SpecGate["Step 2.6+：前置掃描與挑選審查標準"]
  end
  subgraph S2["Stage 2 · 選席授權閘與平行審查"]
    Matrix["Step 2.98：初審選席"] --> SClaude["Claude 初審席（明選才派，規格席另驗許可）"]
    Matrix -.-> SExt["外部模型初審席（明選才派）"]
  end
  subgraph S3["Stage 3 · 交叉驗證與報告寫入閘"]
    Verify["Step 4：交叉驗證（含適用的 Codex 複查）・覆蓋率・行號核對"] --> Report["Step 5–7：報告投影寫入閘與清理"]
  end
  SpecGate --> Matrix
  SClaude --> Verify
  SExt -.-> Verify
```

</details>

## 同目錄與隨附元件對照

| 檔案 | 角色 |
|---|---|
| [`/commands/pr-review.md`](/library/commands/pr-review.md) | 審查步驟、報告格式、錯誤處理、後續追蹤與合併前對帳 |
| [`/review-standards/catalog.md`](/library/review-standards/catalog.md) | 審查標準目錄（必載底線、語言專屬規則、安全性與 AI 生成變更檢查） |
| [`/scripts/pr-review-targets.py`](/library/scripts/pr-review-targets.py) ／ [`/scripts/pr-review-profile.py`](/library/scripts/pr-review-profile.py) | 多目標輸入正規化、容量門檻計算與 repo 專屬規範讀取 |
| [`/scripts/pr-review-c4.py`](/library/scripts/pr-review-c4.py) ＋ [`/hooks/pr-review-c4-dispatch-gate.py`](/library/hooks/pr-review-c4-dispatch-gate.py) | 規格審查席的派工許可與檢查許可的 PreToolUse hook |
| [`/scripts/pr-review-report-projection.py`](/library/scripts/pr-review-report-projection.py) ＋ [`/hooks/pr-review-report-write-gate.py`](/library/hooks/pr-review-report-write-gate.py) | 腳本從證據副檔產生主報告；hook 限制 Write、Edit 直接寫入符合單一 PR 命名規則的報告 |
| [`/scripts/pr-review-codex-set.mjs`](/library/scripts/pr-review-codex-set.mjs) | 多目標 Codex 審查。模型通道需另接 |
