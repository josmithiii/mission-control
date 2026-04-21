"""Tests for memory scanning and frontmatter parsing."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.sources import memory as memory_src


def _write(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body)


def test_scan_empty_projects_dir(tmp_path: Path) -> None:
    scan = memory_src.scan_memories(tmp_path)
    assert scan.entries == []
    assert scan.errors == []


def test_scan_missing_projects_dir(tmp_path: Path) -> None:
    scan = memory_src.scan_memories(tmp_path / "does-not-exist")
    assert scan.entries == []
    assert scan.errors == []


def test_parses_valid_entry(tmp_path: Path) -> None:
    _write(
        tmp_path / "proj-a" / "memory" / "docker.md",
        "---\n"
        "name: docker-setup\n"
        "description: Docker setup notes\n"
        "type: project\n"
        "---\n"
        "\n"
        "Details here.\n",
    )
    scan = memory_src.scan_memories(tmp_path)
    assert len(scan.entries) == 1
    assert scan.errors == []
    e = scan.entries[0]
    assert e.name == "docker-setup"
    assert e.description == "Docker setup notes"
    assert e.type == "project"
    assert e.project == "proj-a"
    assert e.filename == "docker.md"
    assert "Details here." in e.body
    assert e.is_index is False


def test_parses_memory_md_index_without_frontmatter(tmp_path: Path) -> None:
    _write(
        tmp_path / "proj-a" / "memory" / "MEMORY.md",
        "# MEMORY — project index\n\n- foo\n",
    )
    scan = memory_src.scan_memories(tmp_path)
    assert len(scan.entries) == 1
    e = scan.entries[0]
    assert e.is_index is True
    assert e.type == "index"
    assert "project index" in e.body


def test_missing_frontmatter_collected_as_error(tmp_path: Path) -> None:
    _write(tmp_path / "proj-a" / "memory" / "broken.md", "# Just markdown\n")
    _write(
        tmp_path / "proj-a" / "memory" / "ok.md",
        "---\nname: ok\ndescription: d\ntype: user\n---\nbody\n",
    )
    scan = memory_src.scan_memories(tmp_path)
    # Good entry still surfaces.
    assert len(scan.entries) == 1
    assert scan.entries[0].name == "ok"
    # Bad entry is reported, not hidden.
    assert len(scan.errors) == 1
    err = scan.errors[0]
    assert err.path.name == "broken.md"
    assert "missing required" in err.message


def test_parse_entry_direct_still_raises(tmp_path: Path) -> None:
    """The low-level parser fails fast; only the scan wrapper softens errors."""
    f = tmp_path / "bad.md"
    f.write_text("# no frontmatter\n")
    with pytest.raises(memory_src.MemoryParseError):
        memory_src._parse_entry(f, "proj")


def test_unknown_type_collected_as_error(tmp_path: Path) -> None:
    _write(
        tmp_path / "proj-a" / "memory" / "weird.md",
        "---\nname: x\ndescription: y\ntype: bogus\n---\nbody\n",
    )
    scan = memory_src.scan_memories(tmp_path)
    assert scan.entries == []
    assert len(scan.errors) == 1
    assert "unknown memory type" in scan.errors[0].message


def test_ordering_index_first(tmp_path: Path) -> None:
    _write(
        tmp_path / "proj-a" / "memory" / "alpha.md",
        "---\nname: alpha\ndescription: d\ntype: user\n---\n",
    )
    _write(
        tmp_path / "proj-a" / "memory" / "MEMORY.md",
        "# index\n",
    )
    _write(
        tmp_path / "proj-a" / "memory" / "zebra.md",
        "---\nname: zebra\ndescription: d\ntype: user\n---\n",
    )
    scan = memory_src.scan_memories(tmp_path)
    assert [e.filename for e in scan.entries] == ["MEMORY.md", "alpha.md", "zebra.md"]


def test_find_entry(tmp_path: Path) -> None:
    _write(
        tmp_path / "proj-a" / "memory" / "one.md",
        "---\nname: one\ndescription: d\ntype: reference\n---\nbody\n",
    )
    found = memory_src.find_entry(tmp_path, "proj-a", "one.md")
    assert found is not None
    assert found.name == "one"
    missing = memory_src.find_entry(tmp_path, "proj-a", "nope.md")
    assert missing is None


def test_group_by_project(tmp_path: Path) -> None:
    _write(
        tmp_path / "proj-a" / "memory" / "a.md",
        "---\nname: a\ndescription: d\ntype: user\n---\n",
    )
    _write(
        tmp_path / "proj-b" / "memory" / "b.md",
        "---\nname: b\ndescription: d\ntype: user\n---\n",
    )
    scan = memory_src.scan_memories(tmp_path)
    groups = memory_src.group_by_project(scan)
    assert [g.project for g in groups] == ["proj-a", "proj-b"]
    assert len(groups[0].entries) == 1


def test_display_name_reconstructs_path() -> None:
    g = memory_src.ProjectGroup(project="-home-user-w-openclaw")
    assert g.display_name == "/home/user/w/openclaw"
