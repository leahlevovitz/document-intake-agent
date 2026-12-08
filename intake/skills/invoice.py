"""Skill: חשבונית / חשבונית מס."""
from __future__ import annotations

import os
import re
from datetime import date
from typing import Any

from ..models import DocType, Issue, Severity
from ..parsing import (find_amount, find_business_id, find_field, is_valid_israeli_id, parse_amount,
                       parse_date, to_date)
from .base import Skill, clean, table_rows

VAT_RATE = float(os.environ.get("INTAKE_VAT_RATE", "0.18"))  # שיעור המע"מ בישראל מ-2025
TOLERANCE = 1.0  # ש"ח: פער עיגול מקובל


class InvoiceSkill(Skill):
    doc_type = DocType.INVOICE
    name = "extract-invoice"
    tool_name = "record_invoice"
    tool_description = "Record the fields of an Israeli tax invoice exactly as they appear in the document"
    system_prompt = (
        "You extract data from Israeli invoices (חשבונית / חשבונית מס) for an accounting office. "
        "Copy values exactly as printed; never compute or guess a missing value - leave it null. "
        "Amounts are numbers without currency symbols or thousands separators. Dates as YYYY-MM-DD. "
        "vat_rate is a fraction (18% -> 0.18). business_id is the supplier's ח.פ / ע.מ, digits only."
    )
    required = ("invoice_number", "supplier_name", "date", "total")
    schema = {
        "type": "object",
        "properties": {
            "invoice_number": {"type": ["string", "null"]},
            "supplier_name": {"type": ["string", "null"]},
            "business_id": {"type": ["string", "null"]},
            "customer_name": {"type": ["string", "null"]},
            "date": {"type": ["string", "null"], "description": "YYYY-MM-DD"},
            "subtotal": {"type": ["number", "null"], "description": "before VAT"},
            "vat_rate": {"type": ["number", "null"]},
            "vat_amount": {"type": ["number", "null"]},
            "total": {"type": ["number", "null"], "description": "including VAT"},
            "line_items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "description": {"type": "string"},
                        "quantity": {"type": ["number", "null"]},
                        "unit_price": {"type": ["number", "null"]},
                        "total": {"type": ["number", "null"]},
                    },
                    "required": ["description"],
                },
            },
        },
        "required": ["invoice_number", "supplier_name", "date", "total"],
    }

    def extract_by_rules(self, text: str) -> dict[str, Any]:
        number = None
        m = re.search(r"(?:חשבונית(?:\s*מס)?(?:\s*קבלה)?|invoice)\s*(?:מס'|מספר|no\.?|#)?\s*[:#]?\s*(\d{2,})",
                      text, re.IGNORECASE)
        if m:
            number = m.group(1)
        vat_rate, vat_amount = find_vat(text)
        items = []
        for cols in table_rows(text, 4):
            qty, price, tot = (parse_amount(c) for c in cols[-3:])
            if tot is not None and qty is not None:
                items.append({"description": cols[0], "quantity": qty, "unit_price": price, "total": tot})
        return {
            "invoice_number": number,
            "supplier_name": find_field(text, ["ספק", "שם העסק", "מאת", "Supplier", "From"]),
            "business_id": find_business_id(text),
            "customer_name": find_field(text, ["לקוח", "לכבוד", "Customer", "Bill to"]),
            "date": find_field(text, ["תאריך", "Date"]),
            "subtotal": find_amount(text, [r'סכום לפני מע"מ', r'סה"כ לפני מע"מ', "Subtotal"]),
            "vat_rate": vat_rate,
            "vat_amount": vat_amount,
            "total": find_amount(text, [r'סה"כ לתשלום', r'סה"כ כולל מע"מ', r'סה"כ(?!\s*לפני)', r"Total(?!\s*before)"]),
            "line_items": items,
        }

    def normalize(self, raw: dict[str, Any]) -> dict[str, Any]:
        rate = raw.get("vat_rate")
        if rate is not None:
            rate = float(rate)
            rate = rate / 100 if rate > 1 else rate
        bid = raw.get("business_id")
        return {
            "invoice_number": clean(str(raw["invoice_number"])) if raw.get("invoice_number") else None,
            "supplier_name": clean(raw.get("supplier_name")),
            "business_id": re.sub(r"\D", "", str(bid)) if bid else None,
            "customer_name": clean(raw.get("customer_name")),
            "date": parse_date(raw.get("date")),
            "subtotal": parse_amount(raw.get("subtotal")),
            "vat_rate": rate,
            "vat_amount": parse_amount(raw.get("vat_amount")),
            "total": parse_amount(raw.get("total")),
            "line_items": [
                {"description": clean(i.get("description")), "quantity": parse_amount(i.get("quantity")),
                 "unit_price": parse_amount(i.get("unit_price")), "total": parse_amount(i.get("total"))}
                for i in (raw.get("line_items") or [])
            ],
        }

    def validate(self, d: dict[str, Any]) -> list[Issue]:
        issues: list[Issue] = []
        if not d["business_id"]:
            issues.append(Issue("missing_business_id", "לא נמצא ח.פ / ע.מ של הספק", Severity.WARNING))
        elif not is_valid_israeli_id(d["business_id"]):
            issues.append(Issue("invalid_business_id", f"מספר עוסק לא תקין (ספרת ביקורת): {d['business_id']}"))

        rate = d["vat_rate"] if d["vat_rate"] is not None else VAT_RATE
        if d["vat_rate"] is not None and abs(d["vat_rate"] - VAT_RATE) > 1e-6:
            issues.append(Issue("unusual_vat_rate", f"שיעור מע\"מ {d['vat_rate']:.0%} שונה מ-{VAT_RATE:.0%}",
                                Severity.WARNING))
        sub, vat, total = d["subtotal"], d["vat_amount"], d["total"]
        if sub is not None and vat is not None and abs(sub * rate - vat) > TOLERANCE:
            issues.append(Issue("vat_mismatch", f"מע\"מ {vat:,.2f} לא תואם {rate:.0%} מ-{sub:,.2f} "
                                                 f"(צפוי {sub * rate:,.2f})"))
        if sub is not None and vat is not None and total is not None and abs(sub + vat - total) > TOLERANCE:
            issues.append(Issue("total_mismatch", f"סכום לפני מע\"מ + מע\"מ = {sub + vat:,.2f}, אבל הסה\"כ הוא {total:,.2f}"))
        if sub is None and vat is None and total is not None:
            issues.append(Issue("no_vat_breakdown", "אין פירוט מע\"מ - ייתכן שזו חשבונית עסקה או קבלה", Severity.WARNING))
        if d["line_items"] and sub is not None:
            items_sum = sum(i["total"] or 0 for i in d["line_items"])
            if abs(items_sum - sub) > TOLERANCE:
                issues.append(Issue("items_mismatch", f"סכום השורות {items_sum:,.2f} שונה מהסכום לפני מע\"מ {sub:,.2f}",
                                    Severity.WARNING))
        issues += check_date(d["date"])
        return issues

    def duplicate_key(self, d: dict[str, Any]) -> tuple | None:
        if not d.get("invoice_number"):
            return None
        return ("invoice", d.get("business_id") or d.get("supplier_name"), d["invoice_number"])


_VAT_LINE = re.compile(r'^\s*(?:מע"מ|VAT)(?!\s*(?:לפני|כולל))(.*)$', re.MULTILINE | re.IGNORECASE)
_PERCENT = re.compile(r"(\d+(?:\.\d+)?)\s*%|%\s*(\d+(?:\.\d+)?)")


def find_vat(text: str) -> tuple[float | None, float | None]:
    """שורת המע"מ: מפריד בין האחוז לסכום, בלי תלות בסדר (ב-PDF עברי הסדר מתהפך לפעמים)."""
    m = _VAT_LINE.search(text)
    if not m:
        return None, None
    rest = m.group(1)
    rate = None
    pm = _PERCENT.search(rest)
    if pm:
        rate = float(pm.group(1) or pm.group(2)) / 100
        rest = rest[:pm.start()] + " " + rest[pm.end():]
    return rate, parse_amount(rest)


def check_date(iso: str | None) -> list[Issue]:
    dt = to_date(iso)
    if dt and dt > date.today():
        return [Issue("future_date", f"התאריך {iso} עתידי")]
    if dt and (date.today() - dt).days > 365 * 2:
        return [Issue("old_date", f"המסמך מלפני יותר משנתיים ({iso})", Severity.WARNING)]
    return []
