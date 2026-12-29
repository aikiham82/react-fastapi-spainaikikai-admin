"""Take back the title and the insurance a payment line granted, before the line is deleted."""

from dataclasses import replace
from typing import List

from src.application.ports.insurance_repository import InsuranceRepositoryPort
from src.application.ports.license_repository import LicenseRepositoryPort
from src.application.ports.member_payment_repository import MemberPaymentRepositoryPort
from src.application.use_cases.insurance.generate_insurance_from_payment_use_case import PAYMENT_TYPE_TO_INSURANCE_TYPE
from src.domain.entities.insurance import Insurance, InsuranceStatus, insurance_season_year
from src.domain.entities.license import InstructorCategory, LicenseStatus
from src.domain.entities.member_payment import TITLE_PAYMENT_TYPES, MemberPayment


async def take_back_what_it_gave(
    line: MemberPayment,
    member_payments: MemberPaymentRepositoryPort,
    licences: LicenseRepositoryPort,
    insurances: InsuranceRepositoryPort,
) -> None:
    """A title or insurance lasts while a completed line pays for it; a kyu or dan licence keeps its date."""
    pays_title = line.payment_type in TITLE_PAYMENT_TYPES
    if not pays_title and not line.covers_insurance:
        return
    others = [
        other for other in await member_payments.find_by_member_id(line.member_id)
        if other.id != line.id and other.is_completed
    ]
    if pays_title:
        await _take_back_title(line, others, licences)
    await _take_back_insurances(line, others, insurances)


async def _take_back_title(line: MemberPayment, others: List[MemberPayment], licences: LicenseRepositoryPort) -> None:
    titles = [other for other in others if other.payment_type in TITLE_PAYMENT_TYPES]
    latest = max(titles, key=lambda other: other.payment_year, default=None)
    still_paid = latest is not None and latest.payment_year >= line.payment_year
    title_payments = {other.payment_id for other in titles} | {line.payment_id}

    for held in await licences.find_by_member_id(line.member_id):
        if (
            held.instructor_category == InstructorCategory.NONE
            or held.status == LicenseStatus.REVOKED
            or held.last_payment_id not in title_payments
        ):
            continue
        licence = replace(held)
        from_this_payment = held.last_payment_id == line.payment_id
        if still_paid:
            if not from_this_payment:
                continue
            licence.last_payment_id = latest.payment_id
        elif not held.is_renewed:
            if not from_this_payment:
                continue
            licence.give_up_title()
        elif held.expiration_date and held.expiration_date.year == line.payment_year:
            licence.end_the_year_before()
            licence.last_payment_id = latest.payment_id if latest else None
        else:
            continue
        await licences.update(licence)


async def _take_back_insurances(
    line: MemberPayment, others: List[MemberPayment], insurances: InsuranceRepositoryPort
) -> None:
    for held in await insurances.find_by_member_id(line.member_id):
        if (
            held.payment_id != line.payment_id
            or held.status == InsuranceStatus.CANCELLED
            or not _pays_for(line, held)
        ):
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
    season = line.payment_year if line.is_insurance_payment else insurance_season_year(line.created_at)
    return insurance.end_date is not None and insurance.end_date.year == season
