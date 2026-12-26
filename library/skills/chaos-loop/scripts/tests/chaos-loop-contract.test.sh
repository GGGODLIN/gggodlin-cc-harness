#!/usr/bin/env bash
set -euo pipefail

skill="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)/SKILL.md"
passed=0
failed=0

# 反向檢查只接受 grep 的「找不到」，不能把讀檔失敗當成通過。
check() {
  local label="$1" pattern="$2" expected="${3:-0}" status=0
  command grep -qE -- "$pattern" "$skill" || status=$?
  if [ "$status" -eq "$expected" ]; then
    passed=$((passed + 1))
  else
    printf 'FAIL: %s\n' "$label" >&2
    failed=$((failed + 1))
  fi
}

check '入口名稱' '^name: chaos-loop$'
check '可由主控呼叫' '^disable-model-invocation: true$' 1
check '不重問本場已有同意' 'AFK.*不重問'
check '回收後能取回有效改動' '每輪.*取回.*補丁'
check '停機未確認時繼續查停' '停止未確認.*保留.*查停'
check '不無條件取消巡查' '任何退出都取消' 1
check '受託時交還主控' '中間交件.*AFK'
check '執行席不能用掉交班預留' '扣除預留.*驗證停發'
check '消耗前先計量' '首筆受限消耗前'
check '主控失聯時能獨立停止與回收' '失聯.*停發.*回收'
check '計入在途請求和收尾成本' '已結算.*在途.*預留'
check '同帳號不等於隔離' '同帳號.*讀權'
check '啟動不是授權' '啟動入口只開始訪談，不授權派工'
check '執行環境與派工由讀者接線' '讀者自備.*執行環境.*派工.*具名派工同意.*明選外部額度席'
check '先核准再執行' '真人明確核准範圍、資源、派工與驗收.*第 2 步'
check '主控獨立驗收' '主控用乾淨原版.*候選.*正常對照和未見題'
check '交回後另行選用' '等使用者明選後另行套用.*不自動合回、推送或部署'

printf 'PASS=%d FAIL=%d\n' "$passed" "$failed"
[ "$failed" -eq 0 ]
printf '%s\n' 'CHAOS_LOOP_CONTRACT_PASS'
