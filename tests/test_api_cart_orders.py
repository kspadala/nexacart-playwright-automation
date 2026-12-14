import pytest

pytestmark = [pytest.mark.api, pytest.mark.regression]


def pid(api_utils, test_data, key):
    return api_utils.getProductByName(test_data["products"][key])["id"]


# --------------------------------- cart ------------------------------------ #
@pytest.mark.smoke
def test_add_to_cart_and_totals(api_utils, new_user, test_data):
    t = new_user["token"]
    api_utils.addToCart(t, pid(api_utils, test_data, "headphones"), 2)
    cart = api_utils.get("/api/cart", t).json()
    assert cart["itemCount"] == 2
    assert cart["pricing"] == {"subtotal": 179.98, "discount": 0.0, "shipping": 0.0, "total": 179.98, "couponCode": None}


def test_adding_same_product_accumulates_quantity(api_utils, new_user, test_data):
    p = pid(api_utils, test_data, "bottle")
    api_utils.addToCart(new_user["token"], p, 1)
    cart = api_utils.addToCart(new_user["token"], p, 2)
    assert cart["items"][0]["quantity"] == 3


def test_update_and_remove_cart_item(api_utils, new_user, test_data):
    t, p = new_user["token"], pid(api_utils, test_data, "tee")
    api_utils.addToCart(t, p, 1)
    assert api_utils.put(f"/api/cart/{p}", {"quantity": 4}, t).json()["itemCount"] == 4
    assert api_utils.delete(f"/api/cart/{p}", t).json()["itemCount"] == 0
    assert api_utils.delete(f"/api/cart/{p}", t).status == 404


def test_clear_cart(api_utils, new_user, test_data):
    t = new_user["token"]
    api_utils.addToCart(t, pid(api_utils, test_data, "tee"), 1)
    api_utils.addToCart(t, pid(api_utils, test_data, "bottle"), 1)
    assert api_utils.delete("/api/cart", t).json()["itemCount"] == 0


def test_carts_are_isolated_between_users(api_utils, new_user, test_data):
    api_utils.addToCart(new_user["token"], pid(api_utils, test_data, "tee"), 1)
    other = api_utils.registerUser("iso." + new_user["userEmail"])
    assert api_utils.get("/api/cart", other["token"]).json()["itemCount"] == 0


@pytest.mark.negative
@pytest.mark.parametrize("qty", [0, -1, 100, "2", 1.5, None])
def test_add_to_cart_invalid_quantity(api_utils, new_user, test_data, qty):
    r = api_utils.post("/api/cart", {"productId": pid(api_utils, test_data, "tee"), "quantity": qty}, new_user["token"])
    assert r.status == 400


@pytest.mark.negative
def test_cannot_exceed_stock_in_cart(api_utils, new_user, test_data):
    t, p = new_user["token"], pid(api_utils, test_data, "notebook")   # stock = 3
    r = api_utils.post("/api/cart", {"productId": p, "quantity": 4}, t)
    assert r.status == 409 and "Only 3 left" in r.json()["message"]


@pytest.mark.negative
def test_out_of_stock_and_unknown_product(api_utils, new_user, test_data):
    t = new_user["token"]
    assert api_utils.post("/api/cart", {"productId": pid(api_utils, test_data, "retired_mug")}, t).status == 409
    assert api_utils.post("/api/cart", {"productId": 99999}, t).status == 404


# -------------------------------- orders ----------------------------------- #
@pytest.mark.smoke
def test_create_order_from_cart_clears_cart(api_utils, new_user, test_data, shipping):
    t = new_user["token"]
    api_utils.addToCart(t, pid(api_utils, test_data, "headphones"), 1)
    r = api_utils.post("/api/orders", {"shipping": shipping, "paymentMethod": "paypal"}, t)
    assert r.status == 201
    body = r.json()
    assert body["orderId"].startswith("NXC-") and body["order"]["status"] == "placed"
    assert api_utils.get("/api/cart", t).json()["itemCount"] == 0
    assert body["orderId"] in [o["orderId"] for o in api_utils.get("/api/orders", t).json()["orders"]]


@pytest.mark.parametrize("items_qty,coupon,sub,disc,ship,total", [
    (1, None, 12.00, 0.00, 4.99, 16.99),        # below free-shipping threshold
    (4, None, 48.00, 0.00, 4.99, 52.99),        # just below £50
    (5, None, 60.00, 0.00, 0.00, 60.00),        # free shipping
    (5, "SAVE10", 60.00, 6.00, 0.00, 54.00),    # coupon, still free shipping
    (5, "save10", 60.00, 6.00, 0.00, 54.00),    # coupon is case-insensitive
    (4, "SAVE10", 48.00, 4.80, 4.99, 48.19),    # coupon pushes below threshold
])
def test_order_pricing_rules(api_utils, new_user, test_data, shipping, items_qty, coupon, sub, disc, ship, total):
    t = new_user["token"]
    payload = {"items": [{"productId": pid(api_utils, test_data, "bottle"), "quantity": items_qty}],
               "shipping": shipping, "paymentMethod": "card"}
    if coupon:
        payload["couponCode"] = coupon
    order = api_utils.post("/api/orders", payload, t).json()["order"]
    assert (order["subtotal"], order["discount"], order["shipping"], order["total"]) == (sub, disc, ship, total)


