"""קריאת טקסט מקבצים: PDF עם שכבת טקסט, TXT ו-Markdown."""
from __future__ import annotations

import logging
import re
from pathlib import Path

TEXT_TYPES = {".pdf", ".txt", ".md"}
IMAGE_TYPES = {".jpg", ".jpeg", ".png", ".webp"}
SUPPORTED = TEXT_TYPES | IMAGE_TYPES


class UnreadableDocument(Exception):
    pass


def read_text(path: Path, llm=None) -> str:
    """מחזיר את הטקסט של המסמך. סריקות ותמונות נקראות עם Claude (ראייה ממוחשבת)."""
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED:
        raise UnreadableDocument(f"סוג קובץ לא נתמך: {suffix}")
    if suffix in IMAGE_TYPES:
        return _transcribe(path, llm, "תמונה")
    text = _read_pdf(path) if suffix == ".pdf" else path.read_text(encoding="utf-8-sig")
    if not text.strip():
        if suffix == ".pdf":  # PDF סרוק בלי שכבת טקסט
            return _transcribe(path, llm, "PDF סרוק")
        raise UnreadableDocument("הקובץ ריק")
    return text


def _transcribe(path: Path, llm, kind: str) -> str:
    if llm is None or not hasattr(llm, "transcribe"):
        raise UnreadableDocument(f"{kind} - כדי לקרוא סריקות צריך חיבור ל-Claude (ANTHROPIC_API_KEY)")
    try:
        text = llm.transcribe(path)
    except Exception as e:
        raise UnreadableDocument(f"{kind} - Claude לא הצליח לקרוא את הקובץ ({type(e).__name__})") from e
    if not text or not text.strip():
        raise UnreadableDocument(f"{kind} - לא נמצא טקסט")
    return text


def _read_pdf(path: Path) -> str:
    logging.getLogger("pdfminer").setLevel(logging.ERROR)  # הודעות פנימיות לא רלוונטיות
    try:
        import pdfplumber
    except ImportError:  # pragma: no cover
        pdfplumber = None
    if pdfplumber is not None:
        with pdfplumber.open(path) as pdf:
            pages = [p.extract_text() or "" for p in pdf.pages]
        return _fix_rtl("\n".join(pages))
    from pypdf import PdfReader  # pragma: no cover

    return _fix_rtl("\n".join(p.extract_text() or "" for p in PdfReader(path).pages))  # pragma: no cover


def _fix_rtl(text: str) -> str:
    """חלק מקבצי ה-PDF מחזירים עברית הפוכה (ץיבוביל במקום ליבוביץ). מזהה ומתקן."""
    if not text:
        return text
    reversed_markers = ["ןובשח", "תינובשח", "הלבק", "םוכס", "ךיראת"]
    normal_markers = ["חשבון", "חשבונית", "קבלה", "סכום", "תאריך"]
    rev = sum(text.count(m) for m in reversed_markers)
    norm = sum(text.count(m) for m in normal_markers)
    if rev > norm:
        return "\n".join(_reverse_line(line) for line in text.splitlines())
    return text


_LTR_RUN = re.compile(r"[0-9A-Za-z.,:/\-₪%@_]+")


def _reverse_line(line: str) -> str:
    """הופך את סדר השורה, ומחזיר מספרים ומילים באנגלית לכיוון המקורי שלהם."""
    flipped = line[::-1]
    return _LTR_RUN.sub(lambda m: m.group(0)[::-1], flipped)
