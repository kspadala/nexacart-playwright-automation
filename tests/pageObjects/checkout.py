from playwright.sync_api import expect

from .basePage import BasePage
from .orderDetails import OrderDetailsPage


class CheckoutPage(BasePage):
    def navigate(self):
        self.page.goto("/checkout")
        return self

    def fillShipping(self, s, payment="card"):
        self.page.get_by_label("Full name").fill(s["fullName"])
        self.page.get_by_label("Address").fill(s["address"])
        self.page.get_by_label("City").fill(s["city"])
        self.page.get_by_label("Postcode").fill(s["postcode"])
        self.page.get_by_label("Country").select_option(s["country"])
        self.page.get_by_label("Payment method").select_option(payment)

    def selectPaymentOutcome(self, outcome):
        self.page.get_by_label("Simulated payment outcome").select_option(outcome)

    def applyCoupon(self, code):
        self.page.get_by_label("Coupon code").fill(code)
        self.page.get_by_role("button", name="Apply coupon").click()

    @property
    def couponMessage(self):
        return self.page.get_by_test_id("coupon-message")

    def expectSummary(self, subtotal=None, discount=None, shipping=None, total=None):
        for key, val in (("subtotal", subtotal), ("discount", discount), ("shipping", shipping), ("total", total)):
            if val is not None:
                expect(self.page.get_by_test_id(f"summary-{key}")).to_have_text(val)

    def placeOrderExpectingError(self):
        self.page.get_by_role("button", name="Place order").click()
        return self.page.get_by_role("alert")

    def placeOrder(self):
        self.page.get_by_role("button", name="Place order").click()
        self.page.wait_for_url("**/orders/NXC-*")
        return OrderDetailsPage(self.page)
