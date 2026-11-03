"""Real local-Git evidence tests; no network or NotebookLM credentials are used."""

import importlib.util
import json
import os
import subprocess
from pathlib import Path

import pytest


@pytest.fixture
def history():
    path = Path(__file__).resolve().parents[1] / "history.py"
    spec = importlib.util.spec_from_file_location("project_history_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def git(project, *arguments):
    environment = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    result = subprocess.run(
        ["git", "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false", "-C", str(project), *arguments],
        capture_output=True,
        text=True,
        check=True,
        env=environment,
    )
    return result.stdout.strip()


def commit(project, relative, content, subject):
    path = project / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    git(project, "add", "--", relative)
    git(project, "commit", "-m", subject)
    return git(project, "rev-parse", "HEAD")


@pytest.fixture
def repository(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    git(project, "init", "-b", "main")
    git(project, "config", "user.name", "History fixture")
    git(project, "config", "user.email", "fixture@example.invalid")
    commit(project, "README.md", "# Example\nA versioned project.\n", "Initial project")
    return project


def test_history_preserves_reachable_commits_tags_and_document_evidence(history, repository):
    first = git(repository, "rev-parse", "HEAD")
    git(repository, "tag", "v1.0")
    second = commit(repository, "docs/decision.md", "# Decision\nUse explicit notebook IDs.\n", "Add decision record")
    git(repository, "tag", "-a", "v1.1", "-m", "Release candidate")
    result = history.collect_history(repository)
    assert result["snapshot"]["commit"] == second
    assert result["coverage"]["scope"] == "HEAD"
    assert result["coverage"]["total_commits"] == result["coverage"]["included_commits"] == 2
    assert {entry["commit"] for entry in result["commits"]} == {first, second}
    assert {entry["name"] for entry in result["tags"]} == {"v1.0", "v1.1"}
    assert all(entry["reachable_from_head"] for entry in result["tags"])
    documents = {entry["path"]: entry for entry in result["documents"]}
    assert set(documents) == {"README.md", "docs/decision.md"}
    assert len(documents["docs/decision.md"]["sha256"]) == 64
    assert documents["README.md"]["size"] == (repository / "README.md").stat().st_size


def test_limits_explicitly_report_omitted_history(history, repository):
    git(repository, "tag", "v1")
    commit(repository, "README.md", "Version two", "Second")
    git(repository, "tag", "v2")
    commit(repository, "README.md", "Version three", "Third")
    git(repository, "tag", "v3")
    result = history.collect_history(repository, max_commits=1, max_tags=1)
    coverage = result["coverage"]
    assert coverage["total_commits"] == coverage["total_tags"] == 3
    assert coverage["included_commits"] == coverage["included_tags"] == 1
    assert coverage["commits_truncated"] is True
    assert coverage["tags_truncated"] is True
    assert result["warnings"]


def test_unmerged_tag_is_not_treated_as_current_history(history, repository):
    git(repository, "switch", "-c", "experiment")
    side = commit(repository, "docs/experiment.md", "Unmerged experiment", "Experimental change")
    git(repository, "tag", "experimental")
    git(repository, "switch", "main")
    result = history.collect_history(repository)
    assert side not in {entry["commit"] for entry in result["commits"]}
    tag = next(entry for entry in result["tags"] if entry["name"] == "experimental")
    assert tag["commit"] == side
    assert tag["reachable_from_head"] is False
    assert "release" not in tag


def test_shallow_clone_is_explicitly_incomplete(history, repository, tmp_path):
    commit(repository, "README.md", "A later version", "Later version")
    clone = tmp_path / "shallow"
    git(tmp_path, "clone", "--depth", "1", repository.as_uri(), str(clone))
    result = history.collect_history(clone)
    assert result["coverage"]["is_shallow"] is True
    assert result["coverage"]["total_commits"] == 1
    assert result["warnings"]


def test_document_edits_change_digest_even_when_both_worktrees_are_dirty(history, repository):
    (repository / "README.md").write_text("Uncommitted first revision", encoding="utf-8")
    first = history.snapshot(repository)
    (repository / "README.md").write_text("Uncommitted second revision", encoding="utf-8")
    second = history.snapshot(repository)
    assert first["dirty"] is second["dirty"] is True
    assert first["commit"] == second["commit"]
    assert first["documents_digest"] != second["documents_digest"]


def test_managed_memory_artifacts_do_not_make_the_project_dirty(history, repository):
    before = history.snapshot(repository)
    directory = repository / ".project-memory"
    directory.mkdir()
    (directory / "config.json").write_text('{"project_id":"example"}', encoding="utf-8")
    (directory / "README.md").write_text("Generated artifact", encoding="utf-8")
    after = history.snapshot(repository)
    assert before == after
    assert after["dirty"] is False


def test_subdirectory_does_not_silently_collect_parent_project(history, repository):
    child = repository / "nested"
    child.mkdir()
    with pytest.raises(history.HistoryError):
        history.collect_history(child)


def test_empty_or_non_git_project_is_rejected(history, tmp_path):
    with pytest.raises(history.HistoryError):
        history.collect_history(tmp_path)
    git(tmp_path, "init", "-b", "main")
    with pytest.raises(history.HistoryError):
        history.collect_history(tmp_path)


def test_report_excludes_doc_contents_credentials_identity_and_untracked_files(history, repository):
    commit(repository, "docs/architecture.md", "CANARY_PRIVATE_DOC_CONTENT", "Add architecture")
    git(repository, "config", "remote.origin.url", "https://user:CANARY_REMOTE_SECRET@example.invalid/repo")
    (repository / "docs/untracked.md").write_text("CANARY_UNTRACKED_CONTENT", encoding="utf-8")
    (repository / ".env").write_text("TOKEN=CANARY_CREDENTIAL", encoding="utf-8")
    git(repository, "commit", "--allow-empty", "-m", "Document milestone", "-m", "CANARY_COMMIT_BODY")
    result = history.collect_history(repository)
    serialized = json.dumps(result)
    for value in ("CANARY_", "fixture@example.invalid", "History fixture"):
        assert value not in serialized
    assert "docs/untracked.md" not in {entry["path"] for entry in result["documents"]}
    assert result["snapshot"]["dirty"] is True


def test_tracked_symlink_is_not_followed(history, repository, tmp_path):
    secret = tmp_path / "external.md"
    secret.write_text("CANARY_EXTERNAL_SECRET", encoding="utf-8")
    docs = repository / "docs"
    docs.mkdir()
    (docs / "linked.md").symlink_to(secret)
    git(repository, "add", "docs/linked.md")
    git(repository, "commit", "-m", "Add linked documentation")
    result = history.collect_history(repository)
    assert "docs/linked.md" not in {entry["path"] for entry in result["documents"]}
    assert "CANARY_EXTERNAL_SECRET" not in json.dumps(result)
    assert result["coverage"]["documents_skipped"] >= 1
    assert result["warnings"]


def test_oversized_document_is_reported_as_skipped(history, repository, monkeypatch):
    monkeypatch.setattr(history, "MAX_DOCUMENT_BYTES", 3)
    result = history.collect_history(repository)
    assert result["documents"] == []
    assert result["coverage"]["documents_skipped"] == 1
    assert result["warnings"]


@pytest.mark.parametrize("limits", [{"max_commits": 0}, {"max_commits": -1}, {"max_tags": 0}, {"max_tags": -1}])
def test_invalid_collection_limits_are_rejected(history, repository, limits):
    with pytest.raises(history.HistoryError):
        history.collect_history(repository, **limits)


def test_changed_head_during_collection_is_rejected(history, repository, monkeypatch):
    before = history.snapshot(repository)
    changed = {**before, "commit": "f" * 40}
    monkeypatch.setattr(history, "snapshot", lambda project: changed)
    with pytest.raises(history.HistoryError):
        history.collect_history(repository)


def test_tracked_code_edits_change_worktree_digest_when_status_stays_dirty(history, repository):
    commit(repository, "src/main.py", "print('original')\n", "Add entry point")
    (repository / "src/main.py").write_text("print('first')\n", encoding="utf-8")
    first = history.snapshot(repository)
    (repository / "src/main.py").write_text("print('second')\n", encoding="utf-8")
    second = history.snapshot(repository)
    assert first["dirty"] is second["dirty"] is True
    assert first["status_digest"] == second["status_digest"]
    assert first["worktree_digest"] != second["worktree_digest"]


def test_valid_commit_with_empty_subject_is_not_lost(history, repository):
    git(repository, "commit", "--allow-empty", "--allow-empty-message", "-m", "")
    result = history.collect_history(repository, max_commits=1)
    assert result["coverage"]["included_commits"] == 1
    assert any(entry["subject"] == "" for entry in result["commits"])


def test_non_commit_tag_is_skipped_with_evidence_gap(history, repository):
    blob = git(repository, "rev-parse", "HEAD:README.md")
    git(repository, "tag", "document-blob", blob)
    result = history.collect_history(repository)
    assert result["coverage"]["total_tags"] == 1
    assert result["coverage"]["included_tags"] == 0
    assert result["tags"] == []
    assert any("document-blob" in warning for warning in result["warnings"])


def test_new_tag_changes_snapshot_without_a_new_commit(history, repository):
    before = history.snapshot(repository)
    git(repository, "tag", "v1.0")
    after = history.snapshot(repository)
    assert before["commit"] == after["commit"]
    assert before["dirty"] is after["dirty"] is False
    assert before["tags_digest"] != after["tags_digest"]
