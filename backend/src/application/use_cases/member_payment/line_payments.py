"""Pair each member payment line with the transaction behind it."""

import asyncio
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, Iterable, List, Optional

from src.application.ports.payment_repository import PaymentRepositoryPort
from src.domain.entities.member_payment import MemberPayment
from src.domain.entities.payment import Payment, PaymentStatus
from src.domain.spain_time import year_in_spain


@dataclass(frozen=True)
class LinePayment:
    paid: Optional[Payment] = None
    received_by_card: bool = False
    imported: bool = False

    @property
    def paid_at(self) -> Optional[datetime]:
        return self.paid.charged_at if self.paid else None


async def payments_by_id(
    payment_ids: Iterable[Optional[str]], payment_repository: PaymentRepositoryPort
) -> Dict[str, Payment]:
    ids = list({payment_id for payment_id in payment_ids if payment_id})
    found = await asyncio.gather(*(payment_repository.find_by_id(payment_id) for payment_id in ids))
    return {payment_id: payment for payment_id, payment in zip(ids, found) if payment}


async def line_payments_for(
    lines: List[MemberPayment], payment_repository: PaymentRepositoryPort
) -> List[LinePayment]:
    parent_by_id = await payments_by_id((line.payment_id for line in lines), payment_repository)
    result = []
    for line in lines:
        parent = parent_by_id.get(line.payment_id)
        paid = parent if parent and line.is_completed and parent.status == PaymentStatus.COMPLETED else None
        result.append(LinePayment(
            paid=paid,
            received_by_card=bool(parent and parent.is_received_by_card),
            imported=line.is_imported or bool(parent and parent.is_excel_import),
        ))
    return result


def charged_year(line: MemberPayment, line_payment: LinePayment) -> int:
    """Calendar year a line was charged; an import never stored the day, so it goes by the year it covers."""
    if line_payment.imported:
        return line.payment_year
    return year_in_spain(line_payment.paid_at or line.created_at)
