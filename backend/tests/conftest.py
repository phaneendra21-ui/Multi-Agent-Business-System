import atexit
import os
import shutil
import tempfile
import pytest
from fastapi.testclient import TestClient

_TEST_DIR = tempfile.mkdtemp(prefix="stratwise_pytest_")
_TEST_DB = os.path.join(_TEST_DIR, "test_suite.db").replace("\\", "/")
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB}"
atexit.register(lambda: shutil.rmtree(_TEST_DIR, ignore_errors=True))


def login_or_register(client: TestClient, email: str = "tester@stratwise.local", password: str = "StrongPass123!", display_name: str = "Test Founder"):
    sess = client.get("/api/auth/session").json()
    if sess.get("authenticated") and sess.get("csrf_token"):
        client.headers["X-CSRF-Token"] = sess["csrf_token"]
        return sess
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    if res.status_code == 401:
        res = client.post(
            "/api/auth/register",
            json={
                "display_name": display_name,
                "email": email,
                "password": password,
                "confirm_password": password,
            },
        )
    assert res.status_code in (200, 201), res.text
    data = res.json()
    client.headers["X-CSRF-Token"] = data["csrf_token"]
    return data


@pytest.fixture
def anon_client():
    from app.main import app
    with TestClient(app) as c:
        yield c


@pytest.fixture
def authed_client():
    from app.main import app
    with TestClient(app) as c:
        login_or_register(c)
        yield c
