import os
import tempfile
import pytest
from fastapi.testclient import TestClient
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# временная БД
tmp_db = os.path.join(tempfile.gettempdir(), "test_coffee.db")
if os.path.exists(tmp_db):
    os.remove(tmp_db)
os.environ["DATABASE_URL"] = f"sqlite:///{tmp_db}"

from main import app  # noqa: E402
from db import init_db  # noqa: E402

# Явно создаём таблицы
init_db()

client = TestClient(app)


def auth_header(username, password):
    import base64
    token = base64.b64encode(f"{username}:{password}".encode()).decode()
    return {"Authorization": f"Basic {token}"}


@pytest.fixture(scope="module", autouse=True)
def setup_user():
    r = client.post("/auth/register", json={"username": "tester", "password": "secret"})
    assert r.status_code in (201, 409)


def test_create_item():
    r = client.post(
        "/api/items",
        json={
            "name": "Тестовый кофе",
            "price": 150,
            "stock": 5,
            "category": "coffee",
            "description": "для теста",
        },
        headers=auth_header("tester", "secret"),
    )
    assert r.status_code == 201
    data = r.json()
    assert data["name"] == "Тестовый кофе"
    assert "id" in data


def test_get_missing_item_404():
    r = client.get("/api/items/999999")
    assert r.status_code == 404


def test_create_item_without_auth_401():
    r = client.post(
        "/api/items",
        json={"name": "Без авторизации", "price": 100, "stock": 1},
    )
    assert r.status_code == 401