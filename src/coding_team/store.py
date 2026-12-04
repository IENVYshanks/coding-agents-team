from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Protocol, cast

from .models import CodingTask


class TaskStore(Protocol):
    def save(self, task: CodingTask) -> None: ...

    def load(self, task_id: str) -> CodingTask: ...

    def append_event(self, task_id: str, occurred_at: str, state: str) -> None: ...


class SQLiteTaskStore:
    """Transactional task state plus an append-only workflow event log."""

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(path)
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA journal_mode=WAL")
        self._connection.execute("PRAGMA foreign_keys=ON")
        self._connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id TEXT PRIMARY KEY,
                record_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS task_events (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id TEXT NOT NULL,
                occurred_at TEXT NOT NULL,
                state TEXT NOT NULL,
                FOREIGN KEY (task_id) REFERENCES tasks(id)
            );
            """
        )
        self._connection.commit()

    def close(self) -> None:
        self._connection.close()

    def save(self, task: CodingTask) -> None:
        record = json.dumps(task.to_dict(), sort_keys=True, separators=(",", ":"))
        updated_at = task.history[-1]["at"] if task.history else task.created_at
        self._connection.execute(
            """
            INSERT INTO tasks (id, record_json, updated_at) VALUES (?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                record_json = excluded.record_json,
                updated_at = excluded.updated_at
            """,
            (task.id, record, updated_at),
        )
        self._connection.commit()

    def load(self, task_id: str) -> CodingTask:
        if not task_id or any(character not in "0123456789abcdef-" for character in task_id):
            raise ValueError("invalid task id")
        row = self._connection.execute(
            "SELECT record_json FROM tasks WHERE id = ?", (task_id,)
        ).fetchone()
        if row is None:
            raise KeyError(f"task not found: {task_id}")
        value = json.loads(row["record_json"])
        if not isinstance(value, dict):
            raise TypeError("invalid task record")
        return CodingTask.from_dict(cast(dict[str, Any], value))

    def append_event(self, task_id: str, occurred_at: str, state: str) -> None:
        self._connection.execute(
            "INSERT INTO task_events (task_id, occurred_at, state) VALUES (?, ?, ?)",
            (task_id, occurred_at, state),
        )
        self._connection.commit()

    def events(self, task_id: str) -> list[dict[str, str | int]]:
        rows = self._connection.execute(
            """SELECT event_id, occurred_at, state FROM task_events
               WHERE task_id = ? ORDER BY event_id""",
            (task_id,),
        ).fetchall()
        return [dict(row) for row in rows]

