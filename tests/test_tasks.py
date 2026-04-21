"""Tests for task board loading."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.sources import tasks as tasks_src


def test_missing_file_returns_empty_board(tmp_path: Path) -> None:
    board = tasks_src.load_tasks(tmp_path / "tasks.json")
    assert board.tasks == []


def test_loads_valid_board(tmp_path: Path) -> None:
    f = tmp_path / "tasks.json"
    f.write_text(
        json.dumps(
            {
                "tasks": [
                    {
                        "id": "t1",
                        "title": "Ship v0.1",
                        "status": "in_progress",
                        "assignee": "claw",
                        "project": "mission-control",
                        "updated": "2026-04-21T10:00:00Z",
                        "notes": "scaffolding",
                    }
                ]
            }
        )
    )
    board = tasks_src.load_tasks(f)
    assert len(board.tasks) == 1
    assert board.tasks[0].title == "Ship v0.1"
    assert board.tasks[0].status == "in_progress"


def test_grouped_by_status_has_all_columns(tmp_path: Path) -> None:
    f = tmp_path / "tasks.json"
    f.write_text(
        json.dumps(
            {
                "tasks": [
                    {"id": "a", "title": "A", "status": "todo", "assignee": "user"},
                    {"id": "b", "title": "B", "status": "done", "assignee": "claw"},
                ]
            }
        )
    )
    board = tasks_src.load_tasks(f)
    groups = board.grouped_by_status()
    assert set(groups.keys()) == {"todo", "in_progress", "done"}
    assert len(groups["todo"]) == 1
    assert len(groups["in_progress"]) == 0
    assert len(groups["done"]) == 1


def test_invalid_status_raises(tmp_path: Path) -> None:
    f = tmp_path / "tasks.json"
    f.write_text(
        json.dumps(
            {
                "tasks": [
                    {
                        "id": "t1",
                        "title": "bad",
                        "status": "blocked",
                        "assignee": "user",
                    }
                ]
            }
        )
    )
    with pytest.raises(ValidationError):
        tasks_src.load_tasks(f)


def test_invalid_assignee_raises(tmp_path: Path) -> None:
    f = tmp_path / "tasks.json"
    f.write_text(
        json.dumps(
            {
                "tasks": [
                    {
                        "id": "t1",
                        "title": "bad",
                        "status": "todo",
                        "assignee": "bob",
                    }
                ]
            }
        )
    )
    with pytest.raises(ValidationError):
        tasks_src.load_tasks(f)


def test_malformed_json_raises(tmp_path: Path) -> None:
    f = tmp_path / "tasks.json"
    f.write_text("{not json")
    with pytest.raises(json.JSONDecodeError):
        tasks_src.load_tasks(f)
