---
name: "Licence expiry notice goes to club admins"
description: "The 30/15/7-day licence expiry notice stops going to each member and goes as one digest per club to its admins with an active account, or to the super admin when the club has none"
created_at: "2026-12-16T13:25:00Z"

created_by:
  tool: "Claude Code"
  model:
    name: "Claude Opus"
    version: "5.5"
    reasoning_effort: "low"

implemented_by:
  - tool: "Claude Code"
    model:
      name: "Claude Opus"
      version: "5.5"
      reasoning_effort: "low"
last_implementation_at: "2026-12-16T13:25:00Z"
has_completed_all_phases: true
---

# Licence expiry notice goes to club admins

## Context

Club admins pay the licences, not the members, yet the daily job emailed every member whose licence expires in 30, 15 or 7 days. Production on 2026-12-16 (read only):

- 439 active licences expire on 2026-12-31. Each run sent about 177 emails: 43 to deregistered members and 3 to members already holding a 2027 licence.
- 54 clubs have a member flagged `club_role=admin`; in 35 of them one admin has no active account (students wrongly flagged admin). The recipient is therefore the **active account** (`User.email`) of an admin member of the club, never `Member.email`.
- The body printed `Tipo: LicenseType.KYU`.

Decisions (user, 2026-12-16): one email per club per notice day; a club with no admin holding an active account sends its digest to the super admin; keep 30, 15 and 7 days.

### Real-data matrix (one test per row)

| Row | Case | Expected |
|---|---|---|
| 1 | Active member, licence expiring in N days | listed in the club digest |
| 2 | Active member without email | listed (the member's email is irrelevant) |
| 3 | Deregistered member (`inactive`) | not listed |
| 4 | Member holding a later licence | not listed |
| 5 | Club with one admin with active account | digest to that account |
| 6 | Club with two admins, one without active account | digest only to the active one |
| 7 | Club with no admin holding an active account | digest to the super admin |
| 8 | Any member | never emailed |

## Public contracts

- **Use case** `SendLicenseExpirationNotificationsUseCase.__init__(license_repository, member_repository, user_repository, club_repository, email_service)`; `execute() -> dict` unchanged in shape, counting one notification per club email; `details` entries carry `club_id`, `licenses` and `days_until_expiry`.
- **Scheduler** `create_notification_scheduler` wires the two new repositories.
- **Spanish copy**: subject `{URGENTE: |AVISO: }{n} licencia(s) de {club} caduca(n) en {d} días`; body greets the club, lists member name, licence number, grade and expiry date, and points to the management panel.
- **Tests**: `test_send_license_expiration_notifications_use_case.py` rewritten with one case per matrix row plus "logs ids, not addresses".

## Phase 1: one digest per club to its admins

- [x] Rewrite the test suite with the matrix rows (RED).
- [x] Group expiring, renewable licences by the member's club; skip deregistered members and members with a later licence.
- [x] Resolve recipients: active accounts linked to admin members of the club; fall back to the active super admin.
- [x] Render the club digest with HTML-escaped names; drop `LicenseType.KYU` from the copy.
- [x] Wire `user_repository` and `club_repository` in the scheduler.
- [x] Verify typechecking, linting and tests with the project's verification commands. Fix issues if any.
- [x] STOP. Present the changes and suggest commit messages. Do not continue without explicit approval.
