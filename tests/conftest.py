import json
import warnings
import sqlite3
import sys
import threading
import time
import uuid
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from utils.trace_redaction import sanitize_trace_archive  # noqa: E402

REPORT_DIR = ROOT / "reports"
DATA_DIR = Path(__file__).resolve().parent / "data"


# --------------------------------------------------------------------------- #
# Command line options
# --------------------------------------------------------------------------- #
def pytest_addoption(parser):
    parser.addoption("--browser_name", action="store", default="chrome", help="chrome | firefox | webkit")
    parser.addoption("--url_name", action="store", default="",
                     help="Base URL of a running NexaCart. Empty = start a local instance automatically")
    parser.addoption("--tc-sheet", action="store", default=str(Path(__file__).resolve().parent / "testcases" / "NexaCart_Test_Cases.xlsx"),
                     help="Excel test-case workbook that receives Pass/Fail results after each run")
    parser.addoption("--no-tc-update", action="store_true", default=False, help="Do not write results into the test-case workbook")
    try:  # pytest-playwright already provides --headed; only add it when missing
        parser.addoption("--headed", action="store_true", default=False, help="Run the browser headed")
    except ValueError:
        pass


def pytest_configure(config):
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    (REPORT_DIR / "screenshots").mkdir(parents=True, exist_ok=True)
    (REPORT_DIR / "traces").mkdir(parents=True, exist_ok=True)
    config._nx_results = []
    config._nx_deselected_items = []
    config._nx_started = time.time()
    config._nx_base_url = ""
    config._nx_tc_message = ""


# --------------------------------------------------------------------------- #
# Environment: base URL (auto-starts the app unless --url_name is given)
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="session")
def base_url(request, tmp_path_factory):
    url = request.config.getoption("--url_name")
    if url:
        request.config._nx_base_url = url.rstrip("/")
        request.config._nx_db_path = None
        yield url.rstrip("/")
        return
    from werkzeug.serving import make_server
    from app.app import create_app

    db_file = tmp_path_factory.mktemp("nexacart_db") / "test.db"
    request.config._nx_db_path = str(db_file)
    server = make_server("127.0.0.1", 0, create_app(db_path=str(db_file), testing=True), threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    request.config._nx_base_url = f"http://127.0.0.1:{server.server_port} (local, auto-started)"
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


# --------------------------------------------------------------------------- #
# Browser fixtures
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="session")
def playwright():
    with sync_playwright() as p:
        yield p


@pytest.fixture(scope="session")
def browser(playwright, request):
    name = request.config.getoption("--browser_name").lower()
    headed = request.config.getoption("--headed", default=False)
    launcher = {"chrome": playwright.chromium, "chromium": playwright.chromium,
                "firefox": playwright.firefox, "webkit": playwright.webkit}[name]
    b = launcher.launch(headless=not headed)
    yield b
    b.close()


@pytest.fixture(scope="function")
def browserInstance(browser, base_url, request):
    """Fresh, isolated browser context + page per test (screenshot & trace kept on failure)."""
    context = browser.new_context(base_url=base_url, viewport={"width": 1280, "height": 800})
    context.tracing.start(screenshots=True, snapshots=True)
    page = context.new_page()
    page.set_default_timeout(8000)
    try:
        yield page
    finally:
        report = getattr(request.node, "rep_call", None)
        if report is None or not report.failed:
            setup_report = getattr(request.node, "rep_setup", None)
            if setup_report is not None and setup_report.failed:
                report = setup_report
        failed = report is not None and report.failed
        safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in request.node.name)[:90]
        artifacts = []
        if failed:
            screenshot = REPORT_DIR / "screenshots" / f"{safe}.png"
            try:
                page.screenshot(path=str(screenshot))
                artifacts.append(("screenshot", screenshot))
            except Exception:
                pass
            trace = REPORT_DIR / "traces" / f"{safe}.zip"
            try:
                context.tracing.stop(path=str(trace))
                if trace.is_file():
                    sanitize_trace_archive(trace)
                    artifacts.append(("trace", trace))
            except Exception:
                trace.unlink(missing_ok=True)
                warnings.warn("Playwright trace was discarded because it could not be sanitized", RuntimeWarning)
        else:
            try:
                context.tracing.stop()
            except Exception:
                pass
        try:
            context.close()
        except Exception:
            pass

        if report is not None and failed and artifacts:
            try:
                import pytest_html
                extras = list(getattr(report, "extras", []))
                for kind, path in artifacts:
                    if kind == "screenshot":
                        extras.append(pytest_html.extras.image(str(path)))
                    else:
                        extras.append(pytest_html.extras.url(f"traces/{path.name}", name="Playwright trace"))
                report.extras = extras
            except Exception:
                pass
            try:
                import allure
                for kind, path in artifacts:
                    attachment_type = (allure.attachment_type.PNG if kind == "screenshot"
                                       else allure.attachment_type.ZIP)
                    allure.attach.file(str(path), name=f"Failure {kind}", attachment_type=attachment_type)
            except Exception:
                pass


# --------------------------------------------------------------------------- #
# API / data fixtures
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="session")
def api_utils(playwright, base_url):
    from utils.apiBase import APIUtils
    utils = APIUtils(playwright, base_url)
    yield utils
    utils.dispose()


