---
name: classify-document
description: Decide what kind of bookkeeping document a file is (invoice, receipt, bank statement or unknown). Use when the pipeline marked a document unknown_type or low_confidence, or when the user asks what a document is.
---

# Classify a document

1. Run the classifier:
   ```bash
   python -m intake classify <file>
   ```
2. If `confidence` is below 0.6, open the file and decide yourself using these definitions:
   - **invoice** – חשבונית / חשבונית מס / חשבונית מס קבלה: a supplier charges for goods or services, usually with VAT.
   - **receipt** – קבלה: confirms that a payment was received. It may mention the invoice it pays ("עבור חשבונית") and is still a receipt.
   - **bank_statement** – דף חשבון: opening balance, a list of transactions, closing balance.
   - **unknown** – anything else (letters, notes, contracts). Do not force it into a type.
3. If you identified the type, run the matching extract skill with `--type`:
   ```bash
   python -m intake extract <file> --type invoice
   ```
4. Tell the user the type, and in one line why.
