#!/bin/bash
# daily-local-analysis-trigger.test.sh — gate-authoring checklist §3 的三件回歸
# （known-good / known-bad / 邊界），加繞行場景表裡有機械攔截點的那幾條。
# 用法：bash daily-local-analysis-trigger.test.sh
set -uo pipefail

HOOK="$(cd "$(dirname "$0")" && pwd)/daily-local-analysis-trigger.sh"
PASS=0
FAIL=0

fire() {  # fire <prompt> → 印 "yes" 或 "no"
  local out
  out=$(printf '%s' "$1" | python3 -c 'import json,sys; print(json.dumps({"prompt": sys.stdin.read()}))' \
        | bash "$HOOK" 2>/dev/null)
  [ -n "$out" ] && echo yes || echo no
}

ctx() {  # ctx <prompt> → 印 additionalContext
  printf '%s' "$1" | python3 -c 'import json,sys; print(json.dumps({"prompt": sys.stdin.read()}))' \
    | bash "$HOOK" 2>/dev/null \
    | jq -r '.hookSpecificOutput.additionalContext // ""'
}

check() {
  local name="$1" expect="$2" actual="$3"
  if [ "$expect" = "$actual" ]; then
    PASS=$((PASS + 1)); printf '  ok   %-46s %s\n' "$name" "$actual"
  else
    FAIL=$((FAIL + 1)); printf '  FAIL %-46s expect=%s actual=%s\n' "$name" "$expect" "$actual"
  fi
}

echo "== known-good：該注入 =="
check "「每日本機分析」"        yes "$(fire '每日本機分析')"
check "「今日本機分析」"        yes "$(fire '今日本機分析')"
check "帶前後綴的自然說法"      yes "$(fire '幫我跑一下每日本機分析，謝謝')"

echo "== known-bad：不該注入 =="
check "系統通知含關鍵字"        no  "$(fire '[SYSTEM NOTIFICATION] 每日本機分析 完成')"
check "task-notification 含關鍵字" no "$(fire '<task-notification>每日本機分析</task-notification>')"
check "無關鍵字"                no  "$(fire '幫我看一下 wiki 健康度')"
LONG=$(python3 -c "print('每日本機分析 ' + 'x'*320)")
check ">300 字元的引用脈絡"     no  "$(fire "$LONG")"

echo "== 邊界：長度守衛的線 =="
AT300=$(python3 -c "print('每日本機分析' + 'x'*294)")   # len 300
AT301=$(python3 -c "print('每日本機分析' + 'x'*295)")   # len 301
check "剛好 300 字元 → 注入"    yes "$(fire "$AT300")"
check "301 字元 → 不注入"       no  "$(fire "$AT301")"

