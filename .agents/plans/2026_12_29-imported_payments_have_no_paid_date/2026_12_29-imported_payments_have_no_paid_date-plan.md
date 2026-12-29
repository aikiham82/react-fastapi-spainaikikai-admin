---
name: "Imported payments have no paid date"
description: "A payment written by the Excel bulk load stops showing the day of the load as its paid date, on screen and in the payments download"
created_at: "2026-12-29T19:00:00Z"

created_by:
  tool: "Claude Code"
  model:
    name: "Claude Opus"
    version: "5.6"

implemented_by:
  - tool: "Claude Code"
    model:
      name: "Claude Opus"
      version: "5.6"
last_implementation_at: "2026-12-29T19:20:00Z"
has_completed_all_phases: true
---

# Imported payments have no paid date

## Goal

A line loaded from the Excel reads "Sin fecha de pago". Payments charged in the app keep their date.

## Context

- The Excel sync writes one transaction per club (`transaction_id` starts with `EXCEL_IMPORT_`) whose `payment_date` is the day of the load. The panel shows it as the day the club paid: the secretary read an accident insurance paid in November as paid in June.
- `Payment.charged_at` already tells both apart, but only the year filter of the downloads uses it.
- Scope in production (read-only, 2026-12-29): 24 of these transactions and 906 completed lines, 435 of them accident insurance.

### Real cases

| Line | Transaction | Paid date |
|---|---|---|
| completed | charged in the app, card or manual | its day |
| completed | Excel load, method `redsys` or none | none |
| completed | none (panel import, `import_…`) | none, as today |
| pending or refunded | any | none, as today |

## Public contracts

- `LinePayment.paid_at` (new property, `line_payments.py`): `paid.charged_at`, or `None` without a payment.
- `GET /member-payments/member/{id}/history` and `GET /member-payments/club/{id}`: same fields, `paid_at` is null for a loaded line. The club list puts those lines last.
- `GET /import-export/payments/export`: "Fecha Pago" is empty for a loaded line, and those lines go last.
- No change in copy, database or frontend: `getPaidParts` already answers "Sin fecha de pago" and hides the method when there is no date.

## Phase 1: the day of the load is never shown as a paid date

- [x] Failing tests: member history, club list endpoint, club list order, payments download
- [x] `LinePayment.paid_at`, used by both routes, by the club list order and by the download
- [x] `docs/domain/a-payment-line-shows-a-date-only-when-paid.md` covers the Excel load
- [x] Verify typechecking, linting and tests with the project's verification commands. Fix issues if any.
- [x] STOP. Present the changes and suggest commit messages. Do not continue without explicit approval.

## Out of scope

- Production data: nothing is corrected or deleted.
- `received_by_card` stays true for loaded lines, so a club still cannot edit them.
- The season Historial opens on.
