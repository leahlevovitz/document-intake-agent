"""Skill: קבלה על תשלום שהתקבל."""
from __future__ import annotations

import re
from typing import Any

from ..models import DocType, Issue, Severity
from ..parsing import find_amount, find_business_id, find_field, is_valid_israeli_id, parse_amount, parse_date
from .base import Skill, clean
from .invoice import check_date

PAYMENT_METHODS = {
    "העברה בנקאית": "bank_transfer", "העברה": "bank_transfer", "bank transfer": "bank_transfer",
    "מזומן": "cash", "cash": "cash", "צ'ק": "check", "שיק": "check", "check": "check",
    "אשראי": "credit_card", "כרטיס אשראי": "credit_card", "credit": "credit_card", "ביט": "app", "bit": "app",
    "פייבוקס": "app",
}


class ReceiptSkill(Skill):
    doc_type = DocType.RECEIPT
    name = "extract-receipt"
    tool_name = "record_receipt"
    tool_description = "Record the fields of a receipt (קבלה) exactly as they appear in the document"
    system_prompt = (
        "You extract data from Israeli receipts (קבלה) for an accounting office. "
        "Copy values exactly as printed; leave missing values null. Amounts are numbers. Dates as YYYY-MM-DD. "
        "payment_method is one of: bank_transfer, cash, check, credit_card, app, other. "
        "reference_invoice is the invoice number this receipt pays, if mentioned."
    )
    required = ("receipt_number", "date", "amount")
    schema = {
        "type": "object",
        "properties": {
            "receipt_number": {"type": ["string", "null"]},
            "issuer_name": {"type": ["string", "null"]},
            "business_id": {"type": ["string", "null"]},
            "payer_name": {"type": ["string", "null"]},
            "date": {"type": ["string", "null"]},
            "amount": {"type": ["number", "null"]},
            "payment_method": {"type": ["string", "null"],
                               "enum": ["bank_transfer", "cash", "check", "credit_card", "app", "other", None]},
            "reference_invoice": {"type": ["string", "null"]},
        },
        "required": ["receipt_number", "date", "amount"],
    }

    def extract_by_rules(self, text: str) -> dict[str, Any]:
        num = re.search(r"(?:קבלה|receipt)\s*(?:מס'|מספר|no\.?|#)?\s*[:#]?\s*(\d{2,})", text, re.IGNORECASE)
        ref = re.search(r"(?:עבור\s*)?חשבונית(?:\s*מס)?\s*(?:מס'|מספר)?\s*[:#]?\s*(\d{2,})", text)
        return {
            "receipt_number": num.group(1) if num else None,
            "issuer_name": find_field(text, ["שם העסק", "מאת", "ספק", "From"]),
            "business_id": find_business_id(text),
            "payer_name": find_field(text, ["התקבל מאת", "התקבל מ", "שם המשלם", "Received from"]),
            "date": find_field(text, ["תאריך", "Date"]),
            "amount": find_amount(text, ["סכום", r'סה"כ', "Amount", "Total"]),
            "payment_method": find_field(text, ["אמצעי תשלום", "Payment method"]),
            "reference_invoice": ref.group(1) if ref else None,
        }

    def normalize(self, raw: dict[str, Any]) -> dict[str, Any]:
        bid = raw.get("business_id")
        return {
            "receipt_number": clean(str(raw["receipt_number"])) if raw.get("receipt_number") else None,
            "issuer_name": clean(raw.get("issuer_name")),
            "business_id": re.sub(r"\D", "", str(bid)) if bid else None,
            "payer_name": clean(raw.get("payer_name")),
            "date": parse_date(raw.get("date")),
            "amount": parse_amount(raw.get("amount")),
            "payment_method": _method(raw.get("payment_method")),
            "reference_invoice": clean(str(raw["reference_invoice"])) if raw.get("reference_invoice") else None,
        }

    def validate(self, d: dict[str, Any]) -> list[Issue]:
        issues: list[Issue] = []
        if d["amount"] is not None and d["amount"] <= 0:
            issues.append(Issue("non_positive_amount", f"סכום הקבלה לא חיובי: {d['amount']}"))
        if not d["payment_method"]:
            issues.append(Issue("missing_payment_method", "לא צוין אמצעי תשלום", Severity.WARNING))
        if d["business_id"] and not is_valid_israeli_id(d["business_id"]):
            issues.append(Issue("invalid_business_id", f"מספר עוסק לא תקין (ספרת ביקורת): {d['business_id']}"))
        issues += check_date(d["date"])
        return issues

    def duplicate_key(self, d: dict[str, Any]) -> tuple | None:
        if not d.get("receipt_number"):
            return None
        return ("receipt", d.get("business_id") or d.get("issuer_name"), d["receipt_number"])


def _method(value: str | None) -> str | None:
    if not value:
        return None
    v = str(value).strip().lower()
    if v in {"bank_transfer", "cash", "check", "credit_card", "app", "other"}:
        return v
    for key, code in PAYMENT_METHODS.items():
        if key in v:
            return code
    return "other"
