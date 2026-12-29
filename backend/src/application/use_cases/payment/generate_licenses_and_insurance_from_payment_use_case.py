"""Generate the licences and insurance a completed payment pays for."""

import logging
from datetime import datetime
from typing import List, Optional, Set

from src.application.ports.insurance_repository import InsuranceRepositoryPort
from src.application.ports.license_repository import LicenseRepositoryPort
from src.application.ports.member_payment_repository import MemberPaymentRepositoryPort
from src.application.use_cases.insurance.generate_insurance_from_payment_use_case import GenerateInsuranceFromPaymentUseCase
from src.application.use_cases.license.generate_licenses_from_payment_use_case import GenerateLicensesFromPaymentUseCase
from src.application.use_cases.payment.one_change_at_a_time import one_change_at_a_time
from src.application.use_cases.payment.paid_titles import paid_titles_by_member
from src.domain.entities.member_payment import TITLE_PAYMENT_TYPES, MemberPayment, MemberPaymentType

logger = logging.getLogger(__name__)


class GenerateLicensesAndInsuranceFromPaymentUseCase:
    """Create or renew License and Insurance entities from completed member payments.

    Fukushidoin and Shidoin payments implicitly include RC insurance,
    so synthetic SEGURO_RC payments are added for those members
    unless an explicit SEGURO_RC payment already exists.

    Failures are logged and swallowed: the payment is already recorded.
    """

    def __init__(
        self,
        license_repository: Optional[LicenseRepositoryPort],
        insurance_repository: Optional[InsuranceRepositoryPort],
        member_payment_repository: MemberPaymentRepositoryPort,
    ):
        self.license_repository = license_repository
        self.insurance_repository = insurance_repository
        self.member_payment_repository = member_payment_repository

    async def execute(
        self,
        member_payments: List[MemberPayment],
        payment_id: str,
        payment_year: int,
        paid_at: datetime,
    ) -> None:
        async with one_change_at_a_time:
            await self._generate(member_payments, payment_id, payment_year, paid_at)

    async def _generate(
        self,
        member_payments: List[MemberPayment],
        payment_id: str,
        payment_year: int,
        paid_at: datetime,
    ) -> None:
        license_payments = [mp for mp in member_payments if mp.is_license_payment]
        insurance_payments = [mp for mp in member_payments if mp.is_insurance_payment]

        members_with_rc = {
            mp.member_id for mp in member_payments if mp.payment_type == MemberPaymentType.SEGURO_RC
        }
        for ip in member_payments:
            if ip.payment_type in TITLE_PAYMENT_TYPES and ip.member_id not in members_with_rc:
                insurance_payments.append(MemberPayment(
                    payment_id=ip.payment_id,
                    member_id=ip.member_id,
                    payment_year=ip.payment_year,
                    payment_type=MemberPaymentType.SEGURO_RC,
                    concept=f"Seguro RC (incluido en {ip.payment_type.value})",
                    amount=0.0,
                    status=ip.status,
                ))

        if license_payments and self.license_repository:
            try:
                keep_title_of = await self._members_whose_title_is_paid(license_payments, payment_id, payment_year, paid_at)
                await GenerateLicensesFromPaymentUseCase(self.license_repository).execute(
                    license_payments, payment_id, payment_year, keep_title_of
                )
            except Exception:
                logger.exception("Failed to auto-generate licenses for payment %s", payment_id)

        if insurance_payments and self.insurance_repository:
            try:
                await GenerateInsuranceFromPaymentUseCase(self.insurance_repository).execute(
                    insurance_payments, payment_id, paid_at
                )
            except Exception:
                logger.exception("Failed to auto-generate insurance for payment %s", payment_id)

    async def _members_whose_title_is_paid(
        self, license_payments: List[MemberPayment], payment_id: str, payment_year: int, paid_at: datetime
    ) -> Set[str]:
        """The money is already in, so a grade paid on top of a paid title is reported for a manual refund."""
        paying_grade = {mp.member_id for mp in license_payments if mp.payment_type not in TITLE_PAYMENT_TYPES}
        paid_titles = await paid_titles_by_member(self.member_payment_repository, paying_grade, payment_year, paid_at)
        paid_apart = [member_id for member_id, title in paid_titles.items() if title.payment_id != payment_id]
        if paid_apart:
            logger.error("Payment %s charged a grade to members with a paid title, review by hand: %s", payment_id, paid_apart)
        return set(paid_titles)
