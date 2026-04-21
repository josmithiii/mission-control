"""Read the Mission Control task board from a single JSON file.

Canonical location: ~/.claude/mission-control/tasks.json

Schema:

    {
        "tasks": [
            {
                "id": "uuid-or-slug",
                "title": "Short title",
                "status": "todo" | "in_progress" | "done",
                "assignee": "user" | "claw",
                "project": "openclaw",              // optional
                "updated": "2026-04-21T10:00:00Z",  // optional ISO8601
                "notes": "free text"                // optional
            }
        ]
    }

OpenClaw is responsible for writing this file; Mission Control only reads it.
Missing file → empty board (not an error — the file doesn't exist yet).
Malformed JSON or schema violations → raise. (Fail fast.)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field


TaskStatus = Literal["todo", "in_progress", "done"]
Assignee = Literal["user", "claw"]

STATUS_ORDER: tuple[TaskStatus, ...] = ("todo", "in_progress", "done")


class Task(BaseModel):
    id: str
    title: str
    status: TaskStatus
    assignee: Assignee
    project: str | None = None
    updated: str | None = None
    notes: str | None = None


class TaskBoard(BaseModel):
    tasks: list[Task] = Field(default_factory=list)

    def grouped_by_status(self) -> dict[TaskStatus, list[Task]]:
        groups: dict[TaskStatus, list[Task]] = {s: [] for s in STATUS_ORDER}
        for t in self.tasks:
            groups[t.status].append(t)
        return groups


def load_tasks(path: Path) -> TaskBoard:
    if not path.exists():
        return TaskBoard()
    raw = json.loads(path.read_text())
    return TaskBoard.model_validate(raw)
