# `/trial-review` — 觀察期到期檢討與摩擦消費圖解

試用到期，或同一份紀錄累積了幾次卡關，該保留、修改還是撤掉？可以先用虛構工具試提醒。**整套檢討流程尚未接好**，不要把收到提醒當成結案。下圖是 [command 的流程](/library/folder-level/.claude/commands/trial-review.md)，不是本版已通過的步驟。

先照[提醒安裝頁](/library/install/folder-level/.claude/hooks/trial-review.sh.md)離線試一次。`TRIAL_REVIEW_QUERY_ONLY=1` 只查詢，不用註冊。應看到 `demo-linter` 到期。缺 `jq` 時單跑 hook 可能退出 0 卻沒有訊息；如果看到 `detail-missing`，請檢查範例明細。

## 接到自己的環境前

- [註冊範例](/library/folder-level/.claude/settings.json)用 `UserPromptSubmit`，不是開啟 session 就檢查。只在家目錄下的 `Desktop/projects` 收到該 session 第一個符合條件的輸入時檢查，不含子目錄。只改註冊路徑不會改變 hook 內的工作目錄和帳本位置。這個範例不需要複製設定檔。
- 一般提醒另讀本機摩擦紀錄並記住已通知項目。預設同檔有 3 筆未通知的個人待辦才報；唯讀查詢則數仍待處理的項目，不消耗提醒。只有查詢會另外檢查段落結構；需有同目錄的 `friction-review-state.py`。少了它，仍可能正常顯示試用到期。
- [寫回工具](/library/folder-level/.claude/hooks/trial-writeback.py)操作同一專案的 `trials/active.md`，不是唯讀提醒。需要 Python 3、`fcntl` 和認領時的 `CLAUDE_CODE_SESSION_ID`。從含 `hooks/` 和 `trials/` 的目錄執行指令。認領後、研究前先用 `snapshot` 保存本項原文。讀者明確確認後，修改明細前先用 `validate` 核對原快照、認領者和期限。不符就停，不另取快照覆蓋。延期先保存舊紀錄，再用 `extend` 更新日期與原因並釋放時間鎖。
- 結案先確認 `archived.md` 已保存本項，再用 `close` 和原快照移除總表中的該項。工具不會代查讀者同意、封存或索引。索引缺行才用 [ledger-index.py](/library/scripts/ledger-lifecycle/ledger-index.py) 追加。核對索引後，只有差異為零才能搬移資源。若結案明細列出 GitHub repo 且不是一次性對照沙盒，索引對帳後還必須在自己的本機工具登記保留、抽取或否決。下方的虛構帳本測試不會驗證這條接線。

🔌 接線點：試用結案的專案紀錄 — 見 WIRING.md

請先按[介面說明](/WIRING.md#試用結案的專案紀錄)設定隱私檢查，用虛構專案試寫並查回處置和封存位置，再確認不合規的理由會被拒絕且紀錄不變。未接好時，保留已完成的封存和索引，標明專案紀錄未完成，不重做封存。

## 用虛構帳本測試

從公開 repo 根目錄執行。只試[寫回測試](/library/folder-level/.claude/hooks/trial-writeback.test.sh)時，執行 `bash folder-level/.claude/hooks/trial-writeback.test.sh`，應看到 `TRIAL_WRITEBACK_FIXTURES_PASS`。測試自建暫存帳本，不要換成自己的資料。

要連[檢討流程測試](/library/folder-level/.claude/hooks/trial-review-friction-consumption.test.sh)一起跑，另需 `jq`。以下把圖解和指令放在一起，從這份 repo 讀共用規則，讓測試讀暫存副本的 `trials/active.md`。不必註冊 hook。

```bash
(
  set -eu
  trial=$(mktemp -d "${TMPDIR:-$HOME}/trial-check.XXXXXXXX")
  printf '測試目錄：%s\n' "$trial"
  cp -R folder-level/.claude/commands folder-level/.claude/hooks examples/trials "$trial/"
  CLAUDE_EXT_ROOT="$PWD" bash "$trial/hooks/trial-review-friction-consumption.test.sh"
)
```

要看到最後的 `TOTAL`、`FAIL=0` 和 `SKIP-EXT=0`，跳過項目仍未驗證。這不代表實際對話或跨工具結案已通過。測試後可移除印出的暫存目錄。[資源歸檔測試](/library/folder-level/.claude/hooks/trial-archive-resources.test.py)另從原 repo 位置讀 `examples/trials`，只搬 `.claude` 會找不到。

## 運作流程圖

![/trial-review 觀察期到期檢討與摩擦消費流程](/folder-level/.claude/commands/trial-review-flow.svg)

<details>
<summary>展開查看 Mermaid 結構原始碼（供 Agent／文字搜尋對照）</summary>

```mermaid
flowchart LR
  subgraph S1["Stage 1 · 到期候選與摩擦盤點"]
    Step0["Step 0：掃描到期 Trial、達門檻摩擦與結構 lint"] --> Step1A["Step 1A：收集工具／Hook 真實行為證據"] --> Step1B["Step 1B：摩擦帳本分群、實物查證與按需歷史比對"]
  end
  subgraph S2["Stage 2 · 推薦門檻與拍板決定"]
    Gate1["GATE 1：修法實物與人類訊號推薦門檻"] --> Decide["呈現 3–4 句短背景與拍板選單"]
    Gate1 -.-> FoldIn["拍板折入規則／Skill／Hook（選用）"]
  end
  subgraph S3["Stage 3 · 歸檔與獨立審計"]
    Archive["Step 2：鎖驗證批次寫入、歸檔與索引同步"] --> Verify["GATE 2：Self-Verify 獨立審計守門閘"]
  end
  Step1B --> Gate1
  Decide --> Archive
  FoldIn -.-> Archive
```

</details>

## 同目錄與隨附元件對照

| 檔案 | 角色 |
|---|---|
| [`/folder-level/.claude/commands/trial-review.md`](/library/folder-level/.claude/commands/trial-review.md) | Step 0–4 完整檢討、摩擦分群消費、歸檔與 Self-Verify 規範 |
| [`/folder-level/.claude/hooks/trial-review.sh`](/library/folder-level/.claude/hooks/trial-review.sh) | 檢查到期試用與待審摩擦。只有唯讀查詢另做結構檢查 |
| [`/folder-level/.claude/hooks/trial-archive-resources.py`](/library/folder-level/.claude/hooks/trial-archive-resources.py) | 搬移試用資源目錄，按需更新其中 `restore.sh` 的路徑；不會更新帳本或索引 |
| [`/folder-level/.claude/hooks/friction-review-state.py`](/library/folder-level/.claude/hooks/friction-review-state.py) | 摩擦檔 24 小時時間鎖、原文快照比對、待折／休眠批次狀態轉換、90 天退場與結構 `lint／bootstrap` 輔助程式 |
| [`/friction/PROTOCOL.md`](/library/friction/PROTOCOL.md) ／ [`/examples/trials/active.md`](/library/examples/trials/active.md) | 摩擦紀錄格式協議與觀察期帳本範例 |
