# NexaCart

E-commerce & order-management application (Flask + SQLite) with a Playwright/pytest regression framework
laid out like your original `PytestPython` project.

## Run the website
```bash
pip install -r requirements.txt            # app only (add -r requirements-test.txt to run the tests)
python -m app.app            # -> http://127.0.0.1:5000
```
Demo logins (`demo@nexacart.com`, `alex.morgan@nexacart.com`, and `admin@nexacart.com`) are seeded only in local development and test databases. Running `python -m app.app` enables local development mode; deployments must set `NEXACART_SECRET`.
Deploy (Render/Railway/Heroku style): `Procfile` is included (`gunicorn "app.app:create_app()"`). Set `NEXACART_SECRET`.

## Features
40 seeded products across six categories with search + category filter, product pages, stock levels, cart, checkout (coupon `SAVE10`, expired and minimum-spend coupon validation, free shipping over £50,
else £4.99), local/test-only simulated successful/failed/declined payments (no real payment integration), order history/details, customer cancel (restores stock), admin order-status workflow
(placed → processing → shipped → delivered / cancelled), token-based REST API under `/api`.

Existing SQLite databases are upgraded additively with `PRAGMA user_version`; missing catalog seed rows are inserted by SKU without deleting existing users, stock, carts, or orders. New passwords use Werkzeug's scrypt hashing, and legacy hashes are upgraded after a successful login. Passwords and hashes are excluded from test reports, including failure traces.

## Test framework (`tests/`)
| Your framework | NexaCart |
|---|---|
| `conftest.py` (`browserInstance`, `--browser_name`, `--url_name`) | same options; auto-starts the app when `--url_name` is empty; screenshot + trace on failure |
| `pageObjects/` (login, dashboard, orders...) | `login, register, shop, product, cart, checkout, ordersHistory, orderDetails, admin` |
| `utils/apiBaseFramework.py` | `utils/apiBase.py` (`createOrder`, `registerUser`, ...) |
| `data/credentials.json` | `data/credentials.json`, `data/testdata.json` |
| `features/*.feature` + pytest-bdd | `features/orderTransaction.feature`, `test_bdd_order.py` |
| `@pytest.mark.smoke`, network mocking tests | markers: smoke, regression, ui, api, e2e, integration, negative, network, bdd, security |

```bash
python run_tests.py smoke
python run_tests.py quicktests             # fast unit tests before pushing
python run_tests.py regression              # regression-marked tests
python run_tests.py api                     # API only
python run_tests.py ui                      # browser tests
python run_tests.py e2e
python run_tests.py all                     # every collected test
python run_tests.py regression --headed --browser_name firefox
python run_tests.py ui --browser_name webkit
python run_tests.py smoke --url_name https://your-host    # against a deployed site
```
The terminal shows a per-suite collection count. Reports: `reports/report.html` (built in), `reports/junit.xml`, failure screenshots/traces in `reports/`
(open a trace with `playwright show-trace reports/traces/<test>.zip`).
Tests are independent: each creates its own user via the API. Run serially (shared catalogue stock). GitHub Actions runs smoke on pull requests and daily at 08:00 UTC, regression every other day at 08:00 UTC, and the full suite every Tuesday and Friday at 08:00 UTC. API/UI suites (Chromium, Firefox, WebKit) also run on pull requests; Python dependencies are version-constrained.

Enable the repository's pre-push check once with `git config core.hooksPath .githooks`. After that, every `git push` runs `python3 run_tests.py quicktests` first and only pushes if the unit tests pass. Run that command directly to check changes without pushing.

## Deploy (Render, free tier)
1. Push this folder to a GitHub repo.
2. Render dashboard → New → Blueprint → pick the repo (`render.yaml` configures everything), or New → Web Service with
   build `pip install -r requirements.txt` and start `gunicorn "app.app:create_app()" --bind 0.0.0.0:$PORT`.
3. Set `NEXACART_SECRET` (the blueprint generates one). Test-reset routes are registered only by explicitly creating a test app and are disabled when `NEXACART_ENV=production`.
4. Check `https://<your-app>.onrender.com/api/health`, then run `python run_tests.py smoke --url_name https://<your-app>.onrender.com`.
Data is SQLite: on a free host the disk is ephemeral, so orders reset on redeploy. For persistence set `NEXACART_DB` to a path on
a mounted disk, or move to Postgres.

## Reports and the test-case sheet
| Output | What it is | How to open |
|---|---|---|
| `reports/report.html` | Built-in dashboard: totals, pass rate, by file / marker, slowest tests, filters, failure screenshots | double-click (always produced) |
| `tests/testcases/NexaCart_Test_Cases.xlsx` | 92 test cases + 25 scenarios; **Status / Last Run / Duration / Failure Reason are filled in automatically** after each run | Excel / Google Sheets |
| `reports/allure-results/` | Allure data (only when `allure-pytest` is installed) | `allure serve reports/allure-results` |
| `reports/junit.xml` | For CI tools | - |

Allure CLI: macOS `brew install allure`, Windows `scoop install allure`, or `npm install -g allure-commandline` (needs Java 8+).
Automated cases link to tests through the *Automation Script* column (`file::function`). Manual cases are updated by hand.
Use `--no-tc-update` to leave the workbook untouched, `--tc-sheet <path>` to write to another copy.
Regenerate the workbook from `tests/testcases/testcase_data.py` with `python tests/testcases/build_testcase_sheet.py --force` (this clears recorded results).
