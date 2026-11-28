"""Side effects of task changes: notification messages for the assignee."""

import logging
from dataclasses import dataclass
from datetime import datetime

from app.config import get_settings
from app.models import Task
from app.services.notifications import Notifier

logger = logging.getLogger("taskflow.task_events")


@dataclass(frozen=True)
class TaskSnapshot:
    assignee_id: int | None
    deadline: datetime | None
    status: str | None

    @classmethod
    def of(cls, task: Task | None) -> "TaskSnapshot":
        if task is None:
            return cls(None, None, None)
        return cls(task.assignee_id, task.deadline, task.status)


def _deadline_iso(deadline: datetime | None) -> str | None:
    return deadline.isoformat() + "Z" if deadline else None


def build_message(kind: str, task: Task) -> dict:
    assignee = task.assignee
    return {
        "type": kind,
        "taskId": task.id,
        "taskTitle": task.title,
        "projectName": task.project.name,
        "recipientEmail": assignee.email if assignee else None,
        "recipientName": assignee.display_name if assignee else None,
        "deadline": _deadline_iso(task.deadline),
        "link": f"{get_settings().app_base_url}/tasks/{task.id}",
    }


def on_task_saved(task: Task, before: TaskSnapshot, notifier: Notifier) -> None:
    """Called after a task was created or updated and committed.

    Notification failures are logged, never raised: the task change itself already succeeded.
    """
    if task.assignee_id is not None and task.assignee_id != before.assignee_id:
        try:
            notifier.publish(build_message("TaskAssigned", task))
        except Exception:
            logger.exception("Could not publish TaskAssigned for task %s", task.id)
