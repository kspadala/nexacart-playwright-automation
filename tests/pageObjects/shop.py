from playwright.sync_api import expect

from .basePage import BasePage


class ShopPage(BasePage):
    def navigate(self):
        self.page.goto("/")
        expect(self.cards.first).to_be_visible()
        return self

    @property
    def cards(self):
        return self.page.get_by_test_id("product-card")

    def card(self, productName):
        return self.cards.filter(has_text=productName)

    def search(self, text):
        self.page.get_by_placeholder("Search products").fill(text)
        self.page.get_by_role("button", name="Search").click()

    def filterByCategory(self, category):
        self.page.get_by_label("Category").select_option(category)

    def productNames(self):
        return self.cards.locator("h3").all_inner_texts()

    def expectProductCount(self, count):
        expect(self.page.get_by_test_id("result-count")).to_have_text(f"{count} product{'' if count == 1 else 's'}")

    def addToCart(self, productName):
        self.page.get_by_role("button", name=f"Add {productName} to cart").click()

    def openProduct(self, productName):
        from .product import ProductPage
        self.page.get_by_role("link", name=f"View details for {productName}").click()
        return ProductPage(self.page)

    def verifyProductPresent(self, productName):
        expect(self.card(productName)).to_be_visible()
