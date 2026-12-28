"""The server refuses a club admin a licence or title that does not fit the member."""

from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.domain.entities.license import AgeCategory, InstructorCategory, License, TechnicalGrade
from src.domain.entities.member import Member
from src.domain.entities.member_payment import MemberPayment, MemberPaymentStatus, MemberPaymentType
from src.domain.entities.payment import Payment, PaymentMethod, PaymentStatus
from src.domain.entities.price_configuration import PriceConfiguration
from src.infrastructure.web.dependencies import (
    get_auth_context,
    get_initiate_annual_payment_use_case,
    get_license_repository,
    get_member_payment_repository,
    get_member_repository,
    get_payment_repository,
    get_price_configuration_repository,
    get_register_manual_payment_use_case,
    get_update_member_payment_use_case,
)
from src.infrastructure.web.routers.member_payments import router as member_payments_router
from src.infrastructure.web.routers.payments import router as payments_router
from tests.api.callers import OWN_CLUB, club_admin, super_admin

pytestmark = [pytest.mark.api, pytest.mark.auth]

INSTRUCTOR = "member-instructor"
KYU = "member-kyu"
NEWCOMER = "member-newcomer"
UNIDENTIFIED = "member-unidentified"
MEMBERS = [
    Member(id=INSTRUCTOR, club_id=OWN_CLUB, first_name="Ana", last_name="Example", birth_date=datetime(1980, 1, 1)),
    Member(id=KYU, club_id=OWN_CLUB, first_name="Beto", last_name="Example", birth_date=datetime(1990, 1, 1)),
    Member(id=NEWCOMER, club_id=OWN_CLUB, first_name="Carla", last_name="Example", birth_date=datetime(1974, 1, 1), dni="00000000T"),
    Member(id=UNIDENTIFIED, club_id=OWN_CLUB, first_name="Dani", last_name="Example", birth_date=datetime(1974, 1, 1)),
]
LICENCES = [
    License(license_number="QA-1", member_id=INSTRUCTOR, grade="3 dan", technical_grade=TechnicalGrade.DAN,
            instructor_category=InstructorCategory.SHIDOIN, age_category=AgeCategory.ADULTO),
    License(license_number="QA-2", member_id=KYU, grade="2 kyu", technical_grade=TechnicalGrade.KYU,
            instructor_category=InstructorCategory.NONE, age_category=AgeCategory.ADULTO),
]
THIS_YEAR = datetime.utcnow().year
COUNT_FIELD = {"kyu": "kyu_count", "dan": "dan_count", "shidoin": "shidoin_count", "fukushidoin": "fukushidoin_count", "seguro_rc": "seguro_rc_count"}


def line_of(payment_type: MemberPaymentType, member_id: str = KYU, year: int = THIS_YEAR) -> MemberPayment:
    return MemberPayment(
        id="line-1", payment_id="pay-1", member_id=member_id, payment_year=year, payment_type=payment_type,
        concept="line", amount=15, status=MemberPaymentStatus.COMPLETED,
    )


@pytest.fixture
def use_cases():
    payment = Payment(id="pay-1", club_id=OWN_CLUB, amount=15, status=PaymentStatus.COMPLETED, payment_method=PaymentMethod.CASH, payment_year=2026)
    form_data = SimpleNamespace(payment_url="https://example.com/pay", ds_signature_version="v1", ds_merchant_parameters="p", ds_signature="s")
    return SimpleNamespace(
        payment=payment,
        line=line_of(MemberPaymentType.LICENCIA_KYU),
        initiate=AsyncMock(**{"execute.return_value": SimpleNamespace(payment_id="pay-1", order_id="o", total_amount=15.0, line_items=[], form_data=form_data)}),
        manual=AsyncMock(**{"execute.return_value": SimpleNamespace(payment=payment, member_payments=[], invoice=None)}),
        paid=[],
        update_line=AsyncMock(**{"execute.return_value": line_of(MemberPaymentType.LICENCIA_KYU)}),
    )


