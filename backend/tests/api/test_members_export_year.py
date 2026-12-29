"""The member export takes a year: who had joined and is active, plus who paid that year."""

from datetime import datetime
from io import BytesIO
from types import SimpleNamespace

import openpyxl
import pytest
from fastapi import FastAPI, status
from fastapi.testclient import TestClient

from src.domain.entities.member import Member, MemberStatus
from src.domain.entities.member_payment import MemberPayment, MemberPaymentStatus
from src.infrastructure.web.dependencies import (
    get_all_members_use_case,
    get_auth_context,
    get_club_repository,
    get_member_payment_repository,
)
from src.infrastructure.web.routers.import_export import router
from tests.api.callers import OTHER_CLUB, OWN_CLUB, club_admin, super_admin

pytestmark = [pytest.mark.api]


def member(name: str, joined, club_id: str = OWN_CLUB, **fields) -> Member:
    return Member(id=name, first_name=name, last_name="Example", dni=name, club_id=club_id,
                  registration_date=joined, **fields)


MEMBERS = [
    member("veteran", datetime(2024, 3, 1)),
    member("newcomer", datetime(2026, 3, 1)),
    member("newcomer-paid-2025", datetime(2026, 3, 1)),
    member("newcomer-owes-2025", datetime(2026, 3, 1)),
    member("without-join-date", None, created_at=datetime(2025, 5, 1)),
    member("suspended", datetime(2024, 3, 1), status=MemberStatus.SUSPENDED),
    member("left-paid-2025", datetime(2024, 3, 1), status=MemberStatus.INACTIVE),
    member("left", datetime(2024, 3, 1), status=MemberStatus.INACTIVE),
    member("other-club", datetime(2024, 3, 1), club_id=OTHER_CLUB),
]


def line(member_id: str, payment_year: int, line_status=MemberPaymentStatus.COMPLETED) -> MemberPayment:
    return MemberPayment(payment_id="payment", member_id=member_id, payment_year=payment_year, status=line_status)


LINES = [
    line("newcomer-paid-2025", 2025),
    line("newcomer-owes-2025", 2025, MemberPaymentStatus.PENDING),
    line("left-paid-2025", 2025),
]


class AllMembers:
    async def execute(self, limit=0, club_id=None):
        return [m for m in MEMBERS if club_id is None or m.club_id == club_id]


class Lines:
    async def find_by_member_ids_year(self, member_ids, payment_year, status=None):
        return [
            item for item in LINES
            if item.member_id in member_ids and item.payment_year == payment_year and status in (None, item.status)
        ]


class NoClubs:
    async def find_all(self):
        return []


@pytest.fixture
def exported():
    def run(ctx=None, **params) -> set:
        app = FastAPI()
        app.include_router(router, prefix="/api/v1")
        app.dependency_overrides = {
            get_auth_context: lambda: ctx or super_admin(),
            get_all_members_use_case: AllMembers,
            get_member_payment_repository: Lines,
            get_club_repository: NoClubs,
        }
        response = TestClient(app).get("/api/v1/import-export/members/export", params=params)
        if response.status_code != status.HTTP_200_OK:
            return response.status_code
        header, *rows = openpyxl.load_workbook(BytesIO(response.content)).active.iter_rows(values_only=True)
        return {row[header.index("DNI")] for row in rows}

    return run


def test_a_past_year_carries_who_had_joined_and_who_paid_it(exported):
    assert exported(year=2025) == {
        "veteran", "newcomer-paid-2025", "without-join-date", "left-paid-2025", "other-club"
    }


def test_a_deregistered_member_is_only_in_the_years_they_paid(exported):
    assert exported(year=2026).isdisjoint({"left-paid-2025", "left"})
    assert {"newcomer", "newcomer-owes-2025", "veteran"} <= exported(year=2026)


def test_without_a_year_everybody_is_exported(exported):
    assert exported() == {m.id for m in MEMBERS}


def test_a_super_admin_narrows_a_year_to_a_club(exported):
    assert exported(year=2025, club_id=OTHER_CLUB) == {"other-club"}


@pytest.mark.parametrize("params", [{}, {"year": 2025}, {"year": 2025, "club_id": OTHER_CLUB}])
def test_a_club_admin_never_gets_the_members_of_another_club(exported, params):
    assert "other-club" not in exported(club_admin(), **params)


def test_a_year_out_of_range_is_refused(exported):
    assert exported(year=1899) == status.HTTP_422_UNPROCESSABLE_ENTITY
