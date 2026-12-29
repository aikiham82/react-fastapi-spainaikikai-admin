"""Get the insurances the insurance download carries."""

import asyncio
from typing import List, Optional

from src.application.ports.payment_repository import PaymentRepositoryPort
from src.application.use_cases.insurance.get_all_insurances_use_case import GetAllInsurancesUseCase
from src.domain.entities.insurance import Insurance, InsuranceStatus, InsuranceType, insurance_season_year
from src.domain.entities.payment import Payment, PaymentStatus
from src.domain.exceptions.insurance import InvalidInsuranceDataError
from src.domain.spain_time import year_in_spain


class GetInsurancesForExportUseCase:
    """Insurances by status and type; the year is a season for accidents and a calendar year for RC."""

    def __init__(self, get_all_insurances: GetAllInsurancesUseCase, payment_repository: PaymentRepositoryPort):
        self.get_all_insurances = get_all_insurances
        self.payment_repository = payment_repository

    async def execute(
        self,
        club_id: Optional[str] = None,
        status: Optional[InsuranceStatus] = None,
        insurance_type: Optional[InsuranceType] = None,
        year: Optional[int] = None,
    ) -> List[Insurance]:
        if year is not None and insurance_type is None:
            raise InvalidInsuranceDataError("Elige el tipo de seguro para filtrar por año")

        insurances = [
            insurance for insurance in await self.get_all_insurances.execute(limit=0, club_id=club_id)
            if (status is None or insurance.effective_status == status)
            and (insurance_type is None or insurance.insurance_type == insurance_type)
        ]
        if year is None:
            return insurances
        if insurance_type == InsuranceType.ACCIDENT:
            return [i for i in insurances if i.start_date and insurance_season_year(i.start_date) == year]

        payment_ids = list({i.payment_id for i in insurances if i.payment_id})
        found = await asyncio.gather(*(self.payment_repository.find_by_id(pid) for pid in payment_ids))
        charges = dict(zip(payment_ids, found))
        return [i for i in insurances if _paid_year(i, charges.get(i.payment_id)) == year]


def _paid_year(insurance: Insurance, charge: Optional[Payment]) -> int:
    charged = charge and charge.status == PaymentStatus.COMPLETED and not charge.is_excel_import
    return year_in_spain((charge.payment_date if charged else None) or insurance.created_at)
