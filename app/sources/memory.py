"""Scan and parse auto-memory files written by Claude Code / OpenClaw.

Layout:
    <projects_dir>/<project_slug>/memory/MEMORY.md      (index, no frontmatter)
    <projects_dir>/<project_slug>/memory/*.md           (entries with YAML frontmatter)

Entries are expected to have frontmatter with `name`, `description`, and
`type` fields. We fail fast (raise) if an entry is missing those — this is
research code; silent fallbacks hide bugs.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import frontmatter

log = logging.getLogger(__name__)

MemoryType = Literal["user", "feedback", "project", "reference", "index", "other"]

VALID_TYPES: set[str] = {"user", "feedback", "project", "reference"}


@dataclass(frozen=True)
class MemoryEntry:
    project: str                # e.g. "-home-user-w-openclaw"
    filename: str               # e.g. "docker-openclaw-setup.md"
    path: Path
    name: str
    description: str
    type: MemoryType
    body: str
    is_index: bool = False

    @property
    def slug(self) -> str:
        return self.filename.removesuffix(".md")


class MemoryParseError(ValueError):
    """Raised when a memory file is malformed."""


def _parse_entry(path: Path, project: str) -> MemoryEntry:
    post = frontmatter.load(path)
    is_index = path.name == "MEMORY.md"

    if is_index:
        return MemoryEntry(
            project=project,
            filename=path.name,
            path=path,
            name=post.metadata.get("name", "MEMORY index"),
            description=post.metadata.get("description", "Project memory index"),
            type="index",
            body=post.content,
            is_index=True,
        )

    # Non-index files must have the standard auto-memory frontmatter.
    missing = [k for k in ("name", "description", "type") if k not in post.metadata]
    if missing:
        raise MemoryParseError(
            f"{path}: missing required frontmatter keys: {missing}"
        )

    mem_type = post.metadata["type"]
    if mem_type not in VALID_TYPES:
        raise MemoryParseError(
            f"{path}: unknown memory type {mem_type!r} "
            f"(expected one of {sorted(VALID_TYPES)})"
        )

    return MemoryEntry(
        project=project,
        filename=path.name,
        path=path,
        name=str(post.metadata["name"]),
        description=str(post.metadata["description"]),
        type=mem_type,  # type: ignore[arg-type]
        body=post.content,
    )


@dataclass(frozen=True)
class MemoryScanError:
    path: Path
    project: str
    message: str


@dataclass
class ScanResult:
    entries: list[MemoryEntry] = field(default_factory=list)
    errors: list[MemoryScanError] = field(default_factory=list)

    def __len__(self) -> int:
        return len(self.entries)

    def __iter__(self):
        return iter(self.entries)


def scan_memories(projects_dir: Path) -> ScanResult:
    """Walk every project's memory/ dir and return parsed entries + errors.

    Ordering: projects alphabetical; within a project, MEMORY.md first then
    entries alphabetical.

    Per-file parse errors are collected into `result.errors` and logged as
    warnings. They do not abort the scan — otherwise one malformed file
    would hide every other memory from the UI. Research-code fail-fast is
    preserved at the parser level (_parse_entry still raises).
    """
    result = ScanResult()
    if not projects_dir.exists():
        return result
    for project_dir in sorted(projects_dir.iterdir()):
        mem_dir = project_dir / "memory"
        if not mem_dir.is_dir():
            continue
        md_files = sorted(
            mem_dir.glob("*.md"),
            key=lambda p: (p.name != "MEMORY.md", p.name),
        )
        for md_path in md_files:
            try:
                result.entries.append(_parse_entry(md_path, project_dir.name))
            except MemoryParseError as e:
                log.warning("memory parse error: %s", e)
                result.errors.append(
                    MemoryScanError(
                        path=md_path,
                        project=project_dir.name,
                        message=str(e).split(": ", 1)[-1],
                    )
                )
    return result


def find_entry(
    projects_dir: Path, project: str, filename: str
) -> MemoryEntry | None:
    """Load a single entry by project slug + filename."""
    path = projects_dir / project / "memory" / filename
    if not path.is_file():
        return None
    return _parse_entry(path, project)


@dataclass
class ProjectGroup:
    project: str
    entries: list[MemoryEntry] = field(default_factory=list)

    @property
    def display_name(self) -> str:
        # Project slugs are the absolute path with "/" replaced by "-".
        # Strip the leading "-" and convert back for a readable label.
        s = self.project.lstrip("-")
        return "/" + s.replace("-", "/")


def group_by_project(
    entries: list[MemoryEntry] | ScanResult,
) -> list[ProjectGroup]:
    items = entries.entries if isinstance(entries, ScanResult) else entries
    groups: dict[str, ProjectGroup] = {}
    for e in items:
        groups.setdefault(e.project, ProjectGroup(project=e.project)).entries.append(e)
    return sorted(groups.values(), key=lambda g: g.project)
