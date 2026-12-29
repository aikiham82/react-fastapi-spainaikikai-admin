"""Deleting a paid title or insurance takes back the title and the insurance that payment granted."""

import asyncio
import random
from dataclasses import replace
from datetime import datetime
from unittest.mock import AsyncMock

import pytest

from src.application.use_cases.license.generate_licenses_from_payment_use_case import GenerateLicensesFromPaymentUseCase
from src.application.use_cases.license.update_license_use_case import UpdateLicenseUseCase
from src.application.use_cases.payment.delete_member_payment_use_case import DeleteMemberPaymentUseCase
from src.application.use_cases.payment.delete_payment_use_case import DeletePaymentUseCase
from src.application.use_cases.payment.update_member_payment_use_case import UpdateMemberPaymentUseCase
from src.domain.entities.insurance import Insurance, InsuranceStatus, InsuranceType, insurance_season
from src.domain.entities.license import InstructorCategory, License, LicenseStatus, LicenseType, TechnicalGrade
from src.domain.entities.member_payment import MemberPayment, MemberPaymentStatus, MemberPaymentType
from src.domain.exceptions.payment import InvalidPaymentDataError, InvalidPaymentStatusError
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


def end_of(year):
    return datetime(year, 12, 31, 23, 59, 59)


def title(renewed=True, grade="3º Dan", year=2027, payment_id="p-1", issued=datetime(2020, 1, 1), before=None,
          licence_id="lic-title", category=InstructorCategory.SHIDOIN):
    return License(
        id=licence_id, license_number="100", member_id=MEMBER, license_type=LicenseType.DAN, grade=grade,
        technical_grade=TechnicalGrade.DAN, instructor_category=category, is_renewed=renewed,
        issue_date=issued, expiration_date=end_of(year), last_payment_id=payment_id,
        expiration_before_payments=end_of(before) if before else None,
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
        repository.update.side_effect = lambda entity: stored.__setitem__(entity.id, entity) or entity
        repository.create.side_effect = lambda entity: stored.__setitem__("lic-title", replace(entity, id="lic-title"))
        repository.find_active_by_member_year.side_effect = lambda member_id, payment_year, **kind: next((
            entity for entity in stored.values()
            if entity.status == LicenseStatus.ACTIVE and entity.issue_date >= datetime(payment_year, 1, 1)
            and entity.expiration_date <= end_of(payment_year)
            and (entity.technical_grade.value, entity.instructor_category.value) == tuple(kind.values())
        ), None)
        repository.count_by_license_number_prefix.return_value = 0
        return repository

    async def pay(self, paid):
        self.lines[paid.id] = paid
        await GenerateLicensesFromPaymentUseCase(self.licence_repository).execute(
            [paid], paid.payment_id, paid.payment_year
        )

    async def edit_by_hand(self, **changes):
        self.licence_repository.find_by_id.side_effect = self.licences.get
        await UpdateLicenseUseCase(self.licence_repository).execute("lic-title", **changes)

    async def move_line(self, line_id, year):
        self.member_payments.exists_for_member_year_type.return_value = False
        self.member_payments.update.side_effect = lambda mp: self.lines.__setitem__(mp.id, mp) or mp
        await UpdateMemberPaymentUseCase(
            self.member_payments, self.payments, self.licence_repository, self.insurance_repository
        ).execute(line_id, payment_year=year)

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


async def test_a_title_renewed_before_its_date_was_kept_expires_the_year_before():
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

    assert store.title == replace(renewed_later, expiration_before_payments=end_of(2025))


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


async def test_paying_ahead_and_deleting_does_not_give_the_year_in_between():
    store = Store([], [title(payment_id=None, renewed=False, year=2025)])

    await store.pay(line("mp-1", year=2027))
    assert store.title.expiration_date == end_of(2027)
    await store.delete_line()

    assert (store.title.expiration_date, store.title.status) == (end_of(2025), LicenseStatus.EXPIRED)
    assert store.title.instructor_category == InstructorCategory.SHIDOIN


@pytest.mark.parametrize("order", [("mp-26", "mp-27"), ("mp-27", "mp-26")])
async def test_deleting_every_payment_leaves_the_date_it_had_before_all_of_them(order):
    store = Store([], [title(payment_id=None, renewed=False, year=2025)])
    await store.pay(line("mp-26", year=2026, payment_id="p-26"))
    await store.pay(line("mp-27", year=2027, payment_id="p-27"))

    for line_id in order:
        await store.delete_line(line_id)

    assert store.title.expiration_date == end_of(2025)


@pytest.mark.parametrize("order", [("mp-26", "mp-27"), ("mp-27", "mp-26")])
async def test_a_title_that_payments_gave_goes_with_the_last_of_them(order):
    store = Store([])
    await store.pay(line("mp-26", year=2026, payment_id="p-26"))
    await store.pay(line("mp-27", year=2027, payment_id="p-27"))

    await store.delete_line(order[0])
    assert store.title.status == LicenseStatus.ACTIVE
    await store.delete_line(order[1])

    assert store.title.status == LicenseStatus.REVOKED


async def test_a_title_given_paid_and_deleted_twice_is_annulled_again():
    store = Store([])
    for line_id, year in (("mp-1", 2027), ("mp-2", 2026)):
        await store.pay(line(line_id, year=year, payment_id=f"p-{year}"))
        assert store.title.expiration_date == end_of(year)
        await store.delete_line(line_id)
        assert store.title.status == LicenseStatus.REVOKED


async def test_a_dan_licence_paid_the_year_before_keeps_that_year():
    store = Store([line("mp-dan", DAN, year=2026, payment_id="p-dan"), line("mp-1")], [title(before=2025)])

    await store.delete_line()

    assert store.title.expiration_date == end_of(2026)


async def test_a_date_the_federation_moved_afterwards_is_untouched():
    extended = title(year=2028, before=2026)
    store = Store([line("mp-1")], [extended])

    await store.delete_line()

    assert store.title == replace(extended, last_payment_id=None)


async def test_a_line_moved_to_another_year_still_takes_its_title_back():
    store = Store([], [title(payment_id=None, renewed=False, year=2025)])
    await store.pay(line("mp-1", year=2027))

    await store.move_line("mp-1", 2026)
    assert store.title.expiration_date == end_of(2026)
    await store.delete_line()

    assert store.title.expiration_date == end_of(2025)


async def test_moving_a_line_to_a_past_year_never_shortens_what_the_title_already_had():
    store = Store([], [title(payment_id=None, renewed=False, year=2026)])
    await store.pay(line("mp-1", year=2027))

    await store.move_line("mp-1", 2025)

    assert store.title.expiration_date == end_of(2026)


@pytest.mark.parametrize("last_payment", ["p-1", "p-2"])
async def test_two_titles_paid_for_the_same_year_cover_each_other_when_only_one_licence_holds_a_title(last_payment):
    other = line("mp-2", MemberPaymentType.TITULO_FUKUSHIDOIN, payment_id="p-2")
    store = Store([line("mp-1"), other], [title(payment_id=last_payment)])

    await store.delete_line()

    assert (store.title.expiration_date, store.title.last_payment_id) == (end_of(2027), "p-2")


async def test_a_fukushidoin_payment_does_not_keep_a_separate_shidoin():
    fukushidoin = title(payment_id="p-2", licence_id="lic-other", category=InstructorCategory.FUKUSHIDOIN)
    store = Store(
        [line("mp-1"), line("mp-2", MemberPaymentType.TITULO_FUKUSHIDOIN, payment_id="p-2")],
        [title(renewed=False, grade="Shidoin"), fukushidoin],
    )

    await store.delete_line()

    assert store.title.status == LicenseStatus.REVOKED
    assert store.licences["lic-other"] == fukushidoin


async def test_a_title_an_older_payment_created_is_not_lost_with_a_payment_that_did_not_renew_it():
    created = title(renewed=False, grade="Shidoin", payment_id="p-old", year=2028)
    store = Store([line("mp-old", year=2026, payment_id="p-old"), line("mp-1")], [created])

    await store.delete_line()

    assert store.title == created


async def test_deleting_an_older_title_does_not_retie_a_licence_of_a_third_payment():
    held = title(payment_id="p-past", before=2024)
    store = Store([
        line("mp-1", year=2026), line("mp-2", payment_id="p-2"), line("mp-past", year=2025, payment_id="p-past"),
    ], [held])

    await store.delete_line()

    assert store.title == held


async def test_an_annulled_rc_stays_annulled_and_passes_to_the_payment_that_remains():
    annulled = replace(insurance(), status=InsuranceStatus.CANCELLED)
    store = Store([line("mp-1"), line("mp-2", RC, payment_id="p-2")], insurances=[annulled])

    await store.delete_line()

    assert (store.rc.status, store.rc.payment_id) == (InsuranceStatus.CANCELLED, "p-2")


async def test_an_rc_paid_twice_in_the_same_payment_is_kept_whatever_its_dates():
    store = Store([line("mp-1"), line("mp-2", RC)], insurances=[insurance(season=2028)])

    await store.delete_line()

    assert store.rc.status == InsuranceStatus.ACTIVE


async def test_an_imported_title_does_not_keep_an_rc_since_nobody_knows_the_day_it_was_paid():
    imported = line("mp-2", year=2026, payment_id="import_20261121_3", paid_on=datetime(2026, 11, 21))
    store = Store([line("mp-1"), imported], insurances=[insurance()])

    await store.delete_line()

    assert store.rc.status == InsuranceStatus.CANCELLED


async def test_a_line_that_could_not_be_deleted_is_reported():
    store = Store([line("mp-1")])
    store.member_payments.delete.side_effect = None
    store.member_payments.delete.return_value = False

    with pytest.raises(InvalidPaymentDataError):
        await store.delete_line()
    with pytest.raises(InvalidPaymentStatusError):
        await store.delete_payment()

    store.payments.delete.assert_not_called()


async def test_a_title_the_federation_gave_back_is_not_lost_with_the_next_payment():
    given = replace(title(payment_id="p-26", year=2026), title_given_by_payment=True)
    store = Store([line("mp-26", year=2026, payment_id="p-26")], [given])
    await store.delete_line("mp-26")
    assert store.title.instructor_category == InstructorCategory.NONE
    await store.edit_by_hand(instructor_category="shidoin")
    await store.pay(line("mp-1", year=2027))

    await store.delete_line()

    assert (store.title.instructor_category, store.title.expiration_date) == (InstructorCategory.SHIDOIN, end_of(2026))


async def test_a_deleted_fukushidoin_line_leaves_the_separate_shidoin_of_its_payment():
    shidoin = title()
    fukushidoin = title(renewed=False, grade="Fukushidoin", licence_id="lic-other", category=InstructorCategory.FUKUSHIDOIN)
    store = Store([line("mp-1", MemberPaymentType.TITULO_FUKUSHIDOIN)], [shidoin, fukushidoin])

    await store.delete_line()

    assert store.title == shidoin
    assert store.licences["lic-other"].status == LicenseStatus.REVOKED


@pytest.mark.parametrize("paid", [
    line("mp-other", MemberPaymentType.SEGURO_ACCIDENTES, year=2026, payment_id="p-2"),
    line("mp-other", MemberPaymentType.CUOTA_CLUB, year=2026, payment_id="p-2"),
    line("mp-other", MemberPaymentType.LICENCIA_KYU, year=2026, payment_id="p-2"),
], ids=["an-insurance", "the-club-fee", "another-licence"])
async def test_a_line_that_does_not_pay_that_licence_gives_the_title_no_extra_year(paid):
    store = Store([paid, line("mp-1")], [title(before=2025)])

    await store.delete_line()

    assert store.title.expiration_date == end_of(2025)


async def test_a_given_title_goes_back_to_the_last_year_paid_not_to_the_one_in_between():
    store = Store([])
    await store.pay(line("mp-25", year=2025, payment_id="p-25"))
    await store.pay(line("mp-27", year=2027, payment_id="p-27"))

    await store.delete_line("mp-27")

    assert store.title.expiration_date == end_of(2025)


async def test_a_title_only_licence_renewed_before_its_date_was_kept_is_not_lost():
    earlier = line("mp-26", year=2026, payment_id="p-26")
    store = Store([earlier], [title(grade="Shidoin", year=2026, payment_id="p-26")])
    await store.pay(line("mp-1", year=2027))

    await store.delete_line()

    assert (store.title.status, store.title.expiration_date) == (LicenseStatus.ACTIVE, end_of(2026))
    await store.delete_line("mp-26")
    assert (store.title.status, store.title.expiration_date) == (LicenseStatus.EXPIRED, end_of(2025))


async def test_moving_the_only_line_left_of_a_given_title_moves_it_to_that_year():
    store = Store([])
    await store.pay(line("mp-26", year=2026, payment_id="p-26"))
    await store.pay(line("mp-27", year=2027, payment_id="p-27"))
    await store.delete_line("mp-26")

    await store.move_line("mp-27", 2024)

    assert store.title.expiration_date == end_of(2024)


@pytest.mark.parametrize("order", [("mp-old", "mp-26"), ("mp-26", "mp-old")])
async def test_a_year_paid_after_an_older_renewal_is_not_taken_for_a_date_it_already_had(order):
    store = Store([line("mp-old", year=2027, payment_id="p-old")], [title(payment_id="p-old")])
    await store.pay(line("mp-26", year=2026, payment_id="p-26"))

    for line_id in order:
        await store.delete_line(line_id)

    assert store.title.expiration_date == end_of(2025)


@pytest.mark.parametrize("order", [("mp-26", "mp-27"), ("mp-27", "mp-26")])
async def test_two_renewals_older_than_the_kept_date_leave_no_year_unpaid(order):
    lines = [line("mp-26", year=2026, payment_id="p-26"), line("mp-27", year=2027, payment_id="p-27")]
    store = Store(lines, [title(payment_id="p-27")])

    for line_id in order:
        await store.delete_line(line_id)

    assert store.title.expiration_date == end_of(2025)


@pytest.mark.parametrize("payment_type", [MemberPaymentType.TITULO_SHIDOIN, DAN])
async def test_moving_a_line_away_and_back_leaves_the_licence_as_paid(payment_type):
    category = InstructorCategory.SHIDOIN if payment_type != DAN else InstructorCategory.NONE
    store = Store([], [title(payment_id=None, renewed=False, year=2026, category=category)])
    await store.pay(line("mp-1", payment_type, year=2027))

    await store.move_line("mp-1", 2025)
    assert store.title.expiration_date == end_of(2026)
    await store.move_line("mp-1", 2027)

    assert store.title.expiration_date == end_of(2027)


async def test_moving_and_deleting_a_line_keeps_the_year_another_line_pays():
    store = Store([], [title(payment_id=None, renewed=False, year=2025)])
    await store.pay(line("mp-26", year=2026, payment_id="p-26"))
    await store.pay(line("mp-27", year=2027, payment_id="p-27"))

    await store.move_line("mp-27", 2024)
    assert store.title.expiration_date == end_of(2026)
    await store.delete_line("mp-27")

    assert (store.title.expiration_date, store.title.last_payment_id) == (end_of(2026), "p-26")


async def test_a_date_the_federation_set_on_a_given_title_survives_the_payments():
    store = Store([])
    await store.pay(line("mp-26", year=2026, payment_id="p-26"))
    await store.edit_by_hand(expiration_date=end_of(2027))
    await store.pay(line("mp-27", year=2027, payment_id="p-27"))

    await store.delete_line("mp-27")

    assert store.title.expiration_date == end_of(2027)
    await store.delete_line("mp-26")
    assert (store.title.status, store.title.expiration_date) == (LicenseStatus.ACTIVE, end_of(2027))


@pytest.mark.parametrize("known", [True, False], ids=["", "stored-before-knowing-who-gave-it"])
async def test_a_title_the_federation_named_is_not_taken_with_a_line_turned_into_a_title(known):
    store = Store([])
    await store.pay(line("mp-1", DAN))
    if not known:
        store.licences["lic-title"] = replace(store.title, title_given_by_payment=None)
    await store.edit_by_hand(instructor_category="shidoin")
    store.lines["mp-1"] = replace(store.lines["mp-1"], payment_type=MemberPaymentType.TITULO_SHIDOIN)

    await store.delete_line()

    assert (store.title.instructor_category, store.title.expiration_date) == (InstructorCategory.SHIDOIN, end_of(2026))


async def test_moving_a_shidoin_line_ignores_the_fukushidoin_the_member_also_holds():
    fukushidoin = title(
        payment_id=None, renewed=False, year=2026, licence_id="lic-other", category=InstructorCategory.FUKUSHIDOIN
    )
    store = Store([], [title(payment_id=None, renewed=False, year=2026), fukushidoin])
    await store.pay(line("mp-1", year=2027))

    await store.move_line("mp-1", 2026)
    await store.delete_line()

    assert store.title.expiration_date == end_of(2026)
    assert store.licences["lic-other"] == fukushidoin


async def test_two_lines_deleted_at_once_do_not_shelter_each_other():
    store = Store(
        [line("mp-1"), line("mp-2", RC, payment_id="p-2")], [title(before=2025)], insurances=[insurance()]
    )


    async def read_after_a_pause(_):
        found = list(store.lines.values())
        await asyncio.sleep(0)
        return found

    store.member_payments.find_by_member_id.side_effect = read_after_a_pause

    await asyncio.gather(store.delete_line("mp-1"), store.delete_line("mp-2"))

    assert store.rc.status == InsuranceStatus.CANCELLED


async def test_the_exact_day_it_expired_before_being_paid_comes_back():
    mid_year = datetime(2025, 6, 30)
    store = Store([], [replace(title(payment_id=None, renewed=False), expiration_date=mid_year)])
    await store.pay(line("mp-1"))

    await store.delete_line()

    assert store.title.expiration_date == mid_year


async def test_an_annulled_licence_with_the_title_paid_does_not_hide_that_it_paid_the_one_in_force():
    annulled = replace(
        title(licence_id="lic-other", category=InstructorCategory.FUKUSHIDOIN, payment_id=None), status=LicenseStatus.REVOKED
    )
    store = Store([line("mp-1", MemberPaymentType.TITULO_FUKUSHIDOIN)], [title(before=2025), annulled])

    await store.delete_line()

    assert store.title.expiration_date == end_of(2025)


async def test_a_dan_licence_a_payment_created_moves_to_the_exact_year_of_its_line():
    store = Store([])
    await store.pay(line("mp-1", DAN, year=2027))

    await store.move_line("mp-1", 2025)

    assert store.title.expiration_date == end_of(2025)


async def test_moving_a_line_keeps_the_day_a_renewed_licence_was_issued():
    store = Store([], [title(payment_id=None, renewed=False, year=2025)])
    await store.pay(line("mp-1", year=2026))

    await store.move_line("mp-1", 2027)

    assert (store.title.issue_date, store.title.expiration_date) == (datetime(2020, 1, 1), end_of(2027))


async def test_a_line_set_as_pending_moved_and_deleted_leaves_no_unpaid_title():
    store = Store([], [title(payment_id=None, renewed=False, year=2025)])
    await store.pay(line("mp-1", year=2027))
    store.lines["mp-1"] = replace(store.lines["mp-1"], status=MemberPaymentStatus.PENDING)

    await store.move_line("mp-1", 2026)
    await store.delete_line()

    assert store.title.expiration_date == end_of(2025)


YEARS = range(2024, 2028)


@pytest.mark.parametrize("had", [None, 2024, 2025, 2026])
@pytest.mark.parametrize("payment_type", [MemberPaymentType.TITULO_SHIDOIN, DAN])
async def test_any_order_of_paying_moving_and_deleting_leaves_exactly_what_is_paid(had, payment_type):
    """100 random histories for each start: after every step the licence lasts what it had or what is still paid."""
    pays_title = payment_type != DAN
    category = InstructorCategory.SHIDOIN if pays_title else InstructorCategory.NONE
    for seed in range(100):
        chance = random.Random(seed)
        store = Store([], [title(payment_id=None, renewed=False, year=had, category=category)] if had else [])
        history = []
        for step in range(8):
            free = [year for year in YEARS if year not in {paid.payment_year for paid in store.lines.values()}]
            action = chance.choice(["pay", "move", "delete"] if pays_title else ["pay", "move"])
            if action == "pay" and free:
                year = chance.choice(free)
                history.append(f"pay {year}")
                await store.pay(line(f"mp-{step}", payment_type, year=year, payment_id=f"p-{step}"))
            elif store.lines and action != "pay":
                moved = chance.choice(sorted(store.lines))
                year = chance.choice(free) if action == "move" and free else None
                history.append(f"{action} {store.lines[moved].payment_year} {year or ''}")
                if action == "delete":
                    await store.delete_line(moved)
                elif year:
                    await store.move_line(moved, year)
            paid = [stored.payment_year for stored in store.lines.values()]
            if not store.licences:
                continue
            if paid or had:
                assert store.title.expiration_date == end_of(max([*paid, *([had] if had else [])])), history
                assert store.title.status != LicenseStatus.REVOKED, history
            else:
                assert store.title.status == LicenseStatus.REVOKED, history
