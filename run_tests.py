#!/usr/bin/env python3
"""NexaCart test runner.

  python run_tests.py smoke          # critical-path checks
  python run_tests.py regression     # full regression suite (default)
  python run_tests.py quicktests     # fast unit tests, suitable before pushing
  python run_tests.py api | ui | e2e | network | negative | bdd
  python run_tests.py regression --headed --browser_name firefox
  python run_tests.py smoke --url_name https://your-nexacart-host     # test a deployed site
Extra arguments are passed straight to pytest. Reports land in ./reports/
"""
import importlib.util
import sys
from pathlib import Path

import pytest

SUITES = {"smoke", "regression", "api", "ui", "e2e", "integration",
          "negative", "network", "bdd", "security", "all", "quicktests"}

if __name__ == "__main__":
    args = sys.argv[1:]
    suite = args.pop(0) if args and args[0] in SUITES else "regression"
    Path("reports").mkdir(parents=True, exist_ok=True)
    cmd = ["tests", "--junitxml=reports/junit.xml"]
    if suite != "all":
        cmd += ["-m", "unit" if suite == "quicktests" else suite]
    if importlib.util.find_spec("pytest_html"):
        cmd += ["--html=reports/pytest_html_report.html", "--self-contained-html"]
    allure = importlib.util.find_spec("allure_commons") is not None
    if allure:
        cmd += ["--alluredir=reports/allure-results", "--clean-alluredir"]
    code = pytest.main(cmd + args)
    print("\nReports: reports/report.html, reports/junit.xml | tests/testcases/NexaCart_Test_Cases.xlsx")
    if allure:
        print("Allure:   allure serve reports/allure-results      (needs the Allure CLI, see README)")
    else:
        print("Allure:   pip install allure-pytest to also produce an Allure report")
    sys.exit(code)
