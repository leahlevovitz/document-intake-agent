"""פונקציות עזר לפענוח סכומים, תאריכים ומספרי עוסק, ולחיפוש שדות לפי תוויות."""
from __future__ import annotations

import re
from datetime import date, datetime

_AMOUNT_RE = re.compile(r"-?\d{1,3}(?:,\d{3})+(?:\.\d+)?|-?\d+(?:\.\d+)?")
_DATE_PATTERNS = [
    (re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b"), ("y", "m", "d")),
    (re.compile(r"\b(\d{1,2})[/.](\d{1,2})[/.](\d{4})\b"), ("d", "m", "y")),
    (re.compile(r"\b(\d{1,2})[/.](\d{1,2})[/.](\d{2})\b"), ("d", "m", "yy")),
]


def parse_amount(value: str | float | int | None) -> float | None:
    """'₪1,180.00' -> 1180.0 ; מחזיר None אם אין מספר."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return round(float(value), 2)
    text = str(value).replace("₪", "").replace("ש\"ח", "").replace("NIS", "")
    m = _AMOUNT_RE.search(text)
    if not m:
        return None
    return round(float(m.group(0).replace(",", "")), 2)


def parse_date(value: str | None) -> str | None:
    """מחזיר תאריך בפורמט ISO (YYYY-MM-DD) או None."""
    if not value:
        return None
    for pattern, order in _DATE_PATTERNS:
        m = pattern.search(str(value))
        if not m:
            continue
        parts = dict(zip(order, m.groups()))
        year = int(parts["y"]) if "y" in parts else 2000 + int(parts["yy"])
        try:
            return date(year, int(parts["m"]), int(parts["d"])).isoformat()
        except ValueError:
            return None
    return None


def to_date(iso: str | None) -> date | None:
    if not iso:
        return None
    try:
        return datetime.strptime(iso, "%Y-%m-%d").date()
    except ValueError:
        return None


def is_valid_israeli_id(number: str | None) -> bool:
    """בדיקת ספרת ביקורת של ת.ז / ע.מ / ח.פ (9 ספרות)."""
    if not number:
        return False
    digits = re.sub(r"\D", "", str(number))
    if not digits or len(digits) > 9:
        return False
    digits = digits.zfill(9)
    total = 0
    for i, ch in enumerate(digits):
        n = int(ch) * (1 if i % 2 == 0 else 2)
        total += n - 9 if n > 9 else n
    return total % 10 == 0


def find_field(text: str, labels: list[str]) -> str | None:
    """מחפש שורה שמתחילה באחת התוויות ומחזיר את מה שאחרי הנקודתיים (או אחרי התווית)."""
    for label in labels:
        pattern = re.compile(rf"^\s*{label}\s*[:：\-]?\s*(.+?)\s*$", re.MULTILINE | re.IGNORECASE)
        m = pattern.search(text)
        if m and m.group(1).strip():
            return m.group(1).strip()
    return None


def find_amount(text: str, labels: list[str]) -> float | None:
    raw = find_field(text, labels)
    return parse_amount(raw) if raw else None


def find_business_id(text: str) -> str | None:
    raw = find_field(text, [r"ח\.?\s?פ\.?", r"ע\.?\s?מ\.?", r"עוסק מורשה", r"מספר עוסק", r"Company ID", r"VAT ID"])
    if not raw:
        return None
    m = re.search(r"\d[\d\- ]{6,12}\d", raw)
    return re.sub(r"\D", "", m.group(0)) if m else None
