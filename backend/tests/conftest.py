import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, enable_sqlite_foreign_keys, get_db
from app.main import create_app


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    enable_sqlite_foreign_keys(engine)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)()
    yield session
    session.close()


@pytest.fixture
def client(db_session):
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    return TestClient(app)


@pytest.fixture(autouse=True)
def reset_login_limiter():
    from app.routers.auth import login_limiter

    login_limiter._failures.clear()


@pytest.fixture
def register(client):
    """Registers a user and returns (user json, auth headers)."""

    def _register(email: str, name: str | None = None, password: str = "parola-sigura-1"):
        response = client.post(
            "/api/auth/register",
            json={"email": email, "display_name": name or email.split("@")[0], "password": password},
        )
        assert response.status_code == 201, response.text
        data = response.json()
        return data["user"], {"Authorization": f"Bearer {data['access_token']}"}

    return _register


@pytest.fixture
def admin(register):
    return register("admin@example.com", "Admin")


@pytest.fixture
def member(admin, register):
    return register("ana@example.com", "Ana")


@pytest.fixture
def other_member(admin, register):
    return register("bogdan@example.com", "Bogdan")


@pytest.fixture
def notifier(client):
    """In-memory notifier wired into the app, to assert on published messages."""
    from app.services.notifications import LoggingNotifier, get_notifier

    fake = LoggingNotifier()
    client.app.dependency_overrides[get_notifier] = lambda: fake
    return fake


@pytest.fixture
def storage(client, tmp_path):
    from app.services.storage import LocalStorage, get_storage

    local = LocalStorage(str(tmp_path / "uploads"), "test-secret")
    client.app.dependency_overrides[get_storage] = lambda: local
    return local
