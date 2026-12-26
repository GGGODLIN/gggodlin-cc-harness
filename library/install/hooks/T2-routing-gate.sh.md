派 subagent 時可能選錯角色或意外沿用主模型；這支 hook 在派工前依角色、模型與派工條件檢查。

**先看資料去向**：程式預設在本機 `~/.claude/hooks/T2-routing-gate.trace.log` 記下判斷路徑。一般派工還可能在 `~/.claude/logs/T2-routing-gate-audit.jsonl` 留下 session 識別、角色、說明和 prompt 開頭最多 200 位元組。若不能留下這些資料，請勿啟用。

**安裝**：先備份設定和同名檔案，確認有 Bash、`jq`、Python 3 及寫入稽核紀錄所用的 `/usr/bin/lockf`。核對[派工規則](/library/references/subagent-routing.md)和 [WIRING.md](/WIRING.md) 的「後端標記 CC_VENDOR」。

- 把[共用包裝程式](/library/install/hooks/fable-gate.sh.md)、[派工檢查程式](/library/hooks/T2-routing-gate.sh)、[雙席審查配套](/library/hooks/review-spec-dual-permit.py)及[必要性審查配套](/library/hooks/review-spec-yagni-permit.py)放在 `~/.claude/hooks/`，保留執行權限、位置與檔名。不必同時安裝工作目錄提醒。
- 把 `agents/routed-*.md` 放在 `~/.claude/agents/`。程式用 `~/.claude/hooks/routed-enforce.on` 是否存在來判斷是否強制角色白名單。只複製程式不等於已啟用白名單，也不代表整套審查已接好。

**註冊**：在 `~/.claude/settings.json` 的 `hooks` 核對[公開設定](/library/settings.json)中的這一條。已有就不要重複加入。
- `PreToolUse`（matcher `Agent`）：`~/.claude/hooks/fable-gate.sh ~/.claude/hooks/T2-routing-gate.sh`（`timeout: 10`）

辨識為 Fable 時，包裝程式仍會呼叫派工檢查，並傳入 `CC_FABLE_MAIN=1`。例如在未強制角色白名單的模式下，一般派工有分類標記、未指定模型也未明示允許沿用 Fable，會被拒絕。拿掉包裝程式不能保留這項判斷。

**測試與移除**：[派工測試](/library/hooks/T2-routing-gate.test.sh)和[包裝測試](/library/hooks/fable-gate.test.sh)是兩份不同的測試。若要停用，先移除這條註冊；要移除檔案時，保留其他功能在用的角色、審查配套及包裝程式。復原時先放回程式，再還原備份的註冊。
