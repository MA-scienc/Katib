"""A2A task storage – in-memory task store for Katib."""

from __future__ import annotations

import uuid
from typing import Dict, Optional

from katib.a2a.models import A2ATask, A2ATaskStatus


class TaskStore:
    """Thread-safe in-memory store for A2A tasks.

    Production deployments should swap this for a persistent backend
    (e.g. Redis, Cosmos DB, or a relational store).
    """

    def __init__(self) -> None:
        self._tasks: Dict[str, A2ATask] = {}

    def create_task(self) -> A2ATask:
        """Create and store a new task with a generated ID."""
        task_id = str(uuid.uuid4())
        task = A2ATask(id=task_id, status=A2ATaskStatus.SUBMITTED)
        self._tasks[task_id] = task
        return task

    def get_task(self, task_id: str) -> Optional[A2ATask]:
        """Retrieve a task by ID, or ``None`` if not found."""
        return self._tasks.get(task_id)

    def update_task(self, task: A2ATask) -> None:
        """Persist an updated task back to the store."""
        self._tasks[task.id] = task

    def delete_task(self, task_id: str) -> bool:
        """Remove a task by ID. Returns ``True`` if it existed."""
        return self._tasks.pop(task_id, None) is not None
