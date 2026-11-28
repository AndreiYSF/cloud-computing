from functools import lru_cache
from urllib.parse import quote_plus

from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_JWT_SECRET = "local-dev-secret-change-me-local-dev-secret"


class Settings(BaseSettings):
    """App configuration, read from environment variables (App Settings in Azure)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "local"  # "local" or "azure"

    # Database: SQLite locally, Azure SQL (Managed Identity) when sql_server is set
    database_url: str = "sqlite:///./taskflow.db"
    sql_server: str = ""
    sql_database: str = ""

    # Client id of the user-assigned managed identity (used for SQL, Service Bus, Storage)
    azure_client_id: str = ""

    jwt_secret: str = DEV_JWT_SECRET
    jwt_issuer: str = "taskflow"
    jwt_expire_minutes: int = 60

    # Public URL of the app, used for links in emails
    app_base_url: str = "http://localhost:5173"

    # Service Bus (empty = notifications are only logged)
    servicebus_namespace: str = ""
    servicebus_queue: str = "notifications"

    # Blob Storage (empty = attachments are stored on local disk)
    storage_account: str = ""
    storage_container: str = "attachments"
    local_upload_dir: str = "./uploads"
    max_upload_mb: int = 10

    # Login rate limiting
    login_max_attempts: int = 5
    login_window_seconds: int = 300

    @property
    def is_azure(self) -> bool:
        return self.environment == "azure"

    @property
    def sqlalchemy_url(self) -> str:
        if not self.sql_server:
            return self.database_url
        conn = (
            "Driver={ODBC Driver 18 for SQL Server};"
            f"Server=tcp:{self.sql_server},1433;"
            f"Database={self.sql_database};"
            "Encrypt=yes;TrustServerCertificate=no;Connection Timeout=60;"
            "Authentication=ActiveDirectoryMsi;"
            f"UID={self.azure_client_id};"
        )
        return "mssql+pyodbc:///?odbc_connect=" + quote_plus(conn)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if settings.is_azure and settings.jwt_secret == DEV_JWT_SECRET:
        raise RuntimeError("JWT_SECRET must be configured in Azure")
    return settings
