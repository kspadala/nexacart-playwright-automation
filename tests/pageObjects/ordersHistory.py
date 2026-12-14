from playwright.sync_api import expect

from .basePage import BasePage
from .orderDetails import OrderDetailsPage


class OrdersHistoryPage(BasePage):
    def navigate(self):
        self.page.goto("/orders")
        return self

    def row(self, orderId):
        return self.page.locator("tr").filter(has_text=orderId)

    def selectOrder(self, orderId):
        self.row(orderId).get_by_role("button", name="View").click()
        return OrderDetailsPage(self.page)

    def expectNoOrders(self):
        expect(self.page.get_by_test_id("no-orders")).to_contain_text("You have no orders yet")
