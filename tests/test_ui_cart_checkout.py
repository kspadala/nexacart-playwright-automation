import re
import pytest
from playwright.sync_api import expect

from pageObjects.login import LoginPage

pytestmark = [pytest.mark.ui, pytest.mark.regression]


@pytest.fixture
def shopper(browserInstance, new_user):
    """Logged-in brand-new customer sitting on the shop page."""
    return LoginPage(browserInstance).navigate().login(new_user["userEmail"], new_user["password"])


def test_add_to_cart_updates_badge_and_toast(shopper):
    shopper.addToCart("Everyday Tee")
    shopper.expectToast("Added to cart")
    shopper.expectCartCount(1)
    shopper.addToCart("Everyday Tee")
    shopper.expectCartCount(2)


def test_add_with_quantity_from_product_page(shopper):
    detail = shopper.openProduct("Trail Water Bottle")
    detail.addToCart(3)
    detail.expectToast("Added to cart")
    detail.expectCartCount(3)


@pytest.mark.negative
def test_cannot_add_more_than_stock(shopper):
    detail = shopper.openProduct("Limited Edition Notebook")
    detail.addToCart(4)
    detail.expectToast("Only 3 left")
    detail.expectCartCount(0)


def test_cart_quantity_update_recalculates_totals(shopper):
    shopper.addToCart("Trail Water Bottle")
    cart = shopper.goToCart()
    cart.expectTotals(subtotal="£12.00", shipping="£4.99", total="£16.99")
    cart.setQuantity("Trail Water Bottle", 5)
    cart.expectTotals(subtotal="£60.00", shipping="£0.00", total="£60.00")
    shopper.expectCartCount(5)


@pytest.mark.negative
def test_cart_quantity_above_stock_is_rejected(shopper):
    shopper.addToCart("Limited Edition Notebook")
    cart = shopper.goToCart()
    cart.setQuantity("Limited Edition Notebook", 9)
    cart.expectToast("Only 3 left")
    expect(browserInstance_field(cart, "Limited Edition Notebook")).to_have_value("1")


def browserInstance_field(cart, name):
    return cart.page.get_by_label(f"Quantity for {name}")


def test_remove_item_and_empty_cart(shopper):
    shopper.addToCart("Everyday Tee")
    cart = shopper.goToCart()
    cart.remove("Everyday Tee")
    cart.expectEmpty()
    cart.expectCartCount(0)


def test_empty_cart_checkout_page(shopper):
    shopper.page.goto("/checkout")
    expect(shopper.page.get_by_text("Your cart is empty.")).to_be_visible()


@pytest.mark.smoke
@pytest.mark.e2e
def test_full_checkout_flow(shopper, shipping):
    shopper.addToCart("Aero Wireless Headphones")
    checkout = shopper.goToCart().proceedToCheckout()
    checkout.expectSummary(subtotal="£89.99", discount="-£0.00", shipping="£0.00", total="£89.99")
    checkout.fillShipping(shipping, payment="paypal")
    details = checkout.placeOrder()
    details.verifyOrderMessage()
    details.expectStatus("Placed")
    details.expectTotal("£89.99")
    expect(details.page.get_by_test_id("order-address")).to_contain_text(shipping["address"])
    expect(details.page.get_by_test_id("order-payment")).to_have_text("paypal")
    details.expectCartCount(0)
    # the order is listed in history
    orderId = details.orderId.inner_text()
    history = details.goToOrders()
    expect(history.row(orderId)).to_be_visible()


def test_coupon_applied_in_checkout(shopper, test_data, shipping):
    shopper.addToCart("Pulse Smartwatch")
    checkout = shopper.goToCart().proceedToCheckout()
    checkout.applyCoupon(test_data["coupons"]["valid"])
    expect(checkout.couponMessage).to_have_text("Coupon SAVE10 applied")
    checkout.expectSummary(subtotal="£149.00", discount="-£14.90", shipping="£0.00", total="£134.10")
    checkout.fillShipping(shipping)
    checkout.placeOrder().expectTotal("£134.10")


