"""זיהוי סוג המסמך: קודם חוקים (מהיר וחינמי), ורק כשהם לא בטוחים - Claude."""
from __future__ import annotations

import re

from .models import Classification, DocType

KEYWORDS: dict[DocType, list[tuple[str, float]]] = {
    DocType.INVOICE: [
        (r"(?<!עבור )חשבונית\s*מס", 3), (r"(?<!עבור )חשבונית", 2), (r"מע\"?מ", 1), (r"סה\"?כ\s*לתשלום", 1),
        (r"לפני\s*מע\"?מ", 1), (r"\binvoice\b", 3), (r"\bVAT\b", 1),
    ],
    DocType.RECEIPT: [
        (r"קבלה", 3), (r"התקבל\s*מ", 2), (r"עבור\s*חשבונית", 1), (r"אמצעי\s*תשלום", 1), (r"\breceipt\b", 3),
        (r"received\s*from", 2),
    ],
    DocType.BANK_STATEMENT: [
        (r"דף\s*חשבון", 3), (r"יתרת\s*פתיחה", 2), (r"יתרת\s*סגירה", 2), (r"תנועות", 1),
        (r"מספר\s*חשבון", 1), (r"bank\s*statement", 3), (r"opening\s*balance", 2),
    ],
}

CONFIDENT = 0.6
CLASSIFY_SCHEMA = {
    "type": "object",
    "properties": {
        "doc_type": {"type": "string", "enum": [t.value for t in DocType]},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        "reason": {"type": "string"},
    },
    "required": ["doc_type", "confidence"],
}
CLASSIFY_SYSTEM = (
    "You classify Israeli bookkeeping documents (Hebrew or English) for an accounting office. "
    "invoice = חשבונית / חשבונית מס; receipt = קבלה (payment received); "
    "bank_statement = דף חשבון / תנועות בנק; unknown = anything else. "
    "A 'חשבונית מס קבלה' is an invoice. Be strict: if unsure, answer unknown with low confidence."
)


def classify_by_rules(text: str) -> Classification:
    scores = {
        t: sum(w for pat, w in pats if re.search(pat, text, re.IGNORECASE))
        for t, pats in KEYWORDS.items()
    }
    best = max(scores, key=scores.get)
    total = sum(scores.values())
    if scores[best] == 0:
        return Classification(DocType.UNKNOWN, 0.0, "rules")
    # ביטחון = כמה הסוג המוביל בולט ביחס לאחרים, וכמה ראיות יש לו
    dominance = scores[best] / total
    evidence = min(scores[best] / 5, 1.0)
    return Classification(best, round(dominance * evidence, 2), "rules")


def classify(text: str, llm=None) -> Classification:
    by_rules = classify_by_rules(text)
    if by_rules.confidence >= CONFIDENT or llm is None:
        return by_rules
    try:
        out = llm.structured(
            system=CLASSIFY_SYSTEM, document=text, tool_name="classify_document",
            tool_description="Return the document type", schema=CLASSIFY_SCHEMA,
        )
        return Classification(DocType(out["doc_type"]), float(out.get("confidence", 0.5)), "llm")
    except Exception:
        return by_rules
