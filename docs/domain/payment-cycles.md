# 🎯 Payment cycles

## 💡 Convention

There are **two independent payment cycles**. Conflating them is the single most damaging bug this project has had, and it reached production twice.

### 1. Annual licence / cuota

The federation's yearly renewal: `licencia_kyu` or `licencia_dan`, plus the per-club `cuota_club`.

- Signalled by the **"Fecha de envío"** column in the Excel sheet `2026 SIN SUMA CUOTAS`.
- **No send date means the club did not renew**: no licence, no club fee.
- In the 2026 pass only four clubs submitted: Aikido Hanami, Aikimadrid, Dojo Heijoshin, Musubi Azuqueca.

### 2. Seguro de accidentes + seguro RC

A **separate** cycle running from 1 October to 30 September.

- An insurance paid for payment year N is valid from **1 October N-1 to 30 September N**: the 2026 payment covers 1 October 2025 to 30 September 2026.
- An insurance paid **in the app** covers the season in force on the day it is paid, whatever year the form says: a payment on 2 October 2026 covers 1 October 2026 to 30 September 2027. The form has a single year for licence and insurance, so taking the year literally gave a club paying in autumn an insurance that was already over. The Excel import keeps the payment-year mapping.
- An insurance paid from October to December belongs to **payment year N+1**, the year its season ends (decided 2026-10-20). Duplicate checks compare by payment year, so recording an autumn renewal as year N clashes with the previous season's payment of year N and blocks the renewal: a club renewing on 20 October 2026 got a 400 because the June 2026 insurance, already expired, was "year 2026".
- So an insurance **member payment** records the year of its season, `insurance_season_year(paid_at)`, never the form year; licences and club fee keep the form year. Duplicate checks and paid marks look insurances up by the season in force today (`find_completed_member_payments` in [`completed_member_payments.py`](../../backend/src/application/use_cases/payment/completed_member_payments.py)). The annual payment form proposes N+1 from October to December (`defaultPaymentYear`), and still offers N-1..N+1 for late licences.
- The **Pagos screen keeps payment years literal**: year N shows every payment of payment year N, licences and insurances alike. It opens on the calendar year, offers up to `defaultPaymentYear`, labels each year with its insurance season, and from October points to N+1 where the autumn payments live. Two attempts to show the season in force inside the current year failed review on 2026-10-25: opening on N+1 marked licences still in force as unpaid and emptied the grade groups; reading next season's insurances into year N hid the season that had just ended from every view, counted one insurance in two years and made an insurance registered by hand look unpaid.
- **The Excel downloads go by the day the money was charged, not by the payment year** (decided 2026-12-29). In December 2026 the autumn insurances were payment year 2027, a year the selector did not offer, so the secretary could not download them. "Pagos" takes the calendar year of the charge (`charged_year` in [`line_payments.py`](../../backend/src/application/use_cases/member_payment/line_payments.py)), in Spain's time ([`spain_time.py`](../../backend/src/domain/spain_time.py)); the RC insurance too, and accident insurance takes its season ([`get_insurances_for_export_use_case.py`](../../backend/src/application/use_cases/insurance/get_insurances_for_export_use_case.py)). Imported lines have no real charge day (`payment_date` is the day of the import), so in "Pagos" they keep their payment year and an imported RC goes by the day it was created. Payments of a deregistered club are left out. The totals of a download therefore differ from those of the Pagos screen for the same year. Members of a year follow [the join date rule](member-join-date.md), plus the deregistered ones who paid it.
- **Every screen names a period the same way: `Temporada {N-1}-{NN} · licencias N`** (`seasonLabel` in [`defaultPaymentYear.ts`](../../frontend/src/core/utils/defaultPaymentYear.ts)), so a director can tell which one each screen shows. Historial opens on the year whose licences are in force and, from October, points to "Ya hay pagos de la temporada N+1"; Pendientes, Inicio ("Temporada N+1 pagada", counted by the backend with `insurance_season_year(now)`) and the Clubs list ("con licencia N+1", "Cuota N+1 pendiente") show the season being paid and say its year. "Temporada" alone, without the licence year, is not enough: licences of year N run January to December, insurances October to September. On 2026-10-27 the screens disagreed (Pendientes 2026-27, Historial "Pagos del año 2026 · seguros 2025-26", Inicio 2026) and directors could not tell what was paid; opening Historial on N+1 was tried again and reverted for the reason above.
- **A licence is the payment of one specific year.** "Renovar" on a licence or insurance row never pays the year of that row: it pays the season being paid today, names it on the button ("Renovar 2027" for a licence, "Renovar 2026-27" for an insurance) and sends that exact year (`/payments?renovar=<member>&que=licencia|accidentes|rc&anio=N`). A member can hold 2026 without 2025 (a year off, or new that year); paying a past year is done from Pendientes with "Otra temporada". An insurance row offers it only when the member holds no later insurance of that type (`renewed_insurance_ids`), computed before the list filters so "Caducado" does not hide the newer row: on 2026-11-04 an expired row offered "Renovar 2026-27" right above the 2026-27 insurance already in force.
- The window is computed in one place, `insurance_season` in [`backend/src/domain/entities/insurance.py`](../../backend/src/domain/entities/insurance.py). Never write a calendar year into an insurance.
- Paid independently of the annual renewal and **not** gated on the send date.
- The authoritative coverage list is the sheet **"Seguro de accidentes APP"**.
- A club can hold valid insurance while never having renewed the annual licence.

