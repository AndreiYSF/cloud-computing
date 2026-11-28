from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user, require_admin
from app.models import Role, User
from app.schemas import UserOut, UserRoleUpdate

router = APIRouter(tags=["users"])


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> User:
    return user


@router.get("/users", response_model=list[UserOut])
def list_users(
    search: str = Query("", max_length=100),
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[User]:
    query = select(User).order_by(User.display_name).limit(50)
    if search:
        pattern = f"%{search.lower()}%"
        query = query.where(
            or_(func.lower(User.email).like(pattern), func.lower(User.display_name).like(pattern))
        )
    return list(db.scalars(query))


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user_role(
    user_id: int,
    body: UserRoleUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if user.id == admin.id and body.role != Role.ADMIN:
        # Prevents locking the system out of its last admin by accident
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You cannot demote yourself")
    user.role = body.role
    db.commit()
    return user
