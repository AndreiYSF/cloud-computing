"""Attachment storage: Azure Blob Storage in the cloud, local disk in development.

Downloads never go through the API: the API checks access and hands out a short-lived
link. In Azure that is a read-only *user delegation SAS* (signed with an Entra-issued
key, since the storage account has shared keys disabled). Locally it is an HMAC-signed
URL served by /api/local-files, which mimics the same flow.
"""

import hashlib
import hmac
import threading
import time
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Protocol
from urllib.parse import quote

from app.config import get_settings

DOWNLOAD_LINK_MINUTES = 5


class AttachmentStorage(Protocol):
    def save(self, blob_name: str, data: bytes, content_type: str) -> None: ...

    def delete(self, blob_name: str) -> None: ...

    def download_url(self, blob_name: str, file_name: str) -> str: ...


def _content_disposition(file_name: str) -> str:
    # Forces a download (never rendered inline) and keeps non-ASCII names intact
    return f"attachment; filename*=UTF-8''{quote(file_name)}"


class LocalStorage:
    def __init__(self, root: str, secret: str) -> None:
        self.root = Path(root).resolve()
        self._secret = secret.encode()

    def _path(self, blob_name: str) -> Path:
        path = (self.root / blob_name).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError("invalid blob name")
        return path

    def save(self, blob_name: str, data: bytes, content_type: str) -> None:
        path = self._path(blob_name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def delete(self, blob_name: str) -> None:
        self._path(blob_name).unlink(missing_ok=True)

    def sign(self, blob_name: str, file_name: str, expires: int) -> str:
        payload = f"{blob_name}|{file_name}|{expires}".encode()
        return hmac.new(self._secret, payload, hashlib.sha256).hexdigest()

    def download_url(self, blob_name: str, file_name: str) -> str:
        expires = int(time.time()) + DOWNLOAD_LINK_MINUTES * 60
        sig = self.sign(blob_name, file_name, expires)
        return (
            f"/api/local-files/{quote(blob_name)}"
            f"?name={quote(file_name)}&expires={expires}&sig={sig}"
        )

    def open_signed(self, blob_name: str, file_name: str, expires: int, sig: str) -> Path | None:
        if expires < time.time():
            return None
        if not hmac.compare_digest(sig, self.sign(blob_name, file_name, expires)):
            return None
        path = self._path(blob_name)
        return path if path.is_file() else None


class BlobStorage:
    def __init__(self, account: str, container: str, client_id: str) -> None:
        from azure.identity import DefaultAzureCredential
        from azure.storage.blob import BlobServiceClient

        self.account = account
        self.container = container
        self.account_url = f"https://{account}.blob.core.windows.net"
        credential = DefaultAzureCredential(managed_identity_client_id=client_id or None)
        self._service = BlobServiceClient(self.account_url, credential=credential)
        self._container = self._service.get_container_client(container)
        self._key = None
        self._key_expiry = datetime.min.replace(tzinfo=UTC)
        self._lock = threading.Lock()

    def save(self, blob_name: str, data: bytes, content_type: str) -> None:
        from azure.storage.blob import ContentSettings

        self._container.upload_blob(
            blob_name, data, overwrite=False, content_settings=ContentSettings(content_type=content_type)
        )

    def delete(self, blob_name: str) -> None:
        from azure.core.exceptions import ResourceNotFoundError

        try:
            self._container.delete_blob(blob_name)
        except ResourceNotFoundError:
            pass

    def _delegation_key(self):
        # One delegation key per hour is plenty; each SAS it signs lives only minutes
        with self._lock:
            now = datetime.now(UTC)
            if self._key is None or self._key_expiry - now < timedelta(minutes=10):
                self._key_expiry = now + timedelta(hours=1)
                self._key = self._service.get_user_delegation_key(now - timedelta(minutes=5), self._key_expiry)
            return self._key

    def download_url(self, blob_name: str, file_name: str) -> str:
        from azure.storage.blob import BlobSasPermissions, generate_blob_sas

        now = datetime.now(UTC)
        sas = generate_blob_sas(
            account_name=self.account,
            container_name=self.container,
            blob_name=blob_name,
            user_delegation_key=self._delegation_key(),
            permission=BlobSasPermissions(read=True),
            start=now - timedelta(minutes=2),
            expiry=now + timedelta(minutes=DOWNLOAD_LINK_MINUTES),
            content_disposition=_content_disposition(file_name),
        )
        return f"{self.account_url}/{self.container}/{quote(blob_name)}?{sas}"


@lru_cache
def get_storage() -> AttachmentStorage:
    settings = get_settings()
    if settings.storage_account:
        return BlobStorage(settings.storage_account, settings.storage_container, settings.azure_client_id)
    return LocalStorage(settings.local_upload_dir, settings.jwt_secret)
