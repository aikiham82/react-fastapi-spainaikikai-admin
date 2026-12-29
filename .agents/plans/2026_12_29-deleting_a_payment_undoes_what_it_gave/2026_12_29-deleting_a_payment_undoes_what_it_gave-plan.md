---
name: "Deleting a payment undoes what it gave"
description: "Deleting a paid title or insurance line takes back the title and the insurance it granted, and only the federation creates, edits or deletes insurances by hand"
created_at: "2026-12-29T09:00:00Z"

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
last_implementation_at: "2026-12-29T10:00:00Z"
has_completed_all_phases: true
---

# Deleting a payment undoes what it gave

## Goal
Two holes let a club keep something it did not pay for:

1. Deleting a paid title line, or its whole transaction, leaves the title and the RC in force.
2. `POST /insurances` and `PUT /insurances/{id}` let a club admin create or reshape an insurance in force with no payment.

**Out of scope (owner, 2026-12-29):** Kyu and Dan licences keep today's rule (in force until their date, shown as unpaid, agreed with the secretary on 2026-11-24); refunding a payment and marking a line as pending; giving back a title that a Dan payment removed; the 3 licences and 3 insurances already in production without their payment.

## Context: real cases (production, 2026-12-28)

| Title licences last touched by a payment | Count |
|---|---|
| Renewed by the payment, grade and title | 15 |
| Created by the payment, title only | 6 |
| Created by the payment, grade and title | 2 |

Insurances created by a payment: 163 accident, 25 RC. Eight annulled insurances have no payment behind them.

## Rules

| Deleted line | Result |
|---|---|
| Title that renewed a licence | The title stays and expires on 31 December of the year before the line's |
| Title that created the licence | The title goes; a licence that is only the title is annulled |
| Title, with another completed title line for that year or a later one | Kept, now tied to that other payment |
| Title already renewed by a later payment | Untouched |
| Title or insurance line whose insurance came from that payment | Annulled, unless another completed line covers that type and season; then it is tied to that payment |
| Anything else | Untouched |

What was granted is taken back **before** the line is deleted, so a failure half way leaves a payment to delete again and never a title without one.

## Public contracts

**Use cases**
- New `take_back_what_it_gave(line, member_payments, licences, insurances)` in `use_cases/payment/`.
- `DeleteMemberPaymentUseCase` and `DeletePaymentUseCase` receive the licence and insurance repositories. Same `execute`.

**Domain**
- New `License.give_up_title()`: annuls a title-only licence, else drops the title.

**HTTP**
- `DELETE /member-payments/{id}` and `DELETE /payments/{id}`: same request and response.
- `POST`, `PUT` and `DELETE /insurances`: `403` for a club admin.
- `GET /members/status-board`: an annulled insurance whose payment was deleted is no longer reported in `*_insurance_id`, so ticking it opens a payment instead of reactivating it for free.

**Spanish copy**
- Deleting a title: "Si este pago le dio el título, lo perderá; si solo lo renovó, volverá a vencer el 31/12 del año anterior. El seguro RC incluido se anulará."
- Deleting an insurance: "El seguro que se dio de alta con este pago se anulará."

## Phase 1: deleting a payment takes back the title and the insurance

- [x] Tests of every row in *Rules*, for a line and for a whole transaction
- [x] `take_back_what_it_gave`, wired into both use cases and `dependencies.py`
- [x] Status board: an annulled insurance without its payment is paid again, not reactivated
- [x] Confirmation copy in the club payments, the member history and the status board, with tests
- [x] `docs/domain/payment-cycles.md`
- [x] Verify typechecking, linting and tests. Fix issues if any
- [x] STOP. Present the changes and suggest commit messages. Do not continue without explicit approval

## Phase 2: only the federation writes insurances by hand

- [x] Tests: a club admin gets `403` on create, edit and delete, and still reads its own
- [x] `require_super_admin` on the three routes
- [x] The club admin loses `create` and `update` on `insurance` in `usePermissions`, with tests; "Renovar" stays
- [x] `docs/domain/roles-and-permissions.md`
- [x] Verify typechecking, linting and tests. Fix issues if any
- [x] STOP. Present the changes and suggest commit messages. Do not continue without explicit approval

## Next step
All phases are complete.

## Changes after the code review (2026-12-29)

The review replayed real payment histories and found five that still ended with a title or an insurance nobody pays for. The rule stays the same; what changes is how it is known:

- "Expires the year before" became "expires when it did before being paid". The licence now keeps `expiration_before_payments` and `title_given_by_payment`; no migration, older licences fall back to the year before.
- Paying an annulled title again starts over instead of recovering its old date.
- A line only pays for the title it names, and moving a title line to another year moves its licence whatever its `license_type`. A line cannot be moved beyond next year.
- The status board offers an annulled insurance only when a line of its own kind still pays for it, and warns by the type of the line deleted (`license_payment_type`).
- A line the repository could not delete is an error instead of a silent 204.

## Changes after QA (2026-12-29)

Security QA answered NO SHIP: the date was adjusted step by step, so some orders of paying, moving and deleting still gave a year away and others cut a paid one. It is now recomputed by one rule, shared by deleting and moving a line: the later of the date it had before any payment and the last year still paid.

- A date or title set by the federation is kept whatever payments are deleted.
- A member whose only licence is an annulled title pays like one without licence, so a mistaken title can be corrected.
- A club cannot delete a whole transaction once one of its members is in another club, as already happened with a single line.
- Changes to payment lines run one at a time.
- The rule is checked with random histories of paying, moving and deleting (100 for each starting point): the hand-picked cases had missed moving a line that was not the last one paid.
- The status board and the payment screen offer nothing pre-ticked from an annulled title or an annulled insurance.
- Screens: air beside "Renovar", and every place that deletes a kyu or dan payment says the licence stays in force.

Both holes closed with [Codely](https://codely.com) AI tooling. 🔐 < ↩️ < 🧾
