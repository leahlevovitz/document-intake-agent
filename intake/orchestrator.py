"""ה-Orchestrator: מקבל תיקייה של מסמכים ומנהל את כל הדרך עד לאקסל.

לכל מסמך:  קריאה -> זיהוי סוג -> ניתוב ל-Skill המתאים -> חילוץ -> בדיקות -> סטטוס
ואחרי כל המסמכים: זיהוי כפילויות -> ייצוא לאקסל -> דוח JSON.

מסמך שנכשל לא עוצר את ההרצה: הוא מסומן "לבדיקה" עם הסיבה, וממשיכים הלאה.
"""
from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .classifier import CONFIDENT, classify
from .exporter import export_excel
from .models import DocType, DocumentResult, Issue, Severity, Status
from .reader import SUPPORTED, UnreadableDocument, read_text
from .skills import skill_for

log = logging.getLogger("intake")


@dataclass
class RunReport:
    started_at: str
    model: str
    results: list[DocumentResult] = field(default_factory=list)
    excel_path: str | None = None

    @property
    def counts(self) -> dict[str, int]:
        c = {s.value: 0 for s in Status}
        for r in self.results:
            c[r.status.value] += 1
        return c

    def to_dict(self) -> dict:
        return {"started_at": self.started_at, "model": self.model, "excel": self.excel_path,
                "counts": self.counts, "documents": [r.to_dict() for r in self.results]}


class Orchestrator:
    def __init__(self, llm=None):
        self.llm = llm

    def process_file(self, path: Path) -> DocumentResult:
        try:
            text = read_text(path, self.llm)
        except UnreadableDocument as e:
            return DocumentResult(path.name, DocType.UNKNOWN, 0.0, "none", issues=[Issue("unreadable", str(e))])

        cls = classify(text, self.llm)
        result = DocumentResult(path.name, cls.doc_type, cls.confidence, cls.method)
        skill = skill_for(cls.doc_type)
        if skill is None:
            result.issues.append(Issue("unknown_type", "לא זוהה סוג המסמך - צריך מיון ידני"))
            return result
        if cls.confidence < CONFIDENT:
            result.issues.append(Issue("low_confidence", f"זיהוי הסוג בביטחון נמוך ({cls.confidence:.0%})",
                                       Severity.WARNING))
        log.info("%s -> %s (%s, %.0f%%)", path.name, skill.name, cls.method, cls.confidence * 100)
        data, method, issues = skill.run(text, self.llm)
        result.data, result.extraction_method = data, method
        result.issues += issues
        return result

    def run(self, inbox: Path, out_dir: Path) -> RunReport:
        out_dir.mkdir(parents=True, exist_ok=True)
        report = RunReport(datetime.now().isoformat(timespec="seconds"),
                           getattr(self.llm, "model", None) or "rules-only")
        files = sorted(p for p in inbox.iterdir() if p.is_file() and not p.name.startswith("."))
        seen_hashes: dict[str, str] = {}
        for path in files:
            if path.suffix.lower() not in SUPPORTED:
                report.results.append(DocumentResult(path.name, DocType.UNKNOWN, 0.0, "none", issues=[
                    Issue("unsupported", f"סוג קובץ לא נתמך ({path.suffix}). נתמכים: PDF, תמונות, TXT, MD")]))
                continue
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if digest in seen_hashes:  # אותו קובץ בדיוק פעמיים
                report.results.append(DocumentResult(path.name, DocType.UNKNOWN, 0.0, "none", issues=[
                    Issue("same_file", f"קובץ זהה ל-{seen_hashes[digest]}")]))
                continue
            seen_hashes[digest] = path.name
            try:
                report.results.append(self.process_file(path))
            except Exception as e:  # שום מסמך לא מפיל את כל ההרצה
                log.exception("failed on %s", path.name)
                report.results.append(DocumentResult(path.name, DocType.UNKNOWN, 0.0, "none",
                                                     issues=[Issue("crash", f"שגיאה לא צפויה: {e}")]))
        self._flag_duplicates(report.results)
        report.excel_path = str(export_excel(report, out_dir / f"intake_{datetime.now():%Y%m%d_%H%M%S}.xlsx"))
        (out_dir / "run_report.json").write_text(json.dumps(report.to_dict(), ensure_ascii=False, indent=2),
                                                 encoding="utf-8")
        return report

    @staticmethod
    def _flag_duplicates(results: list[DocumentResult]) -> None:
        """אותה חשבונית (אותו ספק ומספר) שהגיעה פעמיים, גם כקבצים שונים - חשבונית כפולה בהנהלת חשבונות."""
        first: dict[tuple, str] = {}
        for r in results:
            skill = skill_for(r.doc_type)
            key = skill.duplicate_key(r.data) if skill and r.data else None
            if key is None:
                continue
            if key in first:
                r.issues.append(Issue("duplicate", f"כפילות: אותו מסמך כבר נקלט בקובץ {first[key]}"))
            else:
                first[key] = r.file
