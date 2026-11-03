"""Collect bounded, local Git evidence for a project-memory baseline."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path

MAX_DOCUMENT_BYTES = 5 * 1024 * 1024
EXCLUDED_PARTS = {".git", ".project-memory", ".venv", "venv", "node_modules", "__pycache__", "credentials"}
DOCUMENT_DIRS = {"docs", "specs", "adr", "adrs", "decisions"}
DOCUMENT_NAMES = {
    "readme",
    "changelog",
    "changes",
    "release-notes",
    "history",
    "agents",
    "claude",
    "tasks",
    "handoff",
    "roadmap",
    "requirements",
    "architecture",
    "design",
    "contributing",
    "skill",
}
PATHS = ["--", ".", ":(exclude).project-memory"]


class HistoryError(Exception):
    def __init__(self, message, error_code="HISTORY_ERROR", remediation="確認專案根目錄與 Git 歷史後重試。"):
        super().__init__(message)
        self.error_code = error_code
        self.remediation = remediation

    def to_dict(self):
        return {"error_code": self.error_code, "message": str(self), "remediation": self.remediation}


def run_git(project, *args, allowed_codes=(0,)):
    environment = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    environment.update({"GIT_OPTIONAL_LOCKS": "0", "GIT_NO_LAZY_FETCH": "1", "GIT_NO_REPLACE_OBJECTS": "1"})
    command = ["git", "-c", "core.fsmonitor=false", "-C", str(project), *args]
    try:
        result = subprocess.run(command, capture_output=True, timeout=30, check=False, env=environment)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise HistoryError("無法讀取本機 Git 資料。", "GIT_UNAVAILABLE") from exc
    if result.returncode not in allowed_codes:
        raise HistoryError("Git 查詢失敗；不會自動 fetch、切換分支或變更工作區。", "GIT_QUERY_FAILED")
    return result


def git_text(project, *args):
    return run_git(project, *args).stdout.decode("utf-8", errors="replace").rstrip("\n")


def project_root(project):
    root = Path(project).resolve()
    if not root.is_dir():
        raise HistoryError("專案目錄不存在。", "PROJECT_MISSING")
    toplevel = Path(git_text(root, "rev-parse", "--show-toplevel")).resolve()
    if root != toplevel:
        raise HistoryError("必須指定 Git 專案根目錄，不能收集父層專案的歷史。", "PROJECT_ROOT_REQUIRED")
    run_git(root, "rev-parse", "--verify", "HEAD^{commit}")
    return root


def split_paths(value):
    return [Path(os.fsdecode(item)) for item in value.split(b"\0") if item]


def is_document(path):
    lowered = tuple(part.lower() for part in path.parts)
    if any(part in EXCLUDED_PARTS for part in lowered):
        return False
    if any(part.startswith(".env") or "credential" in part or "secret" in part for part in lowered):
        return False
    if path.suffix.lower() not in {".md", ".rst", ".txt"}:
        return False
    stem = path.stem.lower()
    return any(part in DOCUMENT_DIRS for part in lowered[:-1]) or any(
        stem == name or stem.startswith(name + ".") for name in DOCUMENT_NAMES
    )


def has_symlink(root, relative):
    current = root
    for part in relative.parts:
        current /= part
        if current.is_symlink():
            return True
    return False


def file_digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def document_inventory(root):
    paths = split_paths(run_git(root, "ls-files", "-z").stdout)
    candidates = sorted({path for path in paths if is_document(path)})
    documents, warnings = [], []
    for relative in candidates:
        path = root / relative
        if has_symlink(root, relative) or not path.is_file():
            warnings.append(f"文件未讀取（symlink 或不存在）：{relative.as_posix()}")
            continue
        size = path.stat().st_size
        if size > MAX_DOCUMENT_BYTES:
            warnings.append(f"文件超過 5 MiB，未納入指紋：{relative.as_posix()}")
            continue
        documents.append({"path": relative.as_posix(), "sha256": file_digest(path), "size": size})
    return documents, warnings, len(candidates)


def digest_json(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def working_file_state(root, relative):
    path = root / relative
    if has_symlink(root, relative.parent):
        return "parent-symlink-not-followed"
    if path.is_symlink():
        return "symlink:" + hashlib.sha256(os.fsencode(os.readlink(path))).hexdigest()
    if path.is_file():
        return "file:" + file_digest(path)
    return "directory-not-traversed" if path.is_dir() else "missing"


def worktree_digest(root):
    index = run_git(root, "ls-files", "--stage", "-z", *PATHS).stdout
    changed = split_paths(run_git(root, "diff-files", "--name-only", "-z", "--no-ext-diff", *PATHS).stdout)
    working = [(path.as_posix(), working_file_state(root, path)) for path in sorted(set(changed))]
    return digest_json({"index_sha256": hashlib.sha256(index).hexdigest(), "working": working})


def capture(root):
    commit = git_text(root, "rev-parse", "--verify", "HEAD^{commit}")
    branch = run_git(root, "symbolic-ref", "--quiet", "--short", "HEAD", allowed_codes=(0, 1)).stdout
    status = run_git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all", *PATHS).stdout
    documents, warnings, considered = document_inventory(root)
    state = {
        "commit": commit,
        "branch": branch.decode("utf-8", errors="replace").strip() or None,
        "dirty": bool(status),
        "documents_digest": digest_json(documents),
        "status_digest": hashlib.sha256(status).hexdigest(),
        "worktree_digest": worktree_digest(root),
        "tags_digest": hashlib.sha256(
            run_git(root, "for-each-ref", "--format=%(refname)%00%(objectname)", "refs/tags").stdout
        ).hexdigest(),
    }
    return state, documents, warnings, considered


def snapshot(project):
    return capture(project_root(project))[0]


def commit_history(root, head, maximum):
    raw = run_git(root, "log", "-z", f"--max-count={maximum}", "--format=%H%x00%cI%x00%P%x00%s", head).stdout
    values = raw.decode("utf-8", errors="replace").removesuffix("\0").split("\0")
    if len(values) % 4:
        raise HistoryError("Git commit 資料格式不完整。", "HISTORY_PARSE_FAILED")
    return [
        {"commit": values[i], "committed_at": values[i + 1], "parents": values[i + 2].split(), "subject": values[i + 3]}
        for i in range(0, len(values), 4)
    ]


def tag_history(root, head, maximum):
    names = git_text(root, "for-each-ref", "--sort=-creatordate", "--format=%(refname)", "refs/tags").splitlines()
    tags, warnings = [], []
    for reference in names[:maximum]:
        result = run_git(root, "rev-parse", "--verify", reference + "^{commit}", allowed_codes=(0, 128))
        if result.returncode:
            warnings.append(f"Tag 未指向 commit，略過：{reference.removeprefix('refs/tags/')}")
            continue
        commit = result.stdout.decode().strip()
        reachable = run_git(root, "merge-base", "--is-ancestor", commit, head, allowed_codes=(0, 1)).returncode == 0
        tags.append(
            {
                "name": reference.removeprefix("refs/tags/"),
                "commit": commit,
                "committed_at": git_text(root, "show", "-s", "--format=%cI", commit),
                "reachable_from_head": reachable,
            }
        )
    return tags, warnings, len(names)


def coverage_report(root, head, commits, tags, total_tags, limits, considered, documents):
    total_commits = int(git_text(root, "rev-list", "--count", head))
    return {
        "scope": "HEAD",
        "is_shallow": git_text(root, "rev-parse", "--is-shallow-repository") == "true",
        "total_commits": total_commits,
        "included_commits": len(commits),
        "commits_truncated": total_commits > limits[0],
        "total_tags": total_tags,
        "included_tags": len(tags),
        "tags_truncated": total_tags > limits[1],
        "documents_considered": considered,
        "documents_included": len(documents),
        "documents_skipped": considered - len(documents),
        "untracked_content_included": False,
        "submodule_content_included": False,
    }


def coverage_warnings(coverage, documents):
    warnings = ["Tag 是本機 Git 標記，不能單憑 tag 判定已正式發布。", "未讀取 untracked 檔案內容或深入 submodule。"]
    if coverage["is_shallow"]:
        warnings.append("這是 shallow clone，較早的歷史可能不在本機；總 commit 數僅代表本機可見範圍。")
    for key in ("commits_truncated", "tags_truncated"):
        if coverage[key]:
            warnings.append(f"{key}：已達收集上限，必須標明缺口或調整上限補收。")
    names = [Path(item["path"]).stem.lower() for item in documents]
    if not any(name.startswith("readme") for name in names):
        warnings.append("未找到可讀取的 tracked README。")
    if not any(name.startswith(("changelog", "changes", "release-notes")) for name in names):
        warnings.append("未找到可讀取的 tracked changelog／release notes；發布歷程需要其他證據。")
    return warnings


def collect_history(project, max_commits=500, max_tags=100):
    if any(not isinstance(value, int) or isinstance(value, bool) or value <= 0 for value in (max_commits, max_tags)):
        raise HistoryError("max_commits 與 max_tags 必須為正整數。", "HISTORY_LIMIT_INVALID")
    root = project_root(project)
    before, documents, warnings, considered = capture(root)
    commits = commit_history(root, before["commit"], max_commits)
    tags, tag_warnings, total_tags = tag_history(root, before["commit"], max_tags)
    coverage = coverage_report(
        root, before["commit"], commits, tags, total_tags, (max_commits, max_tags), considered, documents
    )
    if snapshot(root) != before:
        raise HistoryError(
            "收集期間專案狀態已改變。", "HISTORY_CHANGED", "停止變更後重新收集，避免混合不同時間的證據。"
        )
    return {
        "schema_version": 1,
        "project_root": str(root),
        "created_at": datetime.now(UTC).isoformat(),
        "snapshot": before,
        "coverage": coverage,
        "commits": commits,
        "tags": tags,
        "documents": documents,
        "warnings": warnings + tag_warnings + coverage_warnings(coverage, documents),
    }
