from playwright.sync_api import expect

from .basePage import BasePage


class AdminOrdersPage(BasePage):
    def navigate(self):
        self.page.goto("/admin")
        return self

    def row(self, orderId):
        return self.page.locator("tr").filter(has_text=orderId)

    def updateStatus(self, orderId, status):
        self.page.get_by_label(f"Status for {orderId}").select_option(status)
        self.page.get_by_role("button", name=f"Update {orderId}").click()

    def expectStatus(self, orderId, status):
        expect(self.row(orderId).get_by_test_id("order-status")).to_have_text(status)

    def expectAccessDenied(self):
        expect(self.page.get_by_role("alert")).to_contain_text("Access denied")
