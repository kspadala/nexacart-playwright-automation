from playwright.sync_api import expect

from .basePage import BasePage


class OrderDetailsPage(BasePage):
    def navigate(self, orderId):
        self.page.goto(f"/orders/{orderId}")
        return self

    @property
    def orderId(self):
        return self.page.get_by_test_id("order-id")

    @property
    def status(self):
        return self.page.get_by_test_id("order-status")

    def verifyOrderMessage(self):
        expect(self.page.locator(".tagline")).to_contain_text("Thank you for shopping with NexaCart")

    def expectStatus(self, status):
        expect(self.status).to_have_text(status)

    def expectTotal(self, total):
        expect(self.page.get_by_test_id("order-total")).to_have_text(total)

    def cancelOrder(self):
        self.page.get_by_role("button", name="Cancel order").click()