@pytest.fixture(scope="session")
def test_data():
    with open(DATA_DIR / "testdata.json") as f:
        return json.load(f)


@pytest.fixture(scope="function")
def new_user(api_utils):
    """A brand-new customer (no cart, no orders) created through the API."""
    return api_utils.registerUser(f"qa.{uuid.uuid4().hex[:10]}@nexacart.test")


@pytest.fixture(scope="session")
def admin_credentials():
    with open(DATA_DIR / "credentials.json") as f:
        return json.load(f)["admin_credentials"]


@pytest.fixture(scope="session")
def customer_credentials():
    with open(DATA_DIR / "credentials.json") as f:
        return json.load(f)["user_credentials"][0]


@pytest.fixture(scope="session")
def bdd_credentials():
    with open(DATA_DIR / "credentials.json") as f:
        users = json.load(f)["user_credentials"]
    return {"demo_customer": users[0], "alex_customer": users[1]}


@pytest.fixture(scope="function")
def shipping(test_data):
    return dict(test_data["shipping_address"])


@pytest.fixture
def product_price_override(base_url, request):
    db_path = request.config._nx_db_path
    if not db_path:
        pytest.skip("Product price overrides require the isolated local test database")
    conn = sqlite3.connect(db_path)
    original_prices = {}

    def set_price(product_id, price_cents):
        row = conn.execute("SELECT price_cents FROM products WHERE id=?", (product_id,)).fetchone()
        if not row:
            raise AssertionError(f"Product {product_id} is missing from the test database")
        original_prices.setdefault(product_id, row[0])
        conn.execute("UPDATE products SET price_cents=? WHERE id=?", (price_cents, product_id))
        conn.commit()

    try:
        yield set_price
    finally:
        for product_id, price_cents in original_prices.items():
            conn.execute("UPDATE products SET price_cents=? WHERE id=?", (price_cents, product_id))
        conn.commit()
        conn.close()


# --------------------------------------------------------------------------- #
# Reporting: store per-phase result on the item + build a self-contained HTML report
# --------------------------------------------------------------------------- #
@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    setattr(item, "rep_" + rep.when, rep)
    if rep.when == "call" or (rep.when == "setup" and rep.outcome != "passed"):
        item.config._nx_results.append({
            "name": item.nodeid, "item_name": item.name, "outcome": "skipped" if rep.skipped else rep.outcome,
            "duration": rep.duration, "markers": sorted({m.name for m in item.iter_markers()
                                                         if m.name not in ("parametrize", "usefixtures")}),
            "error": rep.longreprtext[:8000] if rep.failed else "",
        })


# --------------------------------------------------------------------------- #
# Push results into the Excel test-case workbook (Pass / Fail / Skipped)
# --------------------------------------------------------------------------- #
def pytest_sessionfinish(session, exitstatus):
    cfg = session.config
    results = getattr(cfg, "_nx_results", [])
    if not results:
        return
    from html_report import write_report
    write_report(results, REPORT_DIR / "report.html",
                 {"started": cfg._nx_started, "duration": time.time() - cfg._nx_started,
                  "url": cfg._nx_base_url, "browser": cfg.getoption("--browser_name")}, REPORT_DIR)
    if cfg.getoption("--no-tc-update", default=False):
        return
    sheet = Path(cfg.getoption("--tc-sheet"))
    if not sheet.exists():
        cfg._nx_tc_message = f"Test case sheet not found ({sheet}); run tests/testcases/build_testcase_sheet.py to create it"
        return
    try:
        from tc_reporter import update_workbook
        meta = {"url": cfg._nx_base_url, "browser": cfg.getoption("--browser_name"),
                "command": " ".join(cfg.invocation_params.args), "duration": time.time() - cfg._nx_started}
        cfg._nx_tc_message, _ = update_workbook(results, sheet, meta)
    except Exception as exc:  # never fail the test run because of reporting
        cfg._nx_tc_message = f"Could not update the test case sheet: {exc}"


def pytest_collection_finish(session):
    suites = ("unit", "smoke", "regression", "api", "ui", "e2e", "integration",
              "negative", "network", "bdd", "security")
    collected = [*session.config._nx_deselected_items, *session.items]
    session.config._nx_suite_counts = {
        suite: sum(any(marker.name == suite for marker in item.iter_markers()) for item in collected)
        for suite in suites
    }
    session.config._nx_all_count = len(collected)


def pytest_deselected(items):
    if items:
        items[0].config._nx_deselected_items.extend(items)


def pytest_terminal_summary(terminalreporter, exitstatus, config):
    counts = getattr(config, "_nx_suite_counts", None)
    if counts is not None:
        terminalreporter.write_sep("-", "NexaCart collection summary")
        for suite, count in counts.items():
            terminalreporter.write_line(f"{suite:12} {count}")
        terminalreporter.write_line(f"{'all':12} {config._nx_all_count}")
    if getattr(config, "_nx_tc_message", ""):
        terminalreporter.write_sep("-", "NexaCart test case sheet")
        terminalreporter.write_line(config._nx_tc_message)
