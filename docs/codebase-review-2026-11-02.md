# MySkills codebase review 與新 skill 交付紀錄

初次 review 日期：2026-11-02；現況核對更新：2026-11-04。既有程式 review 基準：`8dc2ab7`；初次 review 開始時 working tree 乾淨。範圍是 skill 集合的結構與主要執行路徑，不是分支 diff review。以下既有程式問題只記錄，未在本次新增 skill 的變更中修正。

**最新狀態**：NotebookLM skill 為 v0.3.1，107 項離線測試於 2026-11-04 重跑通過；首次真實登入、同步、新程序讀回與去重已驗收。2026-11-02 首次驗收有 baseline 與接續更新兩份來源，後續記憶會追加，來源數量以 recall 為準。最新接手資訊見 [HANDOFF.md](HANDOFF.md)。下方 v0.1／v0.2／v0.3 的測試數量與未驗證事項是各階段當時狀態，不代表現在仍未完成雲端驗證。

## 專案理解

這是可獨立安裝的 AI Agent skills monorepo，不是單一服務。入口為各目錄的 SKILL.md；工作由 Agent 指引、參考文件與 Python／shell／JavaScript helper 組成。根目錄提供 Ruff、pytest、Makefile、GitHub Actions；`.specify/` 與 `specs/001-skill-framework/` 保存治理與早期規格。

- Cisco、K8s、ELK：Python CLI 與 SSH 編排、命令生成、設定與資料模型。
- PAN-OS：內嵌 Python 子專案，含 CLI、HTTP/MCP、Pydantic models、local/S3 storage。
- VirusTotal：Click CLI、requests API client、分析模型與 Jinja/WeasyPrint 報告。
- FinMind：獨立 MCP 子專案，資料集查詢、pandas 分析、API client 與 Docker。
- PDF／PPTX：文件處理 scripts、OOXML 工具與格式參考。
- video-downloader／webapp-testing：下載與清理 shell、Playwright 測試輔助。
- canvas-design：設計指引與字型資源。
- docs/deploy.sh 與 wordpress YAML：Kubernetes 測試部署附件，不是 skill 執行入口。

新 skill 沿用獨立資料夾與自足 helper，沒有跨 skill imports。

## 既有問題

P1 代表應優先修正的資料破壞、安全或主要功能誤判；P2 代表功能正確性與驗證可靠性問題。行號對應 review 基準，未變更既有檔案。

