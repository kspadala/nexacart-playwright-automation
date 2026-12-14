"""Write pytest results back into the NexaCart test-case workbook (Pass / Fail / Skipped).

Matching: every row's 'Automation Script' cell holds one or more  file::function  targets
(wildcards allowed). Parametrised ids like  test_x[param]  are folded into  test_x.
"""
import os
import re
from datetime import datetime
from fnmatch import fnmatch

from openpyxl import load_workbook

HEADER_ROW = 1


def _key(nodeid):
    path, _, rest = nodeid.partition("::")
    func = rest.split("::")[-1].split("[")[0]
    return f"{os.path.basename(path)}::{func}"


def _short_error(text):
    lines = [l[1:].strip() for l in text.splitlines() if l.startswith("E ")]
    return " | ".join(lines[:3])[:400] if lines else text.strip().splitlines()[-1][:400] if text.strip() else ""


def update_workbook(results, sheet_path, meta):
    """results: [{'name': nodeid, 'outcome': passed|failed|skipped, 'duration': s, 'error': str}]
    meta: {'url','browser','command','duration'}.  Returns (message, path_written)."""
    wb = load_workbook(sheet_path)
    ws = wb["Test Cases"]
    cols = {str(c.value).strip(): c.column for c in ws[HEADER_ROW] if c.value}
    need = ["TC ID", "Automation Script", "Status", "Last Run", "Duration (s)", "Failure Reason"]
    missing = [n for n in need if n not in cols]
    if missing:
        raise ValueError(f"Test Cases sheet is missing column(s): {', '.join(missing)}")

    keyed = [(_key(r["name"]), r) for r in results]
    now = datetime.now().replace(microsecond=0)
    counts = {"Pass": 0, "Fail": 0, "Skipped": 0}
    for row in range(HEADER_ROW + 1, ws.max_row + 1):
        patterns = [p.strip() for p in re.split(r"[\n;,]+", str(ws.cell(row, cols["Automation Script"]).value or "")) if p.strip()]
        if not patterns:
            continue
        hits = [r for k, r in keyed if any(fnmatch(k, p) for p in patterns)]
        if not hits:
            continue
        failed = [r for r in hits if r["outcome"] == "failed"]
        if failed:
            status = "Fail"
        elif all(r["outcome"] == "skipped" for r in hits):
            status = "Skipped"
        else:
            status = "Pass"
        counts[status] += 1
        ws.cell(row, cols["Status"], status)
        ws.cell(row, cols["Last Run"], now)
        ws.cell(row, cols["Duration (s)"], round(sum(r["duration"] for r in hits), 2))
        ws.cell(row, cols["Failure Reason"],
                f"{failed[0]['name'].split('::')[-1]}: {_short_error(failed[0]['error'])}" if failed else None)

    updated = sum(counts.values())
    if "Run History" in wb.sheetnames and updated:
        rh = wb["Run History"]
        run_no = max(rh.max_row, 1)
        executed = counts["Pass"] + counts["Fail"]
        rh.append([run_no, now, meta.get("url", ""), meta.get("browser", ""), meta.get("command", ""), updated,
                   counts["Pass"], counts["Fail"], counts["Skipped"],
                   (counts["Pass"] / executed) if executed else None, round(meta.get("duration", 0), 1),
                   len(results), sum(r["outcome"] == "failed" for r in results)])
        last = rh.max_row
        rh.cell(last, 2).number_format = "yyyy-mm-dd hh:mm"
        rh.cell(last, 10).number_format = "0.0%"
    wb.calculation.fullCalcOnLoad = True

    target = str(sheet_path)
    try:
        wb.save(target)
    except PermissionError:   # workbook open in Excel
        target = re.sub(r"\.xlsx$", f"_{now:%Y%m%d_%H%M%S}.xlsx", target)
        wb.save(target)
    msg = (f"Test case sheet updated: {counts['Pass']} Pass, {counts['Fail']} Fail, {counts['Skipped']} Skipped "
           f"({updated} cases) -> {target}")
    if target != str(sheet_path):
        msg += "  (original is open/locked, results saved to a copy)"
    return msg, target
