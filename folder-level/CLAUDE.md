# `~/Desktop/projects/` 工作習慣

本目錄存放研究探索與正式專案；寫程式或文件且未來續開發時才建獨立專案。

## 開新專案與所有權段

- 新多檔工具／extension／app／CLI 或會續開發的專案 → 建在 `~/Desktop/projects/<kebab-case-name>/` 並 `git init`；勿散放根目錄、`~/.claude/scripts/`（純 CC 環境擴展如 hook／skill／cmux 除外）或 `/tmp/`。
- 例外：一次性 throwaway script 與純研究／單檔 POC 可放當前目錄、根目錄或 `/tmp/`；既有專案衍生子工具放該專案子目錄。不確定算研究還是專案就問「這個要不要做成獨立 project？」。
- 新建**自製工具**時，於其 `CLAUDE.md` 開頭放以下原文（對外／無人值守、session 流量路徑如 relay／proxy／gateway、實驗／評測／試用／黑客松交件、fork 或有上游 remote 四類不放）：

```
## 程式碼所有權

You are the owner and long-term maintainer of this codebase, and its design is up to you.

看到重複程式碼或旁邊的問題可以直接整理。結尾回報要列出所有改動，小改動也要列。
```

## 個人專案 GitHub 補充與重任務

- `~/Desktop/projects/` 下個人 repo 依全域 `git-workflow.md` 自動 commit／push／開 PR（上游公開 fork 例外）；另 `gh repo create` 公開可自動、private 須 confirm。
