from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_accessible_task, get_current_user
from app.models import Comment, Task, User
from app.schemas import CommentCreate, CommentOut

router = APIRouter(prefix="/tasks/{task_id}/comments", tags=["comments"])


@router.get("", response_model=list[CommentOut])
def list_comments(task: Task = Depends(get_accessible_task), db: Session = Depends(get_db)) -> list[Comment]:
    query = select(Comment).where(Comment.task_id == task.id).order_by(Comment.created_at, Comment.id)
    return list(db.scalars(query))


@router.post("", response_model=CommentOut, status_code=status.HTTP_201_CREATED)
def add_comment(
    body: CommentCreate,
    task: Task = Depends(get_accessible_task),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Comment:
    comment = Comment(task_id=task.id, author_id=user.id, body=body.body)
    db.add(comment)
    db.commit()
    db.refresh(comment)
    return comment
