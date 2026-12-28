"""Member Payment routes."""

from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status, Query

from src.infrastructure.web.dto.member_payment_dto import (
    MemberPaymentStatusResponse,
    MemberPaymentHistoryResponse,
    MemberPaymentResponse,
    MemberPaymentUpdateRequest,
    PaymentTypeStatusResponse,
    ClubPaymentSummaryResponse,
    PaymentTypeSummaryResponse,
    MemberPaymentSummaryResponse,
    UnpaidMembersResponse,
    UnpaidMemberResponse,
    AllClubsPaymentSummaryResponse,
    ClubSummaryItemResponse,
)
from src.infrastructure.web.dependencies import (
    get_member_payment_status_use_case,
    get_member_payment_history_use_case,
    get_club_payment_summary_use_case,
    get_unpaid_members_use_case,
    get_all_clubs_payment_summary_use_case,
    get_list_club_member_payments_use_case,
    get_update_member_payment_use_case,
    get_delete_member_payment_use_case,
    get_auth_context,
    get_license_repository,
    get_member_repository,
    get_member_payment_repository,
    get_payment_repository,
    get_price_configuration_repository,
)
from src.infrastructure.web.authorization import (
    AuthContext,
    require_club_access,
    require_member_access,
    require_not_received_by_card,
    require_super_admin,
)
from src.application.use_cases.payment.initiate_annual_payment_use_case import PAYMENT_TYPE_TO_PRICE_KEY
from src.application.use_cases.payment.refuse_licences_that_do_not_fit import refuse_licences_that_do_not_fit
from src.domain.entities.license import GRADE_ITEMS
from src.domain.entities.member_payment import MEMBER_PAYMENT_TYPE_TO_ITEM, TITLE_PAYMENT_TYPES
from src.domain.exceptions.payment import (
    MemberPaymentNotFoundError,
    InvalidPaymentDataError,
)

router = APIRouter(prefix="/member-payments", tags=["member-payments"])


async def _require_line_access(
    ctx: AuthContext, member_payment_id: str, member_payment_repository, payment_repository, member_repository
) -> None:
    if ctx.is_super_admin:
        return
    line = await member_payment_repository.find_by_id(member_payment_id)
    if not line:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this member")
    await require_member_access(ctx, line.member_id, member_repository)
    parent = await payment_repository.find_by_id(line.payment_id) if line.payment_id else None
    if parent:
        require_club_access(ctx, parent.club_id)
        require_not_received_by_card(ctx, parent)


async def _price_of(price_repository, payment_type: str) -> float:
    price_key = PAYMENT_TYPE_TO_PRICE_KEY.get(MEMBER_PAYMENT_TYPE_TO_ITEM.get(payment_type))
    price = await price_repository.find_by_key(price_key) if price_key else None
    if not price:
        raise InvalidPaymentDataError(f"Tipo de pago sin precio: {payment_type}")
    return price.price


@router.get("/member/{member_id}", response_model=MemberPaymentStatusResponse)
async def get_member_payment_status(
    member_id: str,
    payment_year: Optional[int] = None,
    use_case=Depends(get_member_payment_status_use_case),
    member_repository=Depends(get_member_repository),
    ctx: AuthContext = Depends(get_auth_context)
):
    """
    Get payment status for a member for the current or specified year.

    Returns all payment types with paid/pending status.
    """
    await require_member_access(ctx, member_id, member_repository)
    try:
        result = await use_case.execute(
            member_id=member_id,
            payment_year=payment_year
        )

        return MemberPaymentStatusResponse(
            member_id=result.member_id,
            member_name=result.member_name,
            payment_year=result.payment_year,
            payment_statuses=[
                PaymentTypeStatusResponse(
                    payment_type=s.payment_type,
                    is_paid=s.is_paid,
                    amount=s.amount,
                    payment_date=s.payment_date
                ) for s in result.payment_statuses
            ],
            total_paid=result.total_paid,
            has_all_licenses=result.has_all_licenses,
            has_all_insurances=result.has_all_insurances
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )


