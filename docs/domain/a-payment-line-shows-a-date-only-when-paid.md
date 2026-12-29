# 🎯 A payment line shows a date only when it is paid

## 💡 Convention

A member payment line (`member_payments`) has no date of its own. Its paid date and method come from the transaction it points to (`payment_id` → `transactions`), and they are shown only when **both** are completed:

- The line is `completed` **and** its transaction is `COMPLETED`: show "Pagado el {fecha} · {método}".
- The line is `completed` but its transaction has no date, is missing or is not completed: show "Sin fecha de pago".
- The transaction was written by the Excel load (`transaction_id` starts with `EXCEL_IMPORT_`): show "Sin fecha de pago". Its `payment_date` is the day of the load, so read `LinePayment.paid_at` (from `Payment.charged_at`), never `payment_date`. The payments download leaves "Fecha Pago" empty for it.
- The line is not completed: show no paid text at all, even if its transaction completed (one transaction covers many members and concepts).
- A transaction without `payment_method` is an early Redsys payment from before that field existed: the domain default `redsys` is correct, not a guess.

The join lives in `line_payments_for` (`application/use_cases/member_payment/line_payments.py`), shared by the member history and the club list; the router only copies fields.

## 🏆 Benefits

- A refunded or pending payment never reads as "Pagado el …" next to a badge that says otherwise.
- On 2026-12-29 the secretary read an insurance paid in November as paid in June, the day of the load; 906 completed lines carried that false date.
- An admin can check a claimed payment's date before marking a line as paid.

## 👀 Examples

### ✅ Good: gate on both statuses in the use case

```python
paid = parent if parent and line.is_completed and parent.status == PaymentStatus.COMPLETED else None
```

### ❌ Bad: take the transaction date whatever the statuses

```python
paid_at=transactions[p.payment_id].payment_date
paid_at=line_payment.paid.payment_date
```

## 🧐 Real world examples

- [`line_payments.py`](../../backend/src/application/use_cases/member_payment/line_payments.py)
- [`payment-labels.ts`](../../frontend/src/features/club-payments/utils/payment-labels.ts) (`getPaidLabel`)
- [`test_member_payment_history_paid_at.py`](../../backend/tests/api/test_member_payment_history_paid_at.py)

## 🔗 Related agreements

- [The payments page never guesses what is already paid](payments-never-guess-paid-state.md)
- [Payment cycles](payment-cycles.md)
