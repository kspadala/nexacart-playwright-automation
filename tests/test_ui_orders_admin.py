import pytest
from playwright.sync_api import expect

from pageObjects.login import LoginPage
from pageObjects.orderDetails import OrderDetailsPage

pytestmark = [pytest.mark.ui, pytest.mark.regression]


@pytest.mark.smoke
@pytest.mark.e2e
@pytest.mark.parametrize("account_key", ["demo_customer", "alex_customer"])
def test_e2e_web_api(browserInstance, api_utils, bdd_credentials, account_key):
    """Mirror of the original framework test: create the order by API, verify it through the UI."""
    user_credentials = bdd_credentials[account_key]
    orderId = api_utils.createOrder(user_credentials)

    dashboardPage = LoginPage(browserInstance).navigate().login(user_credentials["userEmail"], user_credentials["password"])
    orderHistoryPage = dashboardPage.goToOrders()
    orderDetailsPage = orderHistoryPage.selectOrder(orderId)
    orderDetailsPage.verifyOrderMessage()
    expect(orderDetailsPage.orderId).to_have_text(orderId)


@pytest.mark.negative
def test_new_customer_has_no_orders(browserInstance, new_user):
    shop = LoginPage(browserInstance).navigate().login(new_user["userEmail"], new_user["password"])
    shop.goToOrders().expectNoOrders()


def test_order_history_shows_newest_first(browserInstance, api_utils, new_user):
    first, second = api_utils.createOrder(new_user), api_utils.createOrder(new_user)
    shop = LoginPage(browserInstance).navigate().login(new_user["userEmail"], new_user["password"])
    shop.goToOrders()
    rows = browserInstance.locator("tbody tr")
    expect(rows).to_have_count(2)
    expect(rows.first).to_contain_text(second)
    expect(rows.last).to_contain_text(first)


def test_customer_cancels_order_from_ui(browserInstance, api_utils, new_user):
    oid = api_utils.createOrder(new_user)
    LoginPage(browserInstance).navigate().login(new_user["userEmail"], new_user["password"])
    details = OrderDetailsPage(browserInstance).navigate(oid)
    details.expectStatus("Placed")
    details.cancelOrder()
    details.expectToast("Order cancelled")
    details.expectStatus("Cancelled")
    expect(browserInstance.get_by_role("button", name="Cancel order")).to_have_count(0)


@pytest.mark.negative
def test_unknown_order_shows_not_found(browserInstance, new_user):
    LoginPage(browserInstance).navigate().login(new_user["userEmail"], new_user["password"])
    browserInstance.goto("/orders/NXC-999999")
    expect(browserInstance.get_by_role("alert")).to_have_text("Order not found.")


@pytest.mark.negative
def test_customer_cannot_open_another_customers_order(browserInstance, api_utils, new_user):
    oid = api_utils.createOrder(api_utils.registerUser("owner." + new_user["userEmail"]))
    LoginPage(browserInstance).navigate().login(new_user["userEmail"], new_user["password"])
    browserInstance.goto(f"/orders/{oid}")
    expect(browserInstance.get_by_role("alert")).to_contain_text("not authorised")


# ------------------------------ admin -------------------------------------- #
@pytest.mark.e2e
@pytest.mark.integration
def test_admin_updates_status_and_customer_sees_it(browser, base_url, api_utils, new_user, admin_credentials):
    oid = api_utils.createOrder(new_user)
    admin_ctx = browser.new_context(base_url=base_url)
    try:
        admin_page = admin_ctx.new_page()
        shop = LoginPage(admin_page).navigate().login(admin_credentials["userEmail"], admin_credentials["password"])
        admin = shop.goToAdmin()
        admin.updateStatus(oid, "processing")
        admin.expectToast("updated to Processing")
        admin.expectStatus(oid, "Processing")
        admin.updateStatus(oid, "shipped")
        admin.expectStatus(oid, "Shipped")
    finally:
        admin_ctx.close()
    customer_ctx = browser.new_context(base_url=base_url)
    try:
        page = customer_ctx.new_page()
        LoginPage(page).navigate().login(new_user["userEmail"], new_user["password"])
        details = OrderDetailsPage(page).navigate(oid)
        details.expectStatus("Shipped")
        expect(page.get_by_role("button", name="Cancel order")).to_have_count(0)
    finally:
        customer_ctx.close()


@pytest.mark.negative
def test_customer_sees_access_denied_on_admin_page(browserInstance, new_user):
    LoginPage(browserInstance).navigate().login(new_user["userEmail"], new_user["password"])
    browserInstance.goto("/admin")
    expect(browserInstance.get_by_role("alert")).to_contain_text("Access denied")


@pytest.mark.negative
@pytest.mark.security
def test_user_input_is_escaped_on_order_page(browserInstance, api_utils, new_user):
    """Script/HTML typed into the shipping name must be shown as text and never executed."""
    payload = '<img src=x onerror="window.__xss=1">'
    shipping = {"fullName": payload, "address": "1 Test Street", "city": "London",
                "postcode": "E1 6AN", "country": "United Kingdom"}
    oid = api_utils.createOrder(new_user, shipping=shipping)
    LoginPage(browserInstance).navigate().login(new_user["userEmail"], new_user["password"])
    OrderDetailsPage(browserInstance).navigate(oid)
    expect(browserInstance.get_by_test_id("order-address")).to_contain_text(payload)
    expect(browserInstance.locator("img[src='x']")).to_have_count(0)
    assert browserInstance.evaluate("window.__xss") is None
