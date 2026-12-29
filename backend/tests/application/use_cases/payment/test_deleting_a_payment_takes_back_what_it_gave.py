"""Deleting a paid title or insurance takes back the title and the insurance that payment granted."""

from dataclasses import replace
from datetime import datetime
from unittest.mock import AsyncMock

import pytest

from src.application.use_cases.payment.delete_member_payment_use_case import DeleteMemberPaymentUseCase
from src.application.use_cases.payment.delete_payment_use_case import DeletePaymentUseCase
from src.domain.entities.insurance import Insurance, InsuranceStatus, InsuranceType, insurance_season
from src.domain.entities.license import InstructorCategory, License, LicenseStatus, LicenseType, TechnicalGrade
from src.domain.entities.member_payment import MemberPayment, MemberPaymentStatus, MemberPaymentType
from src.domain.entities.payment import Payment, PaymentMethod, PaymentStatus

pytestmark = [pytest.mark.unit]

MEMBER = "member-ana"
SHIDOIN = MemberPaymentType.TITULO_SHIDOIN
DAN = MemberPaymentType.LICENCIA_DAN
RC = MemberPaymentType.SEGURO_RC
ACCIDENT = MemberPaymentType.SEGURO_ACCIDENTES


def line(line_id, payment_type=SHIDOIN, year=2027, payment_id="p-1", paid_on=datetime(2026, 12, 20),
         status=MemberPaymentStatus.COMPLETED):
    return MemberPayment(
        id=line_id, payment_id=payment_id, member_id=MEMBER, payment_year=year, payment_type=payment_type,
        amount=70, status=status, created_at=paid_on,
    )


def title(renewed=True, grade="3º Dan", year=2027, payment_id="p-1", issued=datetime(2020, 1, 1)):
    return License(
        id="lic-title", license_number="100", member_id=MEMBER, license_type=LicenseType.INSTRUCTOR, grade=grade,
        technical_grade=TechnicalGrade.DAN, instructor_category=InstructorCategory.SHIDOIN, is_renewed=renewed,
        issue_date=issued, expiration_date=datetime(year, 12, 31, 23, 59, 59), last_payment_id=payment_id,
    )


def insurance(insurance_type=InsuranceType.CIVIL_LIABILITY, payment_id="p-1", season=2027):
    start, end = insurance_season(season)
    return Insurance(
        id=f"ins-{insurance_type.value}", member_id=MEMBER, insurance_type=insurance_type, policy_number="PENDIENTE",
        insurance_company="Example", start_date=start, end_date=end, payment_id=payment_id,
    )


class Store:
    """The four repositories over plain dictionaries, so a test reads what was left stored."""

    def __init__(self, lines, licences=(), insurances=()):
        self.lines = {mp.id: mp for mp in lines}
        self.licences = {lic.id: lic for lic in licences}
        self.insurances = {ins.id: ins for ins in insurances}
        self.member_payments = AsyncMock()
        self.member_payments.find_by_id.side_effect = self.lines.get
        self.member_payments.find_by_member_id.side_effect = lambda _: list(self.lines.values())
        self.member_payments.find_by_payment_id.side_effect = lambda payment_id: [
            mp for mp in self.lines.values() if mp.payment_id == payment_id
        ]
        self.member_payments.delete.side_effect = lambda line_id: bool(self.lines.pop(line_id, None))
        self.licence_repository = self._repository(self.licences)
        self.insurance_repository = self._repository(self.insurances)
        self.payments = AsyncMock()
        self.payments.find_by_id.side_effect = lambda payment_id: Payment(
            id=payment_id, member_id=None, club_id="club-1", amount=70, status=PaymentStatus.COMPLETED,
            payment_method=PaymentMethod.TRANSFER, payment_year=2027,
        )
        self.invoices = AsyncMock()
        self.invoices.find_by_payment_id.return_value = None

    @staticmethod
    def _repository(stored):
        repository = AsyncMock()
        repository.find_by_member_id.side_effect = lambda _: [replace(entity) for entity in stored.values()]
        repository.update.side_effect = lambda entity: stored.__setitem__(entity.id, entity)
        return repository

    async def delete_line(self, line_id="mp-1"):
        await DeleteMemberPaymentUseCase(
            self.member_payments, self.payments, self.licence_repository, self.insurance_repository
        ).execute(line_id)

    async def delete_payment(self, payment_id="p-1"):
        await DeletePaymentUseCase(
            self.payments, self.member_payments, self.invoices, self.licence_repository, self.insurance_repository
        ).execute(payment_id)

    @property
    def title(self):
        return self.licences["lic-title"]

    @property
    def rc(self):
        return self.insurances["ins-civil_liability"]


async def test_a_renewed_title_stays_and_expires_the_year_before():
    store = Store([line("mp-1")], [title()])

    await store.delete_line()

    assert store.title.instructor_category == InstructorCategory.SHIDOIN
    assert store.title.expiration_date == datetime(2026, 12, 31, 23, 59, 59)
    assert store.title.last_payment_id is None


async def test_a_renewed_title_of_a_past_year_is_no_longer_in_force():
    store = Store([line("mp-1", year=2026)], [title(year=2026)])

    await store.delete_line()

    assert store.title.expiration_date.year == 2025
    assert store.title.status == LicenseStatus.EXPIRED


async def test_a_title_goes_back_to_the_payment_that_paid_it_before():
    store = Store([line("mp-0", year=2026, payment_id="p-0"), line("mp-1")], [title()])

    await store.delete_line()

    assert (store.title.expiration_date.year, store.title.last_payment_id) == (2026, "p-0")


