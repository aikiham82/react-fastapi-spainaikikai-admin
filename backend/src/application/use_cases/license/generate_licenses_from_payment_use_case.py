"""Generate licenses automatically from completed annual payment."""

import logging
from dataclasses import replace
from datetime import datetime
from typing import Collection, List, Optional

from src.domain.entities.license import (
    License, LicenseType, LicenseStatus,
    TechnicalGrade, InstructorCategory, AgeCategory,
    current_licences, grade_licence_among, title_among,
)
from src.domain.entities.member_payment import TITLE_PAYMENT_TYPES, MemberPayment, MemberPaymentType
from src.application.ports.license_repository import LicenseRepositoryPort

logger = logging.getLogger(__name__)

# Mapping from MemberPaymentType to license attributes
PAYMENT_TYPE_TO_LICENSE_ATTRS = {
    MemberPaymentType.LICENCIA_KYU: {
        "technical_grade": TechnicalGrade.KYU,
        "instructor_category": InstructorCategory.NONE,
        "age_category": AgeCategory.ADULTO,
        "license_type": LicenseType.KYU,
        "grade": "Kyu",
    },
    MemberPaymentType.LICENCIA_KYU_INFANTIL: {
        "technical_grade": TechnicalGrade.KYU,
        "instructor_category": InstructorCategory.NONE,
        "age_category": AgeCategory.INFANTIL,
        "license_type": LicenseType.KYU,
        "grade": "Kyu Infantil",
    },
    MemberPaymentType.LICENCIA_DAN: {
        "technical_grade": TechnicalGrade.DAN,
        "instructor_category": InstructorCategory.NONE,
        "age_category": AgeCategory.ADULTO,
        "license_type": LicenseType.DAN,
        "grade": "Dan",
    },
    MemberPaymentType.TITULO_FUKUSHIDOIN: {
        "technical_grade": TechnicalGrade.DAN,
        "instructor_category": InstructorCategory.FUKUSHIDOIN,
        "age_category": AgeCategory.ADULTO,
        "license_type": LicenseType.INSTRUCTOR,
        "grade": "Fukushidoin",
    },
    MemberPaymentType.TITULO_SHIDOIN: {
        "technical_grade": TechnicalGrade.DAN,
        "instructor_category": InstructorCategory.SHIDOIN,
        "age_category": AgeCategory.ADULTO,
        "license_type": LicenseType.INSTRUCTOR,
        "grade": "Shidoin",
    },
}


