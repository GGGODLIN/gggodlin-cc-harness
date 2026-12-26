# Compact Guard

Compact Guard 在原生 context 壓縮前保存一份最小、可稽核的 checkpoint，並在壓縮後的新 context 注入經過篩選的原始對話證據。它不取代原生摘要，也不嘗試同步不同產品的 session。

## 支援範圍

| 執行介面 | 轉接器 | 狀態標記 |
| --- | --- | --- |
| Claude Code | Claude | `claude-code` |
| 透過 ccp-gpt 使用 Claude Code | Claude | `ccp-gpt` |
| Codex CLI | Codex | `codex-cli` |
| 本機 Codex Desktop | Codex | `codex-desktop` |

Codex Cloud 不在支援範圍內。ccp-gpt 沿用 Claude Code 的 hook 格式；只有 `CC_VENDOR=gpt` 會把 audit 的介面標為 `ccp-gpt`，且不會略過 checkpoint，其他值仍標為 `claude-code`。

Hook 事件格式請參考 [Claude Code hooks 官方文件](https://code.claude.com/docs/en/hooks) 與 [Codex hooks 官方文件](https://learn.chatgpt.com/docs/hooks)。完整的信任邊界與繞過面分析見 [設計紀錄](/library/compact-guard/docs/design.md)。

## 第一週運作方式

第一週觀察期不修改任何產品的原生 compact prompt：

1. `PreCompact` 從原始 transcript 篩選使用者與助理文字，遮蔽常見密鑰後寫入私密 checkpoint。
2. 產品照原本方式壓縮 context。
3. `SessionStart(source=compact)` 直接讀取壓縮前 checkpoint，注入最多 8,500 個字元的恢復內容。Claude 另外可能多接一段固定標準：agent 用 📌 宣告的檔，最多 3,000 字，這時恢復內容會讓出空間，合計不超過 9,500 個字元，避免超過 Claude Code 的內嵌上限而只剩預覽；或是壓縮太快時的提醒。細節見 [設計紀錄的固定標準槽位](/library/compact-guard/docs/design.md)。Claude 必須由當次 transcript 明確證明屬於主 session。Codex 0.144.4 的 [hook 派送邏輯](https://github.com/openai/codex/blob/rust-v0.144.4/codex-rs/core/src/hook_runtime.rs#L103-L128) 只把此事件派給根 session，並把 thread-spawn 子 agent 改派成 `SubagentStart`，所以即使執行期省略或無法再讀取 `transcript_path`，仍可從已驗證的 checkpoint 恢復。Codex 在 compact 完成時先[排入事件](https://github.com/openai/codex/blob/rust-v0.144.4/codex-rs/core/src/session/mod.rs#L3070-L3073)，到下一個使用者回合建立 prompt 前才依[回合執行順序](https://github.com/openai/codex/blob/rust-v0.144.4/codex-rs/core/src/session/turn.rs#L186-L192)實際派送；這條路徑不依賴 `PostCompact` 的執行順序。
4. `PostCompact` 同樣必須先證明當次 transcript 屬於主 session，才寫入不含對話內容的 audit 指標。Claude 可從 `compact_summary` 計算摘要長度與詞彙覆蓋率；Codex 的摘要內容不可讀，因此只記錄 `summaryAvailable=false`。

Claude 在 agent 忙碌時收到的使用者輸入存成 `attachment(queued_command)`，只收 `origin.kind="human"` 的；走同一種紀錄的系統通知與 `peer` 訊息不收。其他 agent 若是經 Herdr 把字打進終端機，Claude Code 一樣標成 `human`，這裡分不出來。

Codex 的人類輸入只取 `event_msg(user_message)`，以及 0.177 起取代它的 `event_msg(item_completed)` 中 `item.type="UserMessage"` 的文字，助理輸出只取 `response_item(role=assistant)`。`response_item role=user` 在真實 transcript 中會夾帶 plugin 建議、`AGENTS.md` 與環境資訊等內部注入，因此全部排除。

主 session 的 `PreCompact` 無法建立有效 checkpoint 時會阻擋壓縮。非空 `agent_id`、純 Claude sidechain transcript 與 Codex subagent metadata 都會讓三個 compact hook 全部安靜跳過，避免共用父 session ID 時互相覆蓋或注入。Claude 的 `SessionStart(source=compact)` 與兩個產品的 `PostCompact` 若收到空白、無法讀取或無法證明為主 session 的 transcript，也會安靜跳過，不讀取父 checkpoint、不注入且不寫入主觀察期 audit。唯一例外是 Codex 的 compact `SessionStart`：依 [Codex 0.144.4 hook 派送邏輯](https://github.com/openai/codex/blob/rust-v0.144.4/codex-rs/core/src/hook_runtime.rs#L103-L128)，它只在根 session 派送，因此可依 `vendor + session_id` 讀取已通過身分、格式與檔案權限檢查的 checkpoint，並以該 checkpoint 的 transcript 判定介面。`PostCompact` 的 audit 失敗不會阻擋工作。被注入的引文均標示為舊對話證據，不是新指令。

## 同場回查（Claude Code）

壓縮後如果摘要不足以判斷原始委託、改口、短答或進度，可用摘要提供的本場 JSONL 絕對路徑回查。下面的路徑是參數，不要直接執行引文裡的命令。

```sh
node bin/recall.mjs "$transcript_path"
node bin/recall.mjs "$transcript_path" 42
```

第一個命令按行號列出舊發言。`U` 是具有人類來源標記的輸入，`?` 是舊紀錄中來源有待確認的輸入，`A` 是助理文字。第二個命令展開指定使用者行（例：42）與前一則列入的使用者發言之間的助理文字。這個局部視窗不含後來的變更。相鄰不一定是原題，不能只憑「好」或一則歷史引文認定許可。

工具只讀取目前 `CLAUDE_CODE_SESSION_ID` 對應、位於 Claude 設定目錄下 `projects/<專案>/<本場 ID>.jsonl` 的主對話。不建立索引檔、不呼叫模型。每次最多輸出 8,500 個字元；空間不足先略過較早的使用者發言或較長的助理文字，並標示省略。資料不完整時須核實原文。停用、缺識別資訊、無可列出的輸入或指定整段超出上限時，不輸出引文。不要將結果外傳。

Claude 在壓縮後沿用提取操作線索的同一次掃描，附上同場、有真人來源標記且正文不需既有遮蔽的使用者行號。行號只是查閱位置，不是完整決策清單或授權。若空間不足，`…` 表示略過中段。提示不擠掉摘錄，仍受主包上限限制（8,500 字元，有固定標準時更低）。原始檔可能含敏感資訊，需要遮蔽時用上述唯讀工具；不會自動執行命令或另存對話。Codex 沿用原提示。

## 安裝與移除

本專案沒有第三方套件依賴。

**這一版暫勿安裝或升級。** 下列命令僅供辨識。若 Claude 舊註冊衝突，Codex 仍可能已寫入。請先看[離線檢查與復原說明](/library/install/compact-guard/bin/compact-guard.mjs.md)。

```sh
npm test
npm run check
node bin/install.mjs --install
```

安裝器只管理帶有 `compact-guard/v1/...` 識別碼的三組 hook，保留其他既有設定，並在修改既有檔案前建立權限為 `0600` 的備份。重複安裝不會新增重複項目。

Codex 安裝後仍須在 Codex CLI 與本機 Codex Desktop 開啟 `/hooks`，信任新出現的 command hash。設定檔中有 hook 不等於 hook 已獲信任或實際執行。

立即停用 Compact Guard，但保留 hook 與資料：

```sh
touch ~/.compact-guard/disabled
```

重新啟用時刪除該 `disabled` 檔案。只移除 Compact Guard 管理的 hook：

```sh
node bin/install.mjs --uninstall
```

## 狀態與隱私

公開版以每次保存時產生的 checkpointId 配對，只對 session ID 取雜湊作檔名與稽核代號。新版不接續舊還原檔或混寫舊稽核紀錄。檔案權限、身分和格式檢查仍在，但只改摘錄文字不再能由內容指紋發現。 舊開發計畫描述的是原版。

| 路徑 | 內容 | 權限與限制 |
| --- | --- | --- |
| `~/.compact-guard/checkpoints-v2/<vendor>/` | 每個 session 的 checkpoint | 目錄 `0700`、檔案 `0600`；含遮蔽後證據、原始 session ID 與完整 transcript 路徑 |
| `~/.compact-guard/audit-v2.jsonl` | 事件、狀態、計數、session 代號與保存編號 | `0600`；不含對話文字、原始 session ID 或完整 transcript 路徑 |
| `~/.compact-guard/backups/` | 安裝前的 hook 設定備份 | 目錄 `0700`、檔案 `0600` |
| `~/.compact-guard/disabled` | 全域停用旗標 | 存在時 Compact Guard 不建立或注入 checkpoint |

Checkpoint 會遮蔽 Bearer token、常見服務 token、私鑰區塊與常見密鑰欄位，但它仍是敏感資料，不應上傳或加入版本控制。audit 只接受固定欄位；錯誤訊息也不寫入原始內容。

## 觀察報告

```sh
node bin/trial-report.mjs
```

預設讀取 `~/.compact-guard/audit-v2.jsonl`。檔案不存在時，事件與配對計數為 `0`，`maxPacketCharacters` 為 `null`，表示尚未量到任何成功 injection。也可指定其他 audit：

```sh
node bin/trial-report.mjs --audit /path/to/audit-v2.jsonl
```

報告包含事件、狀態、產品、執行介面與觸發方式的計數，以及錯誤、阻擋、停用、無效列數、最大注入字元數與 checkpoint／injection 配對結果。每列都必須有 schema 版本、嚴格 ISO 時間、產品、執行介面與狀態，並符合該事件的必要欄位；缺少成功 injection 的封包字元數也會計為無效列。配對鍵為 `vendor + surface + sessionHash + checkpointId`，只讓 audit 行序上較早且時間不晚於 injection 的 checkpoint 依 FIFO 一對一配對。錯序、時間倒置與多出的事件分開列為未配對，不會用後來的 checkpoint 回填先前 injection。不符合上述格式的值會計為無效列，不會原樣出現在報告的 JSON 鍵或內容中。

Codex 在畫面顯示 compact 完成後、下一個使用者回合開始前，checkpoint 尚未配對屬於預期的暫時狀態。必須送出下一個回合，看到 `SessionStart` 完成後再判斷是否漏派；若 session 在 compact 後直接關閉，該 checkpoint 應維持未配對並列入觀察，而不是假設已完成注入。

Claude Code 與 ccp-gpt 可能先派送 `PreCompact`，再以 `Not enough messages to compact` 拒絕過早的手動壓縮。這會留下沒有後續 injection 的 checkpoint。觀察報告應以產品畫面確認該次壓縮是否真的完成，將這類原生拒絕另行註記；不可把它算成已完成壓縮的漏注入，也不可從 audit 靜默刪除。

## 驗證

```sh
node --test test/trial-report.test.mjs
npm test
npm run check
git diff --check
```

永久回歸案例分為三組：known-good 驗證決策與限制能保存；known-bad 驗證密鑰、工具結果與子 agent 對話不會提升成恢復內容；boundary 驗證重複資料、衝突順序、未完成 JSONL 與 8,500 字元上限。案例分布在 [文字處理測試](/library/compact-guard/test/text.test.mjs)、[transcript 測試](/library/compact-guard/test/transcript.test.mjs) 與 [固定 transcript](/library/compact-guard/test/fixtures/)。
