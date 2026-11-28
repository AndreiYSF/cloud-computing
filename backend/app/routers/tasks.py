from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import (
    get_accessible_project,
    get_accessible_task,
    get_current_user,
    is_project_member,
    require_admin,
)
from app.models import Project, Task, User
from app.routers.attachments import delete_blobs
from app.schemas import PriorityName, StatusName, TaskCreate, TaskOut, TaskUpdate
from app.services.notifications import Notifier, get_notifier
from app.services.storage import AttachmentStorage, get_storage
from app.services.task_events import TaskSnapshot, cancel_reminder, on_task_saved

router = APIRouter(tags=["tasks"])


def _check_assignee(db: Session, project_id: int, assignee_id: int | None) -> None:
    if assignee_id is not None and not is_project_member(db, project_id, assignee_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Assignee must be a member of the project",
        )


@router.get("/projects/{project_id}/tasks", response_model=list[TaskOut])
def list_tasks(
    project: Project = Depends(get_accessible_project),
    status_filter: StatusName | None = Query(None, alias="status"),
    priority: PriorityName | None = None,
    assignee: str | None = Query(None, description='User id, or "me"'),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Task]:
    query = select(Task).where(Task.project_id == project.id).order_by(Task.created_at.desc())
    if status_filter:
        query = query.where(Task.status == status_filter)
    if priority:
        query = query.where(Task.priority == priority)
    if assignee == "me":
        query = query.where(Task.assignee_id == user.id)
    elif assignee:
        if not assignee.isdigit():
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Invalid assignee")
        query = query.where(Task.assignee_id == int(assignee))
    return list(db.scalars(query))


@router.post("/projects/{project_id}/tasks", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
def create_task(
    body: TaskCreate,
    project: Project = Depends(get_accessible_project),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
    notifier: Notifier = Depends(get_notifier),
) -> Task:
    _check_assignee(db, project.id, body.assignee_id)
    task = Task(
        project_id=project.id,
        title=body.title.strip(),
        description=body.description,
        priority=body.priority,
        deadline=body.deadline,
        assignee_id=body.assignee_id,
        created_by=admin.id,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    on_task_saved(db, task, TaskSnapshot.of(None), notifier)
    return task


@router.get("/tasks/{task_id}", response_model=TaskOut)
def get_task(task: Task = Depends(get_accessible_task)) -> Task:
    return task


@router.patch("/tasks/{task_id}", response_model=TaskOut)
def update_task(
    body: TaskUpdate,
    task: Task = Depends(get_accessible_task),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    notifier: Notifier = Depends(get_notifier),
) -> Task:
    changes = body.model_dump(exclude_unset=True)
    if not user.is_admin:
        # A member may only move the status of tasks assigned to them
        if task.assignee_id != user.id or set(changes) - {"status"}:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the assignee can change the status of this task",
            )
    null_fields = sorted(f for f in ("title", "status", "priority") if f in changes and changes[f] is None)
    if null_fields:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Fields cannot be null: {', '.join(null_fields)}",
        )
    if "assignee_id" in changes:
        _check_assignee(db, task.project_id, changes["assignee_id"])
    if "title" in changes:
        changes["title"] = changes["title"].strip()

    before = TaskSnapshot.of(task)
    for field, value in changes.items():
        setattr(task, field, value)
    db.commit()
    db.refresh(task)
    on_task_saved(db, task, before, notifier)
    return task


@router.delete("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(
    task: Task = Depends(get_accessible_task),
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
    notifier: Notifier = Depends(get_notifier),
    storage: AttachmentStorage = Depends(get_storage),
) -> Response:
    cancel_reminder(task, notifier)
    delete_blobs(task.attachments, storage)
    db.delete(task)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