| 優先序 | 位置 | 問題、影響與建議 |
|---|---|---|
| P1 | [cleanup_temp.sh:58](../skills/video-downloader/scripts/cleanup_temp.sh#L58) | `${base_no_ext}.f*` 過度匹配。下載 `demo.mp4` 後，即使沒有 `--clean-originals`，也會刪除既有 `demo.family-photo.jpg`。離線重現；應只刪除本次 manifest 記錄或專用暫存目錄的檔案。 |
| P1 | [reporter.py:31](../skills/VirusTotal/scripts/reporter.py#L31) | `select_autoescape(["html", "xml"])` 未涵蓋 `report.html.j2`，目標欄位 HTML 可原樣進報告。離線重現 script tag 未轉義；應啟用 autoescape 並檢查連結 scheme。 |
| P1 | [analyzer.py:48](../skills/VirusTotal/scripts/analyzer.py#L48) | `stats.total` 包含 timeout，所有引擎逾時仍判 harmless／安全。離線 `AnalysisStats(timeout=30)` 重現；無有效結果應為 unknown。 |
| P1 | [cluster_scripts.py:94](../skills/k8s-installer/scripts/commands/cluster_scripts.py#L94) | join 失敗後最後的 echo 成功，使整段 shell 回傳 0；installer 只看 exit code。以 `false` 代替 join 安全重現。應 fail-fast 並核對節點實況；其他生成腳本也有類似結構。 |
| P1 | [cluster_scripts.py:24](../skills/k8s-installer/scripts/commands/cluster_scripts.py#L24)、[models.py:53](../skills/k8s-installer/scripts/models.py#L53) | 網路參數未驗證即插入 shell；CIDR 中的分號可插入命令，雙引號中的 `$()` 仍會展開。以無害字串通過 validate 並進入命令生成重現。應驗證 CIDR／IP 範圍、可靠 quoting、控制 heredoc 展開。 |
| P1 | [models.py:116](../skills/pa-ngfw-manager/scripts/paloalto-ngfw-agent-skills/src/pa_agent/models.py#L116)、[policy.py:50](../skills/pa-ngfw-manager/scripts/paloalto-ngfw-agent-skills/src/pa_agent/skills/policy.py#L50) | PAN-OS XML 缺可選 disabled／description 會拋 AttributeError，規則被略過但結果仍 ok。離線 XML 重現；應使用安全預設且回報解析失敗。 |
| P2 | [ci.yml:89](../.github/workflows/ci.yml#L89) | `pytest ... || true` 吞掉測試與收集失敗；依賴安裝也忽略失敗。CI 綠燈不能代表測試通過。應傳遞 exit code，必要時分 skill 執行。 |
| P2 | [local.py:140](../skills/pa-ngfw-manager/scripts/paloalto-ngfw-agent-skills/src/pa_agent/storage/local.py#L140) | 備份 filename 未限制 `../`、絕對路徑或 symlink；read／delete 可越出 backup root。臨時目錄 fixture 重現 read 越界。應 resolve 後確認 containment 並限制允許名稱。 |
| P2 | [analysis.py:293](../skills/finmind/FinMind-McpServer/src/finmind_mcp/tools/analysis.py#L293) | 連續上漲的平均跌幅為零，被替換成 NaN，RSI 誤判中性且產生非有限 JSON 數值。價格 1..20 離線重現；有漲無跌應為 100，另定無漲跌規則。 |
| P2 | [with_server.py:72](../skills/webapp-testing/scripts/with_server.py#L72) | stdout/stderr 設為 PIPE 卻不消費，log 填滿後子程序可能阻塞。靜態確認；應持續讀取、寫入檔案或繼承輸出。 |
| P2 | [pyproject.toml:47](../pyproject.toml#L47)、[Makefile:16](../Makefile#L16) | 根目錄 pytest 一次收集多個名為 `tests` 的套件，產生 `tests.conftest` ImportPathMismatchError。實際 collect-only 得到 FinMind 與 PAN-OS 兩個錯誤。應使用獨立測試環境或修正 namespace／import mode 並驗證。 |

初次 review 發現 README 漏列 VirusTotal、版本不完整，以及 Copilot 指引保留早期 `src/` 與未填指令；這些文件問題已於 2026-11-04 校正。早期 specs 加上歷史標記與現況入口，保留原設計。上表的程式缺陷仍未修正。

補充檢視測試部署附件，另有兩項使用風險（僅靜態檢查，沒有部署或刪除任何資源）：

- [deploy.sh:69](deploy.sh#L69) 的 `delete` 對完整模板執行刪除，包含 Namespace 和 PVC。若 NAMESPACE 指向共用空間，會連帶刪除其他工作負載；資料是否被回收取決於儲存設定。使用說明只稱「刪除 WordPress 部署」，應明示刪除範圍，將 namespace／資料清理分成獨立選項。
- [wordpress.yml:19](wordpress.yml#L19) 的已追蹤靜態 YAML 含非空固定資料庫憑證，並提供直接 apply 範例；未確認是否曾用於真實環境。應引導使用模板與外部 Secret，避免部署固定憑證；報告未複製憑證值。

## 驗證與限制

- VirusTotal：44 passed、1 skipped（PDF renderer）。
- FinMind：指定自身 src 到 PYTHONPATH 後，21 passed。
- PDF bounding-box：10 passed。
- 根目錄 `python3 -m pytest skills/ --collect-only -q`：2 個既有 ImportPathMismatchError，未宣稱全套測試通過。
- `ruff check skills/ --statistics`：453 個既有錯誤；`ruff format --check skills/`：60 個既有檔案需格式化。新 skill 另行檢查。
- `make validate`：全部 skills 顯示通過；此檢查主要驗證文字欄位與章節，不證明執行行為正確。
- 未連線真實 Cisco／Linux／Kubernetes／PAN-OS，未呼叫真實 VirusTotal／FinMind API，未實際下載影片。PDF／PPTX 未完成文件端到端驗證。
- 此 review 包含各主要子系統的靜態檢查與針對性 fixture，不能視為每個檔案／每條流程的完整安全稽核。

## v0.1 初版開發紀錄

新增 [notebooklm-project-memory](../skills/notebooklm-project-memory/SKILL.md)，提供明確 notebook 綁定、含 Git provenance 的 checkpoint、同步與來源全文 recall；本機保留摘要與 receipt，不依賴上一個 session 的聊天狀態。Context7 與隔離安裝的 notebooklm-py 0.8.6 用於核對 SDK。

設計選擇：

- 保存可獨立理解的現況摘要與重要歷程，不上傳整個 repo。
- 原始 source 讀取讓 Agent 能核對 branch／commit／決策，不把 NotebookLM 問答當成唯一事實。
- 固定 title、pending journal、讀回驗證與本機鎖處理重跑及中斷；不聲稱跨機器 exactly-once。
- 已同步 checkpoint 的內容變動應拒絕，用新 checkpoint 記錄修正。
- 不自動刪除來源、改寫其他專案的規則或監聽模型切換。

初版當時的 26 項離線測試全部通過，Ruff lint、format、YAML、引用路徑與函式長度檢查通過。測試使用 fake NotebookLM client，不需要帳號；包含去重、處理逾時、來源延遲可見、已同步內容變動與確認期間併發寫入。該階段尚未執行真實帳號的 checkpoint → sync → recall，也未上傳 repo 摘要；後續 live 驗收結果見 v0.3.1 紀錄。

Skill Creator 的 quick_validate 只接受部分 frontmatter keys，會拒絕本 repo 要求的頂層 `version`。本次保留 repo 規範，以 `make validate`、YAML/連結檢查、腳本 lint 與行為測試驗證，未宣稱該 quick_validate 通過。

## v0.2.0 登入與憑證重用

後續新增 setup_auth.py，提供一次環境準備與瀏覽器登入、只讀憑證檢查及明確重新登入。憑證固定保存於使用者家目錄的帳號專用路徑，專案 config 只保存 auth_profile；新 session 的 helper 直接解析同一路徑，不依賴先前環境變數。SDK login 同時帶根命令與子命令的 storage 參數，避免 CLI migration 搬動舊憑證。

更新後合計 65 項離線測試通過，Ruff lint／format 與 make validate 通過。包括以實際 SDK CLI 和臨時假資料驗證中止登入不搬移憑證、passive check 不修改檔案；測試禁止外部網路。沒有讀取真實 cookies、替使用者登入或執行雲端資料同步。

其後另依使用者要求實測首次設定：使用者在瀏覽器完成 Google 登入，default profile 保存成功；以全新程序執行 --check 回報 valid，目錄／檔案權限分別為 0700／0600。這段實測只驗證登入與憑證重用，尚未建立 notebook 或上傳專案摘要。

## v0.3.0 歷史初始化與後續對照

新增 history／baseline／status，讓已開發多版的專案先收集本機 Git 與文件證據，由 Agent 整理目標、架構、里程碑、有效決策與缺口，再保存初始記憶。Baseline 保存前核對證據快照；重建以 supersedes／parent 保留修訂關係。Status 分開回報專案指紋差異與過去的上傳收據，不把曾同步視為內容仍然正確。

更新後 96 項離線測試通過，Ruff lint／format 與 make validate 通過。真實 MySkills repo 的離線 history 預覽涵蓋本機 HEAD 可達的 35 commits 與 30 份 tracked 文件索引；本機沒有 tags 或 tracked changelog／release notes，已明確列為歷程證據缺口，未據此捏造發布紀錄。這個版本驗證未建立或上傳雲端 baseline。

## v0.3.1 首次雲端實測與讀回驗證修正

依使用者明確呼叫已安裝 skill，在 MySkills 建立專屬 NotebookLM，整理上述歷史與本次工作內容作為 baseline。第一次上傳後驗證拒絕，原因是 SDK 的 legacy content 會移除 Markdown 並在文字 run 之間插入換行；來源並未因該錯誤被刪除或重複新增。

修正方式保留原文比對，另以受控 Markdown parser 與 SDK rendered_content 核對完整正文；保留全部文字、數值、程式碼與標點及 checkpoint ID 驗證，沒有使用相似度或任意字元刪除。連結／圖片目標無法驗證時仍拒絕。新增 11 項回歸測試後，全 skill 共 107 項離線測試通過，Ruff lint／format 通過。

v0.3.1 已更新到已安裝的 Codex skill。重跑原 checkpoint 後完成 ready／讀回驗證並寫入 receipt；來源沿用第一次建立的同一 source ID。Notebook 綁定、來源 ID 與本次執行產物保存在 .project-memory/，Credential 持續在專案外。

## 2026-11-04 文件與交接整理

重新確認 107 項新 skill 測試、lint／format、12 個 skills 的結構檢查與安裝副本一致性。全 repo 仍有 453 項 lint 問題、60 個待格式化檔案及兩個 pytest collection 衝突，未隱去或將其當成通過。

補齊 README 的 12 個 skills、實際版本與開發／驗證方式；移除未驗證的通用安裝命令；更新 Copilot 指引與新 skill 測試文件清單。新增根目錄 AGENTS.md 與 docs/HANDOFF.md，明確區分目前行為與歷史規格。Git 僅納入 .project-memory/config.json，其餘記憶執行產物與認證資料排除。
