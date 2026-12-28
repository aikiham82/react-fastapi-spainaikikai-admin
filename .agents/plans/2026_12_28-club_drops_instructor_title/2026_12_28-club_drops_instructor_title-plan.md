---
name: "A club pays the grade licence of a member who holds a title"
description: "In Pendientes a club may pay a Shidoin or Fukushidoin holder their own grade licence instead of the title; when that payment completes the title is removed"
created_at: "2026-12-28T15:00:00Z"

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
last_implementation_at: "2026-12-28T15:45:00Z"
has_completed_all_phases: true
---

# A club pays the grade licence of a member who holds a title

## Goal
In Pagos › Pendientes, a member with a title can be paid **that title (default)** or **their own grade licence**: Dan, or Kyu / Kyu infantil by age. Paying the grade renews it, keeps its number and removes the title.

**Out of scope:** Dan → title, changing the type of an existing payment line, production data changes.

## Decisions (owner, 2026-12-28)

- Only from title to grade: naming an instructor stays with the federation.
- The title is removed when the payment completes, even some days before the year ends; the screen says so.
- Two phases, released together.

## Findings that shape the design
- **`payable_licence_items` must stay as it is.** Two other callers rely on it:
  - The status board takes a single item from it (`members.py`, `_licence_item`).
  - `PUT /member-payments/{id}` uses it through the guard. Widening it would let a club turn a paid 70 € title line into a 20 € Dan and keep both the title and the RC.
- **Titles are stored in several shapes** (production, 103 active members):

| Current licences | Members |
|---|---|
| One dan licence with the title | 75 |
| Kyu licence with a title | 12 |
| Dan + another dan licence with the title | 8 |
| Dan + a licence whose grade text is only the title | 6 |
| Two or more licences with a title | 2 |

- **Titles do not lapse by themselves:** 39 title licences expired on 2025-12-31 and are still `active`. They must be cleared explicitly.

## Public contracts

**Domain, `license.py`**
- New `payable_licence_items_for_new_payment(licences, birth_date, today, payment_year, identified=False) -> frozenset`: the result of `payable_licence_items_for_year`, plus the member's own grade item when they hold a title.
- New `License.drop_title()`: sets `instructor_category` to `none` and `license_type` to the grade. A title-only grade text becomes "Dan" or "Kyu".

**Guard, `refuse_licences_that_do_not_fit.py`**
- It receives the rule to apply. `POST /payments/annual/initiate` and `POST /payments/manual` use the new one; the line edit keeps the current one.
- For new payments by a club, it also refuses:
  - a title and a grade for the same member in one request;
  - a grade when that member's title is already paid for that year.

**HTTP and MongoDB:** no new endpoints, DTOs or fields.

**Spanish copy**
- Under the row, when the grade is chosen: `Al pagar Licencia Dan dejará de constar como Shidoin. Solo la Federación puede volver a ponerlo.` (labels vary)
- Refusal: `{nombre} ya tiene pagado {título} de {año}`
- Refusal: `{nombre} no puede pagar a la vez un título y una licencia de grado`

## Phase 1: one licence holding grade and title

**Backend**
1. Add the domain rule and `drop_title()`.
2. Wire the guard into both payment endpoints, including the two refusals.
3. In `GenerateLicensesFromPaymentUseCase`, when a grade is paid for the current or a later year and the member holds a title, renew that same licence without the title. Past years stay history and never remove one.

**Frontend, `payment-checklist.ts` and `PaymentChecklist.tsx`**
1. `licenceChoicesOf` returns `[title, own grade]` for title holders. The existing select then appears.
2. Remove `offersRc`; whether RC is offered depends on the licence chosen. `rcPaid` means only "RC paid", and `isUpToDate` accepts a title as covering RC.
3. Choosing the grade shows the RC chip unticked, since insurance is optional. Going back to the title removes it.
4. Show the warning copy.

**Tests (write first)**
- Domain: Shidoin and Fukushidoin with Dan, adult kyu and child kyu; Dan without a title still gets only `dan`; existing `payable_licence_items` cases unchanged.
- Generation: "3º Dan" + Shidoin paying Dan gives one licence, "3º Dan", no title, expiring 2027-12-31, and none created. Paying a past year keeps the title.
- API (`test_club_admin_licence_must_fit.py`): Dan accepted by card and manually; Dan → Shidoin refused; both refusals; changing a title line to Dan still refused.
- Frontend: title is the default; choosing Dan updates counts, total and RC; "Marcar todo lo pendiente" keeps the choice; "Renovar" on RC still ticks the title; an unfinished payment with Dan is resumed.

- [x] Verify typechecking, linting and tests with the project's verification commands. Fix issues if any.
- [x] STOP. Present the changes and suggest commit messages. Do not continue without explicit approval.

Suggested commit: `✨ feat(payments): a club pays the grade licence of a member with a title`

## Phase 2: members with several licences

1. Renew the licence chosen by `grade_licence_among`, among the non-annulled ones of the paid grade.
2. On the other non-annulled licences, annul those that are only a title and call `drop_title()` on those that also hold a grade.
3. Do this before the "licence already exists for this year" early exit, so a repeated webhook gives the same result.
4. Update `payment-cycles.md` and `a-club-changes-the-grade-number-not-the-kind.md`.

**Tests**
- Each multi-licence shape in the table ends with one renewed grade and no current title.
- Running the generation twice changes nothing more.
- Annulled licences are untouched.
- A title registered in the same payment as the grade (super admin only) is kept.
- The status board then proposes `dan`.

- [x] Verify typechecking, linting and tests with the project's verification commands. Fix issues if any.
- [x] STOP. Present the changes and suggest commit messages. Do not continue without explicit approval.

Suggested commit: `🐛 fix(licenses): paying a grade clears a title held on another licence`

## Verification
Run the independent suites at the same time:

```bash
(cd backend && poetry run pytest) & (cd frontend && npm run lint) & (cd frontend && npm run build) & (cd frontend && npm run test) & wait
```

Check each exit status. Then test in the browser with invented data as club admin: Shidoin → Dan with and without RC, back to Shidoin, and a kyu holder with a title.

## Risks
- **Lower income:** 70 € becomes 20 €, or 55 € with RC. The federation asked for this.
- **Not reversible by the club:** deleting the payment does not restore the title. The warning says who can.
- **Also applies to the super admin:** paying Dan for a title holder will remove the title; today it adds a second licence.

## Release
Ship both phases together. Merge, push and deploy each need the owner's OK. Confirm it is live before telling Guille.