@pytest.mark.negative
def test_invalid_coupon_rejected(api_utils, new_user, test_data, shipping):
    r = api_utils.post("/api/orders", {"items": [{"productId": pid(api_utils, test_data, "bottle"), "quantity": 1}],
                                     "shipping": shipping, "paymentMethod": "card", "couponCode": "NOPE"}, new_user["token"])
    assert r.status == 400 and r.json()["message"] == "Invalid coupon code"


@pytest.mark.negative
@pytest.mark.parametrize(("coupon", "message"), [
    ("EXPIRED10", "Coupon has expired"),
    ("MINSPEND", "Minimum spend of £25.00 required"),
])
def test_coupon_rules_rejected(api_utils, new_user, test_data, shipping, coupon, message):
    payload = {"items": [{"productId": pid(api_utils, test_data, "bottle"), "quantity": 1}],
               "shipping": shipping, "paymentMethod": "card", "couponCode": coupon}
    r = api_utils.post("/api/orders", payload, new_user["token"])
    assert r.status == 400 and r.json()["message"] == message


def test_minimum_spend_coupon_applies_at_threshold(api_utils, new_user, test_data, shipping):
    payload = {"items": [{"productId": pid(api_utils, test_data, "bottle"), "quantity": 3}],
               "shipping": shipping, "paymentMethod": "card", "couponCode": "MINSPEND"}
    r = api_utils.post("/api/orders", payload, new_user["token"])
    assert r.status == 201
    assert r.json()["order"]["discount"] == 3.6


@pytest.mark.parametrize(("price_cents", "status", "expected_totals"), [
    (2499, 400, None),
    (2500, 201, (25.00, 2.50, 4.99, 27.49)),
    (2501, 201, (25.01, 2.50, 4.99, 27.50)),
])
def test_minimum_spend_coupon_boundary(
    api_utils, new_user, test_data, shipping, product_price_override,
    price_cents, status, expected_totals,
):
    product = api_utils.getProductByName(test_data["products"]["bottle"])
    product_price_override(product["id"], price_cents)
    original_stock = product["stock"]
    response = api_utils.post("/api/orders", {
        "items": [{"productId": product["id"], "quantity": 1}],
        "shipping": shipping,
        "paymentMethod": "card",
        "couponCode": test_data["coupons"]["minimum_spend"],
    }, new_user["token"])
    assert response.status == status

    if status == 400:
        assert response.json()["message"] == "Minimum spend of £25.00 required"
        assert api_utils.get("/api/orders", new_user["token"]).json()["orders"] == []
        assert api_utils.getProduct(product["id"])["stock"] == original_stock
        return

    order_id = response.json()["orderId"]
    try:
        order = response.json()["order"]
        assert (order["subtotal"], order["discount"], order["shipping"], order["total"]) == expected_totals
        assert api_utils.getProduct(product["id"])["stock"] == original_stock - 1
    finally:
        api_utils.post(f"/api/orders/{order_id}/cancel", token=new_user["token"])
    assert api_utils.getProduct(product["id"])["stock"] == original_stock


@pytest.mark.parametrize(("outcome", "message"), [
    ("failed", "Simulated payment failed"),
    ("declined", "Simulated payment was declined"),
])
@pytest.mark.negative
def test_simulated_payment_failures_do_not_create_orders(api_utils, new_user, test_data, shipping, outcome, message):
    product = api_utils.getProductByName(test_data["products"]["bottle"])
    payload = {"items": [{"productId": product["id"], "quantity": 1}],
               "shipping": shipping, "paymentMethod": "card", "paymentOutcome": outcome}
    response = api_utils.post("/api/orders", payload, new_user["token"])
    assert response.status == 402 and response.json()["message"] == message
    assert api_utils.get("/api/orders", new_user["token"]).json()["orders"] == []
    assert api_utils.getProduct(product["id"])["stock"] == product["stock"]


def test_simulated_payment_success_creates_order(api_utils, new_user, test_data, shipping):
    payload = {"items": [{"productId": pid(api_utils, test_data, "bottle"), "quantity": 1}],
               "shipping": shipping, "paymentMethod": "card", "paymentOutcome": "success"}
    response = api_utils.post("/api/orders", payload, new_user["token"])
    assert response.status == 201 and response.json()["order"]["status"] == "placed"


def test_order_decrements_stock_and_cancel_restores_it(api_utils, new_user, test_data, shipping):
    t = new_user["token"]
    p = pid(api_utils, test_data, "watch")
    before = api_utils.getProduct(p)["stock"]
    oid = api_utils.createOrder(new_user, [{"productId": p, "quantity": 2}], shipping)
    assert api_utils.getProduct(p)["stock"] == before - 2
    assert api_utils.post(f"/api/orders/{oid}/cancel", token=t).status == 200
    assert api_utils.getProduct(p)["stock"] == before
    assert api_utils.getOrder(t, oid)["status"] == "cancelled"