@pytest.mark.negative
def test_invalid_coupon_message_and_totals_unchanged(shopper, test_data):
    shopper.addToCart("Pulse Smartwatch")
    checkout = shopper.goToCart().proceedToCheckout()
    checkout.applyCoupon(test_data["coupons"]["invalid"])
    expect(checkout.couponMessage).to_have_text("Invalid coupon code")
    checkout.expectSummary(subtotal="£149.00", discount="-£0.00", total="£149.00")


@pytest.mark.negative
@pytest.mark.parametrize(("coupon_key", "message"), [
    ("expired", "Coupon has expired"),
    ("minimum_spend", "Minimum spend of £25.00 required"),
])
def test_coupon_expired_and_minimum_spend_messages(shopper, test_data, coupon_key, message):
    shopper.addToCart("Trail Water Bottle")
    checkout = shopper.goToCart().proceedToCheckout()
    checkout.applyCoupon(test_data["coupons"][coupon_key])
    expect(checkout.couponMessage).to_have_text(message)
    checkout.expectSummary(subtotal="£12.00", discount="-£0.00", total="£16.99")


@pytest.mark.e2e
@pytest.mark.integration
@pytest.mark.parametrize(("outcome", "message"), [
    ("success", None),
    ("failed", "Simulated payment failed"),
    ("declined", "Simulated payment was declined"),
], ids=("success", "failed", "declined"))
def test_simulated_payment_outcomes_in_checkout_ui(
    shopper, new_user, api_utils, shipping, test_data, outcome, message,
):
    product = api_utils.getProductByName(test_data["products"]["bottle"])
    starting_stock = product["stock"]
    shopper.addToCart(product["name"])
    checkout = shopper.goToCart().proceedToCheckout()
    checkout.fillShipping(shipping)
    checkout.selectPaymentOutcome(outcome)

    if outcome == "success":
        details = checkout.placeOrder()
        details.expectStatus("Placed")
        details.expectTotal("£16.99")
        details.expectCartCount(0)
        order_id = details.orderId.inner_text()
        try:
            assert api_utils.getProduct(product["id"])["stock"] == starting_stock - 1
            assert order_id in [
                order["orderId"] for order in api_utils.get("/api/orders", new_user["token"]).json()["orders"]
            ]
        finally:
            api_utils.post(f"/api/orders/{order_id}/cancel", token=new_user["token"])
        assert api_utils.getProduct(product["id"])["stock"] == starting_stock
        return

    alert = checkout.placeOrderExpectingError()
    expect(alert).to_have_text(message)
    expect(shopper.page).to_have_url(re.compile(r"/checkout$"))
    shopper.expectCartCount(1)
    assert api_utils.get("/api/orders", new_user["token"]).json()["orders"] == []
    assert api_utils.getProduct(product["id"])["stock"] == starting_stock


def test_shipping_fee_shown_for_small_orders(shopper):
    shopper.addToCart("Everyday Tee")
    checkout = shopper.goToCart().proceedToCheckout()
    checkout.expectSummary(subtotal="£15.00", shipping="£4.99", total="£19.99")


@pytest.mark.negative
def test_checkout_required_field_validation(shopper):
    shopper.addToCart("Everyday Tee")
    checkout = shopper.goToCart().proceedToCheckout()
    alert = checkout.placeOrderExpectingError()
    for msg in ("Full name is required", "Address is required", "City is required",
                "Postcode is required", "Country is required", "Payment method must be one of"):
        expect(alert).to_contain_text(msg)
    expect(shopper.page).to_have_url(re.compile(r"/checkout$"))


@pytest.mark.negative
@pytest.mark.integration
def test_checkout_fails_when_stock_sold_out_meanwhile(shopper, api_utils, shipping, new_user, test_data):
    shopper.addToCart("Limited Edition Notebook")
    checkout = shopper.goToCart().proceedToCheckout()
    # another customer buys all remaining stock before this user pays
    rival = api_utils.registerUser("rival." + new_user["userEmail"])
    notebook = api_utils.getProductByName(test_data["products"]["notebook"])
    rival_order = api_utils.createOrder(rival, [{"productId": notebook["id"], "quantity": notebook["stock"]}])
    try:
        checkout.fillShipping(shipping)
        alert = checkout.placeOrderExpectingError()
        expect(alert).to_contain_text("Insufficient stock")
    finally:  # give the stock back so other tests keep a predictable catalogue
        api_utils.post(f"/api/orders/{rival_order}/cancel", token=rival["token"])
