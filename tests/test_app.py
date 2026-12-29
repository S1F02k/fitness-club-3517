import os

os.environ["DATABASE_URL"] = "sqlite:///./test.db"

import pytest
from fastapi.testclient import TestClient
from app.config import DISCOUNT_PERCENT, DISCOUNT_THRESHOLD, FILTER_MAX, FILTER_MIN, REPORT_DAYS
from app.database import Base, SessionLocal, engine
from app.main import app
from app.seed import calculate_final_price, run_seed


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    run_seed(db, count=30)
    db.close()
    with TestClient(app) as c:
        yield c
    if os.path.exists("test.db"):
        os.remove("test.db")


def get_token(client, username, password):
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    return r.json()["access_token"]


def test_discount_applied_above_threshold():
    disc, final_amt = calculate_final_price(400000)
    assert disc == DISCOUNT_PERCENT == 7.0
    assert final_amt == 372000.0


def test_discount_not_applied_at_threshold():
    disc, final_amt = calculate_final_price(DISCOUNT_THRESHOLD)
    assert disc == 0.0
    assert final_amt == float(DISCOUNT_THRESHOLD)


def test_discount_not_applied_below_threshold():
    disc, final_amt = calculate_final_price(100000)
    assert disc == 0.0
    assert final_amt == 100000.0


def test_index_has_zachetka_footer(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "Зачётка: 09с3517" in r.text


def test_register_new_user(client):
    r = client.post("/api/auth/register", json={"username": "newbie", "password": "secret"})
    assert r.status_code == 200
    assert r.json()["role"] == "user"


def test_register_duplicate_fails(client):
    r = client.post("/api/auth/register", json={"username": "admin", "password": "secret"})
    assert r.status_code == 400


def test_login_admin_success(client):
    r = client.post("/api/auth/login", json={"username": "admin", "password": "admin123"})
    assert r.status_code == 200
    assert "access_token" in r.json()


def test_login_wrong_password(client):
    r = client.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
    assert r.status_code == 401


def test_orders_require_auth(client):
    r = client.get("/api/orders")
    assert r.status_code == 403


def test_user_can_create_order_with_discount(client):
    token = get_token(client, "user", "user123")
    r = client.post(
        "/api/orders",
        headers={"Authorization": f"Bearer {token}"},
        json={"membership_id": 1, "trainer_id": 1, "hall_id": 1, "amount": 500000},
    )
    assert r.status_code == 201
    assert r.json()["discount_percent"] == 7.0


def test_user_cannot_edit_order_odd_k(client):
    token = get_token(client, "user", "user123")
    r = client.put(
        "/api/orders/1",
        headers={"Authorization": f"Bearer {token}"},
        json={"status": "paid"},
    )
    assert r.status_code == 403


def test_admin_can_edit_order(client):
    token = get_token(client, "admin", "admin123")
    r = client.put(
        "/api/orders/1",
        headers={"Authorization": f"Bearer {token}"},
        json={"status": "paid"},
    )
    assert r.status_code == 200
    assert r.json()["status"] == "paid"


def test_orders_k_range_filter(client):
    token = get_token(client, "admin", "admin123")
    r = client.get("/api/orders?k_range=true&limit=50", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    for item in r.json()["items"]:
        assert FILTER_MIN <= item["amount"] <= FILTER_MAX


def test_report_k_period(client):
    token = get_token(client, "admin", "admin123")
    r = client.get("/api/reports/k-period", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["period_days"] == REPORT_DAYS


def test_catalog_endpoints(client):
    assert client.get("/api/memberships").status_code == 200
    assert client.get("/api/trainers").status_code == 200
    assert client.get("/api/halls").status_code == 200


def test_admin_can_delete_order(client):
    token = get_token(client, "admin", "admin123")
    r = client.delete("/api/orders/2", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
