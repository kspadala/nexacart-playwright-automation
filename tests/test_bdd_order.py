import pytest

pytest.importorskip("pytest_bdd", reason="pip install pytest-bdd to run the BDD scenarios")
from pytest_bdd import given, parsers, scenarios, then, when  # noqa: E402

from pageObjects.login import LoginPage  # noqa: E402

pytestmark = [
    pytest.mark.bdd,
    pytest.mark.regression,
    pytest.mark.ui,
    pytest.mark.e2e,
    pytest.mark.integration,
]
scenarios("features/orderTransaction.feature")


@pytest.fixture
def shared_data():
    return {}


@given(parsers.parse("place the item order for {user_key}"))
def place_item_order(api_utils, bdd_credentials, user_key, shared_data):
    shared_data["order_id"] = api_utils.createOrder(bdd_credentials[user_key])


@given("the user is on landing page")
def user_on_landing_page(browserInstance, shared_data):
    shared_data["login_page"] = LoginPage(browserInstance).navigate()


@when(parsers.parse("I login to portal as {user_key}"))
def login_to_portal(bdd_credentials, user_key, shared_data):
    credentials = bdd_credentials[user_key]
    shared_data["dashboard_page"] = shared_data["login_page"].login(
        credentials["userEmail"], credentials["password"])


@when("navigate to orders page")
def navigate_to_orders_page(shared_data):
    shared_data["orderHistory_page"] = shared_data["dashboard_page"].goToOrders()


@when("select the orderId")
def select_order_id(shared_data):
    shared_data["orderDetails_page"] = shared_data["orderHistory_page"].selectOrder(shared_data["order_id"])


@then("order message is successfully displayed")
def order_message_successfully_displayed(shared_data):
    shared_data["orderDetails_page"].verifyOrderMessage()
