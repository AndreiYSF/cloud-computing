from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    PlainSerializer,
    field_validator,
)


def _to_naive_utc(value: datetime) -> datetime:
    if value.tzinfo is not None:
        value = value.astimezone(UTC).replace(tzinfo=None)
    return value


# Stored as naive UTC, always sent to clients with an explicit "Z"
UtcDatetime = Annotated[
    datetime,
    AfterValidator(_to_naive_utc),
    PlainSerializer(
        lambda v: v.replace(tzinfo=UTC).isoformat().replace("+00:00", "Z"), when_used="json"
    ),
]

RoleName = Literal["admin", "member"]
StatusName = Literal["todo", "in_progress", "done"]
PriorityName = Literal["low", "medium", "high"]


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- auth / users ----------


class RegisterRequest(BaseModel):
    email: EmailStr
    display_name: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("display_name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Display name cannot be empty")
        return value


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


class UserOut(ORMModel):
    id: int
    email: str
    display_name: str
    role: RoleName


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class UserRoleUpdate(BaseModel):
    role: RoleName


# ---------- projects ----------


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)


class ProjectOut(ORMModel):
    id: int
    name: str
    description: str | None
    created_by: int
    created_at: UtcDatetime


# ---------- tasks ----------


class UserBrief(ORMModel):
    id: int
    display_name: str
    email: str


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=10000)
    priority: PriorityName = "medium"
    deadline: UtcDatetime | None = None
    assignee_id: int | None = None


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=10000)
    status: StatusName | None = None
    priority: PriorityName | None = None
    deadline: UtcDatetime | None = None
    assignee_id: int | None = None


class TaskOut(ORMModel):
    id: int
    project_id: int
    title: str
    description: str | None
    status: StatusName
    priority: PriorityName
    deadline: UtcDatetime | None
    assignee: UserBrief | None
    created_by: int
    created_at: UtcDatetime
    updated_at: UtcDatetime


# ---------- comments ----------


class CommentCreate(BaseModel):
    body: str = Field(min_length=1, max_length=5000)

    @field_validator("body")
    @classmethod
    def strip_body(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Comment cannot be empty")
        return value


class CommentOut(ORMModel):
    id: int
    task_id: int
    author: UserBrief
    body: str
    created_at: UtcDatetime


# ---------- attachments ----------


class AttachmentOut(ORMModel):
    id: int
    task_id: int
    file_name: str
    content_type: str
    size: int
    uploader: UserBrief
    created_at: UtcDatetime


class DownloadLink(BaseModel):
    url: str