@pytest.mark.negative
def test_cannot_cancel_twice_or_after_shipping(api_utils, new_user, admin_credentials, test_data):
    t = new_user["token"]
    first = api_utils.createOrder(new_user)
    assert api_utils.post(f"/api/orders/{first}/cancel", token=t).status == 200
    assert api_utils.post(f"/api/orders/{first}/cancel", token=t).status == 409
    second = api_utils.createOrder(new_user)
    admin = api_utils.getToken(admin_credentials)
    api_utils.adminSetStatus(admin, second, "processing")
    api_utils.adminSetStatus(admin, second, "shipped")
    r = api_utils.post(f"/api/orders/{second}/cancel", token=t)
    assert r.status == 409 and "shipped" in r.json()["message"]


@pytest.mark.negative
def test_order_exceeding_stock_is_rejected_atomically(api_utils, new_user, test_data, shipping):
    ok, scarce = pid(api_utils, test_data, "tee"), pid(api_utils, test_data, "notebook")
    stock_before = api_utils.getProduct(ok)["stock"]
    r = api_utils.post("/api/orders", {"items": [{"productId": ok, "quantity": 1}, {"productId": scarce, "quantity": 50}],
                                     "shipping": shipping, "paymentMethod": "card"}, new_user["token"])
    assert r.status == 409
    assert api_utils.getProduct(ok)["stock"] == stock_before
    assert api_utils.get("/api/orders", new_user["token"]).json()["orders"] == []


@pytest.mark.negative
def test_empty_order_rejected(api_utils, new_user, shipping):
    assert api_utils.post("/api/orders", {"shipping": shipping, "paymentMethod": "card"}, new_user["token"]).status == 400


@pytest.mark.negative
@pytest.mark.parametrize("mutation,field", [
    ({"shipping": {}}, "fullName"),
    ({"shipping": {"fullName": "A", "address": "B", "city": "C", "postcode": "1", "country": "UK"}}, "postcode"),
    ({"paymentMethod": "bitcoin"}, "paymentMethod"),
])
def test_checkout_validation(api_utils, new_user, test_data, shipping, mutation, field):
    payload = {"items": [{"productId": pid(api_utils, test_data, "bottle"), "quantity": 1}],
               "shipping": shipping, "paymentMethod": "card", **mutation}
    r = api_utils.post("/api/orders", payload, new_user["token"])
    assert r.status == 400 and field in r.json()["errors"]


@pytest.mark.negative
def test_order_access_control(api_utils, new_user, admin_credentials):
    oid = api_utils.createOrder(new_user)
    stranger = api_utils.registerUser("str." + new_user["userEmail"])
    assert api_utils.get(f"/api/orders/{oid}", stranger["token"]).status == 403
    assert api_utils.post(f"/api/orders/{oid}/cancel", token=stranger["token"]).status == 403
    assert api_utils.get("/api/orders/NXC-999999", new_user["token"]).status == 404
    assert api_utils.get("/api/orders/garbage", new_user["token"]).status == 404
    assert api_utils.get(f"/api/orders/{oid}", api_utils.getToken(admin_credentials)).status == 200
    assert oid not in [o["orderId"] for o in api_utils.get("/api/orders", stranger["token"]).json()["orders"]]


# --------------------------------- admin ----------------------------------- #
def test_admin_status_lifecycle(api_utils, new_user, admin_credentials):
    admin = api_utils.getToken(admin_credentials)
    oid = api_utils.createOrder(new_user)
    for status in ("processing", "shipped", "delivered"):
        assert api_utils.adminSetStatus(admin, oid, status)["status"] == status
    assert oid in [o["orderId"] for o in api_utils.get("/api/admin/orders", admin).json()["orders"]]


@pytest.mark.negative
def test_admin_invalid_transitions(api_utils, new_user, admin_credentials):
    admin = api_utils.getToken(admin_credentials)
    oid = api_utils.createOrder(new_user)
    assert api_utils.put(f"/api/admin/orders/{oid}/status", {"status": "delivered"}, admin).status == 409
    assert api_utils.put(f"/api/admin/orders/{oid}/status", {"status": "bogus"}, admin).status == 400


@pytest.mark.negative
def test_customer_cannot_use_admin_endpoints(api_utils, new_user):
    oid = api_utils.createOrder(new_user)
    assert api_utils.get("/api/admin/orders", new_user["token"]).status == 403
    assert api_utils.put(f"/api/admin/orders/{oid}/status", {"status": "processing"}, new_user["token"]).status == 403


def test_admin_cancel_restores_stock(api_utils, new_user, admin_credentials, test_data):
    p = pid(api_utils, test_data, "watch")
    before = api_utils.getProduct(p)["stock"]
    oid = api_utils.createOrder(new_user, [{"productId": p, "quantity": 1}])
    api_utils.adminSetStatus(api_utils.getToken(admin_credentials), oid, "cancelled")
    assert api_utils.getProduct(p)["stock"] == before
