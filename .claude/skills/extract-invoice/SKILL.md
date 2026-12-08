---
name: extract-invoice
description: Extract and check the fields of an Israeli invoice (חשבונית / חשבונית מס) - number, supplier, ח.פ/ע.מ, date, amount before VAT, VAT and total. Use for any invoice the pipeline flagged, or when the user asks about a specific invoice.
---

# Extract an invoice

```bash
python -m intake extract <file> --type invoice
```

The output is JSON with `data`, `method` (`llm` or `rules`) and `issues`.

## Fields

| field | meaning |
|---|---|
| `invoice_number` | מספר החשבונית |
| `supplier_name`, `business_id` | הספק ומספר העוסק / ח.פ (9 ספרות, נבדקת ספרת ביקורת) |
| `date` | YYYY-MM-DD |
| `subtotal`, `vat_rate`, `vat_amount`, `total` | לפני מע"מ, שיעור (0.18), מע"מ, סה"כ |
| `line_items` | שורות הפריטים |

## Checks the code already runs

- VAT = subtotal × rate (rate from the document, default 18%), tolerance ₪1.
- subtotal + VAT = total.
- Line items add up to the subtotal (warning).
- Business ID check digit; date not in the future.
- Duplicate: same supplier and invoice number seen earlier in the same run.

## If the extraction looks wrong

Open the document and compare field by field. If the code misread a field, report the correct value
from the document to the user. If the document itself is inconsistent (for example VAT does not match),
that is a finding: say exactly which numbers disagree and by how much.