### Insurance is optional for members

A member with the licence paid (or a title, which counts as one) **is paid and "Al día"**, whether or not they hold insurance. Summaries count `members_with_license`; `members_with_insurance` is information, and a missing insurance is shown as a fact ("Sin seguro"), never as a debt. Until November 2026 the club Historial required both and printed "1 de 10 pagados" for ten members with their licence paid.

Pendientes is the exception on purpose: it lists what can still be bought, so a member with the licence paid keeps the insurance tick chips. "Al día" there means nothing is left to buy.

The same reading applies elsewhere: without a payment type, the unpaid list means "no licence or title paid", so an insurance or a club fee alone does not take a member off it. A missing licence is amber on every screen. The member status endpoint lists every type because it does not know the member's grade, so the dialog shows only the licence paid, or one line "Sin licencia pagada en {year}", naming the year because a member may have paid only N+1 from October; showing the others as unpaid painted Dan and titles as debts for a Kyu member.

### A title includes the RC insurance

A completed `titulo_shidoin` or `titulo_fukushidoin` line of year N covers the RC insurance of season N (`MemberPayment.covered_types`), wherever paid status is derived: summaries, member status, unpaid lists, prefill and the duplicate check when a payment starts. Since the form proposes N+1 from October, a title and its RC land in the same year. Moving a title line to another year also moves the RC insurance it generated, unless that season is already covered by another one. An instructor who already paid the season's RC apart and still owes the title sees "El seguro RC de esta temporada ya está pagado" in Pendientes, not "Licencia Shidoin incluye el seguro RC", the line every other instructor sees: it names the licence as the chip does, because "título" appears nowhere else on the row. Since the title is how an instructor pays the RC, "Renovar" on an instructor's RC row ticks the pending title; on 2026-11-04 it answered "no tiene nada pendiente" to 51 instructors with an expired RC and the title unpaid.

### Every completed payment generates its licences and insurance

Whatever the channel, a payment that completes calls [`GenerateLicensesAndInsuranceFromPaymentUseCase`](../../backend/src/application/use_cases/payment/generate_licenses_and_insurance_from_payment_use_case.py) with its member lines: it creates or renews the `License`, creates the season `Insurance`, and adds the RC a title includes. Today the Redsys webhook and the manual payment (`RegisterManualPaymentUseCase`) both do. A new payment path that skips it records the payment but leaves the member on "Sin licencia": until October 2026 the manual payment did exactly that.

### Deleting a payment takes back what it gave

A title or an insurance lasts while a completed line pays for it. Deleting that line, or its whole transaction, takes it back (`take_back_what_it_gave`, decided by the owner on 2026-12-29):

- One rule sets the date, on deleting a line and on moving it to another year (`follow_the_payments`): a licence expires on the later of **the date it had before any payment** (`expiration_before_payments`) and **the last year a completed line still pays for**. Adjusting the date step by step instead gave years away or cut paid ones, depending on the order.
- A title that payments **renewed** stays, with that date. Licences renewed before 2026-12-29 did not keep the date they had: it is taken as 31 December of the year before the first one paid.
- A title that payments **gave** (`title_given_by_payment`) goes with the last of them. A licence that is only the title is annulled, and its member pays again like one without licence; one with a grade keeps the grade. Paying an annulled one again starts over: it lasts until the date just paid.
- A date or a title the federation sets by hand no longer depends on payments: deleting them does not take it back.
- The insurance that came from that payment is annulled, the RC of a title included.
- If another completed line still pays for the same thing, it is kept and tied to that other payment. A Fukushidoin line does not pay for a Shidoin the member also holds. An imported title line does not shelter an RC of another payment: its creation date is the day of the import, not the day it was paid.

