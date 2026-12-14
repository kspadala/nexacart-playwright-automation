from playwright.sync_api import expect

from .basePage import BasePage


class ProductPage(BasePage):
    def navigate(self, productId):
        self.page.goto(f"/product/{productId}")
        return self

    def addToCart(self, quantity=1):
        self.page.get_by_label("Quantity").fill(str(quantity))
        self.page.get_by_role("button", name="Add to cart").click()

    def expectDetails(self, name, price):
        expect(self.page.get_by_role("heading", name=name)).to_be_visible()
        expect(self.page.get_by_test_id("product-price")).to_have_text(price)
