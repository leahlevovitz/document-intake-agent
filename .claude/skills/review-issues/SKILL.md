---
name: review-issues
description: Explain validation findings from the intake pipeline to an accountant and say what to check. Use after process-documents when documents have issues such as vat_mismatch, total_mismatch, duplicate, invalid_business_id or running_balance.
---

# Review validation issues

Read `output/run_report.json` and, for each document with issues, write one short Hebrew line that an
accountant can act on. Errors first, then warnings.

| code | meaning | what to tell them |
|---|---|---|
| `vat_mismatch` | VAT is not rate × subtotal | Expected vs. printed VAT, and the difference. Ask the supplier for a corrected invoice. |
| `total_mismatch` | subtotal + VAT ≠ total | The two numbers and the gap. |
| `duplicate` | same supplier + number already received | Which file it duplicates. Do not record it twice. |
| `same_file` | byte-identical file | Safe to ignore the copy. |
| `invalid_business_id` | ח.פ / ע.מ fails the check digit | Likely a typo or a fake invoice. Verify the supplier. |
| `missing_business_id` | no ח.פ / ע.מ | An invoice without it cannot be used for VAT input. |
| `unusual_vat_rate` | rate is not 18% | Could be an old invoice, an exempt dealer, or an error. |
| `running_balance` / `closing_balance` | bank balances do not add up | The first row that diverges. |
| `future_date` / `old_date` | date out of range | Possibly a wrong date or a wrong year. |
| `unknown_type` / `unreadable` / `unsupported` | not processed | Needs manual sorting or a better scan. |
| `llm_fallback` | Claude was unavailable, rules were used | Fine if no other issue; otherwise double-check the fields. |

Never change the data to make a finding disappear.
