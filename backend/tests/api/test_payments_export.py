"""The payment export carries the paid date, newest first across clubs."""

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

MEMBERS = {
    OWN_CLUB: Member(id="member-ana", first_name="Ana", last_name="Example Test", dni="00000000T", club_id=OWN_CLUB),
    OTHER_CLUB: Member(id="member-luis", first_name="Luis", last_name="Example Demo", dni="11111111H", club_id=OTHER_CLUB),
}
CLUBS = [Club(id=club_id, name=club_id, email=f"{club_id}@example.com") for club_id in MEMBERS]


def line(concept: str, payment_id: str, club_id: str = OWN_CLUB,
         line_status: MemberPaymentStatus = MemberPaymentStatus.COMPLETED) -> MemberPayment:
    return MemberPayment(
        id=f"line-{concept}", payment_id=payment_id, member_id=MEMBERS[club_id].id, payment_year=2026,
        payment_type=MemberPaymentType.SEGURO_ACCIDENTES, concept=concept, amount=15, status=line_status,
    )


def transaction(payment_id: str, paid_at: datetime, payment_status: PaymentStatus = PaymentStatus.COMPLETED) -> Payment:
    return Payment(id=payment_id, status=payment_status, payment_date=paid_at)


@pytest.fixture
def client_for():
    def build(lines: list, transactions: list, ctx=None) -> TestClient:
        found = {payment.id: payment for payment in transactions}

        async def lines_of(member_ids):
            return [item for item in lines if item.member_id in member_ids]

        async def members_of(club_id):
            return [MEMBERS[club_id]]

        app = FastAPI()
        app.include_router(router, prefix="/api/v1")
        app.dependency_overrides = {
            get_auth_context: lambda: ctx or super_admin(),
            get_club_repository: lambda: SimpleNamespace(find_all=AsyncMock(return_value=CLUBS)),
            get_member_repository: lambda: SimpleNamespace(find_by_club_id=members_of),
            get_member_payment_repository: lambda: SimpleNamespace(find_by_member_ids=lines_of),
            get_payment_repository: lambda: SimpleNamespace(find_by_id=AsyncMock(side_effect=found.get)),
        }
        return TestClient(app)

    return build


def export(client: TestClient):
    return client.get("/api/v1/import-export/payments/export", params={"year": 2026})


def exported_column(client: TestClient, header: str) -> list:
    sheet = openpyxl.load_workbook(BytesIO(export(client).content)).active
    headers = [cell.value for cell in sheet[1]]
    return [row[headers.index(header)] for row in sheet.iter_rows(min_row=2)]


def test_a_completed_payment_carries_its_paid_date_as_an_excel_date(client_for):
    client = client_for([line("paid", "tx")], [transaction("tx", datetime(2026, 12, 27, 23, 30))])

    [cell] = exported_column(client, "Fecha Pago")

    assert (cell.value, cell.is_date, cell.number_format) == (datetime(2026, 12, 28), True, "dd/mm/yyyy")


@pytest.mark.parametrize("line_status, transactions", [
    (MemberPaymentStatus.REFUNDED, [transaction("tx", datetime(2026, 12, 1))]),
    (MemberPaymentStatus.PENDING, [transaction("tx", datetime(2026, 12, 1))]),
    (MemberPaymentStatus.COMPLETED, [transaction("tx", datetime(2026, 12, 1), PaymentStatus.PROCESSING)]),
    (MemberPaymentStatus.COMPLETED, [transaction("tx", None)]),
    (MemberPaymentStatus.COMPLETED, []),
], ids=["refunded", "pending", "unfinished transaction", "undated transaction", "no transaction"])
def test_a_line_that_is_not_known_to_be_paid_has_an_empty_date(client_for, line_status, transactions):
    client = client_for([line("undated", "tx", line_status=line_status)], transactions)

    assert [cell.value for cell in exported_column(client, "Fecha Pago")] == [None]


def test_payments_of_every_club_are_sorted_together_newest_first_and_undated_last(client_for):
    client = client_for(
        [
            line("undated", "missing"),
            line("oldest", "tx-old"),
            line("morning", "tx-morning"),
            line("evening", "tx-evening", OTHER_CLUB),
        ],
        [
            transaction("tx-old", datetime(2026, 1, 5)),
            transaction("tx-morning", datetime(2026, 12, 28, 9, 0)),
            transaction("tx-evening", datetime(2026, 12, 28, 18, 0)),
        ],
    )

    assert [cell.value for cell in exported_column(client, "Concepto")] == ["evening", "morning", "oldest", "undated"]


def test_a_payment_loaded_from_the_excel_has_an_empty_date_and_goes_last(client_for):
    loaded = Payment(
        id="tx-excel", status=PaymentStatus.COMPLETED, payment_date=datetime(2026, 6, 15, 13, 21),
        transaction_id="EXCEL_IMPORT_2026_club",
    )
    client = client_for(
        [line("loaded", "tx-excel"), line("charged", "tx")],
        [loaded, transaction("tx", datetime(2026, 1, 5))],
    )

    assert [cell.value for cell in exported_column(client, "Concepto")] == ["charged", "loaded"]
    assert [cell.value for cell in exported_column(client, "Fecha Pago")] == [datetime(2026, 1, 5), None]


def test_a_club_admin_cannot_export_payments(client_for):
    assert export(client_for([], [], club_admin())).status_code == status.HTTP_403_FORBIDDEN
