from playwright.sync_api import expect

from .basePage import BasePage
from .shop import ShopPage


class LoginPage(BasePage):
    def navigate(self, path="/login"):
        self.page.goto(path)
        return self

    def _fill(self, email, password):
        self.page.get_by_label("Email").fill(email)
        self.page.get_by_label("Password", exact=True).fill(password)
        self.page.get_by_role("button", name="Log in").click()

    def login(self, userEmail, password):
        self._fill(userEmail, password)
        self.page.wait_for_url("**/")
        shopPage = ShopPage(self.page)
        expect(self.page.get_by_role("heading", name="Shop")).to_be_visible()
        return shopPage

    def loginExpectingError(self, userEmail, password):
        self._fill(userEmail, password)
        return self.page.get_by_role("alert")

    def goToRegister(self):
        from .register import RegisterPage
        self.page.get_by_role("link", name="Create an account").click()
        return RegisterPage(self.page)
