"""מחלקת הבסיס של Skill.

כל Skill אחראי על סוג מסמך אחד ויודע שלושה דברים:
1. לחלץ נתונים עם Claude (סכמת JSON + הוראות),
2. לחלץ נתונים בלי מודל (חוקים) כגיבוי,
3. לבדוק שהנתונים הגיוניים (validation).
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from ..models import DocType, Issue, Severity


def normalize_text(text: str) -> str:
    # גרשיים עבריים -> מירכאות רגילות, כדי שחוק אחד יתפוס "מע"מ" וגם "מע״מ"
    return text.replace("״", '"').replace("׳", "'").replace("‏", "").replace("‎", "")


class Skill(ABC):
    doc_type: DocType
    name: str
    tool_name: str
    tool_description: str
    system_prompt: str
    schema: dict[str, Any]
    required: tuple[str, ...] = ()

    def run(self, text: str, llm=None) -> tuple[dict[str, Any], str, list[Issue]]:
        """מחלץ ובודק. מחזיר (נתונים, שיטת חילוץ, בעיות)."""
        text = normalize_text(text)
        issues: list[Issue] = []
        data: dict[str, Any] | None = None
        method = "rules"
        if llm is not None:
            try:
                raw = llm.structured(system=self.system_prompt, document=text, tool_name=self.tool_name,
                                     tool_description=self.tool_description, schema=self.schema)
                data, method = self.normalize(raw), "llm"
            except Exception as e:  # המודל לא זמין / החזיר זבל -> ממשיכים עם חוקים
                issues.append(Issue("llm_fallback", f"החילוץ עם Claude נכשל ({type(e).__name__}), עברתי לחוקים",
                                    Severity.WARNING))
        if data is None:
            data = self.normalize(self.extract_by_rules(text))
        issues += self._check_required(data)
        issues += self.validate(data)
        return data, method, issues

    def _check_required(self, data: dict[str, Any]) -> list[Issue]:
        return [Issue("missing_field", f"שדה חובה חסר: {f}") for f in self.required if data.get(f) in (None, "", [])]

    @abstractmethod
    def extract_by_rules(self, text: str) -> dict[str, Any]: ...

    @abstractmethod
    def normalize(self, raw: dict[str, Any]) -> dict[str, Any]: ...

    @abstractmethod
    def validate(self, data: dict[str, Any]) -> list[Issue]: ...

    def duplicate_key(self, data: dict[str, Any]) -> tuple | None:
        """מפתח לזיהוי מסמך כפול באותה הרצה. None = לא בודקים."""
        return None


def clean(value: Any) -> Any:
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


def table_rows(text: str, min_cols: int) -> list[list[str]]:
    """שורות טבלה בפורמט a | b | c. מדלג על שורת כותרת (בלי ספרות)."""
    rows = []
    for line in text.splitlines():
        if line.count("|") < min_cols - 1:
            continue
        cols = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cols) >= min_cols and any(ch.isdigit() for ch in line):
            rows.append(cols)
    return rows
