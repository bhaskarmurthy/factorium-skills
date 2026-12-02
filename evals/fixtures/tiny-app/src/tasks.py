"""Task management domain service."""

from typing import Dict, List


class TaskService:
    def __init__(self) -> None:
        self._tasks: Dict[str, dict] = {}

    def create_task(self, task_id: str, title: str, owner_id: str) -> dict:
        task = {"id": task_id, "title": title, "owner_id": owner_id, "done": False}
        self._tasks[task_id] = task
        return task

    def complete_task(self, task_id: str) -> dict:
        task = self._tasks[task_id]
        task["done"] = True
        return task

    def list_tasks(self, owner_id: str) -> List[dict]:
        return [t for t in self._tasks.values() if t["owner_id"] == owner_id]
