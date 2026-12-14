import re
import pytest
from playwright.sync_api import expect

from pageObjects.shop import ShopPage

pytestmark = [pytest.mark.ui, pytest.mark.regression]


@pytest.mark.smoke
def test_catalog_lists_all_products(browserInstance, test_data):
    shop = ShopPage(browserInstance).navigate()
    shop.expectProductCount(test_data["catalog_size"])
    shop.verifyProductPresent("Aero Wireless Headphones")


def test_search_filters_products(browserInstance):
    shop = ShopPage(browserInstance).navigate()
    shop.search("bottle")
    shop.expectProductCount(1)
    assert shop.productNames() == ["Trail Water Bottle"]


def test_search_no_results_message(browserInstance):
    shop = ShopPage(browserInstance).navigate()
    shop.search("zzzz-not-a-product")
    shop.expectProductCount(0)
    expect(browserInstance.get_by_text("No products found.")).to_be_visible()


def test_category_filter(browserInstance):
    shop = ShopPage(browserInstance).navigate()
    shop.filterByCategory("Outdoors")
    shop.expectProductCount(7)
    for name in shop.productNames():
        assert name in (
            "Summit Daypack", "Trail Water Bottle", "Ridge Camping Lantern",
            "Insulated Travel Flask", "Folding Picnic Blanket", "All-weather Torch", "Hiking Socks",
        )


def test_stock_labels(browserInstance, test_data):
    shop = ShopPage(browserInstance).navigate()
    expect(shop.card(test_data["products"]["notebook"])).to_contain_text("Only 3 left")
    expect(shop.card(test_data["products"]["retired_mug"])).to_contain_text("Out of stock")
    expect(shop.card(test_data["products"]["tee"])).to_contain_text("In stock")


@pytest.mark.negative
def test_out_of_stock_product_cannot_be_added(browserInstance, test_data):
    ShopPage(browserInstance).navigate()
    expect(browserInstance.get_by_role("button", name=f"Add {test_data['products']['retired_mug']} to cart")).to_be_disabled()


def test_product_detail_page(browserInstance):
    shop = ShopPage(browserInstance).navigate()
    detail = shop.openProduct("Pulse Smartwatch")
    detail.expectDetails("Pulse Smartwatch", "£149.00")
    expect(browserInstance).to_have_url(re.compile(r"/product/"))


@pytest.mark.negative
def test_unknown_product_page(browserInstance):
    browserInstance.goto("/product/99999")
    expect(browserInstance.get_by_role("alert")).to_have_text("Product not found.")


@pytest.mark.negative
def test_guest_add_to_cart_redirects_to_login(browserInstance):
    shop = ShopPage(browserInstance).navigate()
    shop.addToCart("Everyday Tee")
    expect(browserInstance).to_have_url(re.compile(r"/login\?next="))


@pytest.mark.negative
def test_unknown_url_shows_not_found(browserInstance):
    resp = browserInstance.goto("/does-not-exist")
    assert resp.status == 404
    expect(browserInstance.get_by_role("heading", name="Page not found")).to_be_visible()
