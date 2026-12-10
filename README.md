# MySkills - AI Agent Skills

這是一個 AI Agent Skills 集合，可安裝到 Claude CLI、Codex CLI、Copilot CLI 等 AI 工具中使用。

目前有 **15 個獨立 skills**。接續開發先讀 [交接與現況](docs/HANDOFF.md)；既有程式問題與驗證範圍見 [Codebase review](docs/codebase-review-2026-11-02.md)。

## 什麼是 Skill？

Skill 是一份 `SKILL.md` 文件，定義了 AI Agent 應如何執行特定任務。當使用者提出相關需求時，AI 會讀取 SKILL.md 並依照其中的指示完成工作。

## 專案結構

```
MySkills/
├── skills/                   # 各 Skill 獨立目錄
│   └── <skill-name>/
│       ├── SKILL.md          # Skill 定義（必要）
│       ├── references/       # 參考文件（選用）
│       └── scripts/          # 執行腳本（選用）
├── .github/
│   ├── agents/               # Copilot Agent 定義（speckit）
│   ├── prompts/              # Copilot Prompt 定義
│   ├── workflows/            # GitHub Actions CI
│   └── ISSUE_TEMPLATE/       # Issue 模板
├── .specify/                 # 專案治理（templates、scripts、constitution）
├── docs/                     # Review、交接文件與測試部署附件
├── .project-memory/config.json # MySkills NotebookLM 綁定（不含憑證）
├── AGENTS.md                 # Agent 接手與開發指引
├── pyproject.toml            # 統一 lint/test 設定
└── Makefile                  # 開發命令
```

## 安裝到 AI CLI

每個 skill 可獨立安裝：將整個 `skills/<skill-name>/` 複製到目標 Agent 支援的 skills 目錄，包含其 scripts、references 與 assets。`.github/agents/` 內的 Agent 定義不是 skill 安裝目錄。

此專案的 NotebookLM skill 已在本機安裝到 `~/.codex/skills/notebooklm-project-memory/`。Repo 是開發來源；修改 repo 後需要另外同步安裝副本。其他 Agent 的安裝位置依其環境設定處理，不假設通用的安裝 CLI。

## 使用方式

安裝後，直接對 AI 說：

> 「幫我安裝 K8S 叢集」

AI 會讀取 SKILL.md，然後：
1. 收集必要的節點連線資訊
2. 依照 Execution Workflow 逐步執行
3. 回報安裝進度與結果

## 可用的 Skills

| Skill | 版本 | 說明 |
|-------|------|------|
| [canvas-design](skills/canvas-design/SKILL.md) | 0.1.0 | 設計哲學驅動的視覺藝術創作（海報、資訊圖表、封面） |
| [cisco-configer](skills/cisco-configer/SKILL.md) | 0.1.0 | 透過 SSH 連線 Cisco 網路設備（IOS/NX-OS/ASA/IOS-XR）查詢與設定 |
| [codebase-design](skills/codebase-design/SKILL.md) | 0.1.0 | 深模組設計詞彙、介面比較與測試策略 |
| [improve-codebase-architecture](skills/improve-codebase-architecture/SKILL.md) | 0.1.0 | 以 HTML 圖解審查架構並討論改善方案 |
| [ui-ux-pro-max](skills/ui-ux-pro-max/SKILL.md) | 0.1.0 | 搜尋本機 UI/UX 設計資料，產生設計系統建議 |
| [unslop](skills/unslop/SKILL.md) | 0.1.0 | 把 vibe coding 產出、有 AI 味的介面改造成有個性的設計（繁體中文翻譯，CC BY 4.0；不含上游 scripts） |
| [elk-installer](skills/elk-installer/SKILL.md) | 1.1.0 | 自動化安裝 Elastic Stack（Elasticsearch、Logstash、Kibana、Fleet Server） |
| [finmind](skills/finmind/SKILL.md) | 0.1.0 | FinMind 金融數據 AI 助手 — 透過 MCP Server 查詢台股、美股等金融資料 |
| [k8s-installer](skills/k8s-installer/SKILL.md) | 1.1.2 | 自動化安裝 Kubernetes HA 叢集（Calico CNI + MetalLB LoadBalancer） |
| [notebooklm-project-memory](skills/notebooklm-project-memory/SKILL.md) | 0.3.1 | 補齊既有專案歷史、保存決策與交接摘要到 NotebookLM，供跨 session／跨模型接手 |
| [pdf](skills/pdf/SKILL.md) | 1.0.0 | PDF 處理工具集 — 表單填寫、文字提取、頁面操作、影像轉換 |
| [pptx](skills/pptx/SKILL.md) | 1.0.0 | PowerPoint 簡報建立、編輯與分析 |
| [video-downloader](skills/video-downloader/SKILL.md) | 0.1.0 | 下載線上影片（YouTube 等），支援格式選擇、字幕與播放清單處理 |
| [VirusTotal](skills/VirusTotal/SKILL.md) | 0.1.0 | VirusTotal API 掃描、威脅情資摘要與 HTML/PDF 報告 |
| [webapp-testing](skills/webapp-testing/SKILL.md) | 0.1.0 | Web 應用程式測試工具集（Playwright） |

