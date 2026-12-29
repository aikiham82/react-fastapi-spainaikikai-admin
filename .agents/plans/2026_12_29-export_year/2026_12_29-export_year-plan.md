---
name: "Choose the year of the Excel downloads"
description: "The member, insurance and payment downloads take a year: payments by the day they were charged, accident insurance by season, RC by the day it was paid, members by the year they belonged"
created_at: "2026-12-29T12:00:00Z"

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
last_implementation_at: "2026-12-29T12:30:00Z"
has_completed_all_phases: false
---

# Choose the year of the Excel downloads

## Goal

The secretary picks a year in "Importar y exportar", in sight and not inside "Opciones", and the file carries that year only.

| Download | Options | Starts at | Rows |
|---|---|---|---|
| Pagos | Todos, current year and 4 before | current year | charged that year |
| Seguros, accidentes | Todas, season in force and 4 before | Todas | of that season |
| Seguros, RC | Todos, current year and 4 before | Todos | paid that year |
| Miembros | Todos, current year and 4 before | Todos | members of that year |

**Out of scope:** the licence download, a date column and the order of the rows (branch `worktree-export-dates-b8c8af44`), the validity dates of the RC insurance.

## Context

Payments filter by `payment_year`, the year a line covers. An insurance charged from October belongs to the next one, and the selector stops at the current year, so the autumn insurances cannot be downloaded. Members and insurances have no year at all.

### Rules

**Year of a payment line** (`charged_year`)

1. From an Excel import: `payment_year`, because the import never stored the real day. Recognised by a `payment_id` starting with `import_`, or a parent transaction whose `transaction_id` starts with `EXCEL_IMPORT_`.
2. Completed, with a completed and dated parent: the year of `payment_date`.
3. Anything else (pending, refunded, orphan): the year of `created_at`.

**Year of an insurance**

- Accident: `insurance_season_year(start_date)`. Without a start date it only appears in "Todas".
- RC: the year its transaction was charged; `created_at` when there is none, or it is an import.

**Member of a year**: active and `joined_by(year)`, or holds a completed line with that `payment_year`. It is the rule of the club summaries, plus the deregistered members who paid.

Dates are stored in naive UTC and read in Spain's time, so a charge on 31 December at 23:30 UTC belongs to the next year.

### Real-data matrix (production, read only, 2026-12-29)

| Row | How many | Expected |
|---|---|---|
| Line of payment year 2027 charged in 2026 | 368 (151 accident insurances) | in 2026, not in 2027; its "Año" still says 2027 |
| Line of payment year 2025 charged in 2026 | 13 | in 2026 |
| Line of the in-app import (`import_`, no transaction) | 276, all 2026 | in its payment year |
| Line of the Excel sync (`EXCEL_IMPORT_`) | 904 of 2026, 2 of 2027 | in its payment year |
| Pending or refunded line | none today | by its creation date |
| Accident insurance from 01/10/2025 or 24/11/2025 | 438 | season 2025-26 |
| Accident insurance from 01/10/2026 or 24/11/2026 | 245, 9 annulled | season 2026-27 |
| RC with a transaction, starting 2024, 2025 or 2026 | 32 | year of the transaction |
| RC without a transaction | 434 | year it was created |
| Active member without a join date | 601, created 2023 to 2026 | from the year they were created |
| Deregistered member | 247 | only in the years they paid |
| Biggest club | 190 members | a club admin gets their own members only |

## Public contracts

| Contract | Change |
|---|---|
| `GET /import-export/payments/export` | optional `year` (1900 to 2100) replaces `payment_year`; without it, every line |
| `GET /import-export/insurances/export` | optional `year`; with it and no valid `insurance_type`, 400 "Elige el tipo de seguro para filtrar por año" |
| `GET /import-export/members/export` | optional `year`; the club scope does not change |
| `MemberPaymentRepositoryPort.find_by_member_ids(member_ids)` | new, with its Mongo adapter |
| `GetPaymentsForExportUseCase`, `GetInsurancesForExportUseCase`, `GetMembersForExportUseCase` | new |
| Copy | "Año", "Temporada", "Temporada 2026-27", "Todos", "Todas", "Elige el tipo de seguro para poder elegir el año" |

No change to collections and no migration.

## Phase 1: payments

- [x] `backend/tests/api/test_payments_export_year.py`, one case per payment row of the matrix, plus: charged on 31 December at 23:30 UTC, no year returns every line, a year out of range is refused, a club admin gets 403
- [x] `find_by_member_ids` in the port and the adapter, `LinePayment.imported`, `GetPaymentsForExportUseCase`, router
- [x] The selector leaves "Opciones", offers "Todos" and sends `year`; the file name says the year or "todos"; "Descargar plantilla" sends the current year
- [x] `ImportExportPage.test.tsx`: the selector is in sight, sends the year chosen, "Todos" sends none
- [x] Verify typechecking, linting and tests with the project's verification commands. Fix issues if any.
- [x] STOP. Present the changes and suggest commit messages. Do not continue without explicit approval.

## Phase 2: insurances

- [ ] `backend/tests/api/test_insurances_export_year.py`, one case per insurance row of the matrix, plus: a year without a type is a 400, the status filter still applies
- [ ] `GetInsurancesForExportUseCase` and router, filtering before the members are read
- [ ] "Tipo de seguro" leaves "Opciones"; the selector is "Temporada" or "Año" by type, is cleared when the type changes, and is replaced by the hint without a type
- [ ] Screen tests: the hint, the seasons, the reset
- [ ] Verify typechecking, linting and tests with the project's verification commands. Fix issues if any.
- [ ] STOP. Present the changes and suggest commit messages. Do not continue without explicit approval.

## Phase 3: members

- [ ] `backend/tests/api/test_members_export_year.py`: joined in 2026 is not in 2025 unless they paid 2025, deregistered only in the years paid, a club admin never gets another club's members, no year returns everybody
- [ ] `GetMembersForExportUseCase`, router and selector
- [ ] `docs/domain/payment-cycles.md`: the downloads go by the day charged, the Pagos screen by `payment_year`
- [ ] Verify typechecking, linting and tests with the project's verification commands. Fix issues if any.
- [ ] STOP. Present the changes and suggest commit messages. Do not continue without explicit approval.
