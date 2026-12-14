from .basePage import BasePage
from .shop import ShopPage


class RegisterPage(BasePage):
    def navigate(self):
        self.page.goto("/register")
        return self

    def fillForm(self, name, email, password, confirm=None):
        self.page.get_by_label("Full name").fill(name)
        self.page.get_by_label("Email").fill(email)
        self.page.get_by_label("Password", exact=True).fill(password)
        self.page.get_by_label("Confirm password").fill(password if confirm is None else confirm)

    def submit(self):
        self.page.get_by_role("button", name="Create account").click()

    def register(self, name, email, password, confirm=None):
        self.fillForm(name, email, password, confirm)
        self.submit()
        self.page.wait_for_url("**/")
        return ShopPage(self.page)

    @property
    def error(self):
        return self.page.get_by_role("alert")