@pytest.fixture
def client_as(use_cases):
    def build(ctx) -> TestClient:
        app = FastAPI()
        app.include_router(payments_router, prefix="/api/v1")
        app.include_router(member_payments_router, prefix="/api/v1")
        app.dependency_overrides = {
            get_auth_context: lambda: ctx,
            get_initiate_annual_payment_use_case: lambda: use_cases.initiate,
            get_register_manual_payment_use_case: lambda: use_cases.manual,
            get_update_member_payment_use_case: lambda: use_cases.update_line,
            get_license_repository: lambda: SimpleNamespace(find_by_member_ids=AsyncMock(return_value=LICENCES)),
            get_price_configuration_repository: lambda: SimpleNamespace(
                find_by_key=AsyncMock(side_effect={
                    "dan-none-adulto": PriceConfiguration(key="dan-none-adulto", price=20.0, category="license"),
                    "seguro_rc": PriceConfiguration(key="seguro_rc", price=35.0, category="insurance"),
                }.get)
            ),
            get_member_repository: lambda: SimpleNamespace(
                find_by_club_id=AsyncMock(return_value=MEMBERS),
                find_by_id=AsyncMock(side_effect={m.id: m for m in MEMBERS}.get),
            ),
            get_member_payment_repository: lambda: SimpleNamespace(
                find_by_id=AsyncMock(return_value=use_cases.line),
                find_by_member_ids_year=AsyncMock(
                    side_effect=lambda ids, year, status=None: [l for l in use_cases.paid if l.payment_year == year]
                ),
            ),
            get_payment_repository: lambda: SimpleNamespace(find_by_id=AsyncMock(return_value=use_cases.payment)),
        }
        return TestClient(app)

    return build


def assignment(member_id: str, items: tuple) -> list:
    return [{"member_id": member_id, "member_name": "Forged Name", "payment_types": list(items)}]


def initiate(client: TestClient, member_id: str, *items: str):
    return client.post("/api/v1/payments/annual/initiate", json={
        "payer_name": "Club Example", "club_id": OWN_CLUB, "payment_year": THIS_YEAR,
        **{COUNT_FIELD[item]: 1 for item in items}, "member_assignments": assignment(member_id, items),
    })


def manual(client: TestClient, member_id: str, *items: str):
    return client.post("/api/v1/payments/manual", json={
        "payer_name": "Club Example", "club_id": OWN_CLUB, "payment_year": THIS_YEAR, "payment_method": "cash",
        "member_assignments": assignment(member_id, items),
    })


PAYING = pytest.mark.parametrize(("pay", "use_case", "ok"), [(initiate, "initiate", 200), (manual, "manual", 201)])


@PAYING
@pytest.mark.parametrize(("member_id", "item"), [(INSTRUCTOR, "kyu"), (KYU, "shidoin"), (UNIDENTIFIED, "shidoin")])
def test_a_club_admin_is_refused_a_licence_that_does_not_fit(client_as, use_cases, pay, use_case, ok, member_id, item):
    response = pay(client_as(club_admin()), member_id, item)

    assert response.status_code == 400
    assert "no corresponde a su licencia" in response.json()["detail"]
    assert "Forged" not in response.json()["detail"]
    getattr(use_cases, use_case).execute.assert_not_awaited()


@PAYING
@pytest.mark.parametrize(("member_id", "item"), [(INSTRUCTOR, "shidoin"), (KYU, "kyu"), (KYU, "dan"), (INSTRUCTOR, "seguro_rc"), (INSTRUCTOR, "dan")])
def test_a_club_admin_pays_what_fits(client_as, pay, use_case, ok, member_id, item):
    assert pay(client_as(club_admin()), member_id, item).status_code == ok


@PAYING
@pytest.mark.parametrize("item", ["shidoin", "fukushidoin"])
def test_a_club_admin_pays_a_first_title_for_a_member_without_licence(client_as, pay, use_case, ok, item):
    assert pay(client_as(club_admin()), NEWCOMER, item).status_code == ok


@PAYING
def test_a_club_admin_cannot_pay_a_title_and_a_grade_at_once(client_as, use_cases, pay, use_case, ok):
    response = pay(client_as(club_admin()), INSTRUCTOR, "shidoin", "dan")

    assert response.status_code == 400
    assert response.json()["detail"] == "Ana Example no puede pagar a la vez un título y una licencia de grado"
    getattr(use_cases, use_case).execute.assert_not_awaited()


@PAYING
def test_a_club_admin_cannot_pay_the_grade_when_the_title_is_already_paid(client_as, use_cases, pay, use_case, ok):
    use_cases.paid = [line_of(MemberPaymentType.TITULO_SHIDOIN, INSTRUCTOR)]

    response = pay(client_as(club_admin()), INSTRUCTOR, "dan")

    assert response.status_code == 400
    assert response.json()["detail"] == f"Ana Example ya tiene pagado Título Shidoin de {THIS_YEAR}"
    getattr(use_cases, use_case).execute.assert_not_awaited()


