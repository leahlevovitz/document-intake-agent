"""רישום ה-Skills: ה-Orchestrator שואל כאן איזה Skill מטפל בכל סוג מסמך.

כדי להוסיף סוג מסמך חדש (למשל תלוש שכר): כותבים מחלקה שיורשת מ-Skill ומוסיפים אותה לכאן.
"""
from ..models import DocType
from .bank_statement import BankStatementSkill
from .base import Skill
from .invoice import InvoiceSkill
from .receipt import ReceiptSkill

REGISTRY: dict[DocType, Skill] = {
    s.doc_type: s for s in (InvoiceSkill(), ReceiptSkill(), BankStatementSkill())
}


def skill_for(doc_type: DocType) -> Skill | None:
    return REGISTRY.get(doc_type)


__all__ = ["REGISTRY", "Skill", "skill_for"]