It is taken back **before** the line is deleted: a failure half way leaves a payment to delete again, never a title nobody paid for. Changes to payment lines run one at a time (`one_change_at_a_time`), or two lines deleted at once would each take the other for the one that still pays. That lock lives in the process: the API runs a single worker, and with more it has to move to the database.

A kyu or dan licence is the exception: it stays in force until its date and shows as unpaid, agreed with the secretary on 2026-11-24. Refunding a payment, marking a line as pending or changing its type takes nothing back yet. A title removed by paying a grade does not return when that grade payment is deleted: only the federation gives it back.

### A kyu member passes to dan by paying Licencia Dan

The grade lives on the member's licence and only a super admin may edit a licence. A club reflects a promotion by choosing "Licencia Dan" for a kyu member in Pendientes: a member without licence chooses Kyu, Kyu infantil or Dan, and also Fukushidoin or Shidoin when they have a DNI; an adult kyu only Kyu or Dan (never the cheaper child licence); a child kyu only Kyu infantil or Dan; a dan has no choice; an instructor keeps the title (the default) or goes back to their own grade: Dan, or Kyu / Kyu infantil by age. When that payment completes, the member's own kyu licence becomes "1º Dan" (same number and age category) and is renewed; no second licence is created. It is promoted only when the member holds no dan licence at all and the kyu licence has no instructor category: anything else is left for the federation to correct by editing the licence, as is a different dan number.

The server enforces these choices for a club admin (`payable_licence_items`), when paying by card, registering a manual payment or changing a line's type: until November 2026 they lived only in the browser, so a direct request could pay a kyu licence for an instructor or create a Shidoin licence for a kyu. It decides as the screen does (`_build_license_summary`): among the active licences a title wins. A super admin is not checked, because the federation names instructors. A member holding no licence at all and identified by DNI may be paid any licence or title (without a DNI only Kyu, Kyu infantil or Dan: the DNI is unique, so a club cannot register again someone who already holds a kyu licence and make them an instructor), since a club that registers a new member who is already an instructor elsewhere has nobody else to pay it (Kotodama, 2026-11-20): the title creates a Dan licence with that instructor category and covers the season's RC, so the screen drops the RC chip as soon as a title is chosen and never charges it twice. A member who already holds a kyu or dan licence still gets a first title only from a super admin.

**Paying the grade of an instructor takes the title away** (decided 2026-12-28). A club could only pay the title, although titles came from legacy data and 63 of the 103 holders had never paid one, so it needed the federation to edit the licence first. A **new** payment therefore also accepts the member's own grade (`payable_licence_items_for_new_payment`). When it completes, the grade licence is renewed with its number, a licence that also held the title loses it, and a licence that is only a title is annulled: a title does not lapse alone, since an expired licence stays `active` until something clears it. The RC the title included is then charged apart. Only the federation can give the title back; deleting the payment does not. These limits keep it honest:

- **A paid title is never lost.** A club cannot pay a title and a grade together, nor the grade of a year when the title of that year or a later one is paid (in December both years are on sale). A title and a grade of the same year also count as one licence for the card payment in progress. If the money of a grade arrives anyway, the title stays and the log asks for a review by hand (`paid_titles.py`).
- **Only the title the payer saw goes.** A title that had already expired on another licence is not shown by the screen, so paying the grade leaves it alone. An annulled title never speaks for the member again (`current_licences`).
- **A club changes a paid title line only to the other title**, even after the title is gone: a 70 € title would become a 20 € Dan and keep its RC, directly or through a third type. Other type changes keep the narrower rule (`payable_licence_items_for_year`).
- **The RC of a title runs from the day it was paid**, so a 2026 title paid in November 2026 covers the season until September 2027, and the 2027 screen shows that RC as paid (`find_completed_member_payments`).
- A past year is history and never removes a title. A super admin who registers both in one payment keeps both.

