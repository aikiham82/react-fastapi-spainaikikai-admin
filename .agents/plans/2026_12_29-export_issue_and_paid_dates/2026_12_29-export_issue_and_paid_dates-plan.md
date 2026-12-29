---
name: "The insurance and payment exports show when, newest first"
description: "The insurance Excel gains the issue date and the payment Excel the paid date, both as real Excel dates and newest first; the payment year list reaches the open season"
created_at: "2026-12-29T12:00:00Z"

created_by:
  tool: "Claude Code"
  model:
    name: "Claude Opus"
    version: "5.6"
    reasoning_effort: "low"

implemented_by:
  - tool: "Claude Code"
    model:
      name: "Claude Opus"
      version: "5.6"
      reasoning_effort: "low"
last_implementation_at: "2026-12-29T13:00:00Z"
has_completed_all_phases: true
---

# The insurance and payment exports show when, newest first

## Goal
A super admin downloads Seguros or Pagos and sees the latest rows first, with a date Excel can sort and filter.

**Out of scope:** a screen with the latest payments of every club, a date column in the licence export, several payment years in one file.

## Context (production, read only, 2026-12-29)

- 1,148 insurances, all with `created_at`. The 198 linked to a payment were created on the day of that payment.
- 865 insurances were created on two days (2026-04-17 and 2026-06-15): bulk loads, so their issue date is the load date.
- 1,769 payment lines: 1,493 have a dated completed transaction, 276 (all of 2026) do not.
- 906 lines point to transactions of the 2026-06-15 bulk load, so their paid date is the load date, the same one the Transacciones list shows.
- 370 lines belong to 2027, a year the export selector does not offer today.
- 25 paid insurances were created from 22:00 UTC on, so the UTC day can differ from the day in Spain.

### Matrix of real cases

| Case | Expected |
|---|---|
| Insurance created by a payment, by hand or by a bulk load | the day it was created, in Spain |
| Insurance created on 27/12 at 23:30 UTC | 28/12 |
| Completed line, completed transaction with date | the paid day |
| Completed line without a dated completed transaction | empty cell, last |
| Pending or refunded line, whatever its transaction | empty cell, last |
| Payment year 2027 in December 2026 | offered; not offered in March 2026 |

## Public contracts

| Contract | Change |
|---|---|
| `GET /import-export/insurances/export` | new column `issue_date`, header "Fecha Emisión", from `created_at`; newest first |
| `GET /import-export/payments/export` | new column `paid_at`, header "Fecha Pago", from `line_payments_for`; newest first, undated last |
| Import and export screen | checkboxes "Fecha de emisión" (Seguros) and "Fecha de pago" (Pagos), ticked by default |
| Payment "Año" selector | gains the open season (`defaultPaymentYear(today)`) without dropping the oldest year; the current year stays selected |

No change to collections, permissions or query parameters.

## Phase 1: insurance export

Tests first, in `backend/tests/api/test_insurances_export.py`:

- [x] the issue date is an Excel date formatted `dd/mm/yyyy`, not text
- [x] the newest insurance comes first whatever the repository order
- [x] an insurance created at 23:30 UTC carries the day in Spain
- [x] `columns=issue_date` returns only that column

Code:

- [x] `_madrid_date` in `import_export.py` (naive UTC to a date in `Europe/Madrid`, `None` when empty)
- [x] `_build_excel` formats date cells `dd/mm/yyyy`
- [x] `export_insurances` sorts and adds the column
- [x] `INSURANCE_COLUMNS` gains the checkbox

"Fecha Inicio" and "Fecha Fin" stay as text: the importer reads that format, and a real date would reach it as a number.

- [x] Verify typechecking, linting and tests with the project's verification commands. Fix issues if any.
- [x] STOP. Present the changes and suggest commit messages. Do not continue without explicit approval.

## Phase 2: payment export

Tests first, in `backend/tests/api/test_payments_export.py` (new) and `ImportExportPage.test.tsx`:

- [x] a completed line with a completed transaction carries its paid date
- [x] a refunded, pending or orphan line has an empty cell
- [x] rows of several clubs are sorted together by date, undated last
- [x] the year list offers 2027 on 2026-12-29 and not in March 2026

Code:

- [x] `export_payments` gathers the lines of every club and calls `line_payments_for` once
- [x] rows are sorted by the full instant and carry the column
- [x] `PAYMENT_COLUMNS` gains the checkbox
- [x] `ExportSection` counts the years from `defaultPaymentYear`

- [x] Verify typechecking, linting and tests with the project's verification commands. Fix issues if any.
- [x] STOP. Present the changes and suggest commit messages. Do not continue without explicit approval.

## Verification

- [x] `cd backend && poetry run pytest`
- [x] `cd frontend && npm run lint && npm run build && npm run test`
- [x] both files downloaded from the running app: the date sorts and filters
- [x] the insurance file imported back: the new column is ignored
- [x] `ZoneInfo("Europe/Madrid")` resolves in `python:3.12-slim`

Plan carried out with [Codely](https://codely.com)'s Turbotuga™. 📅 < 🐢 💨
