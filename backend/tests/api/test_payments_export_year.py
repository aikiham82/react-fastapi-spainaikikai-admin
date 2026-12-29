"""The payment export takes the year the money was charged, not the year the line covers."""

from datetime import datetime
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock

import openpyxl
import pytest
from fastapi import FastAPI, status
from fastapi.testclient import TestClient

from src.domain.entities.club import Club
from src.domain.entities.member import Member
from src.domain.entities.member_payment import MemberPayment, MemberPaymentStatus, MemberPaymentType
from src.domain.entities.payment import Payment, PaymentStatus
from src.infrastructure.web.dependencies import (
    get_auth_context,
    get_club_repository,
    get_member_payment_repository,
    get_member_repository,
    get_payment_repository,
)
from src.infrastructure.web.routers.import_export import router
from tests.api.callers import OTHER_CLUB, OWN_CLUB, club_admin, super_admin

pytestmark = [pytest.mark.api]

MEMBER = Member(id="member-ana", first_name="Ana", last_name="Example Test", dni="00000000T", club_id=OWN_CLUB)
OTHER_MEMBER = Member(id="member-luis", first_name="Luis", last_name="Example Demo", dni="11111111H", club_id=OTHER_CLUB)
FORMER_MEMBER = Member(id="member-eva", first_name="Eva", last_name="Example Demo", dni="22222222J", club_id="club-former")
CLUBS = [
    Club(id=OWN_CLUB, name="Dojo Example", email="dojo@example.com"),
    Club(id="club-former", name="Dojo Former", email="former@example.com", is_active=False),
    Club(id=OTHER_CLUB, name="Dojo Other", email="other@example.com"),
]


def charge(payment_id: str, on: datetime, **fields) -> Payment:
    return Payment(id=payment_id, club_id=OWN_CLUB, amount=20, payment_date=on,
                   **{"status": PaymentStatus.COMPLETED, **fields})


def line(concept: str, payment_id: str, payment_year: int, **fields) -> MemberPayment:
    return MemberPayment(
        id=concept, payment_id=payment_id, payment_year=payment_year, concept=concept, amount=20,
        **{"status": MemberPaymentStatus.COMPLETED, "payment_type": MemberPaymentType.LICENCIA_KYU,
           "member_id": MEMBER.id, "created_at": datetime(2020, 1, 1), **fields},
    )


CHARGES = {
    payment.id: payment
    for payment in [
        charge("november", datetime(2026, 11, 5)),
        charge("december", datetime(2026, 12, 20)),
        charge("new-year-in-spain", datetime(2026, 12, 31, 23, 30)),
        charge("excel", datetime(2026, 4, 17), transaction_id="EXCEL_IMPORT_2025_club"),
        charge("undated", None),
        charge("refunded", datetime(2026, 3, 1), status=PaymentStatus.REFUNDED),
    ]
}
LINES = [
    line("autumn insurance", "november", 2027, payment_type=MemberPaymentType.SEGURO_ACCIDENTES),
    line("next licence", "december", 2027),
    line("late licence", "november", 2024),
    line("new year licence", "new-year-in-spain", 2026),
    line("synced", "excel", 2025),
    line("imported", "import_20260417_1", 2025, created_at=datetime(2026, 4, 17)),
    line("pending", "november", 2024, status=MemberPaymentStatus.PENDING, created_at=datetime(2023, 5, 1)),
    line("refunded", "refunded", 2024, status=MemberPaymentStatus.REFUNDED, created_at=datetime(2023, 5, 1)),
    line("orphan", "gone", 2024, created_at=datetime(2023, 5, 1)),
    line("undated", "undated", 2024, created_at=datetime(2023, 5, 1)),
    line("created at midnight in Spain", "gone", 2024, created_at=datetime(2021, 12, 31, 23, 30)),
    line("other club", "november", 2024, member_id=OTHER_MEMBER.id),
]


def members_of(club_id: str, *_, **__) -> list:
    return [m for m in (MEMBER, OTHER_MEMBER, FORMER_MEMBER) if m.club_id == club_id]


def lines_of(member_ids: list) -> list:
    return [item for item in [*LINES, line("former club", "november", 2024, member_id=FORMER_MEMBER.id)]
            if item.member_id in member_ids]


@pytest.fixture
def client_as():
    def build(ctx) -> TestClient:
        app = FastAPI()
        app.include_router(router, prefix="/api/v1")
        app.dependency_overrides = {
            get_auth_context: lambda: ctx,
            get_club_repository: lambda: SimpleNamespace(find_all=AsyncMock(return_value=CLUBS)),
            get_member_repository: lambda: SimpleNamespace(find_by_club_id=AsyncMock(side_effect=members_of)),
            get_member_payment_repository: lambda: SimpleNamespace(find_by_member_ids=AsyncMock(side_effect=lines_of)),
            get_payment_repository: lambda: SimpleNamespace(find_by_id=AsyncMock(side_effect=CHARGES.get)),
        }
        return TestClient(app)

    return build


@pytest.fixture
def client(client_as) -> TestClient:
    return client_as(super_admin())


def export(client: TestClient, **params):
    return client.get("/api/v1/import-export/payments/export", params=params)


def exported(client: TestClient, **params) -> dict:
    response = export(client, **params)
    assert response.status_code == status.HTTP_200_OK
    header, *rows = openpyxl.load_workbook(BytesIO(response.content)).active.iter_rows(values_only=True)
    return {row[header.index("Concepto")]: row[header.index("Año")] for row in rows}


def test_a_year_carries_what_was_charged_in_it_whatever_year_it_covers(client):
    assert exported(client, year=2026) == {"autumn insurance": 2027, "next licence": 2027, "late licence": 2024,
                                            "other club": 2024}


def test_a_charge_at_midnight_belongs_to_the_day_in_spain(client):
    assert exported(client, year=2027) == {"new year licence": 2026}


def test_an_imported_line_goes_by_the_year_it_covers(client):
    assert exported(client, year=2025) == {"synced": 2025, "imported": 2025}


def test_a_line_that_was_not_charged_goes_by_the_day_it_was_created(client):
    assert exported(client, year=2023) == {"pending": 2024, "refunded": 2024, "orphan": 2024, "undated": 2024}


def test_without_a_year_every_line_is_exported(client):
    assert set(exported(client)) == {payment_line.concept for payment_line in LINES}


def test_the_file_is_named_after_the_year(client):
    assert "pagos_export_2026_" in export(client, year=2026).headers["content-disposition"]
    assert "pagos_export_todos_" in export(client).headers["content-disposition"]


@pytest.mark.parametrize("year", [1899, 2101])
def test_a_year_out_of_range_is_refused(client, year):
    assert export(client, year=year).status_code == status.HTTP_422_UNPROCESSABLE_ENTITY


def test_a_club_admin_cannot_export_payments(client_as):
    assert export(client_as(club_admin()), year=2026).status_code == status.HTTP_403_FORBIDDEN


def test_a_charge_created_at_midnight_belongs_to_the_day_in_spain(client):
    assert set(exported(client, year=2022)) == {"created at midnight in Spain"}


def test_the_payments_of_a_deregistered_club_are_left_out(client):
    assert "former club" not in exported(client)


def test_a_panel_opened_before_the_year_was_renamed_still_gets_one_year(client):
    assert exported(client, payment_year=2026) == exported(client, year=2026)
