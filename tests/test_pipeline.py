"""בדיקות: רצות בלי מפתח API ובלי אינטרנט. הנתיב של Claude נבדק עם לקוח מדומה."""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

import pytest
from openpyxl import load_workbook

from intake.classifier import classify
from intake.llm import FakeClient, LLMUnavailable
from intake.models import DocType, Status
from intake.orchestrator import Orchestrator
from intake.parsing import is_valid_israeli_id, parse_amount, parse_date
from intake.reader import UnreadableDocument, _reverse_line, read_text
from intake.skills import skill_for

SAMPLES = Path(__file__).parent.parent / "samples" / "inbox"
INVOICE = skill_for(DocType.INVOICE)
RECEIPT = skill_for(DocType.RECEIPT)
BANK = skill_for(DocType.BANK_STATEMENT)


def codes(issues):
    return {i.code for i in issues}


# ---------- פענוח בסיסי ----------

@pytest.mark.parametrize("raw,expected", [("₪1,180.00", 1180.0), ("2,500", 2500.0), ("45.50 ש\"ח", 45.5),
                                          ("אין", None), (12, 12.0)])
def test_parse_amount(raw, expected):
    assert parse_amount(raw) == expected


@pytest.mark.parametrize("raw,expected", [("12/11/2026", "2026-11-12"), ("1.3.2026", "2026-03-01"),
                                          ("2026-11-30", "2026-11-30"), ("31/02/2026", None), (None, None)])
def test_parse_date(raw, expected):
    assert parse_date(raw) == expected


def test_israeli_id_check_digit():
    assert is_valid_israeli_id("513456780")
    assert not is_valid_israeli_id("513456781")
    assert not is_valid_israeli_id("abc")


def test_reversed_pdf_line_is_fixed():
    assert "תאריך" in _reverse_line(":ךיראת 12/11/2026")
    assert "12/11/2026" in _reverse_line(":ךיראת 12/11/2026")


# ---------- זיהוי סוג ----------

@pytest.mark.parametrize("name,expected", [
    ("invoice_office_supplies.txt", DocType.INVOICE),
    ("invoice_it_support.pdf", DocType.INVOICE),
    ("receipt_client_payment.txt", DocType.RECEIPT),
    ("bank_statement_november.txt", DocType.BANK_STATEMENT),
    ("meeting_notes.txt", DocType.UNKNOWN),
])
def test_classify_samples(name, expected):
    assert classify(read_text(SAMPLES / name)).doc_type == expected


def test_receipt_that_mentions_invoice_is_still_receipt():
    cls = classify(read_text(SAMPLES / "receipt_client_payment.txt"))
    assert cls.doc_type == DocType.RECEIPT and cls.confidence >= 0.6


def test_low_confidence_asks_claude():
    fake = FakeClient({"classify_document": {"doc_type": "receipt", "confidence": 0.9}})
    cls = classify("תשלום עבור שירותים 500", fake)
    assert cls.doc_type == DocType.RECEIPT and cls.method == "llm"


# ---------- חשבונית ----------

def test_invoice_extraction_and_validation_ok():
    data, method, issues = INVOICE.run(read_text(SAMPLES / "invoice_office_supplies.txt"))
    assert method == "rules"
    assert data["invoice_number"] == "10234"
    assert data["business_id"] == "513456780"
    assert data["date"] == "2026-11-12"
    assert (data["subtotal"], data["vat_amount"], data["total"], data["vat_rate"]) == (1000, 180, 1180, 0.18)
    assert len(data["line_items"]) == 2
    assert issues == []


def test_invoice_wrong_vat_is_flagged():
    _, _, issues = INVOICE.run(read_text(SAMPLES / "invoice_wrong_vat.txt"))
    assert "vat_mismatch" in codes(issues)


def test_invoice_pdf_with_flipped_vat_line():
    data, _, issues = INVOICE.run(read_text(SAMPLES / "invoice_it_support.pdf"))
    assert data["vat_amount"] == 216 and data["total"] == 1416
    assert issues == []


def test_invoice_bad_business_id_total_and_future_date():
    future = (date.today() + timedelta(days=10)).strftime("%d/%m/%Y")
    text = (f"חשבונית מס 55\nספק: בדיקה בע\"מ\nח.פ: 513456781\nתאריך: {future}\n"
            "סכום לפני מע\"מ: 100\nמע\"מ 18%: 18\nסה\"כ לתשלום: 150")
    _, _, issues = INVOICE.run(text)
    assert {"invalid_business_id", "total_mismatch", "future_date"} <= codes(issues)


def test_invoice_missing_required_fields():
    _, _, issues = INVOICE.run("חשבונית\nסה\"כ לתשלום: 100")
    assert "missing_field" in codes(issues)


# ---------- קבלה ----------

