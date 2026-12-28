"""Paying again, a member with a title may keep it or go back to their own grade licence."""

from datetime import datetime

import pytest

from src.domain.entities.license import (
    InstructorCategory,
    License,
    LicenseStatus,
    LicenseType,
    TechnicalGrade,
    payable_licence_items_for_new_payment,
)

pytestmark = [pytest.mark.unit]

TODAY = datetime(2026, 12, 28)
ADULT = datetime(1980, 1, 1)
CHILD = datetime(2016, 1, 1)
KYU = TechnicalGrade.KYU
DAN = TechnicalGrade.DAN
SHIDOIN = InstructorCategory.SHIDOIN
FUKUSHIDOIN = InstructorCategory.FUKUSHIDOIN


def licence(grade=DAN, instructor=InstructorCategory.NONE, text="3º Dan", status=LicenseStatus.ACTIVE) -> License:
    return License(
        license_number="QA-1", member_id="member-1", license_type=LicenseType.INSTRUCTOR, grade=text, status=status,
        technical_grade=grade, instructor_category=instructor, expiration_date=datetime(2026, 12, 31),
    )


@pytest.mark.parametrize(
    ("licences", "birth_date", "expected"),
    [
        pytest.param([licence(instructor=SHIDOIN)], ADULT, {"shidoin", "dan"}, id="shidoin with dan"),
        pytest.param([licence(instructor=FUKUSHIDOIN)], ADULT, {"fukushidoin", "dan"}, id="fukushidoin with dan"),
        pytest.param([licence(KYU, SHIDOIN, "3º Kyu")], ADULT, {"shidoin", "kyu"}, id="adult kyu with a title"),
        pytest.param([licence(KYU, SHIDOIN, "3º Kyu")], CHILD, {"shidoin", "kyu_infantil"}, id="child kyu with a title"),
        pytest.param([licence(), licence(instructor=SHIDOIN)], ADULT, {"shidoin", "dan"}, id="dan and a dan with the title"),
        pytest.param([licence(), licence(instructor=SHIDOIN, text="Shidoin")], ADULT, {"shidoin", "dan"}, id="dan and only a title"),
        pytest.param([licence()], ADULT, {"dan"}, id="a dan is never offered a title"),
        pytest.param([licence(KYU, text="3º Kyu")], ADULT, {"kyu", "dan"}, id="kyu"),
        pytest.param([], ADULT, {"kyu", "kyu_infantil", "dan"}, id="no licence, no DNI"),
    ],
)
def test_payable_licence_items_for_new_payment(licences, birth_date, expected):
    assert payable_licence_items_for_new_payment(licences, birth_date, TODAY, 2027) == expected


def test_a_member_without_licence_identified_by_dni_may_be_paid_a_first_title():
    assert "shidoin" in payable_licence_items_for_new_payment([], ADULT, TODAY, 2027, identified=True)


@pytest.mark.parametrize(
    ("held", "grade", "licence_type"),
    [
        (licence(instructor=SHIDOIN), "3º Dan", LicenseType.DAN),
        (licence(KYU, FUKUSHIDOIN, "2º Kyu"), "2º Kyu", LicenseType.KYU),
        (licence(instructor=SHIDOIN, text="Shidoin"), "Dan", LicenseType.DAN),
    ],
)
def test_dropping_the_title_keeps_the_grade(held, grade, licence_type):
    held.drop_title()

    assert held.instructor_category == InstructorCategory.NONE
    assert held.grade == grade
    assert held.license_type == licence_type
