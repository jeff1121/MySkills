# 既有專案的歷史初始化與持續對照

讀取時機：專案已開發／發布多個版本，現在第一次導入專案記憶；或使用者明確要求補齊過往脈絡。此流程建立歷史 baseline，`init` 本身只做 notebook 綁定。

## 1. 盤點可用證據

先確認目標專案根目錄、目前工作的分支與希望回溯的範圍。既有 `.project-memory/config.json` 要沿用；已綁定時先 recall，確認雲端是否已有 baseline，不能因換機或本機 checkpoints 空白而重做同一初始化。

不需要先登入或建立 notebook，就能收集本機證據：

```bash
python <skill-dir>/scripts/main.py --project <repo-root> history
```

回傳 `report_path` 指向 `.project-memory/history/<id>.json`，其中包含：

- HEAD、branch、dirty、tracked 文件／工作樹／tags 指紋。
- 目前 HEAD 可達的 commit hash、父節點、日期與 subject。
- 本機 tags 的對應 commit 與是否可從 HEAD 回溯；包含 annotated／lightweight tags。
- tracked README、CHANGELOG、規格、ADR、架構／任務／交接文件等的路徑、大小與 SHA-256，不含文件全文。
- 收集範圍、總數、上限、shallow 狀態、略過文件與其他缺口。

預設最多收集 500 commits、100 tags；可提高 `--max-commits`、`--max-tags`。達上限不是完整歷史，不能隱去 truncated 標記。Shallow clone 的「總數」也只是本機可見數；如果使用者需要完整歷程，另依可用連線與既有授權取得缺少歷史，再重收。helper 不自動 fetch、checkout、讀 remote URL 或呼叫 NotebookLM。

Untracked 文件、submodule 內部、超過 5 MiB 的文件、symlink 文件不納入文件內容盤點；報告會標示範圍限制。需要它們時由 Agent 針對相關且可讀取的資料補查並註明來源，不直接無差別上傳。Tracked 工作檔變更會在本機計算雜湊，協助偵測收集後的變動；不會把 diff／原始檔內容放進報告。這不是秘密偵測器，上傳前仍需檢閱整理出的摘要。

## 2. 重建值得保留的歷程

收集器只產生證據索引，Agent 必須實際閱讀相關文件與重要變更，才能撰寫記憶。不要把「收集了 500 筆」寫成「已審查 500 筆」。

優先調查：

1. 現在的產品目標、使用者、成功條件與不在範圍的事項。
2. 主要模組、資料流、部署方式與關鍵限制。
3. 起始設計、重大改版、資料遷移、相容性變化與重要 bug 修復。
4. 已有證據的選型理由、被放棄的做法、踩坑與驗證結果。
5. 仍有效的決策、已撤銷的決策、已知缺陷與下一步。

Git commit 說明是線索，重要結論需對照對應 revision 的文件或差異，不能只看標題猜原因。舊版本的文件描述不代表現在仍有效。用 tag／日期／commit 表明事件發生於何時；baseline 的建立時間是整理時間。

如果 release notes、PR、issues、設計討論或部署紀錄在外部服務，使用現有工具讀取與任務相關且有權限的內容；缺少連線就列為缺口。沒有記錄的舊聊天與當年動機不可還原成確定事實。

**版本標記不等於已發布**：Git tag 或版本號只能證明標記存在。有發布紀錄才寫已發布，有部署證據才寫該環境已部署。執行中的正式環境狀態也不能由本機 HEAD 推定；不為了補記憶而改動正式環境。

## 3. 整理初始記憶

使用 [baseline-template.md](../assets/baseline-template.md)，撰寫可獨立理解的完整現況與重要歷程。每個重要決策附相對文件路徑／revision／commit 或外部來源；區分事實、使用者陳述、推論、待確認事項。

歷史很長時以重大里程碑壓縮，保留「何時、變了什麼、為什麼、對現在的影響」。不要貼全部 Git log 或把每個 commit 變成 NotebookLM source。保留尚未解決的矛盾與未覆蓋時段；摘要不能以文字流暢取代證據。

Agent 檢閱後，先綁定專案專屬 notebook，再保存 baseline：

```bash
python <skill-dir>/scripts/main.py --project <repo-root> init --project-id <slug> --notebook-id <id> --auth-profile default
python <skill-dir>/scripts/main.py --project <repo-root> baseline --file <reviewed-baseline.md> --history <report-path>
```

這個 baseline 命令只寫本機。它會核對報告是否屬於目標專案、收集後的 snapshot 是否仍相符，並附上 coverage／缺口與報告雜湊。過期時重收 history，重新檢查摘要中受影響部分，再保存。不要只更換 report 路徑而不核對摘要。

同一專案本機已有 baseline 時，重跑會拒絕。後續通常使用 checkpoint；若使用者要求重新整理全部歷史，用 `baseline --supersedes <舊-baseline-id>` 建立新版本，保留舊 baseline 並建立 parent 關係。這是本機保護，跨 clone 仍須先 recall 核對雲端。

沒有 Git 或尚無 commit 的專案，可由 Agent 根據文件以一般 checkpoint 建立初始摘要，明示沒有 Git 歷史；不要假裝 history 命令已回溯版本。

## 4. 寫入 notebook 並驗證接手

使用者已要求將歷史初始化到指定 NotebookLM，就涵蓋已檢閱 baseline 的上傳。依既有 sync 流程先預覽、再上傳並讀回；不用重新要求同一授權。

```bash
python <skill-dir>/scripts/main.py --project <repo-root> --dry-run sync
python <skill-dir>/scripts/main.py --project <repo-root> --yes sync
python <skill-dir>/scripts/main.py --project <repo-root> recall --limit 5
```

以新程序核對讀回的 source 是否保留：專案目標、現在架構、重大里程碑、有效決策、缺口、下一步，以及 baseline checkpoint ID／Git provenance。receipt 產生才稱為已同步；完成驗收前不要聲稱未驗證的內容已建立。

## 5. 後續保持接近實況

後續 session 先 recall，再做本機狀態對照：

```bash
python <skill-dir>/scripts/main.py --project <repo-root> status
```

它分開回報：

| 欄位 | 代表什麼 |
|---|---|
| `memory.state = matches_recorded_snapshot` | 本機指紋與最近同分支 checkpoint 相符，而且兩者均 clean；仍不是對摘要語意或正式環境的證明。 |
| `outdated` | 有新 commit、文件、tag 或其他 snapshot 差異，需核對／更新記憶。 |
| `needs_review` | 現在或當時有未提交變更，即使指紋相符仍需 Agent 核對。 |
| `unknown` | 舊 checkpoint 沒有新格式指紋，無法自動比較。 |
| `no_checkpoint_for_branch` / `not_initialized` | 尚無目前分支的記憶／尚無本機 checkpoint；若換機先 recall。 |
| `upload.state = last_verified` | 本機存在匹配的成功同步收據，並附驗證時間；此 status 命令沒有即時查詢雲端。 |
| `not_synced` / `pending` / `receipt_mismatch` | 尚未同步、先前結果待核對或收據與內容不符。 |

對新 commit 核對自上一個相關 checkpoint 以來的變更；對 divergence／rewind／找不到舊 commit，不自動套用線性增量。新增版本、架構決策、重要修正或工作交接時，建立一般 checkpoint：保留仍有效的專案全貌，補上此次進展與決策變化，再同步。

歷史補齊只做第一次或明確重建；後續不必反覆讀全部歷史。skill 不會自動監聽 Git、模型切換或背景排程，需由 Agent 在這些時機執行；需要自動化時另整合宿主支援的 hook。
