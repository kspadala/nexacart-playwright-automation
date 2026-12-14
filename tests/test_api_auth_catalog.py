import uuid

import pytest

pytestmark = [pytest.mark.api, pytest.mark.regression]


@pytest.mark.smoke
def test_login_returns_token(api_utils, customer_credentials):
    r = api_utils.post("/api/auth/login", {"email": customer_credentials["userEmail"],
                                           "password": customer_credentials["password"]})
    assert r.status == 200
    body = r.json()
    assert body["token"] and body["user"]["role"] == "customer"


@pytest.mark.negative
@pytest.mark.parametrize("case", ["invalid-credentials", "unknown-account", "empty-fields", "empty-body"])
def test_login_negative(api_utils, case):
    payloads = {
        "invalid-credentials": {"email": "demo@nexacart.com", "password": "wrong"},
        "unknown-account": {"email": "nobody@nexacart.com", "password": "Test@123"},
        "empty-fields": {"email": "", "password": ""},
        "empty-body": {},
    }
    expected_status = {"invalid-credentials": 401, "unknown-account": 401,
                       "empty-fields": 400, "empty-body": 400}
    payload = payloads[case]
    status = expected_status[case]
    assert api_utils.post("/api/auth/login", payload).status == status


def test_login_email_is_case_insensitive(api_utils, customer_credentials):
    email = customer_credentials["userEmail"]
    response = api_utils.post("/api/auth/login", {
        "email": email.upper(),
        "password": customer_credentials["password"],
    })
    assert response.status == 200


def test_register_and_login_roundtrip(api_utils):
    email = f"rt.{uuid.uuid4().hex[:8]}@nexacart.test"
    user = api_utils.registerUser(email)
    assert api_utils.getToken(user)
    me = api_utils.get("/api/auth/me", user["token"]).json()["user"]
    assert me["email"] == email and me["role"] == "customer"


@pytest.mark.negative
def test_register_duplicate_email_rejected(api_utils, new_user):
    r = api_utils.post("/api/auth/register", {"name": "Dup", "email": new_user["userEmail"], "password": "Passw0rd!23"})
    assert r.status == 409


@pytest.mark.negative
@pytest.mark.parametrize("field", ["name", "email", "password"])
def test_register_validation(api_utils, field):
    payloads = {
        "name": {"name": "A", "email": "a@b.co", "password": "Passw0rd!23"},
        "email": {"name": "Valid Name", "email": "not-an-email", "password": "Passw0rd!23"},
        "password": {"name": "Valid Name", "email": "ok@nexacart.test", "password": "short"},
    }
    payload = payloads[field]
    r = api_utils.post("/api/auth/register", payload)
    assert r.status == 400 and field in r.json()["errors"]


@pytest.mark.negative
def test_protected_endpoints_require_token(api_utils):
    for path in ("/api/auth/me", "/api/cart", "/api/orders", "/api/admin/orders"):
        assert api_utils.get(path).status == 401, path


@pytest.mark.negative
def test_tampered_token_rejected(api_utils, new_user):
    assert api_utils.get("/api/auth/me", new_user["token"] + "x").status == 401


def test_bearer_prefix_supported(api_utils, new_user):
    r = api_utils.get("/api/auth/me", "Bearer " + new_user["token"])
    assert r.status == 200


# ------------------------------- catalog ----------------------------------- #
@pytest.mark.smoke
def test_product_list_schema(api_utils, test_data):
    body = api_utils.get("/api/products").json()
    assert len(body["products"]) == test_data["catalog_size"]
    assert body["categories"] == test_data["categories"]
    assert {"id", "sku", "name", "category", "description", "price", "stock"} <= set(body["products"][0])
    assert {p["stock"] == 0 for p in body["products"]} == {False, True}
    assert {p["stock"] <= 5 for p in body["products"]} == {False, True}
    assert len({p["category"] for p in body["products"]}) >= 6


@pytest.mark.parametrize("term,expected", [("headphones", 1), ("HEADPHONES", 1), ("zzz-none", 0)])
def test_product_search(api_utils, term, expected):
    assert len(api_utils.getProducts(search=term)) == expected


def test_product_category_filter(api_utils):
    items = api_utils.getProducts(category="Electronics")
    assert len(items) == 8 and all(p["category"] == "Electronics" for p in items)


def test_search_and_category_combined(api_utils):
    assert [p["name"] for p in api_utils.getProducts(search="Pulse", category="Electronics")] == ["Pulse Smartwatch"]


def test_product_detail_and_404(api_utils):
    pid = api_utils.getProductByName("Pulse Smartwatch")["id"]
    assert api_utils.get(f"/api/products/{pid}").json()["product"]["price"] == 149.0
    assert api_utils.get("/api/products/99999").status == 404


def test_unknown_api_route_returns_json_404(api_utils):
    r = api_utils.get("/api/nope")
    assert r.status == 404 and r.json()["message"]