echo "== user-facing recipe 必須先於內部指示 =="
C=$(ctx '每日本機分析')
FIRST_NONEMPTY=$(printf '%s' "$C" | python3 -c '
import sys
for line in sys.stdin.read().splitlines():
    if line.strip():
        print(line)
        break
')
check "第一個非空內容是固定四格 heading" 1 "$([ "$FIRST_NONEMPTY" = "最後給使用者的 digest 先依固定四格順序呈現：" ] && echo 1 || echo 0)"
SLOT_PASS=0
for slot in "本機分析抓到什麼" "哪些已完成" "哪些尚未處理" "本輪每件只要決定什麼"; do
  n=$(printf '%s' "$C" | grep -cF -- "$slot")
  check "user-facing slot「${slot}」" 1 "$([ "$n" -ge 1 ] && echo 1 || echo 0)"
  [ "$n" -ge 1 ] && SLOT_PASS=$((SLOT_PASS + 1))
done
printf 'user-facing slots=%s/4\n' "$SLOT_PASS"
ORDER=$(printf '%s' "$C" | python3 -c '
import sys
text = sys.stdin.read()
slots = ["本機分析抓到什麼", "哪些已完成", "哪些尚未處理", "本輪每件只要決定什麼"]
positions = [text.find(slot) for slot in slots]
internal = text.find("Workflow tool")
print(1 if internal >= 0 and all(pos >= 0 for pos in positions) and positions == sorted(positions) and all(pos < internal for pos in positions) else 0)
')
check "四格依序且先於 Workflow tool" 1 "$ORDER"
check "四格是 main 呈現 recipe，不是 input schema" 1 "$(printf '%s' "$C" | grep -cF '這四格是 main 最終呈現 recipe，不是 workflow input schema。')"

echo "== 注入內容的必要條款（改壞會靜默掉規則）=="
for kw in "reconcile_cmd" "不要自己算" "recurring_promotion_cmd" "每輪最多 1 個" \
          "處理／忽略／延後" "source_key" "needs_read" "Wiki health" "原文保留" \
          "跨檔不重號" "強制下限" "範圍排除" "進場閘" "不要自行下根因結論" \
          "本次沉底" "只走腳本" "locked surface" "跳過了哪幾條"; do
  n=$(printf '%s' "$C" | grep -c -- "$kw")
  check "含「${kw}」" 1 "$([ "$n" -ge 1 ] && echo 1 || echo 0)"
done

check "ledger-lifecycle source_key 原樣照抄" 1 "$(printf '%s' "$C" | grep -cF 'ledger-lifecycle finding 的 source_key 也要原樣照抄')"
check "ledger-lifecycle 不受產品 repo 排除" 1 "$(printf '%s' "$C" | grep -cF 'ledger-lifecycle 命中不套用產品 repo 排除')"
check "ledger-lifecycle 走 H/M/L 與 pending-actions" 1 "$(printf '%s' "$C" | grep -cF '照既有 H/M/L 三檔、pending-actions、count 升檔與沉底行處理')"
check "ledger-lifecycle 不另建區塊" 1 "$(printf '%s' "$C" | grep -cF '不另建區塊')"
check "session-audit-consume 依實際修改落點分流" 1 "$(printf '%s' "$C" | grep -cF 'session-audit-consume 項目依「實際修改落點」分流')"
check "session-audit-consume 預寫入 pending-actions" 1 "$(printf '%s' "$C" | grep -cF '已在 commit-cursor 階段預寫入 pending-actions.jsonl')"
check "session-audit-consume 不得揉成單一編號或省略規則項" 1 "$(printf '%s' "$C" | grep -cF '不得將不同 source_key 揉成單一編號或靜默省略常駐規則改善項')"
check "session-audit-consume 週六未回覆時每日追問" 1 "$(printf '%s' "$C" | grep -cF '週六未回覆時會在後續每日 reconcile_cmd 自動列出追問')"

echo "== 可選欄（使用者只叫 agent 執行高中低，末尾提醒沒人接）=="
check "含可選欄標題" 1 "$([ "$(printf '%s' "$C" | grep -cF '## 可選（不回也沒關係）')" -ge 1 ] && echo 1 || echo 0)"
check "可選欄在執行完高中低的回報末尾" 1 "$(printf '%s' "$C" | grep -cF '執行完高中低、交完成回報時')"
check "沒回應即略過、不升級進三檔" 1 "$(printf '%s' "$C" | grep -cF '沒回應就算略過，不追問、不升級進高中低')"
check "rules-size 讀最近一份報告" 1 "$(printf '%s' "$C" | grep -cF '最近一份 rules-size 報告')"
check "rules-size 以檔名日期排序" 1 "$(printf '%s' "$C" | grep -cF '依檔名日期取最新')"
check "📏 進可選欄" 1 "$(printf '%s' "$C" | grep -cF '📏 always-on 超標')"
check "⚖️ 進可選欄" 1 "$(printf '%s' "$C" | grep -cF '⚖️ 留/殺待拍板')"
check "🪦 零使用規則進可選欄並指向 /rules-slim" 1 "$(printf '%s' "$C" | grep -cF '🪦 零使用規則 N 條 → /rules-slim')"
check "🪦 讀 rules-size 的零使用標題原文" 1 "$(printf '%s' "$C" | grep -cF '## 🪦 零使用規則候選（N）')"
check "🪦 N 為 0 不列" 1 "$(printf '%s' "$C" | grep -cF 'N 為 0 或報告沒有這段就不列')"
check "🪦 不自動跑 /rules-slim" 1 "$(printf '%s' "$C" | grep -cF '同樣不自動跑 /rules-slim')"
check "可選欄收四種" 1 "$(printf '%s' "$C" | grep -cF '目前收四種')"
check "🪦 零使用段不進三檔不寫 ledger" 1 "$(printf '%s' "$C" | grep -cF '零使用段只進可選欄，不進三檔、不進沉底行、不寫 ledger')"
check "🔔 久未執行提醒讀最近一份 skill-trigger-health 報告" 1 "$(printf '%s' "$C" | grep -cF '## 🔔 久未執行提醒（N）')"
check "🔔 久未執行提醒於首次 digest 直接呈現" 1 "$(printf '%s' "$C" | grep -cF '首次 digest 末尾即呈現')"
check "🔔 濾除週報後已更新 last_skipped_at 或 checked_at／skipped_at 的項目" 1 "$(printf '%s' "$C" | grep -cF 'last_skipped_at')"
# 反向斷言（2026-10-05 前的寫法）：📏 放 digest 末尾時 6 次提醒 0 次執行，舊理由句不得回來
check "舊的「digest 末尾唯一保證被讀到」理由已移除" 0 "$(printf '%s' "$C" | grep -cF '放末尾是因為那是 digest 唯一保證被讀到的位置')"

echo "== routed recap 接線條款 =="
check "啟動 routed recap wrapper" 1 "$(printf '%s' "$C" | grep -cF '~/code/social-info/scripts/local-analysis/recap-daily.sh')"
check "recap 以背景 Bash 啟動" 1 "$(printf '%s' "$C" | grep -cF 'run_in_background=true')"
check "workflow 跳過內建 recap" 1 "$([ "$(printf '%s' "$C" | grep -cF '"external_recap":true')" -ge 1 ] && echo 1 || echo 0)"
check "等待兩條工作再排檔" 1 "$(printf '%s' "$C" | grep -cF 'recap Bash 與 workflow 都完成後')"
check "workflow 回傳 external channel" 1 "$([ "$(printf '%s' "$C" | grep -cF 'external_channels')" -ge 1 ] && echo 1 || echo 0)"
check "recap 失敗進 failed" 1 "$(printf '%s' "$C" | grep -cF '把 recap 加進 failed')"

echo "== recap 候選由 main 查證入帳 =="
for kw in 'recap 只交候選' 'main 核對後才追加' '失敗或缺證據的候選不入帳' '同 quote＋同 session' '同 phrase 或同 suggested_term' 'scan_marker' '不得重寫歷史'; do
  check "recap 交接含「${kw}」" 1 "$([ "$(printf '%s' "$C" | grep -cF -- "$kw")" -ge 1 ] && echo 1 || echo 0)"
done

echo "== main 報告落檔交接 =="
for kw in 'pending_reports' 'report_markdown' 'deferred_writeback' 'daily-local-pending-write.py' '寫入後讀回比對' '不要從通知文字解析正文' '不能把舊檔存在當成本輪成功' '成功後才加入 ran／channels' '只限原 source 已授權'; do
  check "主寫入含「${kw}」" 1 "$([ "$(printf '%s' "$C" | grep -cF -- "$kw")" -ge 1 ] && echo 1 || echo 0)"
done
# 2026-11-26 前的版本要 main 從截斷的通知手抄正文再 Write，曾出 KeyError 與超限重印；舊說法不得回來。
check "不再要求 main 手抄正文用 Write 落檔" 0 "$(printf '%s' "$C" | grep -cF -- '先用 Write 落檔')"

echo "== beads-aging 專屬處理條款 =="
for kw in "beads-aging" "## 🧵 待辦老化" "不得寫入 pending-actions.jsonl" \
          "使用者拍板後" "絕對 repo path" "bead id" "未拍板不得執行 bd" \
          "bd defer" "bd update" "bd close --reason" "不套用第 8 條"; do
  n=$(printf '%s' "$C" | grep -cF -- "$kw")
  check "含 beads 條款「${kw}」" 1 "$([ "$n" -ge 1 ] && echo 1 || echo 0)"
done

echo "== publish-candidate 已於 2026-12-02 剝離改走獨立週末 TUI /harness-publish =="
for kw in '## 📦 公開 harness 發布候選（需要你決策，agent 不得代做）' \
          '## ⚠️ 公開 harness 發布候選檢查失敗' \
          '-publish-candidate.md'; do
  check "不再含「${kw}」" 0 "$(printf '%s' "$C" | grep -cF -- "$kw")"
done

echo "== 第 8 條：distill A 線／habits 候選不被產品 repo 排除濾掉 =="
check "distill A 線與 habits 候選例外存在" 1 "$(printf '%s' "$C" | grep -cF 'distill A 線與 habits channel 的固化／規則候選不套用本條排除')"

check "控制列每週校準提案不會被專案排除吞掉" 1 "$(printf '%s' "$C" | grep -cF 'control-bar-review 只豁免提醒與查漏的判斷規則提案')"
check "原專案待辦仍排除，改動須回測" 1 "$(printf '%s' "$C" | grep -cF '原專案待辦仍排除')"
check "提案經使用者選定才改，交回下週追蹤" 1 "$(printf '%s' "$C" | grep -c '^    - control-bar-review .*需要你決策.*拍板.*正反例.*下週')"

echo "== habits channel 候選歸「需要你決策」（第 14 條）=="
check "第 14 條把 habits 候選與 recurring-errors 升格項歸同一組" 1 "$(printf '%s' "$C" | grep -c '^    - 自決清單只收.*recurring-errors 升格項，與 habits channel 的工作習慣候選.*一律歸這組')"
check "habits 候選行動項只列寫進規則／不寫／再觀察" 1 "$(printf '%s' "$C" | grep -cF '「寫進規則／不寫／再觀察」，agent 不得代做')"
check "第 14 條從末版明細分組計數，核不齊省略總數" 1 "$(printf '%s' "$C" | python3 -c '
import sys
step = sys.stdin.read().partition("\n14. ")[2].partition("\n15. ")[0]
terms = ("末版 H/M/L 明細", "展開編號區間", "按完整編號去重", "自決與待決分開計數",
         "待決不含已拍板或可選項", "改分組後重算", "明細不齊或分組對不上就不報總數")
print(int(all(term in step for term in terms)))
')"

echo "== 顧問停點（注入文字指向的範本必須存在，否則停點靜默失效）=="
ADV_REF='~/.claude/references/advisor-checkpoint.md'
ADV_FIXTURE="$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)/references/advisor-checkpoint.md"
check "注入含顧問停點條" 1 "$(printf '%s' "$C" | grep -c '^16\. 顧問停點')"
check "注入指向範本絕對路徑" 1 "$(printf '%s' "$C" | grep -cF "$ADV_REF")"
check "範本檔存在" 1 "$([ -f "$ADV_FIXTURE" ] && echo 1 || echo 0)"
check "範本保留固定開頭（觀察期靠它計數）" 1 "$(grep -cF '顧問停點（動手前）：這批' "$ADV_FIXTURE")"
check "兩處停點都在同一條" 1 "$(printf '%s' "$C" | grep '^16\. 顧問停點' | grep -c '(b).*(c)')"
check "未觸發的 prompt 不帶顧問停點" 0 "$(ctx '今天天氣如何' | grep -c '顧問停點')"
check "編號 1..17 連續無重號" 1 "$(printf '%s' "$C" | python3 -c '
import re, sys
body = sys.stdin.read().split("照下列規範執行，逐條做完：", 1)[-1]
nums = [int(m.group(1)) for line in body.splitlines() if (m := re.match(r"^(\d+)\. ", line))]
print(1 if nums == list(range(1, 18)) else 0)
')"

echo "== 動態值擺位（prefix cache：日期必須在尾端）=="
LAST=$(printf '%s' "$C" | tail -1)
check "最後一行是本次 args" 1 "$(printf '%s' "$LAST" | grep -c '本次 args')"
# macOS head 不吃 `-n -1`（會 illegal line count 並吐空，讓本檢查假通過）；用 sed 砍末行
BODY=$(printf '%s\n' "$C" | sed '$d')
check "去掉末行後仍有內容（防假通過）" 1 "$([ "$(printf '%s' "$BODY" | wc -c | tr -d ' ')" -gt 500 ] && echo 1 || echo 0)"
check "尾行以外不出現日期" 0 "$(printf '%s' "$BODY" | grep -cE '[0-9]{4}-[0-9]{2}-[0-9]{2}')"

echo "== 輸出必須是合法 JSON（jq 讀得動）=="
check "jq parse" 0 "$(printf '%s' '每日本機分析' \
  | python3 -c 'import json,sys; print(json.dumps({"prompt": sys.stdin.read()}))' \
  | bash "$HOOK" | jq -e '.hookSpecificOutput.hookEventName == "UserPromptSubmit"' >/dev/null 2>&1; echo $?)"

echo
echo "pass=$PASS fail=$FAIL"
[ "$FAIL" -eq 0 ]
