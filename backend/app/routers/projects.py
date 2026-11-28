from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_accessible_project, get_current_user, is_project_member, require_admin
from app.models import Project, ProjectMember, Task, User
from app.schemas import ProjectCreate, ProjectOut, ProjectUpdate, UserOut
from app.routers.attachments import delete_blobs
from app.services.notifications import Notifier, get_notifier
from app.services.storage import AttachmentStorage, get_storage
from app.services.task_events import cancel_reminder

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("", response_model=list[ProjectOut])
def list_projects(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[Project]:
    query = select(Project).order_by(Project.created_at.desc())
    if not user.is_admin:
        query = query.join(ProjectMember).where(ProjectMember.user_id == user.id)
    return list(db.scalars(query))


@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project(
    body: ProjectCreate, admin: User = Depends(require_admin), db: Session = Depends(get_db)
) -> Project:
    project = Project(name=body.name.strip(), description=body.description, created_by=admin.id)
    project.members.append(ProjectMember(user_id=admin.id))
    db.add(project)
    db.commit()
    return project


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(project: Project = Depends(get_accessible_project)) -> Project:
    return project


@router.patch("/{project_id}", response_model=ProjectOut)
def update_project(
    body: ProjectUpdate,
    project: Project = Depends(get_accessible_project),
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Project:
    if body.name is not None:
        project.name = body.name.strip()
    if "description" in body.model_fields_set:
        project.description = body.description
    db.commit()
    return project


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(
    project: Project = Depends(get_accessible_project),
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
    notifier: Notifier = Depends(get_notifier),
    storage: AttachmentStorage = Depends(get_storage),
) -> Response:
    for task in project.tasks:
        cancel_reminder(task, notifier)
        delete_blobs(task.attachments, storage)
    db.delete(project)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{project_id}/members", response_model=list[UserOut])
def list_members(
    project: Project = Depends(get_accessible_project), db: Session = Depends(get_db)
) -> list[User]:
    query = (
        select(User)
        .join(ProjectMember)
        .where(ProjectMember.project_id == project.id)
        .order_by(User.display_name)
    )
    return list(db.scalars(query))


@router.post("/{project_id}/members/{user_id}", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def add_member(
    user_id: int,
    project: Project = Depends(get_accessible_project),
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if is_project_member(db, project.id, user.id):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="User is already a member")
    db.add(ProjectMember(project_id=project.id, user_id=user.id))
    db.commit()
    return user


@router.delete("/{project_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(
    user_id: int,
    project: Project = Depends(get_accessible_project),
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
    notifier: Notifier = Depends(get_notifier),
) -> Response:
    membership = db.get(ProjectMember, (project.id, user_id))
    if membership is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User is not a member")
    # Tasks cannot stay assigned to someone who no longer sees the project
    assigned = db.scalars(select(Task).where(Task.project_id == project.id, Task.assignee_id == user_id))
    for task in assigned:
        cancel_reminder(task, notifier)
        task.assignee_id = None
    db.delete(membership)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
