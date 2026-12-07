"""Offline behavioral checks; no NotebookLM credentials or live services needed."""

import asyncio
import importlib.util
import json
import sys
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def memory(monkeypatch):
    path = Path(__file__).resolve().parents[1] / "main.py"
    monkeypatch.syspath_prepend(str(path.parent))
    spec = importlib.util.spec_from_file_location("project_memory_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def workspace(tmp_path, memory):
    project = tmp_path / "project"
    project.mkdir()
    summary = tmp_path / "summary.md"
    summary.write_text("## 現況\n已完成資料模型。\n\n## 下一步\n驗證交接流程。", encoding="utf-8")
    config = memory.initialize(project, "example-project", "notebook-123")
    return SimpleNamespace(project=project, summary=summary, config=config, directory=memory.memory_path(project))


class FakeSources:
    """Implement only the public SDK operations used by the helper."""

    def __init__(self):
        self.rows = []
        self.documents = {}
        self.calls = []
        self.fail_ready = False
        self.fail_after_add = False
        self.bad_readback = False
        self.hide_sources = False

    async def list(self, notebook_id, *, strict=False):
        assert strict is True
        self.calls.append(("list", notebook_id))
        return [] if self.hide_sources else list(self.rows)

    async def add_text(self, notebook_id, title, content):
        self.calls.append(("add", notebook_id))
        source = SimpleNamespace(id=f"source-{len(self.rows) + 1}", title=title)
        self.rows.append(source)
        self.documents[source.id] = content
        if self.fail_after_add:
            raise TimeoutError("Remote write succeeded but response was lost")
        return source

    async def wait_until_ready(self, notebook_id, source_id, *, timeout=120):
        self.calls.append(("wait", notebook_id, source_id, timeout))
        if self.fail_ready:
            raise TimeoutError("Still processing")
        return next(source for source in self.rows if source.id == source_id)

    async def get_fulltext(self, notebook_id, source_id):
        self.calls.append(("read", notebook_id, source_id))
        content = "truncated content" if self.bad_readback else self.documents[source_id]
        return SimpleNamespace(content=content)


@pytest.fixture
def client():
    return SimpleNamespace(sources=FakeSources())


def tree_snapshot(project):
    return {str(path.relative_to(project)): path.read_bytes() for path in project.rglob("*") if path.is_file()}


def receipts(workspace):
    return list((workspace.directory / "receipts").glob("*.json"))


def run_sync(memory, client, workspace):
    return asyncio.run(memory.sync_sources(client, workspace.directory, workspace.config))


def test_local_checkpoint_keeps_content_identity_and_provenance(memory, workspace):
    first = memory.checkpoint(workspace.project, workspace.summary, session="session-a", model="model-a")
    second = memory.checkpoint(workspace.project, workspace.summary, parents=[first["checkpoint_id"]])
    loaded = memory.local_records(workspace.directory, workspace.config)
    assert loaded == [first, second]
    assert first["summary"] == workspace.summary.read_text(encoding="utf-8").strip()
    assert first["project_id"] == "example-project"
    assert first["session"] == "session-a"
    assert first["model"] == "model-a"
    assert first["checkpoint_id"] != second["checkpoint_id"]
    assert second["parents"] == [first["checkpoint_id"]]
    assert set(first["git"]) == {"commit", "branch", "dirty"}
    assert not receipts(workspace)


def test_initialize_same_binding_is_idempotent(memory, workspace):
    before = tree_snapshot(workspace.project)
    assert memory.initialize(workspace.project, "example-project", "notebook-123") == workspace.config
    assert tree_snapshot(workspace.project) == before


def test_project_remembers_named_account_without_changing_it(memory, tmp_path):
    config = memory.initialize(tmp_path, "my-project", "notebook-work", auth_profile="work")
    assert memory.load_config(memory.memory_path(tmp_path))["auth_profile"] == "work"
    with pytest.raises(memory.MemorySkillError):
        memory.initialize(tmp_path, "my-project", "notebook-work", auth_profile="personal")
    assert memory.load_config(memory.memory_path(tmp_path)) == config


def test_legacy_binding_defaults_to_default_profile_without_rewrite(memory, workspace):
    legacy = {key: value for key, value in workspace.config.items() if key != "auth_profile"}
    memory.atomic_json(workspace.directory / "config.json", legacy)
    before = tree_snapshot(workspace.project)
    config = memory.initialize(workspace.project, "example-project", "notebook-123")
    assert config["auth_profile"] == "default"
    assert tree_snapshot(workspace.project) == before


def test_remote_recall_uses_the_projects_credential_profile(memory, workspace, client, monkeypatch, tmp_path):
    calls = {}

    @contextmanager
    def auth(profile):
        calls["profile"] = profile
        yield tmp_path / profile / "storage_state.json"

    class ClientContext:
        async def __aenter__(self):
            return client

        async def __aexit__(self, *args):
            return False

    def from_storage(**kwargs):
        calls["storage"] = kwargs
        return ClientContext()

    sdk = SimpleNamespace(
        NotebookLMClient=SimpleNamespace(from_storage=from_storage),
        AuthError=PermissionError,
        NotebookLMError=RuntimeError,
    )
    monkeypatch.setitem(sys.modules, "notebooklm", sdk)
    monkeypatch.setattr(memory, "scoped_auth", auth)
    config = {**workspace.config, "auth_profile": "work"}
    result = asyncio.run(memory.remote_operation("recall", workspace.directory, config))
    assert calls["profile"] == "work"
    assert calls["storage"]["path"] == str(tmp_path / "work" / "storage_state.json")
    assert calls["storage"]["backend"] == "web"
    assert result["notebook_id"] == config["notebook_id"]


@pytest.mark.parametrize(
    "project_id,notebook_id", [("another-project", "notebook-123"), ("example-project", "other-nb")]
)
def test_mapping_changes_are_rejected(memory, workspace, project_id, notebook_id):
    before = tree_snapshot(workspace.project)
    with pytest.raises(memory.MemorySkillError):
        memory.initialize(workspace.project, project_id, notebook_id)
    assert tree_snapshot(workspace.project) == before


def test_sync_verifies_ingestion_and_deduplicates_on_repeat(memory, workspace, client):
    record = memory.checkpoint(workspace.project, workspace.summary)
    first = run_sync(memory, client, workspace)
    second = run_sync(memory, client, workspace)
    assert len(client.sources.rows) == 1
    assert [call[0] for call in client.sources.calls].count("add") == 1
    assert first["synced"][0]["source_id"] == second["synced"][0]["source_id"]
    assert len(receipts(workspace)) == 1
    receipt = json.loads(receipts(workspace)[0].read_text())
    assert receipt["checkpoint_id"] == record["checkpoint_id"]
    assert receipt["notebook_id"] == workspace.config["notebook_id"]
    assert len(receipt["sha256"]) == 64
    assert [call[0] for call in client.sources.calls][:4] == ["list", "add", "wait", "read"]


def test_existing_remote_source_is_reused_without_local_receipt(memory, workspace, client):
    record = memory.checkpoint(workspace.project, workspace.summary)
    asyncio.run(client.sources.add_text("notebook-123", memory.source_title(record), memory.source_document(record)))
    client.sources.calls.clear()
    run_sync(memory, client, workspace)
    assert len(receipts(workspace)) == 1
    assert all(call[0] != "add" for call in client.sources.calls)


def test_receipt_does_not_hide_a_deleted_remote_source(memory, workspace, client):
    memory.checkpoint(workspace.project, workspace.summary)
    run_sync(memory, client, workspace)
    client.sources.rows.clear()
    client.sources.documents.clear()
    client.sources.calls.clear()
    run_sync(memory, client, workspace)
    assert [call[0] for call in client.sources.calls] == ["list", "add", "wait", "read"]
    assert len(client.sources.rows) == 1
    assert len(receipts(workspace)) == 1


@pytest.mark.parametrize("available_evidence", ["receipt_only", "remote_only"])
def test_edited_checkpoint_identity_cannot_create_another_source(memory, workspace, client, available_evidence):
    record = memory.checkpoint(workspace.project, workspace.summary)
    run_sync(memory, client, workspace)
    if available_evidence == "receipt_only":
        client.sources.rows.clear()
    else:
        receipts(workspace)[0].unlink()
    changed = {**record, "summary": "Edited summary must use a new checkpoint ID."}
    memory.atomic_json(workspace.directory / "checkpoints" / (record["checkpoint_id"] + ".json"), changed)
    before = tree_snapshot(workspace.project)
    client.sources.calls.clear()
    with pytest.raises(memory.MemorySkillError):
        run_sync(memory, client, workspace)
    assert all(call[0] != "add" for call in client.sources.calls)
    assert tree_snapshot(workspace.project) == before


@pytest.mark.parametrize("failure", ["fail_ready", "bad_readback", "fail_after_add"])
def test_unverified_sync_has_no_receipt_and_retry_reuses_source(memory, workspace, client, failure):
    record = memory.checkpoint(workspace.project, workspace.summary)
    setattr(client.sources, failure, True)
    with pytest.raises((TimeoutError, memory.MemorySkillError)):
        run_sync(memory, client, workspace)
    assert not receipts(workspace)
    assert memory.local_records(workspace.directory, workspace.config) == [record]
    setattr(client.sources, failure, False)
    run_sync(memory, client, workspace)
    assert len(client.sources.rows) == 1
    assert len(receipts(workspace)) == 1


def test_ambiguous_write_is_not_repeated_before_source_becomes_visible(memory, workspace, client):
    memory.checkpoint(workspace.project, workspace.summary)
    client.sources.fail_after_add = True
    client.sources.hide_sources = True
    with pytest.raises(TimeoutError):
        run_sync(memory, client, workspace)
    client.sources.fail_after_add = False
    with pytest.raises(memory.MemorySkillError):
        run_sync(memory, client, workspace)
    assert not receipts(workspace)
    assert [call[0] for call in client.sources.calls].count("add") == 1
    client.sources.hide_sources = False
    run_sync(memory, client, workspace)
    assert len(receipts(workspace)) == 1
    assert [call[0] for call in client.sources.calls].count("add") == 1


def test_duplicate_remote_titles_fail_without_additional_upload(memory, workspace, client):
    record = memory.checkpoint(workspace.project, workspace.summary)
    title = memory.source_title(record)
    client.sources.rows = [SimpleNamespace(id="one", title=title), SimpleNamespace(id="two", title=title)]
    with pytest.raises(memory.MemorySkillError):
        run_sync(memory, client, workspace)
    assert not receipts(workspace)
    assert [call[0] for call in client.sources.calls] == ["list"]


def seed_remote(memory, client, base, project_id, checkpoint_id, created_at):
    record = {**base, "project_id": project_id, "checkpoint_id": checkpoint_id, "created_at": created_at}
    return asyncio.run(
        client.sources.add_text("notebook-123", memory.source_title(record), memory.source_document(record))
    )


def test_recall_is_project_scoped_and_orders_by_checkpoint_time(memory, workspace, client):
    record = memory.checkpoint(workspace.project, workspace.summary)
    project_id = workspace.config["project_id"]
    old = seed_remote(memory, client, record, project_id, "a" * 32, "2026-01-01T01:00:00Z")
    foreign = seed_remote(memory, client, record, "another-project", "b" * 32, "2026-12-01T00:00:00Z")
    newest = seed_remote(memory, client, record, project_id, "c" * 32, "2026-01-03T00:00:00Z")
    middle = seed_remote(memory, client, record, project_id, "d" * 32, "2026-01-02T00:00:00Z")
    collision = seed_remote(memory, client, record, project_id + "-copy", "e" * 32, "2026-12-02T00:00:00Z")
    client.sources.calls.clear()
    result = asyncio.run(memory.recall_sources(client, workspace.config, limit=2))
    assert [source["source_id"] for source in result["sources"]] == [newest.id, middle.id]
    assert result["total"] == 3
    assert result["has_more"] is True
    assert {call[2] for call in client.sources.calls if call[0] == "read"}.isdisjoint(
        {old.id, foreign.id, collision.id}
    )
    assert all(call[1] == "notebook-123" for call in client.sources.calls)


@pytest.mark.parametrize("invalid_content", ["", "wrong checkpoint identity"])
def test_recall_refuses_missing_or_mismatched_remote_content(memory, workspace, client, invalid_content):
    record = memory.checkpoint(workspace.project, workspace.summary)
    source = seed_remote(memory, client, record, record["project_id"], record["checkpoint_id"], record["created_at"])
    client.sources.documents[source.id] = invalid_content
    with pytest.raises(memory.MemorySkillError):
        asyncio.run(memory.recall_sources(client, workspace.config))


def test_recall_empty_project_returns_no_invented_history(memory, workspace, client):
    result = asyncio.run(memory.recall_sources(client, workspace.config))
    assert result["sources"] == []
    assert result["total"] == 0
    assert result["has_more"] is False
    assert [call[0] for call in client.sources.calls] == ["list"]


@pytest.mark.parametrize("limit", [0, -1])
def test_recall_invalid_limit_does_not_access_network(memory, workspace, monkeypatch, capsys, limit):
    def reject_remote(*_args, **_kwargs):
        pytest.fail("Invalid recall limit accessed NotebookLM")

    monkeypatch.setattr(memory, "remote_operation", reject_remote)
    result = memory.main(["--project", str(workspace.project), "recall", "--limit", str(limit)])
    assert result == 1
    assert json.loads(capsys.readouterr().out)["success"] is False


def test_dry_run_initialization_creates_no_files(memory, tmp_path, capsys):
    result = memory.main(
        [
            "--project",
            str(tmp_path),
            "--dry-run",
            "init",
            "--project-id",
            "new-project",
            "--notebook-id",
            "notebook-123",
        ]
    )
    assert result == 0
    assert json.loads(capsys.readouterr().out)["success"] is True
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("command", [["checkpoint"], ["sync"], ["recall"]])
def test_dry_run_commands_never_write_or_access_network(memory, workspace, monkeypatch, capsys, command):
    def reject_remote(*_args, **_kwargs):
        pytest.fail("Dry-run accessed NotebookLM")

    monkeypatch.setattr(memory, "remote_operation", reject_remote)
    memory.checkpoint(workspace.project, workspace.summary)
    before = tree_snapshot(workspace.project)
    extra = ["--file", str(workspace.summary)] if command == ["checkpoint"] else []
    result = memory.main(["--project", str(workspace.project), "--dry-run", *command, *extra])
    assert result == 0
    assert json.loads(capsys.readouterr().out)["success"] is True
    assert tree_snapshot(workspace.project) == before


def test_sync_cli_reports_remote_failure_as_failure(memory, workspace, monkeypatch, capsys):
    async def fail_remote(*_args, **_kwargs):
        raise memory.MemorySkillError("Remote processing failed", "NOTEBOOKLM_ERROR")

    monkeypatch.setattr(memory, "remote_operation", fail_remote)
    memory.checkpoint(workspace.project, workspace.summary)
    result = memory.main(["--project", str(workspace.project), "--json-output", "--yes", "sync"])
    output = json.loads(capsys.readouterr().out)
    assert result == 1
    assert output["success"] is False
    assert output["error"]["error_code"] == "NOTEBOOKLM_ERROR"
    assert not receipts(workspace)


def test_checkpoint_cannot_join_an_in_progress_upload_approval(memory, workspace, client, monkeypatch, capsys):
    record = memory.checkpoint(workspace.project, workspace.summary)
    concurrent_summary = workspace.summary.with_name("concurrent.md")
    concurrent_summary.write_text("Not reviewed for this upload.", encoding="utf-8")

    def approve_after_competing_writer(_prompt):
        preview = json.loads(capsys.readouterr().err)
        assert preview["titles"] == [memory.source_title(record)]
        with pytest.raises(memory.MemorySkillError) as failure:
            memory.checkpoint(workspace.project, concurrent_summary)
        assert failure.value.error_code == "MEMORY_BUSY"
        return "yes"

    async def use_fake_remote(command, directory, config, limit=5):
        assert command == "sync"
        return await memory.sync_sources(client, directory, config)

    monkeypatch.setattr(memory.sys, "stdin", SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr("builtins.input", approve_after_competing_writer)
    monkeypatch.setattr(memory, "remote_operation", use_fake_remote)
    result = memory.main(["--project", str(workspace.project), "sync"])
    assert result == 0
    assert json.loads(capsys.readouterr().out)["success"] is True
    assert [source.title for source in client.sources.rows] == [memory.source_title(record)]
    assert memory.local_records(workspace.directory, workspace.config) == [record]
