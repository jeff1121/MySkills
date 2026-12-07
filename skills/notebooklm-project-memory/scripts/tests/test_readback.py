"""Strict source readback checks with synthetic Markdown and plain-text fixtures."""

import importlib.util
from pathlib import Path

import pytest


@pytest.fixture
def memory(monkeypatch):
    path = Path(__file__).resolve().parents[1] / "main.py"
    monkeypatch.syspath_prepend(str(path.parent))
    spec = importlib.util.spec_from_file_location("readback_memory_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def transformed():
    summary = """# Snapshot

## Goal
數值必須是 42，不可以刪除資料。

- path: `skills/<name>/SKILL.md`
- 保留 alpha-beta 與底線 snake_case。

| Version | Result |
| --- | --- |
| v2 | 42 |

## Next
尾段：重新驗證。
"""
    rendered = """Snapshot
Goal
數值必須是 42，不可以刪除資料。
path: skills/<name>/SKILL.md
保留 alpha-beta 與底線 snake_case。
Version\tResult
v2\t42
Next
尾段：重新驗證。
"""
    checkpoint_id = "a" * 32
    legacy = checkpoint_id + "\n" + rendered.replace("skills/<name>/SKILL.md", "skills/\n<name>\n/SKILL.md")
    return {"checkpoint_id": checkpoint_id, "summary": summary}, legacy, rendered


def test_original_raw_markdown_readback_remains_supported(memory, transformed):
    record, _, _ = transformed
    memory.verify_source(record, record["checkpoint_id"] + "\n" + record["summary"])


def test_rendered_blocks_preserve_full_content_despite_legacy_run_splits(memory, transformed):
    record, legacy, rendered = transformed
    assert "skills/<name>/SKILL.md" not in legacy
    memory.verify_source(record, legacy, rendered)


@pytest.mark.parametrize(
    "before,after",
    [("數值必須是 42", "數值必須是 24"), ("不可以刪除資料", "可以刪除資料"), ("尾段：重新驗證。", "")],
)
def test_rendered_readback_rejects_changed_or_missing_content(memory, transformed, before, after):
    record, legacy, rendered = transformed
    with pytest.raises(memory.MemorySkillError):
        memory.verify_source(record, legacy.replace(before, after), rendered.replace(before, after))


def test_checkpoint_identity_must_still_be_present_in_legacy_readback(memory, transformed):
    record, legacy, rendered = transformed
    with pytest.raises(memory.MemorySkillError):
        memory.verify_source(record, legacy.replace(record["checkpoint_id"], "other-id"), rendered)


@pytest.mark.parametrize(
    "summary,rendered",
    [
        ("[guide](https://example.invalid/spec)", "guide"),
        ("![diagram](https://example.invalid/architecture.png)", "diagram"),
        ("[guide][ref]\n\n[ref]: https://example.invalid/spec", "guide"),
    ],
)
def test_fallback_rejects_links_or_images_whose_targets_are_not_verifiable(memory, summary, rendered):
    record = {"checkpoint_id": "b" * 32, "summary": summary}
    with pytest.raises(memory.MemorySkillError):
        memory.verify_source(record, record["checkpoint_id"] + "\n" + rendered, rendered)


def test_plaintext_alone_with_split_runs_is_not_accepted_as_exact_content(memory, transformed):
    record, legacy, _ = transformed
    with pytest.raises(memory.MemorySkillError):
        memory.verify_source(record, legacy)


def test_fallback_does_not_remove_literal_punctuation(memory, transformed):
    record, legacy, rendered = transformed
    with pytest.raises(memory.MemorySkillError):
        memory.verify_source(
            record, legacy.replace("alpha-beta", "alphabeta"), rendered.replace("alpha-beta", "alphabeta")
        )
