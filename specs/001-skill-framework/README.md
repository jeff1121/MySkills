# 001 歷史規格說明

此目錄保存 2026-01 起始設計、K8s 實作計畫、研究、資料模型與當時的任務紀錄。2026-11-04 補上本說明，避免接手者把已演進的設計當成現況。

原文件中的 `K8S-Installer/`、`skill.yaml`、統一 run/list/info 入口及部分 Flannel 指引屬於當時的設計；後續提交改採 `skills/<name>/SKILL.md` 的獨立技能結構。原 task 勾選與範例輸出不表示現在所有流程已通過測試，亦不代表正式環境部署結果。

目前請依以下入口工作：

- [專案 README](../../README.md)：實際 skill 清單與開發方式。
- [接手與已知限制](../../docs/HANDOFF.md)：目前交付、驗證與待辦。
- [K8s skill](../../skills/k8s-installer/SKILL.md)：目前工作流程；實際行為仍需對照 scripts。
- [開發規範](../../.github/agents/copilot-instructions.md)：獨立部署與程式風格。

保留原文以追溯決策演變；需要變更新的功能需求時，建立新的規格或更新對應 skill，勿改寫歷史紀錄使其看似從未變更。
