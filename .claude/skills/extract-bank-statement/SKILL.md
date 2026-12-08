---
name: extract-bank-statement
description: Extract every transaction from a bank statement (דף חשבון) and reconcile the balances. Use for bank statements flagged by the pipeline or when the user asks about account movements.
---

# Extract a bank statement

```bash
python -m intake extract <file> --type bank_statement
```

## Fields

`bank_name`, `account_number`, `period`, `opening_balance`, `closing_balance`, and `transactions`:
each with `date`, `description`, `credit` (זכות, money in), `debit` (חובה, money out), `balance`.

## Reconciliation the code runs

- Running balance: opening balance + each row's credit − debit must equal the balance printed on that row.
  The first row that disagrees is reported with both numbers.
- Opening balance + all movements = closing balance.
- A row with both credit and debit is an error.

## When reconciliation fails

Find the first row where the computed and printed balances diverge. Usually one of: a row the extractor
missed, a credit read as a debit, or a typo in the amount. Check that row against the document and report it.
