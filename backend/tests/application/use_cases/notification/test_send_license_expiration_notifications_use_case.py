"""Tests for SendLicenseExpirationNotificationsUseCase."""

import logging
from datetime import datetime, timedelta
from unittest.mock import AsyncMock

import pytest

from src.application.use_cases.notification.send_license_expiration_notifications_use_case import (
    SendLicenseExpirationNotificationsUseCase,
)
from src.domain.entities.club import Club
from src.domain.entities.license import License, LicenseStatus
from src.domain.entities.member import ClubRole, Member, MemberStatus
from src.domain.entities.user import GlobalRole, User

IN_SEVEN_DAYS = datetime.utcnow() + timedelta(days=7)
CLUB = Club(id="club-1", name="Dojo Example")


def _license(member_id, expiration_date=IN_SEVEN_DAYS, status=LicenseStatus.ACTIVE, license_id=None):
    return License(
        id=license_id or f"lic-{member_id}",
        license_number=f"LIC-{member_id}",
        member_id=member_id,
        grade="1 kyu",
        status=status,
        expiration_date=expiration_date,
    )


def _member(member_id, club_id="club-1", status=MemberStatus.ACTIVE, role=ClubRole.MEMBER, email=""):
    return Member(
        id=member_id, first_name=f"Name-{member_id}", last_name="Example",
        club_id=club_id, status=status, club_role=role, email=email,
    )


def _user(user_id, member_id=None, active=True, role=GlobalRole.USER):
    return User(
        id=user_id, email=f"{user_id}@example.com", username=user_id,
        member_id=member_id, is_active=active, global_role=role,
    )


SUPER_ADMIN = _user("super", role=GlobalRole.SUPER_ADMIN)


def _use_case(licenses, members, users, clubs=(CLUB,)):
    license_repository = AsyncMock()
    license_repository.find_all.return_value = list(licenses)
    member_repository = AsyncMock()
    member_repository.find_all.return_value = list(members)
    user_repository = AsyncMock()
    user_repository.find_all.return_value = list(users)
    club_repository = AsyncMock()
    club_repository.find_all.return_value = list(clubs)
    email_service = AsyncMock()
    use_case = SendLicenseExpirationNotificationsUseCase(
        license_repository, member_repository, user_repository, club_repository, email_service
    )
    return use_case, email_service


def _sent(email_service):
    return [call.args[0] for call in email_service.send_email.await_args_list]