@router.get("/member/{member_id}/history", response_model=MemberPaymentHistoryResponse)
async def get_member_payment_history(
    member_id: str,
    limit: int = 0,
    use_case=Depends(get_member_payment_history_use_case),
    member_repository=Depends(get_member_repository),
    ctx: AuthContext = Depends(get_auth_context)
):
    """
    Get complete payment history for a member.

    Returns all historical payments sorted by year (newest first).
    """
    await require_member_access(ctx, member_id, member_repository)
    try:
        result = await use_case.execute(
            member_id=member_id,
            limit=limit
        )

        return MemberPaymentHistoryResponse(
            member_id=result.member_id,
            member_name=result.member_name,
            payments=[
                MemberPaymentResponse(
                    id=p.id,
                    payment_id=p.payment_id,
                    member_id=p.member_id,
                    payment_year=p.payment_year,
                    payment_type=p.payment_type.value,
                    concept=p.concept,
                    amount=p.amount,
                    status=p.status.value,
                    paid_at=lp.paid.payment_date if lp.paid else None,
                    payment_method=lp.paid.payment_method.value if lp.paid else None,
                    received_by_card=lp.received_by_card,
                    created_at=p.created_at,
                    updated_at=p.updated_at
                ) for p, lp in zip(result.payments, result.line_payments)
            ],
            total_count=result.total_count
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )


@router.get("/all-clubs/summary", response_model=AllClubsPaymentSummaryResponse)
async def get_all_clubs_payment_summary(
    payment_year: Optional[int] = None,
    use_case=Depends(get_all_clubs_payment_summary_use_case),
    ctx: AuthContext = Depends(get_auth_context)
):
    """Get payment summary for all clubs. Super Admin only."""
    require_super_admin(ctx)

    result = await use_case.execute(payment_year=payment_year)

    return AllClubsPaymentSummaryResponse(
        payment_year=result.payment_year,
        clubs=[
            ClubSummaryItemResponse(
                club_id=c.club_id,
                club_name=c.club_name,
                total_members=c.total_members,
                members_with_license=c.members_with_license,
                members_with_insurance=c.members_with_insurance,
                total_collected=c.total_collected,
                has_club_fee=c.has_club_fee,
            ) for c in result.clubs
        ],
        grand_total_collected=result.grand_total_collected,
        grand_total_members=result.grand_total_members,
    )


@router.get("/club/{club_id}/summary", response_model=ClubPaymentSummaryResponse)
async def get_club_payment_summary(
    club_id: str,
    payment_year: Optional[int] = None,
    use_case=Depends(get_club_payment_summary_use_case),
    ctx: AuthContext = Depends(get_auth_context)
):
    """
    Get payment summary for a club for the current or specified year.

    Returns aggregated stats and member-level payment status.
    """
    require_club_access(ctx, club_id)
    try:
        result = await use_case.execute(
            club_id=club_id,
            payment_year=payment_year
        )

        return ClubPaymentSummaryResponse(
            club_id=result.club_id,
            club_name=result.club_name,
            payment_year=result.payment_year,
            total_members=result.total_members,
            members_with_license=result.members_with_license,
            members_with_insurance=result.members_with_insurance,
            total_collected=result.total_collected,
            has_club_fee=result.has_club_fee,
            by_payment_type=[
                PaymentTypeSummaryResponse(
                    payment_type=pt.payment_type,
                    paid_count=pt.paid_count,
                    total_amount=pt.total_amount
                ) for pt in result.by_payment_type
            ],
            members=[
                MemberPaymentSummaryResponse(
                    member_id=m.member_id,
                    member_name=m.member_name,
                    license_paid=m.license_paid,
                    insurance_paid=m.insurance_paid,
                    total_paid=m.total_paid,
                    grade_group=m.grade_group
                ) for m in result.members
            ]
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )


