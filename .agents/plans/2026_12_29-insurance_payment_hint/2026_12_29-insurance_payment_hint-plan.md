---
name: "Tell clubs that paying creates the insurance"
description: "Seguros tells a club admin that an insurance is created by paying it, also for a new member, with a link to Pagos"
created_at: "2026-12-29T18:30:00Z"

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
last_implementation_at: "2026-12-29T18:50:00Z"
has_completed_all_phases: true
---

# Tell clubs that paying creates the insurance

## Goal

A club admin on Seguros sees that insurances are created by paying them, with a link to Pagos › Pendientes.

## Context

- Since `dceff6d` only the federation creates an insurance by hand. The secretary understood that a club can only renew, and asked to let clubs create the accident insurance of a new member.
- They already can: Pendientes offers "Accidentes" for every active member without that season paid, whether or not they ever had one (`pendingInsuranceOf` in `payment-checklist.ts`), and the payment creates the insurance (`generate_insurance_from_payment_use_case.py`).
- Licencias already carries this hint for licences (`LicenseList.tsx`). Seguros does not.

### Cases

| Case | What the club admin sees |
|---|---|
| Club with insurances | the hint under the toolbar |
| Club with no insurances | the hint inside the empty state, once |
| Filters or search match nothing | the hint under the toolbar and "Quitar filtros" |
| Super admin, any of the above | no hint, "Nuevo seguro" as before |

## Out of scope

- `POST`, `PUT` and `DELETE` of `/insurances` stay super admin only.
- No change to endpoints, use cases, collections or `usePermissions.ts`.

## Contracts

Spanish copy, shown only to whoever cannot create insurances:

- Under the toolbar: "Los seguros se crean al pagarlos, también los de miembros nuevos." and the link "Ir a pagar" to `/payments`.
- Empty list: title "Todavía no hay seguros" unchanged, the same sentence as description and the same link as action.

Test suite: `frontend/src/features/insurance/components/__tests__/InsuranceList.test.tsx`.

## Phase 1: the hint on Seguros

- [x] Failing tests: club admin with insurances, club admin without insurances, super admin with and without insurances
- [x] `InsuranceList.tsx`: the hint with `TextLink`, under the toolbar and in the empty state
- [x] Verify typechecking, linting and tests: `npm run lint && npm run build && npm run test` in `frontend/`, `poetry run pytest` in `backend/`. Fix issues if any
- [x] STOP. Present the changes and suggest commit messages. Do not continue without explicit approval
