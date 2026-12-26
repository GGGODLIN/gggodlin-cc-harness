# Feature Map 範例骨架

## `features/README.md`

```markdown
# Feature Map

| Feature | File | Primary Entry | Preconditions | Verification Status |
|---|---|---|---|---|
| 登入與切換空間 | [auth-switch.md](auth-switch.md) | `/login` | 測試帳號已 seed | 已實跑（證據：`<durable-evidence-path>`） |
| 建立並送出草稿 | [draft-submit.md](draft-submit.md) | `/` 主畫面 | 登入完成 | 未驗證 |
```

## 單一功能檔範例（`features/<feature-slug>.md`）

```markdown
# <Feature Name>

## Sub-features

- 列出這個功能底下必須涵蓋的 2–4 個子行為。

## How to get to it (user POV)

1. 從真實首頁或入口指令出發的操作路徑（不走測試後門或內部 setter）。

## Driving it with <harness>

- 使用穩定 selector / CLI 旗標與真實指令驅動。
- 預期可見狀態：<畫面 / stdout>
- 預期副作用：<檔案 / DB / API 狀態>
- 證據輸出位置：`<durable-evidence-path>`（位於 repo 外或已 `.gitignore` 目錄）

## Gotchas

- 已知前置限制、非同步等待條件或 seed data 缺口（若缺少前提導致無法跑通，記錄失敗原因，不弱化驗證路徑）。
```
