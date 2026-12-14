#!/usr/bin/env python3
"""Generate NexaCart_Test_Cases.xlsx from testcase_data.py.

    python tests/testcases/build_testcase_sheet.py            # create (refuses to overwrite results)
    python tests/testcases/build_testcase_sheet.py --force    # regenerate from scratch (clears recorded results)

After this, every pytest run updates the Status / Last Run / Duration / Failure Reason columns automatically.
"""
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

sys.path.insert(0, str(Path(__file__).parent))
from testcase_data import CASES, SCENARIOS  # noqa: E402

OUT = Path(__file__).parent / "NexaCart_Test_Cases.xlsx"
NAVY, BLUE, LIGHT = "1F2A44", "1F5EFF", "EEF2FB"
thin = Side(style="thin", color="C9D1E3")
BORDER = Border(left=thin, right=thin, top=thin, bottom=thin)
HEAD_FONT, HEAD_FILL = Font(bold=True, color="FFFFFF", name="Calibri", size=11), PatternFill("solid", fgColor=NAVY)
WRAP_TOP = Alignment(wrap_text=True, vertical="top")
CENTER_TOP = Alignment(horizontal="center", vertical="top", wrap_text=True)
GREEN, RED, AMBER, GREY = "C6EFCE", "FFC7CE", "FFE699", "E7E6E6"

CASE_COLS = [  # header, width, centered
    ("TC ID", 13, True), ("Module", 15, False), ("Scenario ID", 12, True), ("Test Case Title", 38, False),
    ("Type", 12, True), ("Priority", 9, True), ("Suite", 11, True), ("Preconditions", 30, False),
    ("Test Steps", 48, False), ("Test Data", 28, False), ("Expected Result", 44, False),
    ("Automation", 12, True), ("Automation Script", 40, False),
    ("Status", 11, True), ("Last Run", 17, True), ("Duration (s)", 11, True), ("Failure Reason", 40, False), ("Tester Comments", 28, False)]
COL = {h: get_column_letter(i + 1) for i, (h, _, _) in enumerate(CASE_COLS)}


def style_header(ws, row=1, height=32):
    for cell in ws[row]:
        cell.font, cell.fill, cell.border = HEAD_FONT, HEAD_FILL, BORDER
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[row].height = height


def status_formatting(ws, rng):
    for text, color in (("Pass", GREEN), ("Fail", RED), ("Blocked", AMBER), ("Skipped", GREY), ("In Progress", AMBER)):
        ws.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=[f'"{text}"'], fill=PatternFill("solid", bgColor=color, fgColor=color)))


