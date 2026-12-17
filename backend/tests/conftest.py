import os
import tempfile

# Configure an isolated SQLite database *before* the app is imported.
_tmp = tempfile.mkdtemp(prefix="payrecon_test_")
# SQLite by default; set TEST_DATABASE_URL (e.g. postgresql+psycopg://...) to run against PostgreSQL as CI does.
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{_tmp}/test.db"
os.environ["LOCAL_STORAGE_DIR"] = f"{_tmp}/storage"
os.environ["USE_CELERY"] = "false"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402

API = "/api/v1"


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def register(client, org="Acme Corp", email="admin@acme.example.com", password="supersecret1"):
    r = client.post(f"{API}/auth/register", json={
        "organization_name": org, "full_name": "Admin User", "email": email, "password": password})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def auth(client):
    return register(client)
