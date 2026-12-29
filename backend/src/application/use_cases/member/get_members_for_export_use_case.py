"""Get the members the member download carries."""

from typing import List, Optional

from src.application.ports.member_payment_repository import MemberPaymentRepositoryPort
from src.application.use_cases.member.get_all_members_use_case import GetAllMembersUseCase
from src.domain.entities.member import Member
from src.domain.entities.member_payment import MemberPaymentStatus


class GetMembersForExportUseCase:
    """Every member, or those of one year: active and joined by then, or with a payment of that year."""

    def __init__(self, get_all_members: GetAllMembersUseCase, member_payment_repository: MemberPaymentRepositoryPort):
        self.get_all_members = get_all_members
        self.member_payment_repository = member_payment_repository

    async def execute(self, club_id: Optional[str] = None, year: Optional[int] = None) -> List[Member]:
        members = await self.get_all_members.execute(0, club_id)
        if year is None:
            return members

        payments = await self.member_payment_repository.find_by_member_ids_year(
            member_ids=[m.id for m in members if m.id], payment_year=year, status=MemberPaymentStatus.COMPLETED
        )
        paid_member_ids = {payment.member_id for payment in payments}
        return [m for m in members if (m.is_active and m.joined_by(year)) or m.id in paid_member_ids]
