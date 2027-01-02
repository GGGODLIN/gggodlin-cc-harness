# Trial 觀察期紀律

- 開新 trial（工具／觀察期／hook 試用／review 觀察）→ 先讀檔頭格式正本，再 append H2 entry 到 `~/Desktop/projects/.claude/trials/active.md`（`trial-review.sh` 唯一 ledger，漏登＝漏接提醒，禁只記 memory／docs）。
- 如果開案，就在寫明細前讀 `~/.claude/references/verification-recipes-and-probes.md`「試用判讀」；如果回看試用，就在判讀成效前讀同段。
- Review 日預設開案 `+7 天`（使用者另指定除外）；樣本不足時照常跑 review 並「延一輪」。
- **同場小改併成一筆**：同一場對話裝上的自製小改動（改一句規則、修一支小工具）共用一筆 trial，明細每件一節，寫改了什麼、要看什麼、怎麼回退；之後再加就續寫同一份，回看日不動。回看時每件各判、一題問完。外部工具、會花錢、公司的事、使用者要親看或約好「沒達到就還原」的，另開一筆。
- **自建工具上線比照開 trial**：自寫 CLI／script／hook 進入 PATH symlink、always-on 規則、launchd 或 MCP 任一即算上線；不套用 `safe-trial.sh`，直接 append H2 ＋寫 detail 檔。
