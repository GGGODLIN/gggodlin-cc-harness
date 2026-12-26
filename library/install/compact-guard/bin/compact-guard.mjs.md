context 壓縮後，原生摘要常漏掉關鍵的原話與決定；compact-guard 在壓縮前存一份可稽核的 checkpoint，壓縮後把篩選過的原始對話證據注回來。

**這一版暫勿安裝或升級。** 保留舊目錄，別複製 hook 註冊。下方檢查只驗離線案例，不代表 Claude Code 或 Codex 已信任並派送 hook。

公開版每次保存都用新編號，對話文字相同也不會沿用編號。只對 session ID 取雜湊作檔名和紀錄代號。補回前仍檢查檔案權限、身分和格式，但如果有人只改了摘錄文字，公開版不能靠內容指紋發現。

- 新版還原檔在 `~/.compact-guard/checkpoints-v2/<vendor>/`，紀錄在 `~/.compact-guard/audit-v2.jsonl`。指定 `COMPACT_GUARD_HOME` 時也使用這兩個新名稱。舊資料留在原處，不匯入、不覆寫。退回時換回原工具和原註冊，舊版不接續新版資料。
- 新舊版仍共用同一資料根下的 `disabled` 旗標。Claude 如取得可用的還原資料，可能再讀逐字稿補操作線索，並依 agent 指定的本機檔案補回最多 3,000 字。`COMPACT_GUARD_ANCHOR_DISABLE=1` 只停用固定標準和壓縮頻率提醒。手動回查會輸出本場對話引文，請勿外傳。

**若已執行安裝器**，請分別查 `~/.claude/settings.json` 和 `~/.codex/hooks.json`。例如沿用舊公開設定時，Claude 會報 `MANAGED_ID_COLLISION`，Codex 卻可能已寫入三條註冊。`partial` 表示部分失敗。`--uninstall` 不會還原舊路徑。若有安裝前備份，請對照 `~/.compact-guard/backups/`，只復原本次變動，保留其他修改。

### 升級前先找舊註冊

在 repo 根目錄用 Python 3 執行[唯讀檢查](/library/scripts/check-upgrade.py)。每份設定都要指定平台和檔案。若只查一端，就只保留該端的 `--compact-guard 平台 檔案`。工具不找其他設定、不執行命令、不寫檔，也不判斷 hook 是否已啟用。

```sh
python3 -IB scripts/check-upgrade.py --compact-guard claude "$HOME/.claude/settings.json" --compact-guard codex "$HOME/.codex/hooks.json"
```

`1:SessionStart[1].hooks[0]` 指第一份輸入的第二組第一條。先備份兩端。`conflicts` 只列舊公開版 Claude 的三種完整註冊；若將來決定移開舊項，逐一複核，只移開相符群組，從後往前處理。保留共用程式和其他設定。

- `unknown` 是其餘項目，不能當作可刪除。`shared` 標出其中提到舊程式路徑的位置；`reviewIds` 標出有壓縮保護識別碼的位置。兩者可能重疊。安裝器產生的絕對路徑也有識別碼，不等於舊版衝突。
- 任一檔無法核對時先保留原狀。查不到衝突不代表可以安裝。要復原時先停用新版，分別對照兩端備份，只撤掉本次新增的註冊，在原位補回舊項，保留其間其他改動。

### 逐端演練：只用隔離的測試目錄

安裝器會先寫 Claude，再寫 Codex，沒有單端開關。不要在日常目錄直接執行，也別照抄根目錄 `settings.json` 的舊註冊。先用上面的唯讀檢查核對兩份測試設定，備份到各自目錄之外。由你決定是否手動移開已確認的舊群組。若有共用路徑、識別碼或來源不明的同類項目尚未釐清，先停在這裡。

1. 從 repo 根目錄用空白家目錄產生兩份範例。最後一行是範例目錄。只有 `status` 為 `installed` 且兩端各為 `updated` 才接下一步。失敗時保留兩份現場，不要重跑覆蓋。

```sh
(
  set -eu
  demo=$(mktemp -d "${TMPDIR:-/tmp}/compact-guard.XXXXXXXX")
  HOME="$demo" node compact-guard/bin/install.mjs --install
  printf '%s\n' "$demo"
)
```

2. **Claude Code**：核對範例的 `.claude/settings.json`。在另一份隔離的 Claude 測試設定中，逐項合併 `hooks` 下的三組命令，不覆蓋整份設定。**Codex**：等 Claude 驗完後，再用範例的 `.codex/hooks.json` 對隔離的 Codex 測試設定做同樣核對。兩邊都要確認 Node 和程式的絕對路徑可信、指向該版，並確認 `--vendor` 分別為 `claude` 和 `codex`。兩端的識別碼不能互抄。每次只改正在驗的那一端，保留其他命令和順序。
3. 每端分別核對 `PreCompact`、`PostCompact` 的 matcher 為 `manual|auto`，`SessionStart` 為 `compact`，各只有一條自己的命令。按[信任與事件說明](/library/compact-guard/README.md)核對客戶端，Codex CLI 與桌面版各自在 `/hooks` 核對信任。只用虛構對話。確認客戶端確實壓縮後，在新版紀錄核對同一平台、介面、session 代號和保存編號的保存與補回；同次只應成功補回一次。Codex 要等下一回合。若只有設定、只手動送過事件或只驗了一端，就列出哪一端尚未驗證。
4. 停用前先記下 `disabled` 是否已存在。在隔離資料根放入 `disabled`，確認兩端不再保存或補回。復原時保持停用，逐端移開這次新增的群組、依原位置補回移開的舊群組，再核對期間其他修改都還在。只有這次新建的停用旗標才可移除。不要把舊還原檔搬到新版目錄。

### 離線檢查

在 repo 根目錄檢查，不必先修改設定。預期保存、補回、跨編號不得配對及舊權限反例通過。

```sh
cd compact-guard
node --test test/hooks.test.mjs test/storage.test.mjs test/trial-report.test.mjs
```

[事件處理程式](/library/compact-guard/src/hooks.mjs)和[手動回查命令](/library/compact-guard/bin/recall.mjs)使用隨附的模組。資料規格見[設計紀錄](/library/compact-guard/docs/design.md)，回查限制見[工具說明](/library/compact-guard/README.md)。
