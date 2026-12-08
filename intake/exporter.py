"""ייצוא לאקסל: גיליון לכל סוג מסמך + גיליון "לבדיקה" + סיכום. מימין לשמאל, מוכן להנהלת חשבונות."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .models import DocType, Status

if TYPE_CHECKING:
    from .orchestrator import RunReport

HEADER_FILL = PatternFill("solid", fgColor="1D3557")
HEADER_FONT = Font(bold=True, color="FFFFFF")
STATUS_FILL = {Status.OK: "E5F4E4", Status.WARNING: "F9EEDA", Status.NEEDS_REVIEW: "FBEBEB"}
STATUS_HE = {Status.OK: "תקין", Status.WARNING: "אזהרה", Status.NEEDS_REVIEW: "לבדיקה"}
TYPE_HE = {DocType.INVOICE: "חשבונית", DocType.RECEIPT: "קבלה", DocType.BANK_STATEMENT: "דף חשבון",
           DocType.UNKNOWN: "לא מזוהה"}
METHOD_HE = {"bank_transfer": "העברה בנקאית", "cash": "מזומן", "check": "צ'ק", "credit_card": "כרטיס אשראי",
             "app": "אפליקציה", "other": "אחר"}
MONEY = '#,##0.00 "₪"'
THIN = Side(style="thin", color="C9D3DF")


def export_excel(report: "RunReport", path: Path) -> Path:
    wb = Workbook()
    _summary(wb.active, report)

    by_type = lambda t: [r for r in report.results if r.doc_type == t]  # noqa: E731

    _table(wb.create_sheet("חשבוניות"), [
        ("קובץ", None), ("סטטוס", None), ("מספר חשבונית", None), ("תאריך", "date"), ("ספק", None),
        ("ח.פ / ע.מ", None), ("לקוח", None), ("לפני מע\"מ", MONEY), ("מע\"מ", MONEY), ("סה\"כ", MONEY),
        ("שיטת חילוץ", None), ("הערות", None),
    ], [[r.file, r.status, d.get("invoice_number"), _d(d.get("date")), d.get("supplier_name"),
         d.get("business_id"), d.get("customer_name"), d.get("subtotal"), d.get("vat_amount"), d.get("total"),
         r.extraction_method, _notes(r)] for r in by_type(DocType.INVOICE) for d in [r.data]], status_col=2)

    _table(wb.create_sheet("קבלות"), [
        ("קובץ", None), ("סטטוס", None), ("מספר קבלה", None), ("תאריך", "date"), ("מנפיק", None),
        ("התקבל מ", None), ("סכום", MONEY), ("אמצעי תשלום", None), ("עבור חשבונית", None),
        ("שיטת חילוץ", None), ("הערות", None),
    ], [[r.file, r.status, d.get("receipt_number"), _d(d.get("date")), d.get("issuer_name"), d.get("payer_name"),
         d.get("amount"), METHOD_HE.get(d.get("payment_method"), d.get("payment_method")),
         d.get("reference_invoice"), r.extraction_method, _notes(r)]
        for r in by_type(DocType.RECEIPT) for d in [r.data]], status_col=2)

    _table(wb.create_sheet("תנועות בנק"), [
        ("קובץ", None), ("חשבון", None), ("תאריך", "date"), ("תיאור", None), ("זכות", MONEY), ("חובה", MONEY),
        ("יתרה", MONEY),
    ], [[r.file, r.data.get("account_number"), _d(t.get("date")), t.get("description"), t.get("credit"),
         t.get("debit"), t.get("balance")]
        for r in by_type(DocType.BANK_STATEMENT) for t in r.data.get("transactions", [])])

    review = [r for r in report.results if r.status != Status.OK]
    _table(wb.create_sheet("לבדיקה"), [
        ("קובץ", None), ("סוג", None), ("סטטוס", None), ("חומרה", None), ("קוד", None), ("מה לבדוק", None),
    ], [[r.file, TYPE_HE[r.doc_type], r.status, "שגיאה" if i.severity.value == "error" else "אזהרה", i.code,
         i.message] for r in review for i in r.issues], status_col=3)

    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


def _summary(ws, report: "RunReport") -> None:
    ws.title = "סיכום"
    ws.sheet_view.rightToLeft = True
    ws["A1"] = "סיכום קליטת מסמכים"
    ws["A1"].font = Font(bold=True, size=14, color="1D3557")
    rows = [
        ("זמן הרצה", datetime.fromisoformat(report.started_at).strftime("%d/%m/%Y %H:%M")),
        ("מנוע חילוץ", report.model),
        ("מסמכים שנקלטו", len(report.results)),
        ("תקינים", report.counts["ok"]),
        ("עם אזהרה", report.counts["warning"]),
        ("לבדיקה ידנית", report.counts["needs_review"]),
    ]
    for t in (DocType.INVOICE, DocType.RECEIPT, DocType.BANK_STATEMENT, DocType.UNKNOWN):
        rows.append((f"{TYPE_HE[t]} - מספר מסמכים", sum(1 for r in report.results if r.doc_type == t)))
    inv_total = sum(r.data.get("total") or 0 for r in report.results
                    if r.doc_type == DocType.INVOICE and r.status != Status.NEEDS_REVIEW)
    rec_total = sum(r.data.get("amount") or 0 for r in report.results
                    if r.doc_type == DocType.RECEIPT and r.status != Status.NEEDS_REVIEW)
    rows += [("סה\"כ חשבוניות תקינות", inv_total), ("סה\"כ קבלות תקינות", rec_total)]
    for i, (k, v) in enumerate(rows, start=3):
        ws.cell(i, 1, k).font = Font(bold=True)
        c = ws.cell(i, 2, v)
        if "סה\"כ" in k:
            c.number_format = MONEY
    ws.column_dimensions["A"].width = 28
    ws.column_dimensions["B"].width = 22


def _table(ws, columns: list[tuple[str, str | None]], rows: list[list[Any]], status_col: int | None = None):
    ws.sheet_view.rightToLeft = True
    for j, (title, _) in enumerate(columns, start=1):
        c = ws.cell(1, j, title)
        c.fill, c.font = HEADER_FILL, HEADER_FONT
        c.alignment = Alignment(horizontal="center", vertical="center")
    for i, row in enumerate(rows, start=2):
        status = row[status_col - 1] if status_col else None
        for j, value in enumerate(row, start=1):
            if isinstance(value, Status):
                value = STATUS_HE[value]
            c = ws.cell(i, j, value)
            c.border = Border(bottom=THIN)
            fmt = columns[j - 1][1]
            if fmt == "date":
                c.number_format = "dd/mm/yyyy"
            elif fmt:
                c.number_format = fmt
            if status is not None and j == status_col:
                c.fill = PatternFill("solid", fgColor=STATUS_FILL[status])
    for j, (title, _) in enumerate(columns, start=1):
        longest = max([len(str(title))] + [len(str(r[j - 1])) for r in rows if r[j - 1] is not None])
        ws.column_dimensions[get_column_letter(j)].width = min(max(longest + 3, 10), 60)
    ws.freeze_panes = "A2"
    if rows:
        ws.auto_filter.ref = f"A1:{get_column_letter(len(columns))}{len(rows) + 1}"


def _d(iso: str | None):
    if not iso:
        return None
    try:
        return datetime.strptime(iso, "%Y-%m-%d")
    except ValueError:
        return iso


def _notes(r) -> str:
    return "; ".join(i.message for i in r.issues)