class GenerateLicensesFromPaymentUseCase:
    """Generate License entities from completed member payments."""

    def __init__(self, license_repository: LicenseRepositoryPort):
        self.license_repository = license_repository

    async def execute(
        self,
        member_payments: List[MemberPayment],
        payment_id: str,
        payment_year: int,
        keep_title_of: Collection[str] = (),
    ) -> List[License]:
        """Generate licenses for each license-type member payment.

        Args:
            member_payments: List of MemberPayment records (already filtered to license types).
            payment_id: The parent payment ID.
            payment_year: The year of the payment (determines license validity period).
            keep_title_of: Members whose title is paid for that year or later, so a grade does not remove it.

        Returns:
            List of created License entities.
        """
        created_licenses: List[License] = []
        issue_date = datetime(payment_year, 1, 1)
        expiration_date = datetime(payment_year, 12, 31, 23, 59, 59)
        past_year = payment_year < datetime.utcnow().year
        paying_a_title = {mp.member_id for mp in member_payments if mp.payment_type in TITLE_PAYMENT_TYPES}
        keeps_title = paying_a_title | set(keep_title_of)

        for mp in member_payments:
            attrs = PAYMENT_TYPE_TO_LICENSE_ATTRS.get(mp.payment_type)
            if not attrs:
                continue

            member_licenses = await self.license_repository.find_by_member_id(mp.member_id)
            pays_a_grade = mp.payment_type not in TITLE_PAYMENT_TYPES
            if pays_a_grade and not past_year and mp.member_id not in keeps_title:
                untitled = await self._give_up_titles(member_licenses, attrs, payment_id, expiration_date)
                if untitled:
                    created_licenses.append(untitled)
                    continue

            # Idempotency: check if license already exists for this member+year+type
            existing = await self.license_repository.find_active_by_member_year(
                member_id=mp.member_id,
                payment_year=payment_year,
                technical_grade=attrs["technical_grade"].value,
                instructor_category=attrs["instructor_category"].value,
            )
            if existing:
                logger.info(
                    "License already exists for member %s, type %s, year %d — skipping",
                    mp.member_id, mp.payment_type.value, payment_year
                )
                continue

            # Try to find an existing license for this member to renew
            renewable = self._find_renewable_license(member_licenses, attrs)
            if not renewable and mp.payment_type == MemberPaymentType.LICENCIA_DAN and not past_year:
                renewable = self._promote_to_first_dan(member_licenses)

            if renewable:
                updated = await self._renew(renewable, payment_id, expiration_date)
                created_licenses.append(updated)
                logger.info(
                    "Renewed license %s for member %s (type: %s, year: %d)",
                    renewable.license_number, mp.member_id, mp.payment_type.value, payment_year
                )
            elif past_year and member_licenses and pays_a_grade:
                logger.info(
                    "Member %s holds another licence: %s of %d recorded as history, no licence created",
                    mp.member_id, mp.payment_type.value, payment_year
                )
            else:
                # No existing license — create a new one
                prefix = f"LIC-{payment_year}-"
                count = await self.license_repository.count_by_license_number_prefix(prefix)
                license_number = f"{prefix}{count + 1:04d}"

                license = License(
                    license_number=license_number,
                    member_id=mp.member_id,
                    license_type=attrs["license_type"],
                    grade=attrs["grade"],
                    status=LicenseStatus.ACTIVE,
                    issue_date=issue_date,
                    expiration_date=expiration_date,
                    technical_grade=attrs["technical_grade"],
                    instructor_category=attrs["instructor_category"],
                    age_category=attrs["age_category"],
                    last_payment_id=payment_id,
                )

                created = await self.license_repository.create(license)
                created_licenses.append(created)
                logger.info(
                    "Created license %s for member %s (type: %s, year: %d)",
                    license_number, mp.member_id, mp.payment_type.value, payment_year
                )

        return created_licenses

    async def _renew(self, license: License, payment_id: str, expiration_date: datetime) -> License:
        license.expiration_date = max(expiration_date, license.expiration_date or expiration_date)
        license.renewal_date = datetime.utcnow()
        license.is_renewed = True
        license.status = LicenseStatus.ACTIVE
        license.last_payment_id = payment_id
        return await self.license_repository.update(license)

    async def _give_up_titles(
        self, licenses: List[License], attrs: dict, payment_id: str, expiration_date: datetime
    ) -> Optional[License]:
        """Paying a grade ends the title the payer was shown, on every licence that carries one.

        Returns the licence of that grade, renewed, or None when there was no title or no licence of that grade.
        """
        held = [lic for lic in licenses if lic.status != LicenseStatus.REVOKED]
        if title_among(current_licences(held)) == InstructorCategory.NONE:
            return None
        titled = [lic for lic in held if lic.instructor_category != InstructorCategory.NONE]

        kept = grade_licence_among([lic for lic in held if lic.technical_grade == attrs["technical_grade"]])
        renewed = None
        if kept:
            untitled = replace(kept)
            untitled.drop_title()
            renewed = await self._renew(untitled, payment_id, expiration_date)

        for lic in titled:
            if lic is kept:
                continue
            ended = replace(lic)
            if ended.holds_only_a_title():
                ended.annul()
            else:
                ended.drop_title()
            await self.license_repository.update(ended)
        return renewed

    @staticmethod
    def _find_renewable_license(
        licenses: List[License], attrs: dict
    ) -> Optional[License]:
        """Find the best license to renew matching the given attributes.

        Prefers the license with the latest expiration_date.
        """
        candidates = [
            lic for lic in licenses
            if lic.technical_grade == attrs["technical_grade"]
            and lic.instructor_category == attrs["instructor_category"]
        ]
        if not candidates:
            return None
        return max(candidates, key=lambda l: l.expiration_date or datetime.min)

    @staticmethod
    def _promote_to_first_dan(licenses: List[License]) -> Optional[License]:
        if any(lic.technical_grade == TechnicalGrade.DAN for lic in licenses):
            return None
        kyu_licences = [
            lic for lic in licenses
            if lic.technical_grade == TechnicalGrade.KYU and lic.instructor_category == InstructorCategory.NONE
        ]
        if not kyu_licences:
            return None
        latest = max(kyu_licences, key=lambda l: l.expiration_date or datetime.min)
        return replace(latest, technical_grade=TechnicalGrade.DAN, license_type=LicenseType.DAN, grade="1º Dan")
