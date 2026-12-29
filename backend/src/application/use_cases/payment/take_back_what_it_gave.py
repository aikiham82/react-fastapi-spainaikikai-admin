"""Take back the title and the insurance a payment line granted, before the line is deleted."""

import asyncio
from dataclasses import replace
from datetime import datetime
from typing import List, Optional

from src.application.ports.insurance_repository import InsuranceRepositoryPort
from src.application.ports.license_repository import LicenseRepositoryPort
from src.application.ports.member_payment_repository import MemberPaymentRepositoryPort
from src.application.use_cases.insurance.generate_insurance_from_payment_use_case import PAYMENT_TYPE_TO_INSURANCE_TYPE
from src.application.use_cases.license.generate_licenses_from_payment_use_case import PAYMENT_TYPE_TO_LICENSE_ATTRS
from src.domain.entities.insurance import Insurance
from src.domain.entities.license import InstructorCategory, License, LicenseStatus, end_of_year
from src.domain.entities.member_payment import TITLE_PAYMENT_TYPES, MemberPayment

IMPORTED_PAYMENT_PREFIX = "import_"
one_change_at_a_time = asyncio.Lock()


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
    held_by_member = await licences.find_by_member_id(line.member_id)
    for held in held_by_member:
        paying = lines_that_pay([line, *others], held, held_by_member)
        if held.instructor_category == InstructorCategory.NONE or line not in paying:
            continue
        rest = [other for other in paying if other is not line]
        titles = [other for other in rest if other.payment_type in TITLE_PAYMENT_TYPES]
        if held.last_payment_id not in {line.payment_id, *(title.payment_id for title in titles)}:
            continue
        licence = replace(held)
        from_this_payment = held.last_payment_id == line.payment_id
        given_by_payment = held.title_given_by_payment
        if given_by_payment is None:
            given_by_payment = from_this_payment and not held.is_renewed
        if given_by_payment and not titles:
            licence.give_up_title()
        else:
            follow_the_payments(licence, paying, rest)
        if from_this_payment:
            latest = max(titles, key=lambda title: title.payment_year, default=None)
            licence.last_payment_id = latest.payment_id if latest else None
        if licence != held:
            await licences.update(licence)


def lines_that_pay(lines: List[MemberPayment], licence: License, held_by_member: List[License]) -> List[MemberPayment]:
    """The licence lines that pay for one licence: its own title and its grade, never another title the member holds."""
    if licence.status == LicenseStatus.REVOKED:
        return []
    titles_held = {held.instructor_category for held in held_by_member if held.status != LicenseStatus.REVOKED}
    has_title = licence.instructor_category != InstructorCategory.NONE

    def pays(line: MemberPayment) -> bool:
        attributes = PAYMENT_TYPE_TO_LICENSE_ATTRS.get(line.payment_type)
        if attributes is None:
            return False
        if line.payment_type not in TITLE_PAYMENT_TYPES:
            return attributes["license_type"] == licence.license_type
        title = attributes["instructor_category"]
        return title == licence.instructor_category or (
            title not in titles_held and (has_title or attributes["license_type"] == licence.license_type)
        )

    return [line for line in lines if pays(line)]


def follow_the_payments(licence: License, before: List[MemberPayment], after: List[MemberPayment]) -> None:
    """Expire on the later of the date it had before any payment and the last year still paid.

    A date that its payments do not explain was set by the federation, and stays. A licence renewed before
    2026-12-29 did not keep the date it had: it is taken as the end of the year before the first one paid.
    """
    had = licence.expiration_before_payments
    if had is None and licence.is_renewed and not licence.title_given_by_payment:
        had = end_of_year(min(line.payment_year for line in before) - 1)
    if not licence.expiration_date or licence.expiration_date.year != _last_year(before, had):
        return
    licence.expiration_before_payments = had
    year = _last_year(after, had) or licence.expiration_date.year - 1
    if year != licence.expiration_date.year:
        licence.expire_on(had if had and had.year == year else end_of_year(year))


def _last_year(lines: List[MemberPayment], had: Optional[datetime]) -> Optional[int]:
    return max([line.payment_year for line in lines] + ([had.year] if had else []), default=None)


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
