---
name: extract-receipt
description: Extract and check a receipt (קבלה) - number, issuer, payer, date, amount, payment method and the invoice it pays. Use for receipts flagged by the pipeline or when the user asks about a payment received.
---

# Extract a receipt

```bash
python -m intake extract <file> --type receipt
```

## Fields

`receipt_number`, `issuer_name`, `business_id`, `payer_name`, `date`, `amount`,
`payment_method` (`bank_transfer` / `cash` / `check` / `credit_card` / `app` / `other`),
`reference_invoice` (the invoice number it pays, if printed).

## Checks

- Amount must be positive; number, date and amount are required.
- Missing payment method is a warning.
- Business ID check digit; date not in the future.

## Tip for the accountant

When `reference_invoice` is present, mention it: it lets them match the receipt to the invoice
and to the incoming transfer in the bank statement.
