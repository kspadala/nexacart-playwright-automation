from playwright.sync_api import Page, expect


class BasePage:
    """Shared header/navigation + toast behaviour used by every page object."""

    def __init__(self, page: Page):
        self.page = page

    @property
    def toast(self):
        return self.page.get_by_test_id("toast")

    @property
    def cartCount(self):
        return self.page.get_by_test_id("cart-count")

    def expectToast(self, text):
        expect(self.toast).to_contain_text(text)

    def expectCartCount(self, count):
        expect(self.cartCount).to_have_text(str(count))

    def goToCart(self):
        from .cart import CartPage
        self.page.locator("#nav-cart").click()
        return CartPage(self.page)

    def goToOrders(self):
        from .ordersHistory import OrdersHistoryPage
        self.page.get_by_role("link", name="Orders", exact=True).click()
        return OrdersHistoryPage(self.page)

    def goToAdmin(self):
        from .admin import AdminOrdersPage
        self.page.get_by_role("link", name="Admin").click()
        return AdminOrdersPage(self.page)

    def logout(self):
        from .login import LoginPage
        self.page.get_by_role("button", name="Log out").click()
        return LoginPage(self.page)