## NotebookLM 專案記憶

安裝 `notebooklm-project-memory` 後，可以對 Agent 說：

> 「把這次的專案進展、重要決策與下一步保存到 NotebookLM。」
>
> 「用 NotebookLM 專案記憶接手這個專案，先核對目前 Git 狀態。」
>
> 「這個專案已經發布過幾個版本，請補齊歷史、目標與重要決策，初始化 NotebookLM 專案記憶。」

第一次先執行登入腳本，再綁定專案 ID 與 NotebookLM notebook ID：

```bash
python3 skills/notebooklm-project-memory/scripts/setup_auth.py
```

腳本準備環境並開啟瀏覽器登入，將憑證保存在專案外的固定目錄。後續 session 依專案的 `auth_profile` 重用憑證，不需重新設定環境變數。Skill 提供本機 checkpoint、同步與原始來源讀取；不會自行監聽模型切換。安裝與操作見 [連線說明](skills/notebooklm-project-memory/references/connector.md)。

既有專案可先用 `history` 盤點 Git 與文件，由 Agent 核對證據並撰寫 `baseline`，一次補齊重要歷程。後續用 `status` 分別檢查記憶是否落後、是否有同步收據，再以 checkpoint 接續；詳見 [歷史初始化流程](skills/notebooklm-project-memory/references/bootstrap.md)。

MySkills 已完成專屬 notebook 的初始化與新程序讀回驗收；本專案沿用 [.project-memory/config.json](.project-memory/config.json)，不要每個 session 重建 notebook。新機器仍需登入有權限的 Google 帳號。Config 僅包含專案／notebook ID 與帳號代稱；Credential、checkpoint、收據及除錯輸出不提交 Git。

## 建立新的 Skill

1. 建立 Skill 資料夾：`mkdir skills/my-new-skill`
2. 建立 `SKILL.md`，包含：
   - YAML frontmatter（name, description, version）
   - Overview（概述）
   - When to Use（使用時機）
   - Parameters（需收集的參數）
   - Execution Workflow（執行步驟）
   - Output（輸出格式）
   - Error Handling（錯誤處理）
3. 選擇性加入 `references/` 參考文件
4. 選擇性加入 `scripts/` 執行腳本

## SKILL.md 格式

```markdown
---
name: my-skill
description: 簡短描述，說明何時使用此 Skill
version: 0.1.0
---

# Skill 名稱

## Overview
詳細說明此 Skill 的功能

## When to Use This Skill
列出觸發此 Skill 的使用者意圖

## Parameters
需要向使用者收集的資訊

## Execution Workflow
### Step 1: ...
### Step 2: ...

## Output
完成後應回報的資訊

## Error Handling
各種錯誤情境的處理方式
```

## 開發

```bash
# 建立獨立開發環境；各 skill 的執行依賴各自安裝
python3 -m venv .venv
.venv/bin/python -m pip install 'ruff==0.15.2' 'skills/finmind/FinMind-McpServer[dev]' pytest-mock
for req in skills/*/scripts/requirements.txt; do .venv/bin/python -m pip install -r "$req" || break; done
source .venv/bin/activate

# 常用命令
make lint          # 執行 ruff lint
make format        # 自動格式化
make test          # 執行所有測試
make validate      # 驗證所有 SKILL.md 結構
make check         # 執行所有檢查（lint + format + validate）
```

NotebookLM skill 的獨立驗證：

```bash
python -m pip install -r skills/notebooklm-project-memory/scripts/requirements.txt
python -m pytest skills/notebooklm-project-memory/scripts/tests -q
ruff check skills/notebooklm-project-memory/scripts
ruff format --check skills/notebooklm-project-memory/scripts
```

CI 分別執行 lint、格式檢查、Skill 結構驗證與 pytest。可在本機執行 `make check` 和 `make test` 重現。SKILL.md 缺少必要欄位或章節時，`make validate` 會回傳失敗。

## 授權

MIT License

例外：`skills/unslop/` 為 [heydamir/unslop](https://github.com/heydamir/unslop)（上游 commit [8091f22](https://github.com/heydamir/unslop/tree/8091f22aaf303843caf45528541f746b4767e3de)）的繁體中文翻譯，原作者 Damir Sokolovsky（[@heydamir](https://x.com/heydamir)），採用 **CC BY 4.0** 授權，**不適用**上述 MIT。翻譯內容有修改（不收錄上游 `scripts/`），授權全文見 [skills/unslop/LICENSE](skills/unslop/LICENSE)。再散布或改編時須保留署名並註明修改。
