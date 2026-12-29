"""Delete MemberPayment use case."""

from datetime import datetime

from src.domain.entities.member_payment import MemberPayment, MemberPaymentStatus
from src.domain.exceptions.payment import InvalidPaymentDataError, MemberPaymentNotFoundError
from src.application.ports.member_payment_repository import MemberPaymentRepositoryPort
from src.application.ports.payment_repository import PaymentRepositoryPort
from src.application.ports.license_repository import LicenseRepositoryPort
from src.application.ports.insurance_repository import InsuranceRepositoryPort
from src.application.use_cases.payment.one_change_at_a_time import one_change_at_a_time
from src.application.use_cases.payment.take_back_what_it_gave import take_back_what_it_gave


class DeleteMemberPaymentUseCase:
    """Use case for deleting a MemberPayment line.

    The title and the insurance it granted are taken back first: if that fails, the line is still there to delete.
    After deletion, recomputes parent Payment.amount = sum of remaining COMPLETED lines.
    """

    def __init__(
        self,
        member_payment_repository: MemberPaymentRepositoryPort,
        payment_repository: PaymentRepositoryPort,
        license_repository: LicenseRepositoryPort,
        insurance_repository: InsuranceRepositoryPort,
    ):
        self.member_payment_repository = member_payment_repository
        self.payment_repository = payment_repository
        self.license_repository = license_repository
        self.insurance_repository = insurance_repository

    async def execute(self, member_payment_id: str) -> bool:
        async with one_change_at_a_time:
            return await self._delete(member_payment_id)

    async def _delete(self, member_payment_id: str) -> bool:
        mp = await self.member_payment_repository.find_by_id(member_payment_id)
        if not mp:
            raise MemberPaymentNotFoundError(member_payment_id)

        payment_id = mp.payment_id
        await self._ensure_parent_covers_refund(mp)
        await take_back_what_it_gave(
            mp, self.member_payment_repository, self.license_repository, self.insurance_repository
        )
        deleted = await self.member_payment_repository.delete(member_payment_id)

        if not deleted:
            raise InvalidPaymentDataError("No se ha podido borrar el pago. Vuelve a intentarlo")
        await self._recompute_parent_amount(payment_id)
        return True

    async def _ensure_parent_covers_refund(self, deleted: MemberPayment) -> None:
        parent = await self.payment_repository.find_by_id(deleted.payment_id)
        if not parent or not parent.refund_amount:
            return
        lines = await self.member_payment_repository.find_by_payment_id(deleted.payment_id)
        parent.ensure_covers_refund(
            sum(
                line.amount for line in lines
                if line.id != deleted.id and line.status == MemberPaymentStatus.COMPLETED
            )
        )

    async def _recompute_parent_amount(self, payment_id: str) -> None:
        """Set Payment.amount = sum of all remaining COMPLETED MemberPayment.amount."""
        lines = await self.member_payment_repository.find_by_payment_id(payment_id)
        completed_total = sum(
            mp.amount for mp in lines
            if mp.status == MemberPaymentStatus.COMPLETED
        )
        parent = await self.payment_repository.find_by_id(payment_id)
        if parent:
            parent.amount = completed_total
            parent.updated_at = datetime.utcnow()
            await self.payment_repository.update(parent)
