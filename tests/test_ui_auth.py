import re
import uuid

import pytest
from playwright.sync_api import expect

from pageObjects.login import LoginPage
from pageObjects.register import RegisterPage

pytestmark = [pytest.mark.ui, pytest.mark.regression]


@pytest.mark.smoke
@pytest.mark.parametrize("account_key", ["demo_customer", "alex_customer"])
def test_login_success(browserInstance, bdd_credentials, account_key):
    user_credentials = bdd_credentials[account_key]
    loginPage = LoginPage(browserInstance).navigate()
    shopPage = loginPage.login(user_credentials["userEmail"], user_credentials["password"])
    expect(shopPage.page.get_by_test_id("nav-user")).not_to_be_empty()
    expect(shopPage.page.get_by_role("button", name="Log out")).to_be_visible()


@pytest.mark.negative
@pytest.mark.parametrize("case", ["invalid-credentials", "unknown-account", "empty-form"])
def test_login_errors(browserInstance, case):
    cases = {
        "invalid-credentials": ("demo@nexacart.com", "wrong-password", "Invalid email or password"),
        "unknown-account": ("ghost@nexacart.com", "Test@123", "Invalid email or password"),
        "empty-form": ("", "", "Email and password are required"),
    }
    email, password, message = cases[case]
    alert = LoginPage(browserInstance).navigate().loginExpectingError(email, password)
    expect(alert).to_have_text(message)
    expect(browserInstance).to_have_url(re.compile(r"/login$"))


@pytest.mark.smoke
def test_register_new_customer(browserInstance):
    email = f"ui.{uuid.uuid4().hex[:8]}@nexacart.test"
    RegisterPage(browserInstance).navigate().register("Taylor UI", email, "Passw0rd!23")
    expect(browserInstance.get_by_test_id("nav-user")).to_have_text("Taylor UI")


@pytest.mark.negative
def test_register_password_mismatch(browserInstance):
    page = RegisterPage(browserInstance).navigate()
    page.fillForm("Taylor UI", "mm@nexacart.test", "Passw0rd!23", confirm="different")
    page.submit()
    expect(page.error).to_have_text("Passwords do not match")


@pytest.mark.negative
def test_register_duplicate_email(browserInstance):
    page = RegisterPage(browserInstance).navigate()
    page.fillForm("Demo Again", "demo@nexacart.com", "Passw0rd!23")
    page.submit()
    expect(page.error).to_contain_text("already exists")


@pytest.mark.negative
def test_register_validation_messages(browserInstance):
    page = RegisterPage(browserInstance).navigate()
    page.fillForm("X", "bad", "short")
    page.submit()
    for msg in ("Full name is required", "A valid email is required", "at least 8 characters"):
        expect(page.error).to_contain_text(msg)


def test_guest_header_hides_member_links(browserInstance):
    browserInstance.goto("/")
    expect(browserInstance.get_by_role("link", name="Log in")).to_be_visible()
    expect(browserInstance.get_by_role("button", name="Log out")).to_be_hidden()
    expect(browserInstance.get_by_role("link", name="Orders", exact=True)).to_be_hidden()


def test_logout_clears_session(browserInstance, customer_credentials):
    shopPage = LoginPage(browserInstance).navigate().login(
        customer_credentials["userEmail"], customer_credentials["password"])
    shopPage.logout()
    expect(browserInstance).to_have_url(re.compile(r"/login$"))
    expect(browserInstance.get_by_role("link", name="Orders", exact=True)).to_be_hidden()


@pytest.mark.negative
@pytest.mark.parametrize("path", ["/cart", "/checkout", "/orders", "/admin"])
def test_protected_pages_redirect_to_login(browserInstance, path):
    browserInstance.goto(path)
    expect(browserInstance).to_have_url(re.compile(r"/login\?next="))


def test_login_redirects_back_to_requested_page(browserInstance, customer_credentials):
    browserInstance.goto("/orders")
    page = LoginPage(browserInstance)
    page._fill(customer_credentials["userEmail"], customer_credentials["password"])
    expect(browserInstance).to_have_url(re.compile(r"/orders$"))


def test_expired_token_forces_relogin(browserInstance, customer_credentials):
    LoginPage(browserInstance).navigate().login(
        customer_credentials["userEmail"], customer_credentials["password"])
    browserInstance.evaluate("localStorage.setItem('nxc_token', 'tampered')")
    browserInstance.goto("/orders")
    expect(browserInstance).to_have_url(re.compile(r"/login"))
    expect(browserInstance.get_by_role("alert")).to_contain_text("session has expired")


def test_admin_link_visible_only_for_admin(browserInstance, admin_credentials, customer_credentials):
    LoginPage(browserInstance).navigate().login(
        customer_credentials["userEmail"], customer_credentials["password"])
    expect(browserInstance.get_by_role("link", name="Admin")).to_be_hidden()
    browserInstance.get_by_role("button", name="Log out").click()
    LoginPage(browserInstance).navigate().login(admin_credentials["userEmail"], admin_credentials["password"])
    expect(browserInstance.get_by_role("link", name="Admin")).to_be_visible()
