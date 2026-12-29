"""The insurance export takes a season for accidents and the year of the charge for civil liability."""

from datetime import datetime
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock

import openpyxl
import pytest
from fastapi import FastAPI, status
from fastapi.testclient import TestClient

from src.domain.entities.insurance import Insurance, InsuranceStatus, InsuranceType
from src.domain.entities.member import Member
from src.domain.entities.payment import Payment, PaymentStatus
from src.infrastructure.web.dependencies import (
    get_all_insurances_use_case,
    get_auth_context,
    get_club_repository,
    get_member_repository,
    get_payment_repository,
)
from src.infrastructure.web.routers.import_export import router
from tests.api.callers import OWN_CLUB, club_admin, super_admin

pytestmark = [pytest.mark.api]

IMPORTED_ON = datetime(2024, 4, 17)
SEASON_2026 = datetime(2025, 10, 1)
SEASON_2027 = datetime(2026, 10, 1)


def insurance(policy: str, kind: InsuranceType, start, **fields) -> Insurance:
    return Insurance(id=policy, member_id=f"member-{policy}", insurance_type=kind, policy_number=policy,
                     insurance_company="Aseguradora Example", start_date=start, **{"created_at": IMPORTED_ON, **fields})


def accident(policy: str, start, **fields) -> Insurance:
    return insurance(policy, InsuranceType.ACCIDENT, start, **fields)


def rc(policy: str, start, **fields) -> Insurance:
    return insurance(policy, InsuranceType.CIVIL_LIABILITY, start, **fields)


INSURANCES = [
    accident("last-season", SEASON_2026),
    accident("last-season-late", datetime(2025, 11, 24)),
    accident("this-season", SEASON_2027),
    accident("annulled", SEASON_2027, status=InsuranceStatus.CANCELLED),
    accident("undated", None),
    rc("rc-june", SEASON_2026, payment_id="june"),
    rc("rc-past-season", datetime(2024, 10, 1), payment_id="june"),
    rc("rc-new-year-in-spain", SEASON_2027, payment_id="new-year"),
    rc("rc-loaded", SEASON_2026),
    rc("rc-synced", SEASON_2026, payment_id="excel"),
    rc("rc-refunded", SEASON_2026, payment_id="refunded"),
]
CHARGES = {
    "june": Payment(id="june", status=PaymentStatus.COMPLETED, payment_date=datetime(2026, 6, 10)),
    "new-year": Payment(id="new-year", status=PaymentStatus.COMPLETED, payment_date=datetime(2026, 12, 31, 23, 30)),
    "excel": Payment(id="excel", status=PaymentStatus.COMPLETED, payment_date=datetime(2026, 4, 17),
                     transaction_id="EXCEL_IMPORT_2026"),
    "refunded": Payment(id="refunded", status=PaymentStatus.REFUNDED, payment_date=datetime(2026, 3, 1)),
}


@pytest.fixture
def members():
    return SimpleNamespace(find_by_id=AsyncMock(
        side_effect=lambda mid: Member(id=mid, first_name="Ana", last_name="Example", dni="0", club_id=OWN_CLUB)
    ))


@pytest.fixture
def get_all():
    return SimpleNamespace(execute=AsyncMock(return_value=INSURANCES))


@pytest.fixture
def client_as(members, get_all):
    def build(ctx) -> TestClient:
        app = FastAPI()
        app.include_router(router, prefix="/api/v1")
        app.dependency_overrides = {
            get_auth_context: lambda: ctx,
            get_all_insurances_use_case: lambda: get_all,
            get_member_repository: lambda: members,
            get_club_repository: lambda: SimpleNamespace(find_all=AsyncMock(return_value=[])),
            get_payment_repository: lambda: SimpleNamespace(find_by_id=AsyncMock(side_effect=CHARGES.get)),
        }
        return TestClient(app)

    return build


@pytest.fixture
def client(client_as) -> TestClient:
    return client_as(super_admin())


def export(client: TestClient, **params):
    return client.get("/api/v1/import-export/insurances/export", params=params)


def exported(client: TestClient, **params) -> set:
    response = export(client, **params)
    assert response.status_code == status.HTTP_200_OK
    header, *rows = openpyxl.load_workbook(BytesIO(response.content)).active.iter_rows(values_only=True)
    return {row[header.index("Nº Póliza")] for row in rows}


def test_an_accident_insurance_goes_by_its_season(client):
    assert exported(client, insurance_type="accident", year=2026) == {"last-season", "last-season-late"}
    assert exported(client, insurance_type="accident", year=2027) == {"this-season", "annulled"}


def test_an_rc_goes_by_the_year_it_was_paid_whatever_season_it_covers(client):
    assert exported(client, insurance_type="civil_liability", year=2026) == {"rc-june", "rc-past-season"}
    assert exported(client, insurance_type="civil_liability", year=2027) == {"rc-new-year-in-spain"}


def test_an_rc_without_a_real_charge_goes_by_the_day_it_was_created(client):
    assert exported(client, insurance_type="civil_liability", year=IMPORTED_ON.year) == {
        "rc-loaded", "rc-synced", "rc-refunded"
    }


def test_the_status_still_applies(client):
    assert exported(client, insurance_type="accident", year=2027, status="cancelled") == {"annulled"}


def test_the_club_still_applies(client, get_all):
    exported(client, insurance_type="accident", year=2027, club_id=OWN_CLUB)

    assert OWN_CLUB in [*get_all.execute.await_args.args, *get_all.execute.await_args.kwargs.values()]


def test_without_a_year_every_insurance_is_exported(client):
    assert exported(client) == {item.policy_number for item in INSURANCES}


def test_only_the_members_of_the_exported_rows_are_read(client, members):
    exported(client, insurance_type="accident", year=2026)

    assert members.find_by_id.await_count == 2


@pytest.mark.parametrize("params", [{}, {"insurance_type": "unknown"}])
def test_a_year_needs_the_insurance_type(client, params):
    response = export(client, year=2026, **params)

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json()["detail"] == "Elige el tipo de seguro para filtrar por año"


def test_a_year_out_of_range_is_refused(client):
    response = export(client, insurance_type="accident", year=2101)

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY


def test_a_club_admin_cannot_export_a_year(client_as):
    response = export(client_as(club_admin()), insurance_type="accident", year=2026)

    assert response.status_code == status.HTTP_403_FORBIDDEN
