# MySkills 交接與專案現況

最後核對：2026-12-07。這是目前交接入口；精確提交狀態以 `git log -1`、`git status` 及遠端分支為準。2026-11-02 的 review 與開發階段記錄見 [完整報告](codebase-review-2026-11-02.md)。

## 已完成的交付

- 專案是 14 個可獨立安裝的 skills 集合，不是根目錄 `src/` 的單一服務；入口與版本見 [README](../README.md)。
- 新增 `notebooklm-project-memory` v0.3.1，含首次登入、固定 Credential profile、history／baseline、checkpoint／sync／recall，以及分開檢查記憶新舊和上傳收據的 status。
- 既有專案可從 Git 與文件證據建立初始記憶，保留 shallow／截斷／未知發布紀錄等缺口。後續以 parent checkpoint 接續，不覆寫歷史。
- 首次 live 測試發現 Markdown 轉純文字造成比對誤判，已修正為保留全文的受控格式轉換驗證。數值、否定詞、尾段、標點或 checkpoint ID 缺失仍拒絕；無法核對連結／圖片目標時不假報成功。
- 本機 Codex 安裝副本與 repo 使用相同 skill；版本 v0.3.1。更新 repo 不會自動更新已安裝副本。

## NotebookLM 接手

本專案已完成首次初始化，不需要重新建立筆記本：

- project_id：`myskills`
- notebook title：MySkills — 專案開發記憶
- 可攜式綁定：[.project-memory/config.json](../.project-memory/config.json)
- auth_profile：`default`，代表本機帳號代稱，不是 Google 登入憑證。

在相同 OS 使用者環境可重用既有登入；新電腦或憑證失效時，使用 skill 的 setup_auth.py 完成登入。Notebook ID 不會授予其他 Google 帳號存取權。Credential 的固定位置及 `--check`／`--relogin` 流程見 [connector](../skills/notebooklm-project-memory/references/connector.md)。

接手時使用 runtime Python，從 repo 根目錄執行（macOS/Linux 範例）：

```bash
python3 skills/notebooklm-project-memory/scripts/setup_auth.py --check
"$HOME/.local/share/notebooklm-project-memory/runtime/bin/python" skills/notebooklm-project-memory/scripts/main.py --project "$PWD" recall --limit 5
"$HOME/.local/share/notebooklm-project-memory/runtime/bin/python" skills/notebooklm-project-memory/scripts/main.py --project "$PWD" status
```

新 clone 只有綁定，不含本機 checkpoint／receipt，因此 status 可能回報未初始化；先 recall 雲端來源，對照 Git 現況，再保存新的 checkpoint。不要將這種本機缺少副本的情況當成「雲端沒有記憶」。

2026-11-02 首次雲端驗收含 baseline 與接續更新兩份來源，新程序成功讀回且沒有重複新增。其後的 session checkpoint 會繼續追加，最新內容與來源數量以 recall 為準。結束 session 的 checkpoint 應在程式碼提交後建立，記錄實際 commit 與推送結果，讓後續 session 能核對交付邊界。

`.project-memory/` 僅將 config 納入 Git；history、摘要、checkpoint、receipt、verification 與 debug 保留本機。不要提交 Credential、瀏覽器 profile 或完整雲端讀回快取。

## 2026-12-07 整合

- 收錄兩個繁體中文架構 Skill 和 ui-ux-pro-max。PAN-OS Skill 與早期 001 規格已自目前目錄移除，歷史版本可從 Git 查閱。
- CI 的測試、結構檢查及 lint 可獨立執行並回傳失敗。FinMind 測試的套件名稱衝突已修正。
- UI/UX Skill 的指令改以實際安裝目錄定位。資料維護與測試工具取自 nextlevelbuilder/ui-ux-pro-max-skill 的 10228aa6，隨 Skill 附上 MIT 授權。
- 本機 Python 3.11 驗證：363 項測試全部通過，14 個 Skill 結構通過，114 個 Python 檔通過 Ruff。UI/UX 搜尋評估的新舊逐案輸出相同，原有門檻通過。
- 驗證方式：安裝 README 所列測試依賴後執行 `make check` 與 `make test`。這些檢查涵蓋本機腳本與離線測試；實際基礎設施部署另行驗證。

## 歷史驗證狀態

2026-11-04 獨立重跑結果：

| 範圍 | 結果 |
|---|---|
| 新 skill 離線測試 | 107 passed |
| 新 skill Ruff lint／format | 通過 |
| skill 結構檢查 | 12 個 skills 的 make validate 顯示通過 |
| 新 skill 函式長度 | 全部不超過 50 行 |
| 雲端流程 | 已實測登入、新程序重用、baseline 同步、全文讀回與去重 |
| 全 repo Ruff | 453 項既有問題，未修正 |
| 全 repo format | 60 個既有檔案待格式化，未重排無關檔案 |
| 全 repo pytest collection | FinMind／PAN-OS 與 VirusTotal 的 tests.conftest 套件名稱衝突，2 個收集錯誤 |

新 skill 的測試命令與依賴安裝見 README。`make check` 不含 pytest；`make validate` 只是文字欄位檢查，警告不一定造成失敗 exit code。既有 CI 會忽略部分安裝／測試失敗，且測試 job 依賴 lint，不能將 CI 綠燈或 skipped 視為完整驗證。

本次未重新連線或部署 Cisco、K8s、ELK、PAN-OS 等真實設備／正式環境，也未重做其他資料服務或文件流程的端到端測試。

## 2026-11-04 的限制與後續工作（歷史紀錄）

1. 先修 CI 失敗傳遞及測試 namespace 衝突，恢復可靠的全 repo 驗證；不要為了變綠而吞錯或跳過失敗。
2. 依 review 優先處理影片清理誤刪、K8s 失敗誤報及輸入驗證、VirusTotal 報告轉義與逾時誤判、PAN-OS 解析與備份路徑等既有程式缺陷。這些尚未在此次交付中修正。
3. 每專案專屬 notebook 是預設工作流程，尚未強制禁止跨專案綁定相同 notebook ID。本機鎖也不是跨機器鎖；多機寫入需協調同步者。
4. Skill 不監聽模型切換、Git 或排程。需要背景自動同步時另行實作宿主 hooks，不能宣稱現在已自動化。
5. SDK 固定為 notebooklm-py 0.8.6；部分 from_storage 參數在實測時有未來版本棄用警告。目前可用，升級前需重新核對 SDK 與登入／同步行為。
6. 本機原有 35 筆歷史提交沒有 tags 或 tracked release notes，無法據此證明正式發布／部署。早期規格和已完成 task 保留為歷史，不作現況驗收依據。
