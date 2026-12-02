"""HTTP API entrypoint wiring auth and task management."""

from src.auth import issue_token, verify_token
from src.tasks import TaskService

_service = TaskService()


def post_login(user_id: str) -> dict:
    return issue_token(user_id)


def post_task(token: str, task_id: str, title: str, owner_id: str) -> dict:
    if not verify_token(token):
        raise PermissionError("Unauthorized")
    return _service.create_task(task_id, title, owner_id)
