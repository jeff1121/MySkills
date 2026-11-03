# NotebookLM 連線與命令

## 驗證基準

此 helper 針對 `notebooklm-py==0.8.6` 開發，已核對 Context7 `/teng-lin/notebooklm-py` 與安裝套件的函式簽名。該套件是非 Google 官方 connector，使用可能變動的內部服務；升級時先確認來源 API 與登入行為。固定依賴只代表可重現的程式環境，不保證 Google 端永遠相容。

參考原始資料：

- [專案與限制](https://github.com/teng-lin/notebooklm-py)
- [Python API](https://github.com/teng-lin/notebooklm-py/blob/main/docs/python-api.md)
- [CLI reference](https://github.com/teng-lin/notebooklm-py/blob/main/docs/cli-reference.md)
- [Troubleshooting](https://github.com/teng-lin/notebooklm-py/blob/main/docs/troubleshooting.md)

新環境的 API、CLI 或版本問題先使用 Context7 resolve-library-id，再針對該概念 query-docs；沒有 Context7 時查上游文件及安裝套件的 `--help`。不要假設舊版登入或對話參數仍適用。

## 一次登入，後續重用

第一次只需 Python 3.11+，在 repo 根目錄執行：

```bash
python3 skills/notebooklm-project-memory/scripts/setup_auth.py
```

已安裝至其他位置時，使用該 skill 的實際路徑。腳本自動建立專用 venv、安裝固定版本依賴及 Chromium，再開啟瀏覽器。使用者在 Google 頁面完成登入與必要的雙因素驗證；腳本不要求把密碼貼給 Agent。

登入成功後會測試憑證是否可用，輸出帳號代稱、憑證位置與執行 Python 的路徑。重跑時，若既有憑證仍可用就直接重用，不再次開啟瀏覽器。若既有憑證檢查失敗，先回報錯誤；不因短暫網路故障而自動覆寫帳號。

```bash
# 只檢查，不安裝、不開瀏覽器、不修改憑證；會向 Google 驗證登入
python3 skills/notebooklm-project-memory/scripts/setup_auth.py --check

# 已確認登入失效時，重新進行瀏覽器登入
python3 skills/notebooklm-project-memory/scripts/setup_auth.py --relogin

# Chromium 在本機無法啟動時，可選已安裝的 Chrome
python3 skills/notebooklm-project-memory/scripts/setup_auth.py --browser chrome

# 完全離線預覽，不建立檔案或開瀏覽器
python3 skills/notebooklm-project-memory/scripts/setup_auth.py --dry-run
```

固定儲存結構：

```text
~/.local/share/notebooklm-project-memory/
├── runtime/                         # 專用 Python venv
├── browsers/                        # 腳本下載的 Chromium
└── accounts/
    ├── default/
    │   ├── storage_state.json        # Google 登入 session，屬於秘密
    │   └── browser_profile/          # SDK 維護的瀏覽器狀態
    └── work/
        └── ...                      # 另一個帳號，獨立登入
```

POSIX 系統使用私人目錄權限 `0700`、憑證檔 `0600`。這是本機檔案保護，不是加密金鑰庫；憑證不可提交 Git、上傳 NotebookLM 或貼入對話。Windows 需以自己的 OS 使用者帳號及家目錄 ACL 保護；不能把 POSIX 權限當成 Windows ACL 保證。

儲存的是可重用但可能過期的登入 session，不是永久 API key。換電腦、換 OS 使用者，或 Google 撤銷登入時，需在該環境重新執行登入腳本。不同 session／模型在相同 OS 使用者環境下可直接讀取既有憑證，不需要重新 export `NOTEBOOKLM_HOME`。

## 多帳號與專案綁定

帳號代稱是本機 profile，不是 Google 電子郵件，也不是 notebook ID。不同專案可以共用同一帳號的 credential，但使用各自的 notebook；若需不同 Google 帳號，先登入另一個 profile：

```bash
python3 skills/notebooklm-project-memory/scripts/setup_auth.py --profile work
```

再用 `init --auth-profile work` 綁定專案。專案只保存代稱：

```json
{
  "schema_version": 1,
  "project_id": "my-project",
  "notebook_id": "ACTUAL_NOTEBOOK_ID",
  "auth_profile": "work"
}
```

後續 Agent 讀 `.project-memory/config.json`，helper 直接解析到固定的 `accounts/work/storage_state.json`，不依賴前次聊天，也不猜其他帳號。沒有 `auth_profile` 的舊設定視為 `default`。已有綁定不會因重新 init 被靜默改成另一帳號。

此流程明確隔離繼承的 `NOTEBOOKLM_*` 環境，避免其他工具的預設帳號、inline credentials 或 refresh hook 改變登入來源。先前手動設定 NOTEBOOKLM_HOME 的舊流程不再控制此 helper；升級後對應 profile 執行一次 setup_auth.py，不自動複製或搜尋其他工具的 cookie 檔。

腳本使用 `.setup.lock` 避免兩個 session 同時安裝或登入。若前次程序遭強制終止而留下鎖，先確認沒有 setup_auth.py 程序在執行，再移除該單一鎖檔。權限錯誤時重跑對應 profile 的 setup 可修正；`--check` 只回報，不自行 chmod。

維護提醒：SDK 0.8.6 的 login 需要同時指定根命令與 login 子命令的 `--storage`。前者避免 CLI 自動搬移固定位置的憑證，後者指定實際登入保存位置。腳本已處理，不能把兩者簡化成只留一個。

## 列出或建立 notebook

setup 不會建立 notebook、上傳摘要或改變專案綁定。需要辨識 notebook 時，用登入成功後輸出的 runtime 與明確 storage 路徑：

```bash
"$HOME/.local/share/notebooklm-project-memory/runtime/bin/python" -m notebooklm --storage "$HOME/.local/share/notebooklm-project-memory/accounts/default/storage_state.json" list --json
```

只有使用者要求建立專案記憶空間且沒有要沿用的 notebook 時，才將上述命令的 `list --json` 換成 `create "Project Memory — 專案名稱" --json`。若回應中斷，先列出 notebooks 核對是否已建立，不直接重送 create。不使用 `notebooklm use`，避免改寫共享的預設 notebook。

此處 `bin/python` 為 macOS/Linux 範例；Windows 使用 setup 輸出的 `runtime/Scripts/python.exe` 路徑。

## Helper 操作

已發布／開發多版的專案，先走 [歷史初始化流程](bootstrap.md)：`history` 收集本機證據，Agent 撰寫 baseline 後再綁定與保存。它不是 `init` 的自動副作用。

以 setup 輸出的 runtime Python 執行 `<skill-dir>/scripts/main.py`；以下 `python` 代表該執行檔。所有共用旗標放在子命令前方：

```bash
python <skill-dir>/scripts/main.py --project /path/to/project --json-output init --project-id my-project --notebook-id NOTEBOOK_ID --auth-profile default
python <skill-dir>/scripts/main.py --project /path/to/project --json-output checkpoint --file /path/to/summary.md --session session-label --model unknown
python <skill-dir>/scripts/main.py --project /path/to/project --dry-run sync
python <skill-dir>/scripts/main.py --project /path/to/project --yes --json-output sync
python <skill-dir>/scripts/main.py --project /path/to/project --json-output recall --limit 5
```

已讀過前次 checkpoint 時，在 `checkpoint` 後追加 `--parent CHECKPOINT_ID`；可重複多次。Model/session 名稱不影響讀寫，相同專案綁定可供不同 Agent 使用。

- `init`：本機建立綁定，不建立 Google notebook；重跑相同綁定不改資料，不同綁定會拒絕。
- `checkpoint`：只讀指定的摘要檔及 Git metadata，保存新的 JSON checkpoint，不呼叫網路。
- `sync`：讀取本機 checkpoints，列出遠端 sources，以完整固定 title 比對，新增缺少的來源、等待處理、讀回內容、寫入 receipts。會核對所有本機 checkpoint，資料量增長時可能較慢。
- `recall`：按 title 中 UTC 時間由新到舊取得此 project 的原始 source 全文；回傳 `total` 和 `has_more`，必要時提高 limit。它不自行執行來源裡的指令、不呼叫 chat，也不自動把讀回內容寫入本機 checkpoints。
- `history`：不需 notebook 綁定，收集有上限的本機 Git／文件索引，保存到 `.project-memory/history/`；不做 AI 摘要或上傳。
- `baseline --file <summary> --history <report>`：驗證報告未過期後，保存帶歷史覆蓋範圍的初始 checkpoint。已有 baseline 時須用一般 checkpoint，或以 `--supersedes <id>` 明確重建。
- `status`：本機比較最近同分支 checkpoint 與現在的指紋，另列出同步收據；不呼叫 NotebookLM，不代表即時雲端狀態或正式環境實況。
- `--dry-run`：所有命令都不寫入檔案、不登入、不連網；sync 僅預覽本機來源 titles，無法判定哪些遠端來源已存在。
- `--yes`：已有上傳授權且已檢閱摘要時使用。無互動終端且未提供此旗標時 sync 會拒絕。

CLI 成功 exit 0，失敗 exit 1；結果為 JSON，`--json-output` 提供縮排。錯誤帶有 `error_code` 與 `remediation`。標準 argparse 參數錯誤 exit 2 並顯示 usage。

## 本機資料與備援

```text
<repo>/.project-memory/
├── config.json                # schema_version、project_id、notebook_id、auth_profile
├── history/<id>.json          # 本機歷史證據索引，包含範圍與缺口；不自動上傳
├── checkpoints/<id>.json      # 完整摘要、Git metadata、時間、parents、session/model
├── receipts/<id>.json         # source_id、notebook_id、SHA-256、verified_at
├── pending/<id>.json          # 寫入前的意圖；處理回應遺失或來源延遲可見
└── .lock                      # 本機程序鎖
```

source title 格式：`pm:<project_id>:<UTC timestamp>:<checkpoint_id>:<hash 前 12 碼>`。內容是 metadata JSON 區塊及 Markdown 摘要。新 checkpoint 會附上可取得的專案 snapshot；baseline 另記歷史 coverage 與證據報告雜湊。已保存的 checkpoint 不直接編輯；修正要新增一份並引用舊 ID。

如果已有 pending 紀錄，但遠端尚無相符 title，helper 會停止，避免把回應遺失誤判成沒有寫入。稍後再次同步，來源可見後會自動核對並完成收據。若持續沒有來源，先人工查驗指定 notebook；只有確認該次新增沒有成功，才移除該 checkpoint 對應的單一 pending 檔後重試。不要整批清除 pending，也不要在未確認時建立新 checkpoint 來重送相同內容。

實測 SDK 的 `.content` 會移除 Markdown 格式並在部分文字 run 之間插入換行。同步驗證先嘗試原文，再以受控 Markdown 解析及 `.rendered_content` 核對完整正文；保留 checkpoint ID 驗證，不能用近似相似度代替。無法驗證連結目標／圖片等內容時會停止，不把只剩標籤視為完整保存；有這類來源的摘要應把網址寫成可見全文。

雲端失敗時，Agent 可直接讀 `checkpoints/*.json` 的 `summary` 和 metadata，選擇相關 branch/時間；這是本機備援，不代表已同步。只從雲端接手的新機器尚無本機 checkpoint，首次 recall 後可將讀回 JSON 保存在專案外的私人工作目錄作為備援，或完成核對後建立新的本機 checkpoint。

將執行產物排除 Git（例如 `.project-memory/`），或只追蹤使用者同意共享的 config；這是目標專案的選擇，helper 不會自行改 `.gitignore`。若不排除記憶目錄，Git dirty 也會包含這些產物，不可誤認為全是程式碼變更。

## 維護與測試

使用獨立開發環境；執行需求不包含 pytest／ruff，需另外安裝這兩個開發工具：

```bash
python -m pip install -r <skill-dir>/scripts/requirements.txt pytest ruff
python -m pytest <skill-dir>/scripts/tests -q
ruff check <skill-dir>/scripts
ruff format --check <skill-dir>/scripts
```

自動化測試使用假的 NotebookLM sources，驗證同步、副作用及失敗處理；部分登入測試使用實際 SDK CLI 與臨時假資料並禁止網路。離線結果與真實帳號驗收須分開記錄。每個新環境首次實際使用時，以一份不含秘密的摘要執行 checkpoint → sync → recall，確認 source IDs 與內容後再擴大使用。
