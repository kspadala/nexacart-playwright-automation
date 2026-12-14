"""Network interception tests (same technique as the original Network1/Network2 tests)."""
import json

import pytest
from playwright.sync_api import expect

from pageObjects.login import LoginPage
from pageObjects.shop import ShopPage

pytestmark = [pytest.mark.ui, pytest.mark.network, pytest.mark.regression]

fakePayloadOrderResponse = {"orders": [], "message": "No Orders"}


def intercept_response(route):
    route.fulfill(json=fakePayloadOrderResponse)


@pytest.mark.smoke
@pytest.mark.integration
def test_orders_empty_state_with_mocked_response(browserInstance, api_utils, new_user):
    api_utils.createOrder(new_user)    # user really has an order ...
    browserInstance.route("**/api/orders", intercept_response)   # ... but the server "returns" none
    LoginPage(browserInstance).navigate().login(new_user["userEmail"], new_user["password"])
    browserInstance.get_by_role("link", name="Orders", exact=True).click()
    expect(browserInstance.get_by_test_id("no-orders")).to_contain_text("You have no orders yet")


def test_product_api_failure_shows_error(browserInstance):
    browserInstance.route("**/api/products*", lambda route: route.fulfill(status=500, json={"message": "boom"}))
    browserInstance.goto("/")
    expect(browserInstance.get_by_role("alert")).to_have_text("Unable to load products. Please try again.")


def test_network_outage_on_add_to_cart(browserInstance, new_user):
    shop = LoginPage(browserInstance).navigate().login(new_user["userEmail"], new_user["password"])
    browserInstance.route("**/api/cart", lambda route: route.abort())
    shop.addToCart("Everyday Tee")
    shop.expectToast("Network error")


def test_mocked_product_catalog_is_rendered(browserInstance):
    fake = {"categories": ["Mock"], "products": [
        {"id": 1, "sku": "M-1", "name": "Mock Gadget", "category": "Mock", "description": "d", "price": 1.5, "stock": 10}]}
    browserInstance.route("**/api/products*", lambda route: route.fulfill(json=fake))
    shop = ShopPage(browserInstance).navigate()
    shop.expectProductCount(1)
    expect(shop.card("Mock Gadget")).to_contain_text("£1.50")


@pytest.mark.negative
@pytest.mark.integration
def test_order_request_redirected_to_foreign_order_is_blocked(browserInstance, api_utils, new_user):
    """Tamper with the request: the UI asks for its own order but the call is re-pointed at someone else's."""
    mine = api_utils.createOrder(new_user)
    foreign = api_utils.createOrder(api_utils.registerUser("victim." + new_user["userEmail"]))
    LoginPage(browserInstance).navigate().login(new_user["userEmail"], new_user["password"])
    browserInstance.route(f"**/api/orders/{mine}",
                          lambda route: route.continue_(url=route.request.url.replace(mine, foreign)))
    browserInstance.goto(f"/orders/{mine}")
    expect(browserInstance.get_by_role("alert")).to_contain_text("not authorised")


def test_checkout_request_payload_contains_selected_options(browserInstance, new_user, shipping):
    shop = LoginPage(browserInstance).navigate().login(new_user["userEmail"], new_user["password"])
    shop.addToCart("Everyday Tee")
    checkout = shop.goToCart().proceedToCheckout()
    checkout.fillShipping(shipping, payment="cod")
    with browserInstance.expect_request(lambda r: r.url.endswith("/api/orders") and r.method == "POST") as req:
        checkout.placeOrder()
    payload = json.loads(req.value.post_data)
    assert payload["paymentMethod"] == "cod" and payload["shipping"]["city"] == shipping["city"]
