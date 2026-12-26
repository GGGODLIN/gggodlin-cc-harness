[繁中白話回報規則](/library/output-styles/Explanatory.md)要求研究或介紹工具的首則回覆最多 650 字，除錯、中場進度、長收尾或拍板最多 800 字。細節可另附檔。這是給模型的寫作指示，不是字數檢查器。

先備份你的同名檔與風格選項。將檔案放在 `~/.claude/output-styles/Explanatory.md`，只參照[設定範例](/library/settings.json)的 `outputStyle` 選用 `Explanatory`，不要覆蓋其他設定。檔案保留 `keep-coding-instructions: true`。停用時還原原選項；如果原本就有同名檔，也要還原。

**分兩步確認**：在新 session 確認載入的是這份繁中規則，再於下一回合確認是否有提醒。檔案刻意與內建風格同名，換版後可能無提示地改用內建內容。只看到 `Explanatory` 名稱不能證明自訂內容已載入，成功載入也不保證每回合都提醒。
