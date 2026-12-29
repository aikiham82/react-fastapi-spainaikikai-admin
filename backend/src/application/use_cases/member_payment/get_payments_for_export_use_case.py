"""Get the member payment lines the payment download carries."""

from dataclasses import dataclass
from typing import List, Optional

from src.application.ports.club_repository import ClubRepositoryPort
from src.application.ports.member_payment_repository import MemberPaymentRepositoryPort
from src.application.ports.member_repository import MemberRepositoryPort
from src.application.ports.payment_repository import PaymentRepositoryPort
from src.application.use_cases.member_payment.line_payments import LinePayment, charged_year, line_payments_for
from src.domain.entities.club import Club
from src.domain.entities.member import Member
from src.domain.entities.member_payment import MemberPayment


@dataclass(frozen=True)
class ExportedPayment:
    payment: MemberPayment
    member: Member
    club: Club
    line_payment: LinePayment


class GetPaymentsForExportUseCase:
    """Lines of every active club, optionally only those charged in one calendar year."""

    def __init__(
        self,
        club_repository: ClubRepositoryPort,
        member_repository: MemberRepositoryPort,
        member_payment_repository: MemberPaymentRepositoryPort,
        payment_repository: PaymentRepositoryPort,
    ):
        self.club_repository = club_repository
        self.member_repository = member_repository
        self.member_payment_repository = member_payment_repository
        self.payment_repository = payment_repository

    async def execute(self, year: Optional[int] = None) -> List[ExportedPayment]:
        found = []
        for club in await self.club_repository.find_all():
            if not club.id or not club.is_active:
                continue
            members = {m.id: m for m in await self.member_repository.find_by_club_id(club.id) if m.id}
            if not members:
                continue
            payments = await self.member_payment_repository.find_by_member_ids(list(members))
            found.extend((payment, members[payment.member_id], club) for payment in payments)

        line_payments = await line_payments_for([payment for payment, _, _ in found], self.payment_repository)
        return [
            ExportedPayment(payment, member, club, line_payment)
            for (payment, member, club), line_payment in zip(found, line_payments)
            if year is None or charged_year(payment, line_payment) == year
        ]
