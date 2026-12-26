# Python 路徑：mutmut 3.8.0

目標是 Python 時，主 workflow 的五步照走，只換 Step 3 的工具，Step 4 前多一道存活複驗。

## 為什麼是 mutmut、不是 unclebob/mutator

2026-11-25 在 某個 Python 專案的 `example_pkg/sample.py`（專案與路徑已匿名） 對照實跑：mutator 回報 0/123（0%），抽 15 個「存活」手動套回乾淨副本，有 10 個會讓測試轉紅。原因是它的 worker 把 `tests/` 用 symlink 連回原專案，測試用 `Path(__file__).resolve()` 找模組時會讀到沒改過的原檔。mutmut 同一目標 1068/1449 killed，抽 13 個存活全部為真。

## Step 3（Python）：跑 mutmut

在專案的乾淨副本或外派環境跑，不在使用者的工作樹裡跑：mutmut 會在 cwd 建 `mutants/` 目錄與 `pyproject.toml` 設定。執行環境照 SKILL.md Step 3 讀 cloud-sandbox 選路。

```bash
python3 -m venv <venv> && <venv>/bin/pip install mutmut==3.8.0 'pytest<9'
```

`pytest<9` 不能省：mutmut 3.8.0 讀 `item._nodeid`，pytest 9 收集 unittest 風格測試時已沒有這個屬性，會在開跑前 AttributeError，結果顯示 0 killed／0 survived。

在副本的 `pyproject.toml` 加（專案原本有 `pyproject.toml` 就併進去，不覆蓋）：

```toml
[tool.mutmut]
source_paths = ["<要 mutate 的檔>"]
also_copy = ["<測試會讀到的其他模組、schema、fixtures>"]
pytest_add_cli_args_test_selection = ["<目標測試檔>"]
```

`also_copy` 漏了測試會讀的檔，mutmut 的 forced-fail 或基準階段就會錯；看到這類錯誤先補 `also_copy`，不要改測試。unittest 寫的測試 pytest 也能收集，不必改寫。

```bash
<venv>/bin/mutmut run
<venv>/bin/mutmut results
<venv>/bin/mutmut export-cicd-stats   # 寫 mutants/mutmut-cicd-stats.json，有 killed／survived／total
```

**Completion criterion**：`mutmut-cicd-stats.json` 的 killed＋survived 大於 0；兩者都是 0 代表沒跑起來，回頭查 pytest 版本與 `also_copy`。

## Step 4 前：存活複驗

每個被 mutate 的函式至少抽一個存活 mutant，套回乾淨副本跑目標測試，測試轉紅就是假存活，代表工具沒把突變送到測試手上，整批結果不可信。

`mutmut show <name>` 的 diff 用函式內相對行號，縮排也被重排，`patch` 套不上；用本 skill 的腳本以文字比對套回：

```bash
for m in $(<venv>/bin/mutmut results | grep ': survived' | sed -E 's/^[[:space:]]*([^:]+):.*/\1/' | awk -F'__mutmut_' '!seen[$1]++'); do
  <venv>/bin/mutmut show "$m" > <輸出目錄>/show-$m.diff
done
python3 ~/.claude/skills/mutation-testing/scripts/reapply_mutant_diffs.py \
  --src <乾淨專案目錄> --target <被 mutate 的檔> --test-cmd "<目標測試命令>" <輸出目錄>/show-*.diff
```

腳本對每個 diff 印 `REAL`（套回後測試仍綠）或 `FALSE`（測試轉紅），多行或同一行文字出現多處的會略過並說明。

**Completion criterion**：抽樣全為 `REAL` 才進 Step 4；出現 `FALSE` 就停，回報哪幾個、怎麼套回的，不分類。

## Step 4–5（Python）

四選一照主流程。等價 mutant（B 類）的原始碼註記用 mutmut 的 `# pragma: no mutate`，只在 repo 已用 mutmut 或慣例接受時加；否則照主流程寫進票檔或活規格。Step 5 rerun 用 `mutmut run`（它會沿用已有結果，只重跑變動的部分）。

常見的雜訊存活：SQL 關鍵字大小寫、訊息字串被插入 `XX`、`timezone.utc` 換成 `None`。前兩類多半歸 B，第三類要看函式輸出有沒有被斷言時區。