A year before the current one also accepts any grade licence (`payable_licence_items_for_year`), because a member may have held another grade then: someone who is Dan today can have Kyu of 2024 recorded. Titles stay limited to the one held today, or a past year would create a false instructor. Such a line is history: when the member already holds any licence it creates none (a title still does) and promotes nobody to 1º Dan, since it used to add a `LIC-2024-…` Kyu next to their Dan, and that Kyu, once it was the latest licence of someone whose Dan had expired, opened the cheap licence for the current year. Moving a line into or out of the current or a later year is judged by the year it lands in, so a past Kyu cannot be carried into today and a current title cannot be carried into a year its member did not hold it; moving it between past years is not checked. The price of this choice, accepted on 2026-11-04: a club can record the cheaper licence for a past year.

### Paid status comes from payments, never from entities

`license_paid` and `insurance_paid` derive **only** from completed `MemberPayment` records for the year (`is_license_payment` / `is_insurance_payment`). The federation `License` entity is used **only** for `grade_group` classification.

A `License` entity can exist with no payment behind it, because licences are bulk-imported from the federation with `last_payment_id = null`. Inferring payment from its existence marks unpaid members as paid.

So a "paid" tick is never a flag. On the super admin's "Estado de socios" board (`GET /members/status-board`, decided with the secretary on 2026-11-24), ticking "Licencia N pagada" opens the manual payment with that member and the licence they hold pre-ticked (`licence_item`, from `payable_licence_items`), and unticking deletes that completed line (see *Deleting a payment takes back what it gave*). The board shows a licence in force without a payment in amber instead of hiding the gap: 226 licences in production were in force with no 2026 payment, because the secretary had moved their dates. A title paid that year counts as the licence paid; when a member has both lines, the licence line is the one unticked.

The other ticks of that board follow the same rule (2026-11-24): each runs an action the panel already had. "Miembro" deregisters or reactivates. "Accidentes" and "RC" act on the insurance whose dates cover today (`insurance_within_its_dates`): a tick without one opens the manual payment with that insurance, recorded in the season being paid whatever year the board shows; an untick annuls it; a tick on an annulled one reactivates it, because its payment line still exists and a second line for the season would be refused. When that payment was deleted, the annulled insurance is not offered and the tick opens the payment. A season already paid without an insurance in its dates is locked and sent to Seguros, and an instructor's RC is locked because the title pays it.

## 🏆 Benefits

- Clubs are billed and displayed according to what they actually paid.
- The two cycles can be reconciled separately, which is how the federation actually operates.
- Deriving status from payments means one source of truth for the Pagos screen.

## 👀 Examples

### ✅ Good: status from completed payments

```python
license_paid = any(
    payment.is_license_payment and payment.is_completed
    for payment in payments_for_year
)
```

### ❌ Bad: status from the licence entity

```python
license_paid = license is not None and license.expiration_date >= end_of_year
```

This is the Muzen Dojo bug of June 2026: about 19 members who had paid only the 15 € `seguro_accidentes` showed "Licencia ✓". Their 2026 licences had been imported from the federation in late 2025 with no associated payment. The overlap between insurance payers and licence holders made it look like insurance was marking licences paid; it was coincidence, and no such coupling exists in the code.

### ❌ Bad: gating both cycles on the send date

The Excel importer originally created `status: "completed"` payments for every roster member, making around 20 clubs appear up to date for 2026. The first correction then over-swung and deleted the insurance payments too, which were legitimate. Both directions were wrong for the same reason: the cycles were treated as one.

## 🧐 Real world examples

- [`backend/src/application/use_cases/member_payment/get_club_payment_summary_use_case.py`](../../backend/src/application/use_cases/member_payment/get_club_payment_summary_use_case.py): the authoritative derivation.
- [`backend/scripts/sync/planner.py`](../../backend/scripts/sync/planner.py): `_append_dependent_actions` gates licence and cuota on `fee.send_date`; insurance is emitted regardless.
- [`backend/scripts/sync/writer.py`](../../backend/scripts/sync/writer.py): adds `cuota_club` and the club fee only for submitted clubs.
- [`backend/scripts/sync/constants.py`](../../backend/scripts/sync/constants.py): standard amounts (kyu cuota 15, seguro accidentes 15; dan cuota varies and is never guessed).
- [`backend/tests/scripts/`](../../backend/tests/scripts): `test_planner.py`, `test_excel_loader.py`.

Re-running the importer (idempotent upserts), from `backend/` with `PYTHONPATH=.`:

```bash
python -m scripts.sync_excel_to_prod --excel <file> --env-file .env.production --execute
```

## 🔗 Related agreements

- [`data-model.md`](data-model.md)
- [`../architecture/backend-hexagonal.md`](../architecture/backend-hexagonal.md)
