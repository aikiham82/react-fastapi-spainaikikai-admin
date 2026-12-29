# 🎯 Club admins manage their club's payments

## 💡 Convention

A club admin sees and changes the payments of **their own club** the same way the super admin does for every club: register a manual payment, delete a transaction, edit or delete a member's payment line, mark that line paid or pending, and refund a transaction. The owner decided this on 2026-10-29, knowing a club admin can now mark as paid something the federation never received.

**The amount of a line stays with the super admin.** A club admin's edit answers `403` when `amount` differs from the stored one, and the panel shows the field read-only and does not send it. When a club admin changes a line's type, the line takes that type's current price, as a new manual line would: keeping the amount let a 15 € line become a 70 € title. Moving a line to another year keeps its amount, because prices have no history. Decided by the owner on 2026-11-04, because setting any amount, 0 included, let a club pay less than the price the server charges elsewhere. `POST /payments/initiate` still takes an amount from the caller; it creates no lines or licences.

**A transaction has no edit.** `PUT /payments/{id}` was removed on 2026-11-03: it wrote any status with no lines, licences or invoice behind it, and nothing called it. A transaction's status changes only through its own path: `POST /payments/manual`, `POST /payments/{id}/confirm`, `PUT /payments/{id}/refund` and the Redsys webhook. Amounts are corrected on the lines.

**Except card payments the federation received.** A Redsys payment that is `COMPLETED` or `REFUNDED` (`Payment.is_received_by_card`), and every line inside it, stays with the super admin: a club admin cannot edit, delete (not even with `force`) or refund it (`require_not_received_by_card`, answering "Los pagos con tarjeta solo los modifica la federación"). Each line in the history and club lists carries `received_by_card`, worked out from its transaction whatever the line's own status, and the panel hides Editar/Eliminar for those lines (`useCanChangePaymentLine`).

**Except payments of a member who has moved to another club.** Neither their line nor the whole transaction can be deleted by the old club: it would take back the title and the RC of someone who is no longer theirs. The federation does it.

The backend holds them to their club on every write:

- A transaction is checked by its club (`_require_stored_payment_access` in `payments.py`). A payment line is checked by its member's club **and** its parent transaction's club (`_require_line_access` in `member_payments.py`): a member who moved club keeps lines paid through the old club, and only the super admin changes those.
- A manual payment needs the club to be theirs **and** every assigned member to belong to it (one read of the club's members), so a club admin cannot pay another club's member through their own club.
- An unknown id answers `403` to a club admin, like another club's id, so ids cannot be probed.
- Anyone who is neither super admin nor club admin gets `403`.
- The all-clubs summary stays super admin only.

In the panel, `canManagePayments` / `canEdit` is `isAssociationAdmin() || isClubAdmin()`, and each line goes through `useCanChangePaymentLine`.

## 🏆 Benefits

- The federation no longer has to fix every club's mistake by hand.
- Clubs that pay in cash or by transfer can record it themselves.

## 👀 Examples

### ✅ Good: a write checks the record's club before running

```python
await _require_stored_payment_access(ctx, payment_id, payment_repository, member_repository)
```

### ❌ Bad: check only the role

```python
require_club_admin_ctx(ctx)   # any club admin edits any club's payment
```

## 🧐 Real world examples

- [`payments.py`](../../backend/src/infrastructure/web/routers/payments.py)
- [`member_payments.py`](../../backend/src/infrastructure/web/routers/member_payments.py)
- [`test_club_admin_manages_payments.py`](../../backend/tests/api/test_club_admin_manages_payments.py)

## 🔗 Related agreements

- [Roles and permissions](roles-and-permissions.md)
- [A payment line shows a date only when it is paid](a-payment-line-shows-a-date-only-when-paid.md)
