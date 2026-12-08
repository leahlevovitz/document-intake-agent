"""Skill: דף חשבון בנק."""
from __future__ import annotations

import re
from typing import Any

from ..models import DocType, Issue, Severity
from ..parsing import find_amount, find_field, parse_amount, parse_date
from .base import Skill, clean, table_rows

TOLERANCE = 0.01


class BankStatementSkill(Skill):
    doc_type = DocType.BANK_STATEMENT
    name = "extract-bank-statement"
    tool_name = "record_bank_statement"
    tool_description = "Record the header and every transaction row of a bank statement"
    system_prompt = (
        "You extract data from Israeli bank statements (דף חשבון) for an accounting office. "
        "List EVERY transaction row in order. credit = money in (זכות), debit = money out (חובה); "
        "use positive numbers and null for the empty side. balance is the running balance printed on the row. "
        "Dates as YYYY-MM-DD. Copy values exactly; never invent rows."
    )
    required = ("account_number", "opening_balance", "closing_balance")
    schema = {
        "type": "object",
        "properties": {
            "bank_name": {"type": ["string", "null"]},
            "account_number": {"type": ["string", "null"]},
            "period": {"type": ["string", "null"]},
            "opening_balance": {"type": ["number", "null"]},
            "closing_balance": {"type": ["number", "null"]},
            "transactions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "date": {"type": ["string", "null"]},
                        "description": {"type": "string"},
                        "credit": {"type": ["number", "null"]},
                        "debit": {"type": ["number", "null"]},
                        "balance": {"type": ["number", "null"]},
                    },
                    "required": ["description"],
                },
            },
        },
        "required": ["account_number", "opening_balance", "closing_balance", "transactions"],
    }

    def extract_by_rules(self, text: str) -> dict[str, Any]:
        tx = []
        for cols in table_rows(text, 5):
            if not parse_date(cols[0]):
                continue
            tx.append({"date": cols[0], "description": cols[1], "credit": cols[2] or None,
                       "debit": cols[3] or None, "balance": cols[4] or None})
        return {
            "bank_name": find_field(text, ["בנק", "שם הבנק", "Bank"]),
            "account_number": find_field(text, ["מספר חשבון", "חשבון", "Account"]),
            "period": find_field(text, ["תקופה", "Period"]),
            "opening_balance": find_amount(text, ["יתרת פתיחה", "Opening balance"]),
            "closing_balance": find_amount(text, ["יתרת סגירה", "Closing balance"]),
            "transactions": tx,
        }

    def normalize(self, raw: dict[str, Any]) -> dict[str, Any]:
        acc = raw.get("account_number")
        return {
            "bank_name": clean(raw.get("bank_name")),
            "account_number": re.sub(r"[^\d\-]", "", str(acc)) or None if acc else None,
            "period": clean(raw.get("period")),
            "opening_balance": parse_amount(raw.get("opening_balance")),
            "closing_balance": parse_amount(raw.get("closing_balance")),
            "transactions": [
                {"date": parse_date(t.get("date")), "description": clean(t.get("description")),
                 "credit": parse_amount(t.get("credit")), "debit": parse_amount(t.get("debit")),
                 "balance": parse_amount(t.get("balance"))}
                for t in (raw.get("transactions") or [])
            ],
        }

    def validate(self, d: dict[str, Any]) -> list[Issue]:
        issues: list[Issue] = []
        txs = d["transactions"]
        if not txs:
            issues.append(Issue("no_transactions", "לא נמצאו תנועות בדף החשבון", Severity.WARNING))
            return issues
        running = d["opening_balance"]
        for n, t in enumerate(txs, start=1):
            if (t["credit"] or 0) and (t["debit"] or 0):
                issues.append(Issue("both_sides", f"בשורה {n} יש גם זכות וגם חובה"))
            if running is not None:
                running = round(running + (t["credit"] or 0) - (t["debit"] or 0), 2)
                if t["balance"] is not None and abs(running - t["balance"]) > TOLERANCE:
                    issues.append(Issue("running_balance", f"שורה {n} ({t['description']}): היתרה המודפסת "
                                                           f"{t['balance']:,.2f} אבל לפי החישוב {running:,.2f}"))
                    running = t["balance"]  # ממשיכים מהיתרה המודפסת כדי לא לגרור את הטעות
        if d["opening_balance"] is not None and d["closing_balance"] is not None:
            expected = round(d["opening_balance"] + sum((t["credit"] or 0) - (t["debit"] or 0) for t in txs), 2)
            if abs(expected - d["closing_balance"]) > TOLERANCE:
                issues.append(Issue("closing_balance", f"יתרת פתיחה + תנועות = {expected:,.2f}, "
                                                       f"אבל יתרת הסגירה היא {d['closing_balance']:,.2f}"))
        return issues
