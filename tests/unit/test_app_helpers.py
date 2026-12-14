import sqlite3

import pytest
from werkzeug.security import check_password_hash

from app.app import (
    SCHEMA_VERSION,
    SEED_PRODUCTS,
    hash_password,
    init_db,
    money,
    password_hash_needs_upgrade,
)

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("cents", "expected"),
    [(0, 0), (1, 0.01), (125, 1.25), (8999, 89.99)],
)
def test_money_converts_cents_to_currency(cents, expected):
    assert money(cents) == expected


def test_hash_password_uses_scrypt_and_verifies_password():
    password = "NexaCart-unit-test-password"

    password_hash = hash_password(password)

    assert password_hash.startswith("scrypt:")
    assert check_password_hash(password_hash, password)
    assert not check_password_hash(password_hash, "incorrect-password")


@pytest.mark.parametrize(
    ("password_hash", "needs_upgrade"),
    [
        ("scrypt:32768:8:1$salt$hash", False),
        ("pbkdf2:sha256:1000$salt$hash", True),
    ],
)
def test_password_hash_upgrade_detection(password_hash, needs_upgrade):
    assert password_hash_needs_upgrade(password_hash) is needs_upgrade


def test_database_initialization_is_idempotent_and_seeds_catalog(tmp_path):
    db_path = str(tmp_path / "unit-test.db")

    init_db(db_path)
    init_db(db_path)

    with sqlite3.connect(db_path) as connection:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        product_count = connection.execute("SELECT COUNT(*) FROM products").fetchone()[0]

    assert version == SCHEMA_VERSION
    assert product_count == len(SEED_PRODUCTS)
