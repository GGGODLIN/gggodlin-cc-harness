#!/usr/bin/env bash
# PostToolUse(Write|Edit) nudge: 當 local design/spec doc 落檔，
# 在 response 用文字選單讓使用者選 review-spec Tier 1-4（2026-07-02 改：原本直接餵 T1 指令、
# 導致 CC 幾乎永遠停在 T1（13:3）；改成使用者主動拍板 Tier）。
# 盯輸出路徑、不修改 review-spec command。
# 對應 command: ~/.claude/commands/review-spec.md
# 本機 spec 路徑：openspec/changes/<change>/design.md 或 .scratch/<feature>/spec.md。
# 2026-07-10: AskUserQuestion 已 deny（2026-07-05 settings.json permissions.deny）、
# 兩個 nudge 都改成 response 文字選單，比照 feedback_no_askuserquestion_inline_options_instead 慣例。
set -euo pipefail

input=$(cat)
file_path=$(printf '%s' "$input" | jq -r '.tool_input.file_path // ""' 2>/dev/null || echo "")
session_id=$(printf '%s' "$input" | jq -r '.session_id // ""' 2>/dev/null || echo "")

# 同一 (session_id, file_path) 只提示一次，避免多次 Edit 連續注入 6–20 次；沒有 session_id 就照常提示。
exit_if_already_nudged() {
  [ -n "$session_id" ] || return 0
  local seen_dir seen_list
  seen_dir="${REVIEW_SPEC_NUDGE_STATE_DIR:-/tmp/review-spec-tier1-nudge-seen}"
  mkdir -p "$seen_dir" 2>/dev/null || true
  # 路徑記在檔案內文：當檔名會撞名，也會超過檔名長度上限。
  seen_list="$seen_dir/$(printf '%s' "$session_id" | tr -c 'A-Za-z0-9_.-' '_').list"
  if [ -f "$seen_list" ] && grep -Fxq -- "$file_path" "$seen_list" 2>/dev/null; then
    exit 0
  fi
  printf '%s\n' "$file_path" >> "$seen_list" 2>/dev/null || true
}

case "$file_path" in
  *openspec/changes/*/design.md|*/.scratch/*/spec.md)
    spec_dir=$(dirname "$file_path")
    # 已有同目錄 *-review.md 代表本 spec 已進過 review，不重複噴選單
    if [ -d "$spec_dir" ] && find "$spec_dir" -maxdepth 1 -type f -name '*-review.md' 2>/dev/null | grep -q .; then
      exit 0
    fi
    exit_if_already_nudged
    cat <<'JSON'
{"hookSpecificOutput":{"hookEventName":"PostToolUse","additionalContext":"⚠️ design/spec doc 落檔。進 to-tickets 前先在 response 列文字選單（a) T1 自審 b) T2 單 critic c) T3 雙跑，選後回傳 `/review-spec 3 <本次 file_path 的絕對路徑>` 只有使用者真正送出 command 才執行 d) T4 跨模型 e) 跳過 review、直接進 to-tickets、不再重問 f) YAGNI 軸，模型代寫 spec 建議至少先跑，與 T1–T4 分開執行；選單最後一行固定放 `<review-spec-entry-menu:v1>`）等使用者回覆，詳見 ~/.claude/commands/review-spec.md。"}}
JSON
    ;;
  *openspec/changes/*/tasks.md)
    # 2026-06-12 加：plan/tasks 落檔 → best-of-N 候選拍板 nudge（借鑑 MiMoCode Max Mode）。
    # 2026-07-08：micro YAGNI 掃描 nudge（ponytail Gate A）已 kill——trial 14 天 16 次 fire、0 次 read-through，見 trials/archived.md。
    # Guard：plan 內 stamp `best-of-n` 後本 hook 不再 fire。
    edited_content=$(printf '%s' "$input" | jq -r '(.tool_input.new_string // .tool_input.content) // ""' 2>/dev/null || echo "")
    if printf '%s' "$edited_content" | grep -qi 'best-of-n'; then
      exit 0
    fi
    exit_if_already_nudged
    cat <<'JSON'
{"hookSpecificOutput":{"hookEventName":"PostToolUse","additionalContext":"plan/tasks 落檔 → best-of-N 候選拍板：挑「解空間寬／碰核心模組／難回滾」task 列文字選單（建議 N 與成本）等拍板；點頭才加 best-of-n 標記，零候選不出聲。"}}
JSON
    ;;
esac
exit 0