@pytest.mark.unit
@pytest.mark.asyncio
class TestSendLicenseExpirationNotificationsUseCase:

    async def test_one_digest_per_club_lists_every_expiring_member(self):
        members = [_member("m1", email="m1@example.com"), _member("m2"), _member("admin", role=ClubRole.ADMIN)]
        use_case, email_service = _use_case(
            [_license("m1"), _license("m2")], members, [_user("u-admin", "admin"), SUPER_ADMIN]
        )

        result = await use_case.execute()

        assert result["errors"] == []
        assert result["notifications_sent"] == 1
        [email] = _sent(email_service)
        assert email.to == ["u-admin@example.com"]
        assert "Name-m1" in email.body_html and "Name-m2" in email.body_html
        assert "Dojo Example" in email.subject
        assert IN_SEVEN_DAYS.strftime("%d/%m/%Y") in email.body_html
        assert "LicenseType" not in email.body_html

    async def test_never_emails_the_member(self):
        members = [_member("m1", email="m1@example.com"), _member("admin", role=ClubRole.ADMIN)]
        use_case, email_service = _use_case([_license("m1")], members, [_user("u-admin", "admin")])

        await use_case.execute()

        assert all("m1@example.com" not in email.to for email in _sent(email_service))

    async def test_skips_deregistered_members(self):
        members = [_member("gone", status=MemberStatus.INACTIVE), _member("admin", role=ClubRole.ADMIN)]
        use_case, email_service = _use_case([_license("gone")], members, [_user("u-admin", "admin")])

        result = await use_case.execute()

        assert result["notifications_sent"] == 0
        email_service.send_email.assert_not_awaited()

    async def test_skips_members_holding_a_later_licence(self):
        later = _license("m1", expiration_date=IN_SEVEN_DAYS + timedelta(days=365), license_id="lic-next")
        members = [_member("m1"), _member("admin", role=ClubRole.ADMIN)]
        use_case, email_service = _use_case([_license("m1"), later], members, [_user("u-admin", "admin")])

        result = await use_case.execute()

        assert result["notifications_sent"] == 0
        email_service.send_email.assert_not_awaited()

    async def test_skips_licences_without_expiration_or_not_active(self):
        members = [_member("m1"), _member("admin", role=ClubRole.ADMIN)]
        use_case, email_service = _use_case(
            [_license("m1", expiration_date=None), _license("m1", status=LicenseStatus.REVOKED, license_id="x")],
            members, [_user("u-admin", "admin")],
        )

        result = await use_case.execute()

        assert result["notifications_sent"] == 0
        email_service.send_email.assert_not_awaited()

    async def test_only_admins_with_an_active_account_receive_it(self):
        members = [
            _member("m1"),
            _member("admin", role=ClubRole.ADMIN),
            _member("student-flagged", role=ClubRole.ADMIN),
            _member("switched-off", role=ClubRole.ADMIN),
        ]
        users = [
            _user("u-admin", "admin"),
            _user("u-off", "switched-off", active=False),
            _user("u-plain", "m1"),
            SUPER_ADMIN,
        ]
        use_case, email_service = _use_case([_license("m1")], members, users)

        await use_case.execute()

        [email] = _sent(email_service)
        assert email.to == ["u-admin@example.com"]

    async def test_a_club_without_reachable_admin_goes_to_the_super_admin(self):
        members = [_member("m1"), _member("student-flagged", role=ClubRole.ADMIN)]
        use_case, email_service = _use_case([_license("m1")], members, [SUPER_ADMIN])

        result = await use_case.execute()

        assert result["notifications_sent"] == 1
        [email] = _sent(email_service)
        assert email.to == ["super@example.com"]
        assert "Dojo Example" in email.subject

    async def test_a_later_licence_that_is_not_active_is_not_a_renewal(self):
        revoked = _license(
            "m1", expiration_date=IN_SEVEN_DAYS + timedelta(days=365),
            status=LicenseStatus.REVOKED, license_id="lic-revoked",
        )
        members = [_member("m1"), _member("admin", role=ClubRole.ADMIN)]
        use_case, email_service = _use_case([_license("m1"), revoked], members, [_user("u-admin", "admin")])

        result = await use_case.execute()

        assert result["notifications_sent"] == 1

    async def test_a_deregistered_admin_is_not_a_recipient(self):
        members = [_member("m1"), _member("former", role=ClubRole.ADMIN, status=MemberStatus.INACTIVE)]
        use_case, email_service = _use_case([_license("m1")], members, [_user("u-former", "former"), SUPER_ADMIN])

        await use_case.execute()

        [email] = _sent(email_service)
        assert email.to == ["super@example.com"]

    async def test_an_undelivered_digest_is_a_failure_not_a_send(self):
        members = [_member("m1"), _member("admin", role=ClubRole.ADMIN)]
        use_case, email_service = _use_case([_license("m1")], members, [_user("u-admin", "admin")])
        email_service.send_email.return_value = False

        result = await use_case.execute()

        assert result["notifications_sent"] == 0
        assert len(result["errors"]) == 1

    async def test_escapes_names_in_the_digest(self):
        members = [
            Member(id="m1", first_name="<b>Ana</b>", last_name="Example", club_id="club-1"),
            _member("admin", role=ClubRole.ADMIN),
        ]
        use_case, email_service = _use_case([_license("m1")], members, [_user("u-admin", "admin")])

        await use_case.execute()

        [email] = _sent(email_service)
        assert "<b>Ana</b>" not in email.body_html
        assert "&lt;b&gt;Ana&lt;/b&gt;" in email.body_html

    async def test_logs_club_and_counts_not_addresses(self, caplog):
        caplog.set_level(logging.INFO)
        members = [_member("m1"), _member("admin", role=ClubRole.ADMIN)]
        use_case, _ = _use_case([_license("m1")], members, [_user("u-admin", "admin")])

        await use_case.execute()

        assert "u-admin@example.com" not in caplog.text
        assert "club club-1" in caplog.text
