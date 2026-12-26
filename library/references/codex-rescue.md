# codex:codex-rescue 可靠用法

`codex:codex-rescue` 透過共用 codex-companion runtime 跑 Codex。實測 2026-05-18（example-owner-blog 外部審稿）、2026-05-25（oldco-shop plan review）有結構性陷阱，照下面用才可靠。

## 硬規則

- **一次只跑一個 job。** runtime 是 shared session，多個 codex-rescue 並行會互卡——實測 3 個並行拖到 49 分零進展、全部 wedge。要審 N 個目標就序列：一個回了再下一個。
- **prompt 內硬性禁止開放式外部查核。** wedge 主因是 Codex 進入 web search / 外部事實查證的無限「Searching:」迴圈。要它「讀檔一次就評，不准 WebSearch / WebFetch / 開 URL / 查 GitHub 星數」。加這條後實測 ~150 秒回完整結果；不加會卡死。
- **不要透過 Agent tool 派 subagent；用 main session 直接 `task` 前景跑（2026-05-25 實測）。** 透過 Agent 派 `codex:codex-rescue`（背景）→ subagent ~147s「早回」時連帶回收背景 codex 進程 → turn 停在讀完檔就死、registry 留 `running` 殭屍、結果永遠搆不到。背景 wrapper 同理會早回。可靠配方見下「起 job」。

## 起 job + 取結果（main session 直接做，別透過 Agent subagent）

helper：`node ~/.claude/plugins/cache/openai-codex/codex/*/scripts/codex-companion.mjs <cmd>`（`*` = 當前版本，用 glob 別寫死）

- **起 job（可靠配方）**：`task --fresh "$(cat /tmp/prompt.txt)"` **前景**跑（不加 `--background`），Bash timeout 設長（如 540000ms）。main session 的 node 進程自己驅動 Codex 到 turn 完成才返回、結果直接進 stdout——這是繞開「早回腰斬」的關鍵。長 prompt 寫檔用 `"$(cat ...)"` 傳避免 escaping。禁外查後實測 ~150-250s。完整旗標 `task [--background] [--fresh|--resume] [--effort none|low|medium|high|xhigh] [prompt]`。
- `status --all --json`：列 registry。**job-id 是 codex-companion 的 `task-xxxxx-xxxxx`**，不是 harness task-id、也不是 codex thread-id；不知 id 就從 `running[].id` 找。
- `cancel [job-id]`：砍 job。**被腰斬的殭屍**（registry `running` 但 `ps -p <pid>` 已死）要先 cancel 才能起新 job（shared session 一次一 job）；起 job 前先 `status --all` 確認 `running: 0`。
- `result [job-id]`：取已完成 job（running 時回 `No job found`）。前景 `task` 已拿 stdout，通常用不到。

**⚠️ 前景路徑的硬天花板（2026-07-19 更新）**：CC Bash tool timeout 上限 **600000ms（10 分鐘）硬 clamp**——寫 900000 會被靜默降成 10 min 然後 SIGTERM（2026-07-14 pr#2205 實撞、rollout 被腰斬）。所以按預期時長分流：

- **短 job（禁外查 task、~150-250s 級）→ 前景跑**（timeout 設 540000ms 以內），仍是首選、最簡單可靠
- **可能 > 8-10 分鐘的 job**（中大型 PR 的 review / adversarial-review、xhigh effort）→ **前景結構性不可行**，走 **subshell + nohup detach + rollout jsonl poll**（輪詢 `~/.codex/sessions/<date>/rollout-*.jsonl` 的 `task_complete` event 判 finish；2026-07-10 pr#4763 5:10 + pr#2197 16:11 兩次實測穩定）。canonical 實作見 `~/.claude/commands/pr-review.md`「Run（background + rollout jsonl poll）」段，照抄別自己發明。舊「前景防 wedge」顧慮已由 nohup + log poll 實測解除

**三種 naive 背景包法仍然會 wedge（不要用）**：

1. **codex 自己 `--background` flag**：`task --background` 不行（codex-companion 設計成前景才 stream stdout）
2. **Agent tool 派 `codex:codex-rescue` subagent**：subagent ~147s 早回連帶回收背景 codex 進程
3. **Bash 外層 `run_in_background=true` 直包 companion + sleep 輪詢 stdout**：node 進程早回、codex 還在跑但 stdout 已斷、registry 留殭屍——跟 nohup detach + rollout poll 的差別在「detach 的是 companion node 進程本身、且 poll 的是 codex rollout jsonl 不是斷掉的 stdout」

❌ Wrong（CC 常犯）：

```bash
# Bash run_in_background=true
node ~/.claude/plugins/cache/openai-codex/codex/*/scripts/codex-companion.mjs task --fresh "$(cat /tmp/prompt.txt)"
sleep 60; cat /tmp/*.output   # background 早回、output 不完整、會撞 wedge / sleep 600 timeout / 反覆 retry 才回頭切前景
```

```bash
# 前景 task 撞 600000ms clamp（exit 143）後，用 --resume-last 追同一個 thread
sleep 300; node .../codex-companion.mjs task --resume-last "continue"   # companion 仍記著舊 task「is still running」、每次 exit 1；sleep 120/300/600 都追不到（2026-08-24 blog Phase 4 實撞 10+ 次）
```
撞 clamp 就把該 thread 當報廢：重開 `task --fresh`（短 job）或改走下面的 nohup detach（長 job），不要 resume-last。

✅ Right（短 job）：

```bash
# Bash timeout=540000（9 分鐘、前景跑；⚠️ 不要寫超過 600000、會被靜默 clamp）
node ~/.claude/plugins/cache/openai-codex/codex/*/scripts/codex-companion.mjs task --fresh "$(cat /tmp/prompt.txt)"
# 結果直接進 stdout
```

✅ Right（長 job）：pr-review.md 的 nohup detach + rollout jsonl poll pattern（poll 外層 timeout ≥ deadline + 60s、不要在 poll 前同 call 串長 sleep）。

**Why**：codex-companion 的 `task` / `review` subcommand 設計成 main process 阻塞等回應、stdout 串流——前景是機制原生路徑，但 CC 端 10 min 硬上限讓長 job 必須 detach；detach 後 stdout 斷是預期行為，完成判定改依 rollout jsonl event，結果從 tee 落檔取。`codex:codex-rescue` subagent 自身被禁 status/result/cancel（只是 forwarder）。

## 何時值得用

外部審稿 / 二次診斷確有價值——實測抓到 self-review 跟人都漏掉的三重確認 bug。但只有「單 job + 禁外查 + 主動取結果」這個配方可靠；不照配方就是當天那串 30+ 分鐘空轉。
