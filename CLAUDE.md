# Document Intake: Orchestrator + Skills

Python system that ingests bookkeeping documents (invoices, receipts, bank statements, scans), extracts
structured data with Claude, validates it, and exports an Excel workbook for an accounting office.

## Commands

```bash
python -m intake run inbox --out output      # full pipeline on a folder
python -m intake run inbox --no-llm          # rules only, no API key needed
python -m intake classify <file>             # document type as JSON
python -m intake extract <file> [--type T]   # extraction + validation as JSON
python -m pytest -q                          # tests, no API key or network needed
```

## Architecture

- `intake/orchestrator.py` – reads each file, classifies, routes to the skill, collects issues,
  flags duplicates, exports. One bad file never stops the run.
- `intake/skills/` – one class per document type (`invoice`, `receipt`, `bank_statement`), registered in
  `skills/__init__.py`. Each skill: Claude extraction with a JSON schema (forced tool use) → rule-based
  fallback → `normalize` → `validate`.
- `intake/classifier.py` – keyword rules first; Claude only when rules are not confident.
- `intake/reader.py` – PDF/TXT/MD text; images and scanned PDFs are transcribed by Claude.
- `intake/exporter.py` – RTL Excel: summary, a sheet per type, and a "לבדיקה" sheet.
- `.claude/skills/` – Claude Code skills; `process-documents` is the orchestrator entry point.

## Rules for changes

- Never guess a missing value: extraction leaves it `null`, validation reports it.
- Validation findings are results, not bugs. Do not loosen a check to make a sample pass.
- Every new rule or document type gets a test in `tests/`; run `python -m pytest -q` before finishing.
- Do not modify files in `samples/inbox/` unless a test needs a new sample.
- Adding a document type: new `Skill` subclass → register in `skills/__init__.py` → keywords in
  `classifier.py` → sheet in `exporter.py` → a `.claude/skills/extract-<type>/SKILL.md` → tests.
