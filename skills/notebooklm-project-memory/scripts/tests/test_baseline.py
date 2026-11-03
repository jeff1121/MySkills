"""Historical onboarding and memory freshness, using local Git without cloud access."""

import importlib.util
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def memory(monkeypatch):
    source = Path(__file__).resolve().parents[1] / "main.py"
    monkeypatch.syspath_prepend(str(source.parent))
    spec = importlib.util.spec_from_file_location("baseline_memory_test", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def git(project, *args):
    return subprocess.run(
        [
            "git",
            "-c",
            "user.name=Fixture",
            "-c",
            "user.email=fixture@example.invalid",
            "-c",
            "commit.gpgsign=false",
            "-c",
            "core.hooksPath=/dev/null",
            "-C",
            str(project),
            *args,
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


@pytest.fixture
def repo(tmp_path, memory):
    project = tmp_path / "project"
    project.mkdir()
    git(project, "init", "-b", "main")
    (project / "README.md").write_text("# Project\nGoal: preserve decisions.\n")
    (project / "app.py").write_text("value = 1\n")
    git(project, "add", ".")
    git(project, "commit", "-m", "Initial implementation")
    git(project, "tag", "v1.0")
    summary = tmp_path / "baseline.md"
    summary.write_text(
        "# Initial memory\nGoal and architecture checked against README; v1.0 is a tag, not proven deployed.\n"
    )
    config = memory.initialize(project, "example-project", "notebook-example")
    return SimpleNamespace(project=project, summary=summary, config=config, directory=memory.memory_path(project))


def baseline_record(memory, repo):
    report = memory.history_report(repo.project)
    return memory.baseline(repo.project, repo.summary, report["report_path"])


def test_history_before_notebook_binding_is_local_and_excludes_own_artifacts(memory, repo):
    (repo.directory / "config.json").unlink()
    result = memory.history_report(repo.project)
    report = json.loads(Path(result["report_path"]).read_text())
    assert result["network_access"] is False
    assert report["coverage"]["total_commits"] == 1
    assert report["snapshot"]["dirty"] is False
    assert memory.snapshot(repo.project) == report["snapshot"]


def test_baseline_preserves_coverage_without_uploading_local_root(memory, repo):
    record = baseline_record(memory, repo)
    assert record["kind"] == "baseline"
    assert record["history"]["coverage"]["scope"] == "HEAD"
    assert record["history"]["coverage"]["included_tags"] == 1
    assert str(repo.project) not in memory.source_document(record)
    assert memory.project_status(repo.project)["upload"]["state"] == "not_synced"
    assert not (repo.directory / "receipts").exists()


def test_repeat_initialization_requires_explicit_supersession(memory, repo):
    first = baseline_record(memory, repo)
    report = memory.history_report(repo.project)
    with pytest.raises(memory.MemorySkillError, match="已有初始記憶"):
        memory.baseline(repo.project, repo.summary, report["report_path"])
    second = memory.baseline(repo.project, repo.summary, report["report_path"], supersedes=first["checkpoint_id"])
    assert second["supersedes"] == first["checkpoint_id"]
    assert second["parents"] == [first["checkpoint_id"]]
    assert len(memory.local_records(repo.directory, repo.config)) == 2


def test_stale_history_rejected_even_when_both_worktrees_are_dirty(memory, repo):
    (repo.project / "app.py").write_text("value = 2\n")
    report = memory.history_report(repo.project)
    (repo.project / "app.py").write_text("value = 3\n")
    assert memory.snapshot(repo.project)["dirty"] is True
    with pytest.raises(memory.MemorySkillError, match="落後"):
        memory.baseline(repo.project, repo.summary, report["report_path"])
    assert not (repo.directory / "checkpoints").exists()


def test_other_projects_evidence_cannot_initialize_this_project(memory, repo):
    report_path = Path(memory.history_report(repo.project)["report_path"])
    report = json.loads(report_path.read_text())
    report["project_root"] = str(repo.project.parent / "another-project")
    report_path.write_text(json.dumps(report))
    with pytest.raises(memory.MemorySkillError, match="不是此專案"):
        memory.baseline(repo.project, repo.summary, report_path)


def test_upload_receipt_does_not_mean_memory_still_matches_code(memory, repo):
    record = baseline_record(memory, repo)
    memory.atomic_json(
        repo.directory / "receipts" / (record["checkpoint_id"] + ".json"),
        {
            "notebook_id": repo.config["notebook_id"],
            "source_id": "source-fixture",
            "sha256": memory.hashlib.sha256(memory.source_document(record).encode()).hexdigest(),
            "verified_at": "2026-11-02T00:00:00Z",
        },
    )
    initial = memory.project_status(repo.project)
    assert initial["memory"]["state"] == "matches_recorded_snapshot"
    assert initial["upload"]["state"] == "last_verified"
    (repo.project / "app.py").write_text("value = 2\n")
    git(repo.project, "add", "app.py")
    git(repo.project, "commit", "-m", "Change behavior")
    current = memory.project_status(repo.project)
    assert current["memory"]["state"] == "outdated"
    assert current["memory"]["commit_relation"] == "ahead"
    assert current["upload"]["state"] == "last_verified"
    assert current["upload"]["remote_checked_now"] is False


def test_dirty_snapshot_never_claims_verified_current(memory, repo):
    (repo.project / "app.py").write_text("value = 2\n")
    baseline_record(memory, repo)
    assert memory.project_status(repo.project)["memory"]["state"] == "needs_review"


def test_another_branch_does_not_inherit_latest_branch_snapshot(memory, repo):
    baseline_record(memory, repo)
    git(repo.project, "switch", "-c", "experiment")
    assert memory.project_status(repo.project)["memory"]["state"] == "no_checkpoint_for_branch"


def test_status_commit_relation_ignores_another_git_environment(memory, repo, monkeypatch, tmp_path):
    baseline_record(memory, repo)
    (repo.project / "app.py").write_text("value = 2\n")
    git(repo.project, "add", "app.py")
    git(repo.project, "commit", "-m", "New version")
    other = tmp_path / "other"
    other.mkdir()
    git(other, "init")
    monkeypatch.setenv("GIT_DIR", str(other / ".git"))
    assert memory.project_status(repo.project)["memory"]["commit_relation"] == "ahead"


def test_baseline_and_history_dry_run_write_nothing(memory, repo):
    evidence = memory.history_report(repo.project)["report_path"]
    before = {str(path): path.read_bytes() for path in repo.directory.rglob("*") if path.is_file()}
    memory.history_report(repo.project, dry_run=True)
    memory.baseline(repo.project, repo.summary, evidence, dry_run=True)
    after = {str(path): path.read_bytes() for path in repo.directory.rglob("*") if path.is_file()}
    assert before == after


def test_legacy_checkpoint_reports_unknown_freshness(memory, repo):
    record = memory.checkpoint(repo.project, repo.summary)
    record.pop("snapshot")
    memory.atomic_json(repo.directory / "checkpoints" / (record["checkpoint_id"] + ".json"), record)
    assert memory.project_status(repo.project)["memory"]["state"] == "unknown"