def test_receipt_extraction():
    data, _, issues = RECEIPT.run(read_text(SAMPLES / "receipt_client_payment.txt"))
    assert data["receipt_number"] == "5521"
    assert data["amount"] == 4720
    assert data["payer_name"] == 'מאפיית הבוקר בע"מ'
    assert data["payment_method"] == "bank_transfer"
    assert data["reference_invoice"] == "880"
    assert issues == []


# ---------- דף בנק ----------

def test_bank_statement_balances():
    data, _, issues = BANK.run(read_text(SAMPLES / "bank_statement_november.txt"))
    assert len(data["transactions"]) == 5
    assert data["closing_balance"] == 14034.5
    assert issues == []


def test_bank_statement_wrong_running_balance():
    text = read_text(SAMPLES / "bank_statement_november.txt").replace("| 10,540.00", "| 10,450.00")
    _, _, issues = BANK.run(text)
    assert "running_balance" in codes(issues)


# ---------- הנתיב של Claude ----------

def test_llm_extraction_is_used_and_normalized():
    fake = FakeClient({"record_invoice": {
        "invoice_number": 10234, "supplier_name": "אופיס פלוס", "business_id": "51-345678-0",
        "date": "12/11/2026", "subtotal": "1,000", "vat_rate": 18, "vat_amount": 180, "total": 1180,
        "line_items": []}})
    data, method, issues = INVOICE.run("חשבונית מס 10234", fake)
    assert method == "llm"
    assert data["invoice_number"] == "10234" and data["business_id"] == "513456780"
    assert data["vat_rate"] == 0.18 and data["subtotal"] == 1000 and data["date"] == "2026-11-12"
    assert issues == []


def test_llm_failure_falls_back_to_rules():
    fake = FakeClient({"record_invoice": LLMUnavailable("down")})
    data, method, issues = INVOICE.run(read_text(SAMPLES / "invoice_office_supplies.txt"), fake)
    assert method == "rules" and data["total"] == 1180
    assert codes(issues) == {"llm_fallback"}


def test_scanned_image_needs_claude():
    with pytest.raises(UnreadableDocument):
        read_text(SAMPLES / "receipt_scan.png")


def test_scanned_image_goes_through_pipeline_with_claude():
    fake = FakeClient({
        "transcribe": {"text": "קבלה מס' 3307\nשם העסק: גן ילדים שמש\nע.מ: 033417627\nתאריך: 22/11/2026\n"
                               "התקבל מאת: כהן ושות'\nסכום: 3,540.00\nאמצעי תשלום: העברה בנקאית"},
        "record_receipt": LLMUnavailable("use rules"),
    })
    result = Orchestrator(fake).process_file(SAMPLES / "receipt_scan.png")
    assert result.doc_type == DocType.RECEIPT
    assert result.data["amount"] == 3540
    assert "transcribe" in fake.calls


# ---------- ה-Orchestrator מקצה לקצה ----------

def test_full_run(tmp_path):
    report = Orchestrator(llm=None).run(SAMPLES, tmp_path)
    by_file = {r.file: r for r in report.results}

    assert by_file["invoice_office_supplies.txt"].status == Status.OK
    assert by_file["invoice_it_support.pdf"].status == Status.OK
    assert by_file["receipt_client_payment.txt"].status == Status.OK
    assert by_file["bank_statement_november.txt"].status == Status.OK
    assert "duplicate" in codes(by_file["invoice_office_supplies_copy.txt"].issues)
    assert "vat_mismatch" in codes(by_file["invoice_wrong_vat.txt"].issues)
    assert by_file["meeting_notes.txt"].status == Status.NEEDS_REVIEW
    assert by_file["receipt_scan.png"].status == Status.NEEDS_REVIEW  # בלי Claude אין OCR

    wb = load_workbook(report.excel_path)
    assert wb.sheetnames == ["סיכום", "חשבוניות", "קבלות", "תנועות בנק", "לבדיקה"]
    assert wb["חשבוניות"].max_row == 1 + 4
    assert wb["תנועות בנק"].max_row == 1 + 5
    assert wb["חשבוניות"].sheet_view.rightToLeft

    saved = json.loads((tmp_path / "run_report.json").read_text(encoding="utf-8"))
    assert saved["counts"] == {"ok": 4, "warning": 0, "needs_review": 4}


def test_one_bad_file_does_not_stop_the_run(tmp_path, monkeypatch):
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    (inbox / "a.txt").write_text(read_text(SAMPLES / "invoice_office_supplies.txt"), encoding="utf-8")
    (inbox / "b.txt").write_text("קבלה מס' 1\nסכום: 10\nתאריך: 01/11/2026", encoding="utf-8")
    original = Orchestrator.process_file

    def boom(self, path):
        if path.name == "a.txt":
            raise RuntimeError("boom")
        return original(self, path)

    monkeypatch.setattr(Orchestrator, "process_file", boom)
    report = Orchestrator().run(inbox, tmp_path / "out")
    assert [r.issues[0].code for r in report.results if r.file == "a.txt"] == ["crash"]
    assert any(r.file == "b.txt" and r.doc_type == DocType.RECEIPT for r in report.results)
