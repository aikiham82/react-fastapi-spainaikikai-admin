"""Take back the title and the insurance a payment line granted, before the line is deleted."""

from dataclasses import replace
from datetime import datetime
from typing import List

from src.application.ports.insurance_repository import InsuranceRepositoryPort
from src.application.ports.license_repository import LicenseRepositoryPort
from src.application.ports.member_payment_repository import MemberPaymentRepositoryPort
from src.application.use_cases.insurance.generate_insurance_from_payment_use_case import PAYMENT_TYPE_TO_INSURANCE_TYPE
from src.application.use_cases.license.generate_licenses_from_payment_use_case import PAYMENT_TYPE_TO_LICENSE_ATTRS
from src.domain.entities.insurance import Insurance
from src.domain.entities.license import InstructorCategory, License, LicenseStatus
from src.domain.entities.member_payment import TITLE_PAYMENT_TYPES, MemberPayment

IMPORTED_PAYMENT_PREFIX = "import_"


async def take_back_what_it_gave(
    line: MemberPayment,
    member_payments: MemberPaymentRepositoryPort,
    licences: LicenseRepositoryPort,
    insurances: InsuranceRepositoryPort,
) -> None:
    """A title or insurance lasts while a completed line pays for it; a kyu or dan licence keeps its date."""
    if not line.covers_insurance:
        return
    others = [
        other for other in await member_payments.find_by_member_id(line.member_id)
        if other.id != line.id and other.is_completed
    ]
    if line.payment_type in TITLE_PAYMENT_TYPES:
        await _take_back_title(line, others, licences)
    await _take_back_insurances(line, others, insurances)


async def _take_back_title(line: MemberPayment, others: List[MemberPayment], licences: LicenseRepositoryPort) -> None:
    titled = [
        licence for licence in await licences.find_by_member_id(line.member_id)
        if licence.instructor_category != InstructorCategory.NONE and licence.status != LicenseStatus.REVOKED
    ]
    titles_held = {licence.instructor_category for licence in titled}

    def pays_for(payment: MemberPayment, licence: License) -> bool:
        """The title it names, or the only one there is when the federation has changed it since."""
        if payment.payment_type not in TITLE_PAYMENT_TYPES:
            return False
        title = PAYMENT_TYPE_TO_LICENSE_ATTRS[payment.payment_type]["instructor_category"]
        return title == licence.instructor_category or title not in titles_held

    for held in titled:
        titles = [other for other in others if pays_for(other, held)]
        if not pays_for(line, held) or held.last_payment_id not in {line.payment_id, *(t.payment_id for t in titles)}:
            continue
        licence = replace(held)
        latest = max(titles, key=lambda title: title.payment_year, default=None)
        from_this_payment = held.last_payment_id == line.payment_id
        given_by_payment = held.title_given_by_payment or (from_this_payment and not held.is_renewed)
        if latest and latest.payment_year >= line.payment_year:
            if not from_this_payment:
                continue
            licence.last_payment_id = latest.payment_id
        elif given_by_payment and not latest:
            licence.give_up_title()
        elif held.expiration_date and held.expiration_date.year == line.payment_year:
            licence.expire_back_on(_expiration_without(line, others, held))
            licence.last_payment_id = latest.payment_id if latest else None
        else:
            continue
        await licences.update(licence)


def _expiration_without(line: MemberPayment, others: List[MemberPayment], licence: License) -> datetime:
    """The latest date still paid before that line's year, or the one the licence had before any payment.

    A licence renewed before 2026-12-29 did not keep that date: it is taken as the end of the previous year.
    """
    paid = [
        _end_of(other.payment_year) for other in others
        if other.is_license_payment and other.payment_year < line.payment_year
    ]
    if licence.title_given_by_payment:
        return max(paid)
    return max([licence.expiration_before_payments or _end_of(line.payment_year - 1), *paid])


def _end_of(year: int) -> datetime:
    return datetime(year, 12, 31, 23, 59, 59)


async def _take_back_insurances(
    line: MemberPayment, others: List[MemberPayment], insurances: InsuranceRepositoryPort
) -> None:
    for held in await insurances.find_by_member_id(line.member_id):
        if held.payment_id != line.payment_id or not _pays_for(line, held):
            continue
        insurance = replace(held)
        heir = next((other for other in others if _pays_for(other, held) and _covers_its_season(other, held)), None)
        if heir:
            insurance.payment_id = heir.payment_id
        else:
            insurance.cancel()
        await insurances.update(insurance)


def _pays_for(line: MemberPayment, insurance: Insurance) -> bool:
    return insurance.insurance_type in {PAYMENT_TYPE_TO_INSURANCE_TYPE.get(covered) for covered in line.covered_types}


def _covers_its_season(line: MemberPayment, insurance: Insurance) -> bool:
    if line.payment_id == insurance.payment_id:
        return True
    paid_on_unknown_day = line.payment_type in TITLE_PAYMENT_TYPES and line.payment_id.startswith(IMPORTED_PAYMENT_PREFIX)
    return (
        not paid_on_unknown_day
        and insurance.end_date is not None and insurance.end_date.year == line.season_covered
    )