def build():
    wb = Workbook()
    n_cases = len(CASES) + 1
    tcs = "'Test Cases'!"

    def rng(col):
        return f"{tcs}${COL[col]}$2:${COL[col]}${n_cases}"

    # ---------------------------------------------------------------- Summary
    ws = wb.active
    ws.title = "Summary"
    ws.sheet_view.showGridLines = False
    ws["A1"], ws["A1"].font = "NexaCart - Test Execution Summary", Font(bold=True, size=18, color=NAVY)
    ws["A2"] = "Last automated run:"
    ws["B2"] = '=IFERROR(LOOKUP(2,1/(\'Run History\'!B2:B2000<>""),\'Run History\'!B2:B2000),"No automated run yet")'
    ws["B2"].number_format, ws["B2"].alignment = "yyyy-mm-dd hh:mm", Alignment(horizontal="left")
    ws["A2"].font = Font(bold=True, color="5A6783")

    ws["A4"] = "Overall"
    ws["A4"].font = Font(bold=True, size=13, color=BLUE)
    rows = [("Total test cases", f"=COUNTA({rng('TC ID')})"),
            ("Automated", f'=COUNTIF({rng("Automation")},"Automated")'),
            ("Manual", f'=COUNTIF({rng("Automation")},"Manual")'),
            ("Pass", f'=COUNTIF({rng("Status")},"Pass")'), ("Fail", f'=COUNTIF({rng("Status")},"Fail")'),
            ("Blocked", f'=COUNTIF({rng("Status")},"Blocked")'), ("Skipped", f'=COUNTIF({rng("Status")},"Skipped")'),
            ("Not Run", f'=COUNTIF({rng("Status")},"Not Run")'),
            ("Executed %", "=IFERROR((B8+B9+B10+B11)/B5,0)"), ("Pass rate (of executed)", "=IFERROR(B8/(B8+B9+B10+B11),0)")]
    for i, (label, formula) in enumerate(rows):
        r = 5 + i
        ws.cell(r, 1, label).border = BORDER
        c = ws.cell(r, 2, formula)
        c.border, c.alignment = BORDER, Alignment(horizontal="center")
        if "%" in label or "rate" in label:
            c.number_format = "0.0%"
    for label, color in (("Pass", GREEN), ("Fail", RED), ("Blocked", AMBER), ("Skipped", GREY)):
        r = 5 + [x[0] for x in rows].index(label)
        ws.cell(r, 1).fill = ws.cell(r, 2).fill = PatternFill("solid", fgColor=color)

    def breakdown(start, title, key_col, keys):
        ws.cell(start, 1, title).font = Font(bold=True, size=13, color=BLUE)
        heads = [title.split(" by ")[-1].title(), "Total", "Pass", "Fail", "Blocked / Skipped", "Not Run", "Pass %"]
        for j, h in enumerate(heads):
            ws.cell(start + 1, 1 + j, h)
        style_header(ws, start + 1, 22)
        for i, key in enumerate(keys):
            r = start + 2 + i
            ws.cell(r, 1, key)
            ws.cell(r, 2, f'=COUNTIF({rng(key_col)},A{r})')
            ws.cell(r, 3, f'=COUNTIFS({rng(key_col)},A{r},{rng("Status")},"Pass")')
            ws.cell(r, 4, f'=COUNTIFS({rng(key_col)},A{r},{rng("Status")},"Fail")')
            ws.cell(r, 5, f'=COUNTIFS({rng(key_col)},A{r},{rng("Status")},"Blocked")+COUNTIFS({rng(key_col)},A{r},{rng("Status")},"Skipped")')
            ws.cell(r, 6, f'=COUNTIFS({rng(key_col)},A{r},{rng("Status")},"Not Run")')
            ws.cell(r, 7, f"=IFERROR(C{r}/B{r},0)").number_format = "0%"
            for j in range(1, 8):
                ws.cell(r, j).border = BORDER
                ws.cell(r, j).alignment = Alignment(horizontal="left" if j == 1 else "center")
        end = start + 1 + len(keys)
        ws.conditional_formatting.add(f"D{start+2}:D{end}", CellIsRule(operator="greaterThan", formula=["0"], fill=PatternFill("solid", bgColor=RED, fgColor=RED)))
        return end + 2

    modules = list(dict.fromkeys(c["module"] for c in CASES))
    nxt = breakdown(17, "Results by module", "Module", modules)
    nxt = breakdown(nxt, "Results by priority", "Priority", ["P1", "P2", "P3"])
    nxt = breakdown(nxt, "Results by suite", "Suite", ["Smoke", "Regression"])
    ws.column_dimensions["A"].width = 30
    for col in "BCDEFG":
        ws.column_dimensions[col].width = 18

    # ---------------------------------------------------------------- Test Scenarios
    sc = wb.create_sheet("Test Scenarios")
    heads = ["Scenario ID", "Module", "Test Scenario", "Requirement", "Priority", "Test Cases", "Passed", "Failed", "Scenario Status"]
    sc.append(heads)
    style_header(sc)
    for i, (sid, mod, name, req, pri) in enumerate(SCENARIOS, start=2):
        sc.append([sid, mod, name, req, pri,
                   f'=COUNTIF({rng("Scenario ID")},A{i})',
                   f'=COUNTIFS({rng("Scenario ID")},A{i},{rng("Status")},"Pass")',
                   f'=COUNTIFS({rng("Scenario ID")},A{i},{rng("Status")},"Fail")',
                   f'=IF(F{i}=0,"No cases",IF(H{i}>0,"Fail",IF(G{i}=F{i},"Pass",IF(G{i}=0,"Not Run","In Progress"))))'])
        for cell in sc[i]:
            cell.border, cell.alignment = BORDER, WRAP_TOP
        for col in "ADEFGHI":
            sc[f"{col}{i}"].alignment = CENTER_TOP
    for col, w in zip("ABCDEFGHI", (13, 16, 56, 14, 9, 11, 9, 9, 15)):
        sc.column_dimensions[col].width = w
    sc.freeze_panes, sc.auto_filter.ref = "A2", f"A1:I{len(SCENARIOS)+1}"
    status_formatting(sc, f"I2:I{len(SCENARIOS)+1}")
    sc.conditional_formatting.add(f"I2:I{len(SCENARIOS)+1}", CellIsRule(operator="equal", formula=['"Not Run"'], fill=PatternFill("solid", bgColor="F2F2F2", fgColor="F2F2F2")))

    # ---------------------------------------------------------------- Test Cases
    tw = wb.create_sheet("Test Cases")
    tw.append([h for h, _, _ in CASE_COLS])
    style_header(tw)
    for c in CASES:
        steps = "\n".join(f"{i}. {s}" for i, s in enumerate(c["steps"], 1))
        tw.append([c["id"], c["module"], c["scenario"], c["title"], c["type"], c["priority"], c["suite"], c["pre"], steps, c["data"],
                   c["expected"], c["automation"], c["auto"], "Not Run", None, None, None, None])
    for r in range(2, len(CASES) + 2):
        for j, (h, _, centered) in enumerate(CASE_COLS, start=1):
            cell = tw.cell(r, j)
            cell.border, cell.alignment = BORDER, CENTER_TOP if centered else WRAP_TOP
        tw[f"{COL['Last Run']}{r}"].number_format = "yyyy-mm-dd hh:mm:ss"
        tw[f"{COL['Duration (s)']}{r}"].number_format = "0.00"
        tw[f"{COL['Automation Script']}{r}"].font = Font(name="Consolas", size=9)
    for i, (_, w, _) in enumerate(CASE_COLS, start=1):
        tw.column_dimensions[get_column_letter(i)].width = w
    last = len(CASES) + 1
    tw.freeze_panes, tw.auto_filter.ref = "E2", f"A1:{get_column_letter(len(CASE_COLS))}{last}"
    for col, items in (("Status", "Pass,Fail,Blocked,Skipped,Not Run"), ("Priority", "P1,P2,P3"), ("Suite", "Smoke,Regression"), ("Automation", "Automated,Manual")):
        dv = DataValidation(type="list", formula1=f'"{items}"', allow_blank=False)
        tw.add_data_validation(dv)
        dv.add(f"{COL[col]}2:{COL[col]}{last}")
    status_formatting(tw, f"{COL['Status']}2:{COL['Status']}{last}")
    tw.conditional_formatting.add(f"{COL['Priority']}2:{COL['Priority']}{last}", CellIsRule(operator="equal", formula=['"P1"'], font=Font(bold=True, color="C00000")))
    tw.conditional_formatting.add(f"{COL['Automation']}2:{COL['Automation']}{last}", CellIsRule(operator="equal", formula=['"Manual"'], fill=PatternFill("solid", bgColor="DDEBF7", fgColor="DDEBF7")))
    tw.sheet_properties.pageSetUpPr.fitToPage = True
    tw.page_setup.orientation, tw.page_setup.fitToHeight = "landscape", 0

    # ---------------------------------------------------------------- Run History
    rh = wb.create_sheet("Run History")
    rh.append(["Run", "Date & Time", "Environment (URL)", "Browser", "Command / Filter", "Test Cases Updated", "Pass", "Fail", "Skipped",
               "Pass %", "Duration (s)", "pytest Tests Run", "pytest Tests Failed"])
    style_header(rh)
    for col, w in zip("ABCDEFGHIJKLM", (7, 19, 38, 10, 38, 13, 8, 8, 9, 9, 12, 13, 13)):
        rh.column_dimensions[col].width = w
    rh.freeze_panes = "A2"

    # ---------------------------------------------------------------- How to use
    rd = wb.create_sheet("How To Use")
    rd.sheet_view.showGridLines = False
    lines = [
        ("How this workbook works", True),
        ("Sheets", True),
        ("Summary: live totals by status, module, priority and suite (formulas, nothing to type).", False),
        ("Test Scenarios: what is being tested, traced to a requirement. Status is calculated from its test cases.", False),
        ("Test Cases: the detailed cases (steps, data, expected result) plus execution results.", False),
        ("Run History: one row appended after every automated run.", False),
        ("", False),
        ("Automatic Pass / Fail", True),
        ("Each automated case lists its pytest target(s) in 'Automation Script' as  file::function  (one per line, * wildcards allowed).", False),
        ("After every pytest run the framework matches executed tests to those targets and writes Status, Last Run, Duration and Failure Reason.", False),
        ("A case is Pass when all its tests passed, Fail when any failed, Skipped when all were skipped. Cases that did not run keep their old status.", False),
        ("Run:  python run_tests.py regression      (add --no-tc-update to leave this file untouched, --tc-sheet <path> to use another copy)", False),
        ("Close the workbook in Excel before running; if it is locked the results are saved to a timestamped copy instead.", False),
        ("", False),
        ("Manual cases", True),
        ("Cases with Automation = Manual are executed by hand: set Status (Pass / Fail / Blocked), fill in Last Run and Tester Comments. The automatic update never touches them.", False),
        ("", False),
        ("Adding a case", True),
        ("Add a row in 'Test Cases' (or in testcase_data.py and rebuild). To automate it, write the pytest test and put  file::function  in 'Automation Script'.", False),
        ("Status legend:  Pass (green)  Fail (red)  Blocked (amber)  Skipped (grey)  Not Run (blank).   Priority: P1 critical, P2 important, P3 nice to have.", False),
    ]
    for i, (text, bold) in enumerate(lines, start=1):
        c = rd.cell(i, 1, text)
        c.font = Font(bold=bold, size=16 if i == 1 else 12 if bold else 11, color=NAVY if bold else "000000")
        c.alignment = Alignment(wrap_text=True, vertical="top")
    rd.column_dimensions["A"].width = 130

    for sheet in wb.worksheets:
        sheet.sheet_properties.pageSetUpPr.fitToPage = True
        sheet.page_setup.orientation, sheet.page_setup.fitToWidth, sheet.page_setup.fitToHeight = "landscape", 1, 0
    wb.move_sheet("How To Use", offset=-3)
    wb.calculation.fullCalcOnLoad = True
    return wb


if __name__ == "__main__":
    if OUT.exists() and "--force" not in sys.argv:
        sys.exit(f"{OUT.name} already exists (it may hold recorded results). Use --force to regenerate it.")
    build().save(OUT)
    print(f"Created {OUT} with {len(CASES)} test cases and {len(SCENARIOS)} scenarios")
