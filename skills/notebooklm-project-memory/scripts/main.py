#!/usr/bin/env python3
"""Persist explicit project summaries and exchange them with NotebookLM sources."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import logging
import os
import re
import subprocess
import sys
import tempfile
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from credentials import CredentialError, scoped_auth
from history import HistoryError, collect_history, run_git, snapshot

LOGGER = logging.getLogger("notebooklm-project-memory")
SCHEMA_VERSION = 1
SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,63}\Z")
IDENTIFIER = re.compile(r"[A-Za-z0-9_-]{1,128}\Z")
CHECKPOINT_ID = re.compile(r"[0-9a-f]{32}\Z")
STAMP = "%Y%m%dT%H%M%S%fZ"


class MemorySkillError(Exception):
    def __init__(self, message, error_code="MEMORY_ERROR", remediation="檢查輸入後重試。"):
        super().__init__(message)
        self.error_code = error_code
        self.remediation = remediation

    def to_dict(self):
        return {"error_code": self.error_code, "message": str(self), "remediation": self.remediation}


def require(condition, message):
    if not condition:
        raise MemorySkillError(message, "VALIDATION_ERROR")


def memory_path(project):
    project = Path(project).resolve()
    require(project.is_dir(), "專案目錄不存在。")
    memory = project / ".project-memory"
    require(not memory.is_symlink(), ".project-memory 不可為 symlink。")
    return memory


def safe_path(memory, *parts):
    target = memory
    for part in parts:
        target /= part
        require(not target.is_symlink(), "記憶檔案與目錄不可為 symlink。")
    return target


def read_json(path):
    value = json.loads(path.read_text(encoding="utf-8"))
    require(isinstance(value, dict), "記憶 JSON 必須為物件。")
    return value


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".memory-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as output:
            json.dump(value, output, ensure_ascii=False, indent=2)
            output.write("\n")
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


@contextmanager
def memory_lock(memory):
    try:
        from filelock import FileLock, Timeout
    except ImportError as exc:
        raise MemorySkillError("缺少 filelock。", "DEPENDENCY_MISSING", "安裝 scripts/requirements.txt。") from exc
    memory.mkdir(exist_ok=True)
    lock = safe_path(memory, ".lock")
    try:
        with FileLock(lock, timeout=1):
            yield
    except Timeout as exc:
        raise MemorySkillError("另一個 Agent 正在操作此專案記憶。", "MEMORY_BUSY", "等待該操作結束後重試。") from exc


def load_config(memory):
    path = safe_path(memory, "config.json")
    require(path.exists(), "尚未初始化專案記憶；先執行 init。")
    config = read_json(path)
    require(config.get("schema_version") == SCHEMA_VERSION, "不支援的設定版本。")
    require(bool(SLUG.fullmatch(str(config.get("project_id", "")))), "project_id 必須為小寫 slug。")
    require(bool(IDENTIFIER.fullmatch(str(config.get("notebook_id", "")))), "notebook_id 格式不正確。")
    require(bool(SLUG.fullmatch(str(config.get("auth_profile", "default")))), "auth_profile 格式不正確。")
    return config


def initialize(project, project_id, notebook_id, dry_run=False, auth_profile="default"):
    memory = memory_path(project)
    require(bool(SLUG.fullmatch(project_id)), "project_id 必須為小寫英數與連字號，最多 64 字元。")
    require(bool(IDENTIFIER.fullmatch(notebook_id)), "notebook_id 必須為 ID，不能傳入完整 URL。")
    require(bool(SLUG.fullmatch(auth_profile)), "auth_profile 必須為小寫 slug。")
    config = {
        "schema_version": SCHEMA_VERSION,
        "project_id": project_id,
        "notebook_id": notebook_id,
        "auth_profile": auth_profile,
    }
    path = safe_path(memory, "config.json")
    if path.exists():
        require(same_binding(load_config(memory), config), "此專案已綁定其他 Notebook 或帳號；不可直接覆寫。")
    if not dry_run:
        with memory_lock(memory):
            if path.exists():
                require(same_binding(load_config(memory), config), "另一個操作已建立不同的 Notebook 或帳號綁定。")
            else:
                atomic_json(path, config)
    return config


def same_binding(existing, requested):
    return {**existing, "auth_profile": existing.get("auth_profile", "default")} == requested


def git_state(project):
    def git(*args):
        result = subprocess.run(
            ["git", "-C", str(project), *args], capture_output=True, text=True, timeout=10, check=False
        )
        return result.stdout.strip() if result.returncode == 0 else None

    try:
        commit = git("rev-parse", "HEAD")
        branch = git("symbolic-ref", "--quiet", "--short", "HEAD")
        status = git("status", "--porcelain", "--untracked-files=normal")
    except FileNotFoundError:
        return {"commit": None, "branch": None, "dirty": None}
    return {"commit": commit, "branch": branch, "dirty": status != "" if status is not None else None}


def checkpoint(project, file, session="unknown", model="unknown", parents=None, dry_run=False, baseline_info=None):
    memory = memory_path(project)
    config = load_config(memory)
    summary = Path(file).read_text(encoding="utf-8").strip()
    require(bool(summary), "摘要檔不可為空。")
    parents = parents or []
    require(all(CHECKPOINT_ID.fullmatch(parent) for parent in parents), "parent 必須為 checkpoint ID。")
    current = optional_snapshot(project)
    if baseline_info:
        require(current == baseline_info["snapshot"], "專案已變更；請重新收集歷史並核對摘要。")
    record = {
        "schema_version": SCHEMA_VERSION,
        "project_id": config["project_id"],
        "checkpoint_id": uuid.uuid4().hex,
        "created_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "git": {key: current[key] for key in ("commit", "branch", "dirty")}
        if current
        else git_state(Path(project).resolve()),
        "snapshot": current,
        "kind": "baseline" if baseline_info else "checkpoint",
        "session": session,
        "model": model,
        "parents": list(dict.fromkeys(parents)),
        "summary": summary,
    }
    if baseline_info:
        record["history"] = baseline_info["history"]
        record["supersedes"] = baseline_info.get("supersedes")
    if not dry_run:
        with memory_lock(memory):
            if baseline_info:
                validate_baseline_parent(memory, config, baseline_info.get("supersedes"))
            require(optional_snapshot(project) == current, "保存期間專案已變更；請核對摘要後重試。")
            path = safe_path(memory, "checkpoints", record["checkpoint_id"] + ".json")
            require(not path.exists(), "Checkpoint ID 已存在。")
            atomic_json(path, record)
    return record


def optional_snapshot(project):
    try:
        return snapshot(project)
    except HistoryError:
        return None


def history_report(project, max_commits=500, max_tags=100, dry_run=False):
    report = collect_history(project, max_commits=max_commits, max_tags=max_tags)
    memory = memory_path(project)
    path = safe_path(memory, "history", uuid.uuid4().hex + ".json")
    if not dry_run:
        with memory_lock(memory):
            atomic_json(path, report)
    return {
        "report_path": str(path) if not dry_run else None,
        "snapshot": report["snapshot"],
        "coverage": report["coverage"],
        "warnings": report["warnings"],
        "network_access": False,
    }


def validate_baseline_parent(memory, config, supersedes):
    existing = [record for record in local_records(memory, config) if record.get("kind") == "baseline"]
    if supersedes:
        require(
            any(record["checkpoint_id"] == supersedes for record in existing), "supersedes 必須指向本機既有 baseline。"
        )
    else:
        require(not existing, "已有初始記憶；後續用 checkpoint，重建時明確指定 --supersedes。")


def baseline(project, file, evidence, session="unknown", model="unknown", supersedes=None, dry_run=False):
    memory = memory_path(project)
    config = load_config(memory)
    report = read_json(Path(evidence))
    require(report.get("schema_version") == 1, "不支援的歷史報告版本。")
    require(report.get("project_root") == str(Path(project).resolve()), "歷史報告不是此專案的本機證據。")
    current = snapshot(project)
    require(report.get("snapshot") == current, "歷史報告已落後於專案；請重跑 history 並更新摘要。")
    validate_baseline_parent(memory, config, supersedes)
    info = {
        "snapshot": current,
        "supersedes": supersedes,
        "history": {
            "collected_at": report["created_at"],
            "coverage": report["coverage"],
            "warnings": report["warnings"],
            "report_sha256": hashlib.sha256(json.dumps(report, sort_keys=True).encode()).hexdigest(),
        },
    }
    return checkpoint(project, file, session, model, [supersedes] if supersedes else [], dry_run, info)


def validate_record(record, project_id):
    require(record.get("schema_version") == SCHEMA_VERSION, "不支援的 checkpoint 版本。")
    require(record.get("project_id") == project_id, "Checkpoint 屬於其他專案。")
    require(bool(CHECKPOINT_ID.fullmatch(str(record.get("checkpoint_id", "")))), "Checkpoint ID 格式錯誤。")
    require(isinstance(record.get("summary"), str) and bool(record["summary"].strip()), "Checkpoint 摘要為空。")
    created_at = datetime.fromisoformat(record["created_at"].replace("Z", "+00:00"))
    require(created_at.tzinfo is not None, "Checkpoint 時間必須包含時區。")
    return record


def local_records(memory, config):
    directory = safe_path(memory, "checkpoints")
    records = []
    for path in sorted(directory.glob("*.json")):
        require(not path.is_symlink(), "Checkpoint 不可為 symlink。")
        record = validate_record(read_json(path), config["project_id"])
        require(path.stem == record["checkpoint_id"], "Checkpoint 檔名與 ID 不一致。")
        records.append(record)
    return sorted(records, key=lambda record: record["created_at"])


def commit_relation(project, previous, current):
    if previous == current:
        return "same"
    result = run_git(project, "merge-base", "--is-ancestor", previous, current, allowed_codes=(0, 1, 128))
    return "ahead" if result.returncode == 0 else "diverged_rewound_or_missing"


def memory_currency(project, record, current):
    previous = record.get("snapshot")
    if not previous:
        return {"state": "unknown", "reason": "舊 checkpoint 沒有可比較的專案指紋。"}
    changed = [key for key in current if current[key] != previous.get(key)]
    relation = commit_relation(project, previous["commit"], current["commit"])
    if current["dirty"] or previous["dirty"]:
        state = "needs_review"
    else:
        state = "outdated" if changed else "matches_recorded_snapshot"
    return {"state": state, "changed_fields": changed, "commit_relation": relation}


def upload_status(memory, config, record):
    pending = safe_path(memory, "pending", record["checkpoint_id"] + ".json")
    receipt_path = safe_path(memory, "receipts", record["checkpoint_id"] + ".json")
    if pending.exists():
        return {"state": "pending", "remote_checked_now": False}
    if not receipt_path.exists():
        return {"state": "not_synced", "remote_checked_now": False}
    receipt = read_json(receipt_path)
    digest = hashlib.sha256(source_document(record).encode("utf-8")).hexdigest()
    matches = receipt.get("sha256") == digest and receipt.get("notebook_id") == config["notebook_id"]
    return {
        "state": "last_verified" if matches else "receipt_mismatch",
        "verified_at": receipt.get("verified_at"),
        "source_id": receipt.get("source_id"),
        "remote_checked_now": False,
    }


def project_status(project):
    memory = memory_path(project)
    config = load_config(memory)
    current = snapshot(project)
    records = local_records(memory, config)
    relevant = [record for record in records if record["git"].get("branch") == current["branch"]]
    result = {"project_id": config["project_id"], "snapshot": current, "network_access": False}
    if not relevant:
        result["memory"] = {"state": "no_checkpoint_for_branch" if records else "not_initialized"}
        result["upload"] = {"state": "not_synced", "remote_checked_now": False}
    else:
        record = relevant[-1]
        result["checkpoint_id"] = record["checkpoint_id"]
        result["memory"] = memory_currency(project, record, current)
        result["upload"] = upload_status(memory, config, record)
    return result


def source_document(record):
    metadata = {key: value for key, value in record.items() if key != "summary"}
    return (
        "# Project memory checkpoint\n\n```json\n"
        + json.dumps(metadata, ensure_ascii=False, sort_keys=True, indent=2)
        + "\n```\n\n"
        + record["summary"]
        + "\n"
    )


def source_title(record):
    timestamp = datetime.fromisoformat(record["created_at"].replace("Z", "+00:00")).astimezone(UTC).strftime(STAMP)
    digest = hashlib.sha256(source_document(record).encode("utf-8")).hexdigest()[:12]
    return f"pm:{record['project_id']}:{timestamp}:{record['checkpoint_id']}:{digest}"


def inline_readback_text(tokens):
    parts = []
    formatting = {"em_open", "em_close", "strong_open", "strong_close"}
    for token in tokens:
        if token.type in {"text", "code_inline"}:
            parts.append(token.content)
        elif token.type in {"softbreak", "hardbreak"}:
            parts.append("\n")
        elif token.type not in formatting:
            raise MemorySkillError(
                "此 Markdown 含無法以純文字完整驗證的連結或其他內容；同步尚未確認。",
                "READBACK_FORMAT_UNSUPPORTED",
                "保留原 checkpoint；需要改用可見完整 URL 等摘要內容時，建立新的 checkpoint，不覆寫舊紀錄。",
            )
    return "".join(parts)


def markdown_readback_text(summary):
    try:
        from markdown_it import MarkdownIt
    except ImportError as exc:
        raise MemorySkillError(
            "缺少 Markdown 解析器。", "DEPENDENCY_MISSING", "安裝 scripts/requirements.txt。"
        ) from exc

    # Preserve every text/code character; only recognized Markdown syntax is removed.
    parser = MarkdownIt("commonmark", {"html": False}).enable("table")
    parts = []
    for token in parser.parse(summary):
        if token.type == "inline":
            parts.append(inline_readback_text(token.children or []))
        elif token.type in {"fence", "code_block"}:
            parts.append(token.content)
        elif token.content:
            raise MemorySkillError("未知的 Markdown 內容；同步尚未確認。", "READBACK_FORMAT_UNSUPPORTED")
    return " ".join("\n".join(parts).split())


def verify_source(record, content, rendered_content=None):
    require(record["checkpoint_id"] in content, "遠端來源缺少 checkpoint ID；同步尚未驗證。")
    normalized = " ".join(content.split())
    summary = " ".join(record["summary"].split())
    if summary in normalized:
        return
    expected = markdown_readback_text(record["summary"])
    candidates = [normalized, " ".join((rendered_content or "").split())]
    require(
        bool(expected) and any(expected in candidate for candidate in candidates),
        "遠端來源尚未完整讀回摘要；保留本機 checkpoint，稍後重試。",
    )


def validate_history(memory, notebook, record, sources):
    title = source_title(record)
    digest = hashlib.sha256(source_document(record).encode("utf-8")).hexdigest()
    for source in sources:
        parts = (source.title or "").split(":")
        if len(parts) == 5 and parts[:2] == ["pm", record["project_id"]] and parts[3] == record["checkpoint_id"]:
            require(source.title == title, "相同 checkpoint ID 的遠端內容已不同；請建立新 checkpoint 表達修正。")
    for directory in ("receipts", "pending"):
        path = safe_path(memory, directory, record["checkpoint_id"] + ".json")
        if path.exists():
            saved = read_json(path)
            require(
                saved.get("title") == title and saved.get("notebook_id") == notebook,
                "Checkpoint 已變動；請保留原檔並建立新 checkpoint。",
            )
            if directory == "receipts":
                require(saved.get("sha256") == digest, "Checkpoint hash 與同步收據不一致；不可改寫歷史。")


async def find_or_add_source(client, memory, notebook, record, sources):
    title = source_title(record)
    matches = [source for source in sources if source.title == title]
    require(len(matches) <= 1, "遠端有同名 checkpoint 來源；請先核對重複來源。")
    if matches:
        return matches[0]
    pending = safe_path(memory, "pending", record["checkpoint_id"] + ".json")
    require(
        not pending.exists(),
        "先前上傳結果不確定，且遠端尚無同名來源；請先核對 NotebookLM，勿直接重送。",
    )
    atomic_json(pending, {"notebook_id": notebook, "title": title, "started_at": datetime.now(UTC).isoformat()})
    source = await client.sources.add_text(notebook, title, source_document(record))
    sources.append(source)
    return source


async def sync_sources(client, memory_dir, config):
    memory = Path(memory_dir)
    notebook = config["notebook_id"]
    sources = await client.sources.list(notebook, strict=True)
    records = local_records(memory, config)
    for record in records:
        validate_history(memory, notebook, record, sources)
    synced = []
    for record in records:
        title = source_title(record)
        source = await find_or_add_source(client, memory, notebook, record, sources)
        await client.sources.wait_until_ready(notebook, source.id, timeout=120)
        fulltext = await client.sources.get_fulltext(notebook, source.id)
        verify_source(record, fulltext.content, getattr(fulltext, "rendered_content", None))
        receipt = {
            "checkpoint_id": record["checkpoint_id"],
            "notebook_id": notebook,
            "source_id": source.id,
            "title": title,
            "sha256": hashlib.sha256(source_document(record).encode("utf-8")).hexdigest(),
            "verified_at": datetime.now(UTC).isoformat(),
        }
        atomic_json(safe_path(memory, "receipts", record["checkpoint_id"] + ".json"), receipt)
        safe_path(memory, "pending", record["checkpoint_id"] + ".json").unlink(missing_ok=True)
        synced.append(receipt)
    return {"notebook_id": notebook, "synced": synced}


def matching_sources(sources, project_id):
    pattern = re.compile(rf"pm:{re.escape(project_id)}:\d{{8}}T\d{{12}}Z:[0-9a-f]{{32}}:[0-9a-f]{{12}}\Z")
    return sorted(
        (source for source in sources if pattern.fullmatch(source.title or "")), key=lambda s: s.title, reverse=True
    )


async def recall_sources(client, config, limit=5):
    require(limit > 0, "limit 必須大於零。")
    notebook = config["notebook_id"]
    sources = matching_sources(await client.sources.list(notebook, strict=True), config["project_id"])
    recalled = []
    for source in sources[:limit]:
        content = (await client.sources.get_fulltext(notebook, source.id)).content
        require(bool(content.strip()), "遠端 checkpoint 內容為空；請稍後重試或使用本機副本。")
        require(source.title.split(":")[-2] in content, "遠端 checkpoint 內容與標題不一致。")
        recalled.append({"source_id": source.id, "title": source.title, "content": content})
    return {"notebook_id": notebook, "sources": recalled, "total": len(sources), "has_more": len(sources) > limit}


async def remote_operation(command, memory, config, limit=5):
    try:
        from notebooklm import AuthError, NotebookLMClient, NotebookLMError
    except ImportError as exc:
        raise MemorySkillError(
            "缺少 NotebookLM SDK。", "DEPENDENCY_MISSING", "安裝 scripts/requirements.txt。"
        ) from exc
    try:
        with scoped_auth(config.get("auth_profile", "default")) as storage:
            async with NotebookLMClient.from_storage(
                path=str(storage),
                profile="default",
                backend="web",
                rate_limit_max_retries=0,
                server_error_max_retries=0,
            ) as client:
                if command == "sync":
                    return await sync_sources(client, memory, config)
                return await recall_sources(client, config, limit)
    except FileNotFoundError as exc:
        raise MemorySkillError(
            "NotebookLM 登入檔不存在。", "AUTH_STORAGE_MISSING", "執行 scripts/setup_auth.py 登入指定 auth_profile。"
        ) from exc
    except AuthError as exc:
        profile = config.get("auth_profile", "default")
        raise MemorySkillError(
            "NotebookLM 登入已失效或遭拒絕。",
            "AUTH_EXPIRED",
            f"執行 scripts/setup_auth.py --profile {profile} --relogin；本機專案記憶仍保留。",
        ) from exc
    except NotebookLMError as exc:
        raise MemorySkillError(
            f"NotebookLM 操作失敗（{type(exc).__name__}），未標示未驗證來源為成功。",
            "NOTEBOOKLM_ERROR",
            "檢查登入與網路。保留本機資料；重跑 sync 會先核對遠端同名來源，不會直接重試新增。",
        ) from exc


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("--project", type=Path, default=Path.cwd())
    result.add_argument("--json-output", action="store_true")
    result.add_argument("--dry-run", action="store_true")
    result.add_argument("--yes", "-y", action="store_true")
    result.add_argument("--verbose", "-v", action="store_true")
    commands = result.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init")
    init.add_argument("--project-id", required=True)
    init.add_argument("--notebook-id", required=True)
    init.add_argument("--auth-profile", default="default")
    capture = commands.add_parser("checkpoint")
    capture.add_argument("--file", type=Path, required=True)
    capture.add_argument("--session", default="unknown")
    capture.add_argument("--model", default="unknown")
    capture.add_argument("--parent", action="append", default=[])
    historical = commands.add_parser("history", help="Collect local evidence before drafting a historical baseline.")
    historical.add_argument("--max-commits", type=int, default=500)
    historical.add_argument("--max-tags", type=int, default=100)
    initial = commands.add_parser("baseline", help="Save a reviewed initial project memory backed by a history report.")
    initial.add_argument("--file", type=Path, required=True)
    initial.add_argument("--history", type=Path, required=True)
    initial.add_argument("--session", default="unknown")
    initial.add_argument("--model", default="unknown")
    initial.add_argument("--supersedes")
    commands.add_parser("status", help="Check memory freshness and last verified upload separately, without network.")
    commands.add_parser("sync")
    recall = commands.add_parser("recall")
    recall.add_argument("--limit", type=int, default=5)
    return result


def execute(args):
    if args.command == "history":
        return history_report(args.project, args.max_commits, args.max_tags, args.dry_run)
    if args.command == "init":
        return initialize(args.project, args.project_id, args.notebook_id, args.dry_run, args.auth_profile)
    if args.command == "checkpoint":
        return checkpoint(args.project, args.file, args.session, args.model, args.parent, args.dry_run)
    if args.command == "baseline":
        return baseline(args.project, args.file, args.history, args.session, args.model, args.supersedes, args.dry_run)
    if args.command == "status":
        return project_status(args.project)
    memory = memory_path(args.project)
    config = load_config(memory)
    if args.command == "recall":
        require(args.limit > 0, "limit 必須大於零。")
    if args.dry_run:
        titles = [source_title(record) for record in local_records(memory, config)] if args.command == "sync" else []
        return {"action": args.command, "config": config, "titles": titles, "network_access": False}
    if args.command == "sync":
        with memory_lock(memory):
            records = local_records(memory, config)
            if not args.yes:
                preview = {"notebook_id": config["notebook_id"], "titles": [source_title(record) for record in records]}
                print(json.dumps(preview, ensure_ascii=False, indent=2), file=sys.stderr)
                require(sys.stdin.isatty(), "上傳前請檢閱摘要；已授權時加 --yes。")
                require(input("將上述摘要同步到 NotebookLM？輸入 yes 確認： ") == "yes", "已取消同步。")
            return asyncio.run(remote_operation("sync", memory, config))
    return asyncio.run(remote_operation("recall", memory, config, args.limit))


def main(argv=None):
    args = parser().parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s [%(levelname)s %(name)s: %(message)s")
    # SDK debug output may include request details; verbose is limited to this helper.
    logging.getLogger("notebooklm").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    LOGGER.setLevel(logging.DEBUG if args.verbose else logging.WARNING)
    LOGGER.debug("Executing %s (dry_run=%s)", args.command, args.dry_run)
    try:
        details = execute(args)
        result = {
            "success": True,
            "message": "預覽完成。" if args.dry_run else "操作完成。",
            "details": details,
            "warnings": [],
        }
    except (MemorySkillError, CredentialError, HistoryError) as exc:
        result = {"success": False, "error": exc.to_dict()}
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as exc:
        error = MemorySkillError(
            f"無法完成操作（{type(exc).__name__}）。", "LOCAL_ERROR", "檢查檔案權限、JSON 與設定；本機記憶仍保留。"
        )
        result = {"success": False, "error": error.to_dict()}
    print(json.dumps(result, ensure_ascii=False, indent=2 if args.json_output else None))
    return 0 if result["success"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
