"""Isolated pytest fixtures for MemoryMesh backend tests."""

import os
import tempfile

# Configure isolated test environment BEFORE importing app modules
_tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp_db.close()

os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", f"sqlite:///{_tmp_db.name}")
os.environ["JWT_SECRET_KEY"] = "test-only-jwt-secret-key-at-least-32-chars-long"
os.environ["AUTH_RATE_LIMIT_PER_MINUTE"] = "20"
os.environ["API_RATE_LIMIT_PER_MINUTE"] = "500"
os.environ["LLM_PROVIDER"] = "none"

from fastapi.testclient import TestClient
import pytest

from app.core.config import get_settings
from app.core.database import Base, get_engine, init_engine, get_session_factory
from app.core.rate_limit import rate_limiter
from app.core.security import hash_password
from app.main import app
from app.models import User


@pytest.fixture(autouse=True)
def reset_db_and_limits():
    """Recreate schema cleanly before each test and reset rate limit buckets."""
    get_settings.cache_clear()
    engine = init_engine(os.environ["DATABASE_URL"])
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    rate_limiter.reset()
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def db_session():
    factory = get_session_factory()
    session = factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


def register_and_login(client: TestClient, email: str, username: str, password: str = "StrongPass123!") -> tuple[dict, str]:
    resp = client.post(
        "/api/auth/register",
        json={"email": email, "username": username, "password": password},
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    headers = {"Authorization": f"Bearer {data['access_token']}"}
    return data["user"], headers["Authorization"]


@pytest.fixture()
def user_a(client: TestClient):
    user, auth_header = register_and_login(client, "alice@example.com", "alice_user")
    return {"user": user, "headers": {"Authorization": auth_header}}


@pytest.fixture()
def user_b(client: TestClient):
    user, auth_header = register_and_login(client, "bob@example.com", "bob_user")
    return {"user": user, "headers": {"Authorization": auth_header}}


@pytest.fixture()
def admin_headers(db_session, client: TestClient):
    admin = User(
        email="admin@example.com",
        username="sys_admin",
        password_hash=hash_password("AdminStrongPass123!"),
        role="admin",
        is_active=True,
    )
    db_session.add(admin)
    db_session.commit()
    resp = client.post(
        "/api/auth/login",
        json={"identifier": "admin@example.com", "password": "AdminStrongPass123!"},
    )
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
