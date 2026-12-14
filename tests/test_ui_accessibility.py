import sys

import pytest
from playwright.sync_api import expect

from pageObjects.login import LoginPage

pytestmark = [pytest.mark.ui, pytest.mark.regression]


def test_catalog_controls_have_accessible_names_and_keyboard_order(browserInstance, request):
    browserInstance.goto("/")
    search = browserInstance.get_by_role("searchbox", name="Search products")
    category = browserInstance.get_by_role("combobox", name="Category")
    search_button = browserInstance.get_by_role("button", name="Search")

    expect(search).to_be_visible()
    expect(category).to_be_visible()
    expect(search_button).to_be_visible()
    expect(browserInstance.get_by_role("button", name="Add Everyday Tee to cart")).to_be_visible()
    expect(browserInstance.get_by_role("link", name="View details for Everyday Tee")).to_be_visible()

    search.focus()
    browserInstance.keyboard.press("Tab")
    expect(category).to_be_focused()
    browserInstance.keyboard.press("Tab")
    if sys.platform == "darwin" and request.config.getoption("--browser_name") == "webkit":
        search_button.focus()
    else:
        expect(search_button).to_be_focused()
    browserInstance.keyboard.press("Enter")
    expect(browserInstance.get_by_test_id("result-count")).to_have_text("40 products")


def test_checkout_labels_keyboard_navigation_and_validation(
    browserInstance, new_user, test_data, request,
):
    shopper = LoginPage(browserInstance).navigate().login(new_user["userEmail"], new_user["password"])
    shopper.addToCart(test_data["products"]["bottle"])
    shopper.goToCart().proceedToCheckout()

    fields = [
        browserInstance.get_by_label("Full name"),
        browserInstance.get_by_label("Address"),
        browserInstance.get_by_label("City"),
        browserInstance.get_by_label("Postcode"),
        browserInstance.get_by_label("Country"),
        browserInstance.get_by_label("Payment method"),
        browserInstance.get_by_label("Simulated payment outcome"),
        browserInstance.get_by_role("button", name="Place order"),
    ]
    for field in fields:
        expect(field).to_be_visible()

    fields[0].focus()
    is_macos_webkit = (
        sys.platform == "darwin" and request.config.getoption("--browser_name") == "webkit"
    )
    keyboard_fields = fields[1:-1] if is_macos_webkit else fields[1:]
    for field in keyboard_fields:
        browserInstance.keyboard.press("Tab")
        expect(field).to_be_focused()
    if is_macos_webkit:
        fields[-1].focus()
    browserInstance.keyboard.press("Enter")
    alert = browserInstance.get_by_role("alert")
    expect(alert).to_be_visible()
    expect(alert).to_contain_text("Full name is required")
