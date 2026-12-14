import json
from zipfile import ZipFile

import pytest

from utils.trace_redaction import REDACTED, sanitize_trace_archive

pytestmark = [pytest.mark.security, pytest.mark.regression]


def test_playwright_trace_redacts_password_actions_and_payloads(tmp_path):
    password = "trace-only-secret"
    trace = tmp_path / "trace.zip"
    records = [
        {"type": "before", "class": "Frame", "method": "fill",
         "params": {"selector": "input[type=password]", "value": password}},
        {"type": "log", "message": f'fill("{password}")'},
        {"type": "frame-snapshot", "snapshot": {
            "html": ["HTML", {}, ["INPUT", {
                "type": "password", "name": "password", "__playwright_value__": password,
            }]],
        }},
    ]
    with ZipFile(trace, "w") as archive:
        archive.writestr("trace.trace", "\n".join(json.dumps(row) for row in records))
        archive.writestr("resources/request.json", json.dumps({"password": password}))

    sanitize_trace_archive(trace)

    with ZipFile(trace) as archive:
        output = "".join(archive.read(name).decode() for name in archive.namelist())
    assert password not in output
    assert output.count(REDACTED) >= 4
