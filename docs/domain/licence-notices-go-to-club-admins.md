# 🎯 Licence expiry notices go to club admins, one digest per club

## 💡 Convention

Club admins pay the licences, so the daily 30/15/7-day expiry notice never emails a member. Each notice day, each club with expiring licences gets **one** email listing them (member, licence number, grade, expiry date).

- **Recipients** are the active accounts (`User.email`) linked to an active member with `club_role=admin` in that club. A member's own email is never used: many members flagged admin are students with no account.
- **No reachable admin** (none with an active account, or a member without club): the digest goes to the active super admin.
- **Left out:** deregistered members, and members holding a later **active** licence (already renewed). A later revoked or pending licence is not a renewal.
- An email the service did not deliver (`send_email` returned `False`) is a failure, not a send.

## 🏆 Benefits

- 2026-12-16: a club admin forwarded a «Tu licencia federativa caduca en 15 días» email that reached members. Each run sent about 177 emails, 43 to deregistered members and 3 to members already renewed for 2027, while 221 members without email were never announced to anyone. The digest sends about 27 emails, all to people who can renew.

## 👀 Examples

### ✅ Good: the recipient is the admin's account

```python
member = members.get(user.member_id)
if user.is_active and member and member.is_club_admin and member.is_active:
    admin_emails[member.club_id].append(user.email)
```

### ❌ Bad: the recipient is the licence holder

```python
member = await self.member_repository.find_by_id(license.member_id)
await self.email_service.send_email(EmailMessage(to=[member.email], ...))
```

## 🧐 Real world examples

- [`send_license_expiration_notifications_use_case.py`](../../backend/src/application/use_cases/notification/send_license_expiration_notifications_use_case.py)
- [`test_send_license_expiration_notifications_use_case.py`](../../backend/tests/application/use_cases/notification/test_send_license_expiration_notifications_use_case.py)

## 🔗 Related agreements

- [Roles and permissions](roles-and-permissions.md)
- [Club admins manage their club's payments](club-admins-manage-their-clubs-payments.md)