async def test_a_renewed_title_issued_that_same_year_keeps_valid_dates():
    store = Store([line("mp-1")], [title(issued=datetime(2027, 1, 1))])

    await store.delete_line()

    assert store.title.issue_date <= store.title.expiration_date


async def test_a_licence_the_payment_created_only_for_the_title_is_annulled():
    store = Store([line("mp-1")], [title(renewed=False, grade="Shidoin")])

    await store.delete_line()

    assert store.title.status == LicenseStatus.REVOKED


async def test_a_licence_the_payment_created_with_a_grade_only_loses_the_title():
    store = Store([line("mp-1")], [title(renewed=False, grade="5º Dan")])

    await store.delete_line()

    assert store.title.instructor_category == InstructorCategory.NONE
    assert (store.title.grade, store.title.status) == ("5º Dan", LicenseStatus.ACTIVE)


async def test_deleting_an_old_title_leaves_the_one_a_later_payment_renewed():
    renewed_later = title(payment_id="p-2")
    store = Store([line("mp-1", year=2026), line("mp-2", payment_id="p-2")], [renewed_later])

    await store.delete_line()

    assert store.title == renewed_later


async def test_a_past_title_recorded_afterwards_does_not_shelter_the_current_one():
    store = Store(
        [line("mp-1", payment_id="p-1"), line("mp-past", year=2026, payment_id="p-past")],
        [title(payment_id="p-past")],
    )

    await store.delete_line("mp-1")

    assert store.title.expiration_date.year == 2026


async def test_deleting_that_past_title_ties_the_licence_to_the_payment_that_still_pays_it():
    store = Store(
        [line("mp-1", payment_id="p-1"), line("mp-past", year=2026, payment_id="p-past")],
        [title(payment_id="p-past")],
    )

    await store.delete_line("mp-past")

    assert (store.title.expiration_date.year, store.title.last_payment_id) == (2027, "p-1")


async def test_a_title_no_payment_gave_is_untouched():
    from_the_federation = title(payment_id=None)
    store = Store([line("mp-1")], [from_the_federation])

    await store.delete_line()

    assert store.title == from_the_federation


async def test_a_licence_already_annulled_stays_annulled():
    annulled = replace(title(), status=LicenseStatus.REVOKED)
    store = Store([line("mp-1")], [annulled])

    await store.delete_line()

    assert store.title == annulled


async def test_a_grade_licence_keeps_its_date():
    dan = replace(title(), instructor_category=InstructorCategory.NONE, license_type=LicenseType.DAN)
    store = Store([line("mp-1", DAN)], [dan])

    await store.delete_line()

    assert store.title == dan


async def test_the_rc_of_a_title_is_annulled():
    store = Store([line("mp-1")], [title()], [insurance(), insurance(InsuranceType.ACCIDENT)])

    await store.delete_line()

    assert store.rc.status == InsuranceStatus.CANCELLED
    assert store.insurances["ins-accident"].status == InsuranceStatus.ACTIVE


@pytest.mark.parametrize("payment_type, insurance_type", [
    (RC, InsuranceType.CIVIL_LIABILITY), (ACCIDENT, InsuranceType.ACCIDENT),
])
async def test_an_insurance_paid_on_its_own_line_is_annulled(payment_type, insurance_type):
    store = Store([line("mp-1", payment_type)], insurances=[insurance(insurance_type)])

    await store.delete_line()

    assert store.insurances[f"ins-{insurance_type.value}"].status == InsuranceStatus.CANCELLED


@pytest.mark.parametrize("other", [
    line("mp-2", RC, year=2027, payment_id="p-2"),
    line("mp-2", SHIDOIN, year=2026, payment_id="p-2", paid_on=datetime(2026, 10, 5)),
])
async def test_an_rc_another_payment_covers_that_season_passes_to_it(other):
    store = Store([line("mp-1"), other], insurances=[insurance()])

    await store.delete_line()

    assert (store.rc.status, store.rc.payment_id) == (InsuranceStatus.ACTIVE, "p-2")


@pytest.mark.parametrize("other", [
    line("mp-2", RC, year=2026, payment_id="p-2"),
    line("mp-2", SHIDOIN, year=2026, payment_id="p-2", paid_on=datetime(2026, 3, 5)),
    line("mp-2", RC, payment_id="p-2", status=MemberPaymentStatus.PENDING),
    line("mp-2", ACCIDENT, payment_id="p-2"),
])
async def test_an_rc_no_other_completed_payment_covers_that_season_is_annulled(other):
    store = Store([line("mp-1"), other], insurances=[insurance()])

    await store.delete_line()

    assert store.rc.status == InsuranceStatus.CANCELLED


async def test_an_insurance_of_another_payment_is_untouched():
    store = Store([line("mp-1")], insurances=[insurance(payment_id="p-9")])

    await store.delete_line()

    assert store.rc.status == InsuranceStatus.ACTIVE


async def test_deleting_the_whole_payment_takes_back_everything_it_gave():
    store = Store(
        [line("mp-1"), line("mp-2", RC), line("mp-3", ACCIDENT)],
        [title()], [insurance(), insurance(InsuranceType.ACCIDENT)],
    )

    await store.delete_payment()

    assert store.lines == {}
    assert store.title.expiration_date.year == 2026
    assert {ins.status for ins in store.insurances.values()} == {InsuranceStatus.CANCELLED}


async def test_a_line_is_kept_when_what_it_gave_could_not_be_taken_back():
    store = Store([line("mp-1")], [title()])
    store.licence_repository.update.side_effect = RuntimeError("database down")

    with pytest.raises(RuntimeError):
        await store.delete_line()

    assert "mp-1" in store.lines