@PAYING
def test_a_club_admin_cannot_pay_the_grade_when_the_title_of_next_year_is_paid(client_as, use_cases, pay, use_case, ok):
    use_cases.paid = [line_of(MemberPaymentType.TITULO_SHIDOIN, INSTRUCTOR, THIS_YEAR + 1)]

    response = pay(client_as(club_admin()), INSTRUCTOR, "dan")

    assert response.status_code == 400
    assert response.json()["detail"] == f"Ana Example ya tiene pagado Título Shidoin de {THIS_YEAR + 1}"
    getattr(use_cases, use_case).execute.assert_not_awaited()


@PAYING
def test_a_super_admin_is_not_checked(client_as, pay, use_case, ok):
    assert pay(client_as(super_admin()), KYU, "shidoin").status_code == ok


def test_a_club_admin_cannot_change_a_line_to_a_licence_that_does_not_fit(client_as, use_cases):
    response = client_as(club_admin()).put("/api/v1/member-payments/line-1", json={"payment_type": "titulo_shidoin"})

    assert response.status_code == 400
    assert "no corresponde a su licencia" in response.json()["detail"]
    use_cases.update_line.execute.assert_not_awaited()


def test_a_club_admin_cannot_turn_a_paid_title_into_a_cheaper_grade(client_as, use_cases):
    use_cases.line = line_of(MemberPaymentType.TITULO_SHIDOIN, INSTRUCTOR)

    response = client_as(club_admin()).put("/api/v1/member-payments/line-1", json={"payment_type": "licencia_dan"})

    assert response.status_code == 400
    use_cases.update_line.execute.assert_not_awaited()


def test_a_club_admin_cannot_move_a_title_into_a_past_year_its_member_did_not_hold_it(client_as, use_cases):
    use_cases.line = line_of(MemberPaymentType.TITULO_SHIDOIN)

    response = client_as(club_admin()).put("/api/v1/member-payments/line-1", json={"payment_year": THIS_YEAR - 1})

    assert response.status_code == 400
    use_cases.update_line.execute.assert_not_awaited()


def test_a_club_admin_moves_a_grade_line_between_years(client_as, use_cases):
    response = client_as(club_admin()).put("/api/v1/member-payments/line-1", json={"payment_year": THIS_YEAR - 1})

    assert response.status_code == 200


@pytest.mark.parametrize(("payment_type", "price"), [("licencia_dan", 20.0), ("seguro_rc", 35.0)])
def test_a_club_admin_changing_a_lines_type_pays_the_price_of_the_new_type(client_as, use_cases, payment_type, price):
    response = client_as(club_admin()).put(
        "/api/v1/member-payments/line-1", json={"payment_type": payment_type, "amount": 15}
    )

    assert response.status_code == 200
    assert use_cases.update_line.execute.await_args.kwargs["amount"] == price


def test_a_club_admin_cannot_set_a_type_without_a_price(client_as, use_cases):
    response = client_as(club_admin()).put("/api/v1/member-payments/line-1", json={"payment_type": "seguro_accidentes"})

    assert response.status_code == 400
    use_cases.update_line.execute.assert_not_awaited()


def test_a_club_admin_keeps_the_amount_when_the_type_stays(client_as, use_cases):
    assert client_as(club_admin()).put("/api/v1/member-payments/line-1", json={"status": "pending"}).status_code == 200
    assert use_cases.update_line.execute.await_args.kwargs["amount"] is None


def test_a_super_admin_keeps_the_amount_they_send_with_a_new_type(client_as, use_cases):
    client_as(super_admin()).put("/api/v1/member-payments/line-1", json={"payment_type": "licencia_dan", "amount": 15})

    assert use_cases.update_line.execute.await_args.kwargs["amount"] == 15


@pytest.mark.parametrize("target", ["licencia_dan", "seguro_rc", "cuota_club"])
def test_a_club_admin_cannot_turn_a_paid_title_into_anything_else_after_the_title_is_gone(client_as, use_cases, target):
    use_cases.line = line_of(MemberPaymentType.TITULO_SHIDOIN, KYU)

    response = client_as(club_admin()).put("/api/v1/member-payments/line-1", json={"payment_type": target})

    assert response.status_code == 400
    assert response.json()["detail"] == "Un título pagado solo se puede cambiar por otro título"
    use_cases.update_line.execute.assert_not_awaited()


def test_a_super_admin_can_change_a_line_to_any_licence(client_as):
    response = client_as(super_admin()).put("/api/v1/member-payments/line-1", json={"payment_type": "titulo_shidoin"})

    assert response.status_code == 200