@router.get("/club/{club_id}/unpaid", response_model=UnpaidMembersResponse)
async def get_unpaid_members(
    club_id: str,
    payment_year: Optional[int] = None,
    payment_type: Optional[str] = None,
    use_case=Depends(get_unpaid_members_use_case),
    ctx: AuthContext = Depends(get_auth_context)
):
    """
    Get list of members who haven't paid for a specific item type.

    If payment_type is not specified, returns all members without a licence or title paid.
    """
    require_club_access(ctx, club_id)
    try:
        result = await use_case.execute(
            club_id=club_id,
            payment_year=payment_year,
            payment_type=payment_type
        )

        return UnpaidMembersResponse(
            club_id=result.club_id,
            payment_year=result.payment_year,
            payment_type=result.payment_type,
            unpaid_members=[
                UnpaidMemberResponse(
                    member_id=m.member_id,
                    member_name=m.member_name,
                    email=m.email,
                    dni=m.dni
                ) for m in result.unpaid_members
            ],
            total_count=result.total_count
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


# ---------------------------------------------------------------------------
# Admin endpoints — super admin, or a club admin within their own club
# IMPORTANT: GET /club/{club_id} is declared AFTER /club/{club_id}/summary
# and /club/{club_id}/unpaid so those more-specific paths are matched first
# by FastAPI's route resolution order.
# ---------------------------------------------------------------------------

@router.get("/club/{club_id}", response_model=List[MemberPaymentResponse])
async def get_club_member_payments(
    club_id: str,
    payment_year: Optional[int] = None,
    use_case=Depends(get_list_club_member_payments_use_case),
    ctx: AuthContext = Depends(get_auth_context),
):
    """List all MemberPayments for a club, optionally filtered by year. Super admin, or that club's admin."""
    require_club_access(ctx, club_id)
    year = payment_year or datetime.now().year
    member_payments = await use_case.execute(club_id=club_id, payment_year=year)
    return [
        MemberPaymentResponse(
            id=item.payment.id,
            payment_id=item.payment.payment_id,
            member_id=item.payment.member_id,
            member_name=item.member_name,
            payment_year=item.payment.payment_year,
            payment_type=item.payment.payment_type.value,
            concept=item.payment.concept,
            amount=item.payment.amount,
            status=item.payment.status.value,
            paid_at=item.line_payment.paid.payment_date if item.line_payment.paid else None,
            payment_method=item.line_payment.paid.payment_method.value if item.line_payment.paid else None,
            received_by_card=item.line_payment.received_by_card,
            created_at=item.payment.created_at,
            updated_at=item.payment.updated_at,
        )
        for item in member_payments
    ]


@router.put("/{member_payment_id}", response_model=MemberPaymentResponse)
async def update_member_payment(
    member_payment_id: str,
    request: MemberPaymentUpdateRequest,
    use_case=Depends(get_update_member_payment_use_case),
    member_payment_repository=Depends(get_member_payment_repository),
    payment_repository=Depends(get_payment_repository),
    member_repository=Depends(get_member_repository),
    license_repository=Depends(get_license_repository),
    price_repository=Depends(get_price_configuration_repository),
    ctx: AuthContext = Depends(get_auth_context),
):
    """Edit a MemberPayment line. Parent Payment amount is recomputed.

    Super admin, or the admin of the member's club, who cannot set the amount: a new type takes its price.
    """
    await _require_line_access(ctx, member_payment_id, member_payment_repository, payment_repository, member_repository)
    amount = request.amount
    try:
        if not ctx.is_super_admin:
            line = await member_payment_repository.find_by_id(member_payment_id)
            target_type = request.payment_type or line.payment_type.value
            type_changes = target_type != line.payment_type.value
            if amount is not None and amount != line.amount and not type_changes:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Solo la federación puede cambiar el importe de una línea de pago",
                )
            target_year = request.payment_year or line.payment_year
            now = datetime.utcnow()
            touches_a_live_year = max(target_year, line.payment_year) >= now.year
            target_item = MEMBER_PAYMENT_TYPE_TO_ITEM.get(target_type)
            if line.payment_type in TITLE_PAYMENT_TYPES and target_item in GRADE_ITEMS:
                raise InvalidPaymentDataError("Un título pagado no se puede cambiar por una licencia de grado")
            if type_changes or (target_year != line.payment_year and touches_a_live_year):
                await refuse_licences_that_do_not_fit(
                    license_repository,
                    [await member_repository.find_by_id(line.member_id)],
                    [(line.member_id, target_item)],
                    target_year,
                    now,
                )
            if type_changes:
                amount = await _price_of(price_repository, target_type)
        mp = await use_case.execute(
            member_payment_id=member_payment_id,
            payment_type=request.payment_type,
            concept=request.concept,
            amount=amount,
            status=request.status,
            payment_year=request.payment_year,
        )
    except MemberPaymentNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except InvalidPaymentDataError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    return MemberPaymentResponse(
        id=mp.id,
        payment_id=mp.payment_id,
        member_id=mp.member_id,
        payment_year=mp.payment_year,
        payment_type=mp.payment_type.value,
        concept=mp.concept,
        amount=mp.amount,
        status=mp.status.value,
        created_at=mp.created_at,
        updated_at=mp.updated_at,
    )


@router.delete("/{member_payment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_member_payment(
    member_payment_id: str,
    use_case=Depends(get_delete_member_payment_use_case),
    member_payment_repository=Depends(get_member_payment_repository),
    payment_repository=Depends(get_payment_repository),
    member_repository=Depends(get_member_repository),
    ctx: AuthContext = Depends(get_auth_context),
):
    """Delete a MemberPayment line. Parent Payment amount is recomputed. Super admin, or the admin of the member's club."""
    await _require_line_access(ctx, member_payment_id, member_payment_repository, payment_repository, member_repository)
    try:
        await use_case.execute(member_payment_id)
    except MemberPaymentNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except InvalidPaymentDataError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    return None
