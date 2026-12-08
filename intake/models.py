"""מודל הנתונים המשותף לכל חלקי המערכת."""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Any


class DocType(str, Enum):
    INVOICE = "invoice"
    RECEIPT = "receipt"
    BANK_STATEMENT = "bank_statement"
    UNKNOWN = "unknown"


class Severity(str, Enum):
    ERROR = "error"      # הנתון שגוי או חסר - חייב בדיקה של אדם
    WARNING = "warning"  # חשוד, כדאי להעיף מבט


class Status(str, Enum):
    OK = "ok"
    WARNING = "warning"
    NEEDS_REVIEW = "needs_review"


@dataclass
class Issue:
    code: str
    message: str
    severity: Severity = Severity.ERROR

    def to_dict(self) -> dict[str, str]:
        return {"code": self.code, "message": self.message, "severity": self.severity.value}


@dataclass
class Classification:
    doc_type: DocType
    confidence: float
    method: str  # "rules" או "llm"


@dataclass
class DocumentResult:
    """התוצאה של מסמך אחד אחרי שעבר את כל הצינור."""

    file: str
    doc_type: DocType
    classification_confidence: float
    classification_method: str
    extraction_method: str = ""          # "llm" / "rules" / ""
    data: dict[str, Any] = field(default_factory=dict)
    issues: list[Issue] = field(default_factory=list)

    @property
    def status(self) -> Status:
        if self.doc_type == DocType.UNKNOWN or any(i.severity == Severity.ERROR for i in self.issues):
            return Status.NEEDS_REVIEW
        if self.issues:
            return Status.WARNING
        return Status.OK

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["doc_type"] = self.doc_type.value
        d["status"] = self.status.value
        d["issues"] = [i.to_dict() for i in self.issues]
        return d
