"""Runtime paths for Mission Control.

Everything is overridable via env vars so tests can point at fixture dirs and
a future Docker build can point at mounted volumes.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Paths:
    claude_home: Path
    projects_dir: Path
    tasks_file: Path

    @classmethod
    def from_env(cls) -> "Paths":
        claude_home = Path(
            os.environ.get("MC_CLAUDE_HOME", str(Path.home() / ".claude"))
        ).expanduser()
        projects_dir = claude_home / "projects"
        tasks_file = Path(
            os.environ.get(
                "MC_TASKS_FILE",
                str(claude_home / "mission-control" / "tasks.json"),
            )
        ).expanduser()
        return cls(
            claude_home=claude_home,
            projects_dir=projects_dir,
            tasks_file=tasks_file,
        )
