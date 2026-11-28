"""Side effects of task changes: notification messages for the assignee."""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Task, TaskStatus, utcnow
from app.services.notifications import Notifier

logger = logging.getLogger("taskflow.task_events")

REMINDER_BEFORE = timedelta(hours=24)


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


def reminder_time(task: Task) -> datetime | None:
    """When the DeadlineReminder should fire, or None if the task needs no reminder.

    No reminder when the task is done, unassigned, has no deadline, or the deadline is
    already less than 24h away (the TaskAssigned email already shows the deadline).
    """
    if task.assignee_id is None or task.deadline is None or task.status == TaskStatus.DONE:
        return None
    fire_at = task.deadline - REMINDER_BEFORE
    return fire_at if fire_at > utcnow() else None


def cancel_reminder(task: Task, notifier: Notifier) -> None:
    """Cancels the scheduled reminder of a task (if any). Caller commits."""
    if task.reminder_seq_number is None:
        return
    try:
        notifier.cancel(task.reminder_seq_number)
    except Exception:
        # Already delivered or expired: nothing left to cancel
        logger.warning("Could not cancel reminder %s of task %s", task.reminder_seq_number, task.id)
    task.reminder_seq_number = None


def _sync_reminder(db: Session, task: Task, notifier: Notifier) -> None:
    cancel_reminder(task, notifier)
    fire_at = reminder_time(task)
    if fire_at is not None:
        task.reminder_seq_number = notifier.schedule(build_message("DeadlineReminder", task), fire_at)
    db.commit()


def on_task_saved(db: Session, task: Task, before: TaskSnapshot, notifier: Notifier) -> None:
    """Called after a task was created or updated and committed.

    Notification failures are logged, never raised: the task change itself already succeeded.
    """
    if task.assignee_id is not None and task.assignee_id != before.assignee_id:
        try:
            notifier.publish(build_message("TaskAssigned", task))
        except Exception:
            logger.exception("Could not publish TaskAssigned for task %s", task.id)

    after = TaskSnapshot.of(task)
    reminder_inputs_changed = (
        after.assignee_id != before.assignee_id
        or after.deadline != before.deadline
        or (after.status == TaskStatus.DONE) != (before.status == TaskStatus.DONE)
    )
    if reminder_inputs_changed:
        try:
            _sync_reminder(db, task, notifier)
        except Exception:
            db.rollback()
            logger.exception("Could not schedule the deadline reminder for task %s", task.id)
