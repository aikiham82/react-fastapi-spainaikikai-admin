"""The insurance export carries the member's birth date and the issue date, newest first."""

from datetime import datetime
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock

import openpyxl
import pytest
from fastapi import FastAPI, status
from fastapi.testclient import TestClient

from src.domain.entities.insurance import Insurance, InsuranceType
from src.domain.entities.member import Member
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

BORN = "member-born"
UNBORN = "member-without-birth-date"


def insurance_of(member_id: str, created_at: datetime = datetime(2026, 1, 5, 12, 0)) -> Insurance:
    return Insurance(
        id=f"insurance-{member_id}",
        member_id=member_id,
        insurance_type=InsuranceType.ACCIDENT,
        policy_number=f"POL-{member_id}",
        insurance_company="Aseguradora Example",
        created_at=created_at,
    )


MEMBERS = {
    BORN: Member(id=BORN, first_name="Ana", last_name="Example Test", dni="00000000T",
                 club_id=OWN_CLUB, birth_date=datetime(1990, 3, 7)),
    UNBORN: Member(id=UNBORN, first_name="Luis", last_name="Example Demo", dni="11111111H",
                   club_id=OWN_CLUB),
}


@pytest.fixture
def get_all():
    return SimpleNamespace(execute=AsyncMock(return_value=[insurance_of(BORN), insurance_of(UNBORN)]))


@pytest.fixture
def client_as(get_all):
    def build(ctx) -> TestClient:
        member_repository = SimpleNamespace(find_by_id=AsyncMock(side_effect=MEMBERS.get))
        app = FastAPI()
        app.include_router(router, prefix="/api/v1")
        app.dependency_overrides = {
            get_auth_context: lambda: ctx,
            get_all_insurances_use_case: lambda: get_all,
            get_member_repository: lambda: member_repository,
            get_payment_repository: lambda: None,
            get_club_repository: lambda: SimpleNamespace(find_all=AsyncMock(return_value=[])),
        }
        return TestClient(app)

    return build


@pytest.fixture
def client(client_as) -> TestClient:
    return client_as(super_admin())


def export(client: TestClient, **params):
    return client.get("/api/v1/import-export/insurances/export", params=params)


def exported_sheet(client: TestClient, **params):
    return openpyxl.load_workbook(BytesIO(export(client, **params).content)).active


def exported_column(client: TestClient, header: str) -> list:
    sheet = exported_sheet(client)
    headers = [cell.value for cell in sheet[1]]
    return [row[headers.index(header)] for row in sheet.iter_rows(min_row=2)]


def exported_birth_dates(client: TestClient) -> dict:
    response = export(client)
    assert response.status_code == status.HTTP_200_OK
    rows = list(openpyxl.load_workbook(BytesIO(response.content)).active.iter_rows(values_only=True))
    header = rows[0]
    return {row[header.index("Nº Póliza")]: row[header.index("Fecha Nacimiento")] for row in rows[1:]}


def test_the_export_carries_the_member_birth_date(client):
    assert exported_birth_dates(client)[f"POL-{BORN}"] == "07/03/1990"


def test_a_member_without_birth_date_exports_an_empty_cell(client):
    assert exported_birth_dates(client)[f"POL-{UNBORN}"] is None


def test_a_club_admin_cannot_export_insurances(client_as, get_all):
    response = export(client_as(club_admin()))

    assert response.status_code == status.HTTP_403_FORBIDDEN
    get_all.execute.assert_not_awaited()


def test_the_issue_date_is_an_excel_date_and_not_text(client, get_all):
    get_all.execute.return_value = [insurance_of(BORN, datetime(2026, 12, 28, 10, 0))]

    [cell] = exported_column(client, "Fecha Emisión")

    assert (cell.value, cell.is_date, cell.number_format) == (datetime(2026, 12, 28), True, "dd/mm/yyyy")


def test_an_insurance_created_late_at_night_carries_the_day_in_spain(client, get_all):
    get_all.execute.return_value = [insurance_of(BORN, datetime(2026, 12, 27, 23, 30))]

    [cell] = exported_column(client, "Fecha Emisión")

    assert cell.value == datetime(2026, 12, 28)


def test_the_newest_insurance_comes_first(client, get_all):
    get_all.execute.return_value = [
        insurance_of(BORN, datetime(2026, 12, 28, 9, 0)),
        insurance_of(UNBORN, datetime(2026, 12, 28, 18, 0)),
    ]

    assert [cell.value for cell in exported_column(client, "Nº Póliza")] == [f"POL-{UNBORN}", f"POL-{BORN}"]


def test_the_issue_date_can_be_the_only_column(client):
    assert [cell.value for cell in exported_sheet(client, columns="issue_date")[1]] == ["Fecha Emisión"]
