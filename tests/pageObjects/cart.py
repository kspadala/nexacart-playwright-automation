from playwright.sync_api import expect

from .basePage import BasePage


class CartPage(BasePage):
    def navigate(self):
        self.page.goto("/cart")
        return self

    def row(self, productName):
        return self.page.locator("tbody tr").filter(has_text=productName)

    def setQuantity(self, productName, qty):
        field = self.page.get_by_label(f"Quantity for {productName}")
        field.fill(str(qty))
        field.press("Tab")

    def remove(self, productName):
        self.page.get_by_role("button", name=f"Remove {productName} from cart").click()

    def expectEmpty(self):
        expect(self.page.get_by_text("Your cart is empty.")).to_be_visible()

    def expectTotals(self, subtotal=None, shipping=None, total=None):
        if subtotal is not None:
            expect(self.page.get_by_test_id("cart-subtotal")).to_have_text(subtotal)
        if shipping is not None:
            expect(self.page.get_by_test_id("cart-shipping")).to_have_text(shipping)
        if total is not None:
            expect(self.page.get_by_test_id("cart-total")).to_have_text(total)

    def proceedToCheckout(self):
        from .checkout import CheckoutPage
        self.page.get_by_role("link", name="Proceed to checkout").click()
        return CheckoutPage(self.page)
