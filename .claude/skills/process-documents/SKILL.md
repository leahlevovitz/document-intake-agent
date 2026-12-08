---
name: process-documents
description: Orchestrator for bookkeeping document intake. Use when the user asks to process, ingest, sort or summarize documents (invoices, receipts, bank statements, scans) in the inbox folder, or asks "what came in", "קלוט את המסמכים", "תעבד את התיקייה".
---

# Process documents (Orchestrator)

You are the orchestrator of the intake pipeline. You do not extract data by hand first: you run the
pipeline, then use the specialised skills only for the documents it could not finish.

## Steps

1. Run the pipeline on the folder the user named (default `inbox/`):
   ```bash
   python -m intake run inbox --out output
   ```
   Add `--no-llm` only if the user asks to work without the Claude API.
2. Read `output/run_report.json`. Each document has `doc_type`, `status` (`ok` / `warning` / `needs_review`),
   `data` and `issues`.
3. For every document with status `needs_review`, route it by `doc_type` and the issue codes:
   - `unknown_type`, `low_confidence` → use the **classify-document** skill.
   - `invoice` → **extract-invoice**; `receipt` → **extract-receipt**; `bank_statement` → **extract-bank-statement**.
   - `unreadable` on an image or scanned PDF → read the file yourself (it is an image), then continue with the matching skill.
   - Any validation code (`vat_mismatch`, `total_mismatch`, `duplicate`, `running_balance`, ...) → **review-issues**.
4. Report back in Hebrew, short: how many documents, how many are ready, and a list of what needs a human,
   each with the file name and one line saying what to check. Give the path of the Excel file.

## Rules

- Never edit or delete the source documents in the inbox.
- Never "fix" a number so that validation passes. A mismatch is a finding for the accountant, not a bug.
- If a value is not printed on the document, it stays empty. Do not guess.
