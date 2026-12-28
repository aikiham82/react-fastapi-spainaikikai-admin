"""Titles already paid, which no grade payment may take away."""

from datetime import datetime
from typing import Dict, Iterable

from src.application.ports.member_payment_repository import MemberPaymentRepositoryPort
from src.domain.entities.member_payment import TITLE_PAYMENT_TYPES, MemberPayment, MemberPaymentStatus


async def paid_titles_by_member(
    member_payment_repository: MemberPaymentRepositoryPort,
    member_ids: Iterable[str],
    payment_year: int,
    today: datetime,
) -> Dict[str, MemberPayment]:
    """The completed title line of each member for that year or a later one; a past year only looks at itself."""
    ids = list(member_ids)
    if not ids:
        return {}
    last_year = payment_year if payment_year < today.year else max(payment_year, today.year + 1)
    return {
        line.member_id: line
        for year in range(payment_year, last_year + 1)
        for line in await member_payment_repository.find_by_member_ids_year(
            ids, year, status=MemberPaymentStatus.COMPLETED
        )
        if line.payment_type in TITLE_PAYMENT_TYPES
    }
