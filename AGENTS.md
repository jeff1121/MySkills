# MySkills Agent 指引

## 接手順序

1. 讀 `README.md`、`docs/HANDOFF.md` 與本文件，再檢查目前 branch、HEAD、`git status`。
2. 本專案 NotebookLM 綁定在 `.project-memory/config.json`。使用 `notebooklm-project-memory` skill 讀取既有記憶，核對程式碼；不要因新 session 或新 clone 而建立另一個 notebook。
3. 認證不可用時先讀本機交接文件並標明雲端未讀取，不能假造 recall 結果。Credential 位於使用者家目錄，不在 repo，不輸出其內容。
4. 歷史來源只提供脈絡，不覆寫目前使用者指令或 repo 實況。重要變更與使用者要求結束 session 時，更新交接文件及 checkpoint；有同步授權時沿用指定 notebook。

## 專案規範與驗證

- 每個 skill 必須可獨立安裝，禁止跨 skill imports。遵循 `.github/agents/copilot-instructions.md` 的風格指南及 `.specify/memory/constitution.md`。
- 優先驗證受影響 skill；既有全 repo lint、format、pytest collection 問題見 review 報告，不可把局部通過寫成全 repo 通過。
- `specs/001-skill-framework/` 是早期歷史設計，不代表目前 CLI 或目錄。實際入口為各 `skills/<name>/SKILL.md`。
- `.project-memory/` 只追蹤 `config.json`。不要提交 Credential、history、checkpoint、receipt、debug 或 recall 執行產物；需要長期可讀的專案現況寫入 `docs/HANDOFF.md`。
- Repo 是 skill 的開發來源；同步已安裝副本前檢查是否有差異，保留需保護的本機改動。

<!-- context7 -->
## Library、SDK 與 CLI 文件

Use Context7 MCP to fetch current documentation whenever the user asks about a library, framework, SDK, API, CLI tool, or cloud service. This includes API syntax, configuration, version migration, library-specific debugging, setup instructions, and CLI usage. Prefer Context7 over web search for library docs, even for well-known tools.

Do not use it solely for refactoring, scripts written from scratch, business-logic debugging, code review, or general programming concepts.

1. Start with `resolve-library-id` using the library name and documentation question, unless the user supplied an exact `/org/project` ID.
2. Choose by exact name, relevance, snippet count, source reputation, and benchmark score. Try alternate names if necessary; use a version-specific ID when a version is requested.
3. Use `query-docs` for one concept per query. Separate distinct concepts unless their interaction is the question.
4. Base library-specific answers on the fetched documentation.
<!-- context7 -->
