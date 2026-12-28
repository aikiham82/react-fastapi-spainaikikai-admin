"""A club admin pays only the licence or title that fits the member."""

from collections import defaultdict
from datetime import datetime
from typing import Callable, Iterable, Tuple

from src.application.ports.license_repository import LicenseRepositoryPort
from src.application.ports.member_payment_repository import MemberPaymentRepositoryPort
from src.domain.entities.license import (
    GRADE_ITEMS,
    LICENCE_ITEMS,
    TITLE_ITEMS,
    payable_licence_items_for_new_payment,
    payable_licence_items_for_year,
)
from src.domain.entities.member import Member
from src.domain.entities.member_payment import (
    ITEM_TYPE_TO_MEMBER_PAYMENT_TYPE,
    PAYMENT_TYPE_LABELS,
    TITLE_PAYMENT_TYPES,
    MemberPaymentStatus,
)
from src.domain.exceptions.payment import InvalidPaymentDataError


async def refuse_licences_that_do_not_fit(
    license_repository: LicenseRepositoryPort,
    members: Iterable[Member],
    lines: Iterable[Tuple[str, str]],
    payment_year: int,
    today: datetime,
    payable_items: Callable[..., frozenset] = payable_licence_items_for_year,
) -> None:
    """Raise InvalidPaymentDataError for the first (member_id, item_type) the member's licences do not allow."""
    licence_lines = [(member_id, item) for member_id, item in lines if item in LICENCE_ITEMS]
    if not licence_lines:
        return

    members_by_id = {member.id: member for member in members}
    held = defaultdict(list)
    for licence in await license_repository.find_by_member_ids(list({member_id for member_id, _ in licence_lines})):
        held[licence.member_id].append(licence)

    for member_id, item in licence_lines:
        member = members_by_id[member_id]
        payable = payable_items(
            held[member_id], member.birth_date, today, payment_year, identified=bool((member.dni or "").strip())
        )
        if item not in payable:
            concept = PAYMENT_TYPE_LABELS[ITEM_TYPE_TO_MEMBER_PAYMENT_TYPE[item].value]
            raise InvalidPaymentDataError(
                f"{member.first_name} {member.last_name} no puede pagar {concept}: no corresponde a su licencia"
            )


async def refuse_new_licences_that_do_not_fit(
    license_repository: LicenseRepositoryPort,
    member_payment_repository: MemberPaymentRepositoryPort,
    members: Iterable[Member],
    lines: Iterable[Tuple[str, str]],
    payment_year: int,
    today: datetime,
) -> None:
    """Same check for a new payment, where a title may give way to the member's grade but is never paid with it."""
    lines = list(lines)
    members_by_id = {member.id: member for member in members}
    paying_grade = {member_id for member_id, item in lines if item in GRADE_ITEMS}
    for member_id, item in lines:
        if item in TITLE_ITEMS and member_id in paying_grade:
            member = members_by_id[member_id]
            raise InvalidPaymentDataError(
                f"{member.first_name} {member.last_name} no puede pagar a la vez un título y una licencia de grado"
            )

    await refuse_licences_that_do_not_fit(
        license_repository, members_by_id.values(), lines, payment_year, today, payable_licence_items_for_new_payment
    )

    if not paying_grade:
        return
    for paid in await member_payment_repository.find_by_member_ids_year(
        list(paying_grade), payment_year, status=MemberPaymentStatus.COMPLETED
    ):
        if paid.payment_type in TITLE_PAYMENT_TYPES:
            member = members_by_id[paid.member_id]
            raise InvalidPaymentDataError(
                f"{member.first_name} {member.last_name} ya tiene pagado "
                f"{PAYMENT_TYPE_LABELS[paid.payment_type.value]} de {payment_year}"
            )
