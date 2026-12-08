"""חיבור ל-Claude API.

המערכת עובדת גם בלי מפתח API: אם אין ANTHROPIC_API_KEY או שהספרייה לא מותקנת,
כל Skill עובר לחילוץ מבוסס חוקים. ככה אפשר להריץ בדיקות והדגמות בלי עלות.
"""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path
from typing import Any

DEFAULT_MODEL = "claude-sonnet-5-5"
MAX_DOC_CHARS = 12_000  # חיסכון בטוקנים: מסמך כספי לא צריך יותר מזה


class LLMUnavailable(Exception):
    pass


class ClaudeClient:
    """עטיפה דקה: שולחת מסמך + סכמת JSON ומחזירה dict מובנה (Tool Use כפוי)."""

    def __init__(self, model: str | None = None, api_key: str | None = None):
        try:
            import anthropic
        except ImportError as e:
            raise LLMUnavailable("הספרייה anthropic לא מותקנת") from e
        key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            raise LLMUnavailable("לא הוגדר ANTHROPIC_API_KEY")
        self._client = anthropic.Anthropic(api_key=key)
        self.model = model or os.environ.get("INTAKE_MODEL", DEFAULT_MODEL)

    def structured(self, *, system: str, document: str, tool_name: str,
                   tool_description: str, schema: dict[str, Any]) -> dict[str, Any]:
        response = self._client.messages.create(
            model=self.model,
            max_tokens=2000,
            # ההוראות הקבועות נשמרות ב-cache, כך שמסמך שני ואילך זול יותר
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            tools=[{"name": tool_name, "description": tool_description, "input_schema": schema}],
            tool_choice={"type": "tool", "name": tool_name},
            messages=[{"role": "user", "content": f"<document>\n{document[:MAX_DOC_CHARS]}\n</document>"}],
        )
        for block in response.content:
            if getattr(block, "type", None) == "tool_use":
                return dict(block.input)
        raise LLMUnavailable("המודל לא החזיר תשובה מובנית")

    def transcribe(self, path: Path) -> str:
        """OCR עם Claude: תמונה או PDF סרוק -> טקסט, שממשיך באותו צינור כמו כל מסמך."""
        media = MEDIA_TYPES[path.suffix.lower()]
        data = base64.standard_b64encode(path.read_bytes()).decode()
        block_type = "document" if media == "application/pdf" else "image"
        response = self._client.messages.create(
            model=self.model,
            max_tokens=4000,
            messages=[{"role": "user", "content": [
                {"type": block_type, "source": {"type": "base64", "media_type": media, "data": data}},
                {"type": "text", "text": TRANSCRIBE_PROMPT},
            ]}],
        )
        return "".join(b.text for b in response.content if getattr(b, "type", None) == "text")


TRANSCRIBE_PROMPT = (
    "This is a scanned or photographed bookkeeping document (usually Hebrew). Transcribe ALL of its text "
    "exactly, line by line, in reading order. Keep labels with their values on the same line (e.g. 'תאריך: 12/11/2026'). "
    "Write table rows as columns separated by ' | '. Do not translate, summarize or fix anything. "
    "Output only the transcription."
)
MEDIA_TYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp",
               ".pdf": "application/pdf"}


def make_client(enabled: bool = True) -> ClaudeClient | None:
    """מחזיר לקוח אם אפשר, אחרת None (והמערכת עובדת עם חוקים)."""
    if not enabled:
        return None
    try:
        return ClaudeClient()
    except LLMUnavailable:
        return None


class FakeClient:
    """לקוח מדומה לבדיקות: מחזיר תשובות מוכנות לפי שם הכלי."""

    def __init__(self, responses: dict[str, dict[str, Any] | Exception]):
        self.responses = responses
        self.calls: list[str] = []
        self.model = "fake"

    def structured(self, *, tool_name: str, **_: Any) -> dict[str, Any]:
        self.calls.append(tool_name)
        r = self.responses.get(tool_name)
        if isinstance(r, Exception):
            raise r
        if r is None:
            raise LLMUnavailable(f"no fake response for {tool_name}")
        return json.loads(json.dumps(r))

    def transcribe(self, path: Path) -> str:
        self.calls.append("transcribe")
        r = self.responses.get("transcribe")
        if isinstance(r, Exception):
            raise r
        if r is None:
            raise LLMUnavailable("no fake transcription")
        return r["text"]
