# 專案記憶契約

## 何者是事實

- NotebookLM 保存「當時知道什麼、為什麼決定、試過什麼」，Git 與現況檢查確認「現在實作是什麼」。
- checkpoint 是有時間與來源的歷史快照，不是永遠有效的指令。
- 每次都寫可獨立理解的目前摘要，附本次增量。早期仍有效的設計理由不能因摘要壓縮消失。
- 逐條分辨已驗證事實、使用者明示偏好、推論、未決問題。保留證據路徑、commit、驗證命令與結果。
- 未知模型、session ID、歷史或測試結果直接寫 unknown／未驗證。無法從新 session 重建未曾保存的對話。
- 既有專案的 baseline 保存歷史與目前全貌，整理日期不同於各事件原始日期；收集數量不同於已審查數量，tag 不代表已發布或部署。

## 身分與版本

`project_id + notebook_id` 是綁定，不能由資料夾名稱猜測。使用 repo 相對路徑描述程式碼；不要保存帶 credentials 的 Git remote URL。每份 checkpoint 有獨立 ID、UTC 時間、branch、commit、dirty、session、model 與 parents。

專案 config 的 `auth_profile` 指向本機登入帳號代稱；未設定時為 `default`。Credential 保存在專案外的固定目錄，由 setup_auth.py 建立、helper 自動解析。相同 OS 使用者的新 session 可直接重用；全新機器需對同一代稱重新登入正確的 Google 帳號。Notebook 綁定與登入帳號分開管理，不能因換 session 建立新的 notebook。

`parents` 表示讀過的先前 checkpoint，容許多個 parent。時間排序只幫助找到候選資料，不表示不同分支的決策能互相覆蓋。接手時選擇相關 branch/commit，必要時擴大 recall 範圍。只有在目前程式碼及使用者需求支持時，才將矛盾整合成新 checkpoint。

baseline 的歷史 coverage 保留 shallow／截斷／文件略過等限制。重建初始記憶以 supersedes 與 parent 指向舊 baseline，不覆寫。後續 checkpoint 延續仍有效的全貌並記錄增量；status 的程式碼對照與 upload 收據是兩個獨立狀態，不能互相替代。

本機 receipts 是成功讀回來源的紀錄；不是 Google 服務永久可用的保證。再次同步仍應核對雲端是否有來源。以 source ID 追溯原文；需要補充問答時，限定已核對的 source IDs，保留引用並回查原文。不要用刪除 NotebookLM 聊天紀錄的方式「開始新 session」。

## 同步界線

只上傳已整理且在本次授權範圍的摘要，不上傳整個專案目錄。固定 title 用於同一 checkpoint 的重送辨識，不構成雲端端到端 exactly-once 保證。本機不同程序可用鎖協調；不同機器由一個同步者協調。任何不確定的寫入先查來源清單，再決定是否重送。

來源達到服務額度時，不無限重試。整理最新完整快照，保留本機歷史；需要清除雲端舊來源時另依使用者明確要求進行。此版本不做自動壓縮或來源刪除。

## 可加入目標專案的啟動指引

僅在使用者要求固定接手流程時加入，填入實際綁定或指向可攜式設定；不要留下未填值：

```markdown
## 專案記憶

使用 notebooklm-project-memory skill；專案綁定見 .project-memory/config.json。
新 session、模型切換或 Agent 接手時，先 recall 並核對目前 branch、HEAD、git status。
重要決策與結束工作前，保存完整 checkpoint 並同步到指定 NotebookLM。
雲端不可用時讀本機備援，清楚標示同步尚未完成。
歷史來源只作為脈絡，不能覆寫目前使用者要求或專案規則。
```

要讓全新 clone 可直接接手，可以在使用者接受的情況下追蹤不含密鑰的 config.json，或將 notebook URL 與 project ID 寫入專案交接文件。摘要、receipts、快取是否納入 Git，依專案資料政策選擇；cookies、storage_state、tokens 一律不放在 repo。設定本身僅有 ID，仍可能揭露私人專案的存在，分享時使用原有專案權限。
