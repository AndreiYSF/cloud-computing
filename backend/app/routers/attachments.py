import logging
import mimetypes
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.deps import get_accessible_task, get_current_user, is_project_member
from app.models import Attachment, Task, User
from app.schemas import AttachmentOut, DownloadLink
from app.services.storage import AttachmentStorage, LocalStorage, _content_disposition, get_storage

logger = logging.getLogger("taskflow.attachments")

router = APIRouter(tags=["attachments"])

CHUNK = 1024 * 1024


def _get_accessible_attachment(
    attachment_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> Attachment:
    attachment = db.get(Attachment, attachment_id)
    if attachment is None or not (
        user.is_admin or is_project_member(db, attachment.task.project_id, user.id)
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attachment not found")
    return attachment


@router.get("/tasks/{task_id}/attachments", response_model=list[AttachmentOut])
def list_attachments(task: Task = Depends(get_accessible_task), db: Session = Depends(get_db)) -> list[Attachment]:
    query = select(Attachment).where(Attachment.task_id == task.id).order_by(Attachment.created_at, Attachment.id)
    return list(db.scalars(query))


@router.post("/tasks/{task_id}/attachments", response_model=AttachmentOut, status_code=status.HTTP_201_CREATED)
async def upload_attachment(
    file: UploadFile,
    task: Task = Depends(get_accessible_task),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: AttachmentStorage = Depends(get_storage),
) -> Attachment:
    max_bytes = get_settings().max_upload_mb * 1024 * 1024
    data = bytearray()
    while chunk := await file.read(CHUNK):
        data.extend(chunk)
        if len(data) > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File larger than {get_settings().max_upload_mb} MB",
            )
    if not data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Empty file")

    file_name = (file.filename or "fisier").replace("/", "_").replace("\\", "_")[:255]
    content_type = (
        file.content_type
        if file.content_type and file.content_type != "application/octet-stream"
        else mimetypes.guess_type(file_name)[0] or "application/octet-stream"
    )[:100]
    # The blob name never contains user input
    blob_name = f"tasks/{task.id}/{uuid4().hex}"
    storage.save(blob_name, bytes(data), content_type)

    attachment = Attachment(
        task_id=task.id,
        blob_name=blob_name,
        file_name=file_name,
        content_type=content_type,
        size=len(data),
        uploaded_by=user.id,
    )
    db.add(attachment)
    db.commit()
    db.refresh(attachment)
    return attachment


@router.get("/attachments/{attachment_id}/download", response_model=DownloadLink)
def download_link(
    attachment: Attachment = Depends(_get_accessible_attachment),
    storage: AttachmentStorage = Depends(get_storage),
) -> DownloadLink:
    return DownloadLink(url=storage.download_url(attachment.blob_name, attachment.file_name))


@router.delete("/attachments/{attachment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_attachment(
    attachment: Attachment = Depends(_get_accessible_attachment),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: AttachmentStorage = Depends(get_storage),
) -> Response:
    if not (user.is_admin or attachment.uploaded_by == user.id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the uploader or an admin can delete")
    storage.delete(attachment.blob_name)
    db.delete(attachment)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/local-files/{blob_name:path}", include_in_schema=False)
def local_file(
    blob_name: str,
    name: str = Query(...),
    expires: int = Query(...),
    sig: str = Query(...),
    storage: AttachmentStorage = Depends(get_storage),
) -> FileResponse:
    """Development-only stand-in for a SAS URL (signed, expiring, no login needed)."""
    if not isinstance(storage, LocalStorage):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    path = storage.open_signed(blob_name, name, expires, sig)
    if path is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid or expired link")
    return FileResponse(path, headers={"Content-Disposition": _content_disposition(name)})


def delete_blobs(attachments: list[Attachment], storage: AttachmentStorage) -> None:
    """Best-effort cleanup of blobs whose rows are being deleted with their task/project."""
    for attachment in attachments:
        try:
            storage.delete(attachment.blob_name)
        except Exception:
            logger.warning("Could not delete blob %s", attachment.blob_name)
