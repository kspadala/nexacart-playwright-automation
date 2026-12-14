import sqlite3
import uuid

import pytest
from werkzeug.security import check_password_hash, generate_password_hash

from app.app import (
    SCHEMA_VERSION,
    SEED_PRODUCTS,
    create_app,
    init_db,
)

pytestmark = [pytest.mark.regression, pytest.mark.security]


def is_scrypt_hash(password_hash):
    return password_hash.startswith("scrypt:")


def test_secret_is_required_outside_local_modes(monkeypatch, tmp_path):
    monkeypatch.setenv("NEXACART_ENV", "production")
    monkeypatch.delenv("NEXACART_SECRET", raising=False)
    with pytest.raises(RuntimeError, match="NEXACART_SECRET must be set"):
        create_app(db_path=str(tmp_path / "missing-secret.db"))


@pytest.mark.api
def test_test_reset_demo_accounts_and_payment_simulation_are_disabled_in_production(
    monkeypatch, tmp_path, customer_credentials
):
    monkeypatch.setenv("NEXACART_ENV", "production")
    monkeypatch.setenv("NEXACART_TESTING", "1")
    monkeypatch.setenv("NEXACART_SECRET", "test-production-config-secret")
    app = create_app(db_path=str(tmp_path / "production.db"))
    client = app.test_client()

    assert client.post("/api/test/reset").status_code == 404
    response = client.post("/api/auth/login", json={
        "email": customer_credentials["userEmail"],
        "password": customer_credentials["password"],
    })
    assert response.status_code == 401
    assert b'id="paymentOutcome"' not in client.get("/checkout").data

    password = f"production-test-{uuid.uuid4().hex}"
    registration = client.post("/api/auth/register", json={
        "name": "Production Test",
        "email": "production.test@nexacart.test",
        "password": password,
    })
    token = registration.get_json()["token"]
    outcome = client.post("/api/orders", headers={"Authorization": token}, json={
        "items": [{"productId": 1, "quantity": 1}],
        "shipping": {
            "fullName": "Production Test",
            "address": "1 Test Street",
            "city": "London",
            "postcode": "E1 6AN",
            "country": "United Kingdom",
        },
        "paymentMethod": "card",
        "paymentOutcome": "failed",
    })
    assert outcome.status_code == 400
    assert client.get("/api/orders", headers={"Authorization": token}).get_json()["orders"] == []


def test_seeded_and_registered_password_hashes_use_scrypt(tmp_path):
    db_path = str(tmp_path / "passwords.db")
    app = create_app(db_path=db_path, testing=True)
    password = "NewUserPassword!42"
    with sqlite3.connect(db_path) as conn:
        seeded_hash = conn.execute(
            "SELECT password_hash FROM users WHERE email=?",
            ("demo@nexacart.com",),
        ).fetchone()[0]

    response = app.test_client().post("/api/auth/register", json={
        "name": "Hash Test",
        "email": "hash.test@nexacart.test",
        "password": password,
    })
    assert response.status_code == 201
    assert "password" not in response.get_json()
    assert "password_hash" not in response.get_json()
    with sqlite3.connect(db_path) as conn:
        registered_hash = conn.execute(
            "SELECT password_hash FROM users WHERE email=?",
            ("hash.test@nexacart.test",),
        ).fetchone()[0]
    assert is_scrypt_hash(seeded_hash), "Seeded password hash method is not scrypt"
    assert is_scrypt_hash(registered_hash), "Registered password hash method is not scrypt"


def test_successful_login_upgrades_legacy_password_hash(tmp_path, customer_credentials):
    db_path = str(tmp_path / "legacy-password.db")
    app = create_app(db_path=db_path, testing=True)
    email = customer_credentials["userEmail"]
    password = customer_credentials["password"]
    legacy_hash = generate_password_hash(password, method="pbkdf2:sha256:1000")
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "UPDATE users SET password_hash=? WHERE email=?",
            (legacy_hash, email),
        )

    response = app.test_client().post("/api/auth/login", json={
        "email": email,
        "password": password,
    })
    assert response.status_code == 200
    assert "password" not in response.get_json()
    assert "password_hash" not in response.get_json()
    with sqlite3.connect(db_path) as conn:
        upgraded_hash = conn.execute(
            "SELECT password_hash FROM users WHERE email=?",
            (email,),
        ).fetchone()[0]
    assert is_scrypt_hash(upgraded_hash), "Successful login did not upgrade the legacy hash"
    assert check_password_hash(upgraded_hash, password)


def test_existing_database_migration_preserves_data_and_backfills_catalog(tmp_path, admin_credentials):
    db_path = str(tmp_path / "legacy-catalog.db")
    app = create_app(db_path=db_path, testing=True)
    token = app.test_client().post("/api/auth/login", json={
        "email": admin_credentials["userEmail"],
        "password": admin_credentials["password"],
    }).get_json()["token"]
    order = app.test_client().post("/api/orders", headers={"Authorization": token}, json={
        "items": [{"productId": 1, "quantity": 1}],
        "shipping": {
            "fullName": "Legacy Order",
            "address": "2 Test Street",
            "city": "London",
            "postcode": "E1 6AN",
            "country": "United Kingdom",
        },
        "paymentMethod": "card",
    })
    assert order.status_code == 201
    order_id = order.get_json()["orderId"]

    with sqlite3.connect(db_path) as conn:
        legacy_skus = [product[0] for product in SEED_PRODUCTS[:13]]
        placeholders = ",".join("?" for _ in legacy_skus)
        conn.execute(f"DELETE FROM products WHERE sku NOT IN ({placeholders})", legacy_skus)
        conn.execute("UPDATE products SET stock=7 WHERE sku='EL-001'")
        conn.execute("PRAGMA user_version=0")

    init_db(db_path, include_demo_users=False)
    init_db(db_path, include_demo_users=False)
    with sqlite3.connect(db_path) as conn:
        products = conn.execute("SELECT id, sku, name, category, stock FROM products").fetchall()
        customer_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        saved_order = conn.execute(
            "SELECT status, total_cents FROM orders WHERE id=?",
            (int(order_id.split("-")[1]),),
        ).fetchone()
        saved_order_items = conn.execute(
            "SELECT COUNT(*) FROM order_items WHERE order_id=?",
            (int(order_id.split("-")[1]),),
        ).fetchone()[0]
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        stock = conn.execute("SELECT stock FROM products WHERE sku='EL-001'").fetchone()[0]
        duplicate_skus = conn.execute(
            "SELECT COUNT(*) FROM (SELECT sku FROM products GROUP BY sku HAVING COUNT(*) > 1)"
        ).fetchone()[0]

    assert len(products) == len(SEED_PRODUCTS) == 40
    assert len({product[3] for product in products}) == 6
    assert customer_count == 3
    assert saved_order == ("placed", 8999)
    assert saved_order_items == 1
    assert version == SCHEMA_VERSION
    assert stock == 7
    assert duplicate_skus == 0


@pytest.mark.api
def test_test_reset_endpoint_is_available_in_explicit_test_app(monkeypatch, tmp_path):
    monkeypatch.setenv("NEXACART_ENV", "test")
    app = create_app(db_path=str(tmp_path / "test.db"), testing=True)
    response = app.test_client().post("/api/test/reset")
    assert response.status_code == 200
