"""Initiate Annual Payment use case."""

import json
from datetime import datetime, timedelta
from typing import Callable, Optional, List, Dict
from dataclasses import dataclass

from src.domain.entities.license import GRADE_ITEMS, TITLE_ITEMS
from src.domain.entities.payment import Payment, PaymentStatus, PaymentType
from src.domain.entities.member_payment import (
    INSURANCE_PAYMENT_TYPES,
    ITEM_TYPE_TO_MEMBER_PAYMENT_TYPE,
    MemberPaymentStatus,
)
from src.application.ports.payment_repository import PaymentRepositoryPort
from src.application.use_cases.payment.completed_member_payments import find_completed_member_payments
from src.application.ports.member_payment_repository import MemberPaymentRepositoryPort
from src.application.ports.price_configuration_repository import PriceConfigurationRepositoryPort
from src.application.ports.redsys_service import (
    RedsysServicePort,
    RedsysPaymentRequest,
    RedsysPaymentFormData
)

IN_FLIGHT_MINUTES = 20
IN_FLIGHT_WINDOW = timedelta(minutes=IN_FLIGHT_MINUTES)

# Maps annual payment item_type to price_configuration key
PAYMENT_TYPE_TO_PRICE_KEY = {
    "club_fee": "club_fee",
    "kyu": "kyu-none-adulto",
    "kyu_infantil": "kyu-none-infantil",
    "dan": "dan-none-adulto",
    "fukushidoin": "dan-fukushidoin-adulto",
    "shidoin": "dan-shidoin-adulto",
    "seguro_accidentes": "seguro_accidentes",
    "seguro_rc": "seguro_rc",
}


@dataclass
class AnnualPaymentLineItem:
    """Line item for annual payment."""
    item_type: str
    description: str
    quantity: int
    unit_price: float
    total: float

    def to_dict(self) -> dict:
        return {
            "item_type": self.item_type,
            "description": self.description,
            "quantity": self.quantity,
            "unit_price": self.unit_price,
            "total": self.total
        }


@dataclass
class MemberAssignment:
    """Assignment of payment types to a specific member."""
    member_id: str
    member_name: str
    payment_types: List[str]

    def to_dict(self) -> dict:
        return {
            "member_id": self.member_id,
            "member_name": self.member_name,
            "payment_types": self.payment_types
        }


@dataclass
class InitiateAnnualPaymentResult:
    """Result of initiating an annual payment."""
    payment_id: str
    order_id: str
    total_amount: float
    line_items: List[AnnualPaymentLineItem]
    form_data: RedsysPaymentFormData


class InitiateAnnualPaymentUseCase:
    """Use case for initiating annual payment through Redsys."""

    def __init__(
        self,
        payment_repository: PaymentRepositoryPort,
        redsys_service: RedsysServicePort,
        price_repository: PriceConfigurationRepositoryPort,
        member_payment_repository: MemberPaymentRepositoryPort = None,
        clock: Callable[[], datetime] = datetime.utcnow,
    ):
        self.payment_repository = payment_repository
        self.redsys_service = redsys_service
        self.price_repository = price_repository
        self.member_payment_repository = member_payment_repository
        self._clock = clock

    async def _get_prices(self) -> Dict[str, float]:
        """Fetch all annual payment prices from database.

        Returns:
            Dict mapping item_type -> price.

        Raises:
            ValueError: If any required prices are missing.
        """
        price_keys = list(PAYMENT_TYPE_TO_PRICE_KEY.values())
        configs = await self.price_repository.find_by_keys(price_keys)
        key_to_config = {c.key: c for c in configs}

        missing = [k for k in price_keys if k not in key_to_config]
        if missing:
            raise ValueError(
                f"Faltan configuraciones de precios: {', '.join(missing)}"
            )

        # Map back to item_type -> price
        return {
            item_type: key_to_config[price_key].price
            for item_type, price_key in PAYMENT_TYPE_TO_PRICE_KEY.items()
        }

    async def _get_descriptions(self) -> Dict[str, str]:
        """Fetch descriptions from price configurations."""
        price_keys = list(PAYMENT_TYPE_TO_PRICE_KEY.values())
        configs = await self.price_repository.find_by_keys(price_keys)
        key_to_config = {c.key: c for c in configs}

        return {
            item_type: key_to_config[price_key].description
            for item_type, price_key in PAYMENT_TYPE_TO_PRICE_KEY.items()
            if price_key in key_to_config
        }

    async def _refuse_what_is_being_paid(
        self,
        club_id: str,
        payment_year: int,
        include_club_fee: bool,
        member_assignments: List[MemberAssignment],
    ) -> None:
        """Refuse an item another card payment of the club is paying right now: the bank would charge it twice."""
        in_flight = await self.payment_repository.find_unfinished_annual(club_id, self._clock() - IN_FLIGHT_WINDOW)
        if not in_flight:
            return

        def same_period(item: str, payment: Payment) -> bool:
            is_insurance = ITEM_TYPE_TO_MEMBER_PAYMENT_TYPE.get(item) in INSURANCE_PAYMENT_TYPES
            return is_insurance or payment.payment_year == payment_year

        being_paid = {
            (assignment["member_id"], item)
            for payment in in_flight
            for assignment in json.loads(payment.member_assignments or "[]")
            for item in assignment.get("payment_types", [])
            if same_period(item, payment)
        }

        def is_being_paid(member_id: str, item: str) -> bool:
            other_kind = TITLE_ITEMS if item in GRADE_ITEMS else GRADE_ITEMS if item in TITLE_ITEMS else ()
            return any((member_id, clashing) in being_paid for clashing in (item, *other_kind))

        names = [
            assignment.member_name
            for assignment in member_assignments
            if any(is_being_paid(assignment.member_id, item) for item in assignment.payment_types)
        ]
        if include_club_fee and any(
            line.get("item_type") == "club_fee"
            for payment in in_flight
            if payment.payment_year == payment_year
            for line in json.loads(payment.line_items_data or "[]")
        ):
            names.append("la cuota del club")
        if names:
            raise ValueError(
                f"Ya hay un pago con tarjeta en curso para {', '.join(names)}. "
                f"Si lo has dejado a medias, inténtalo de nuevo en {IN_FLIGHT_MINUTES} minutos."
            )

    async def execute(
        self,
        payer_name: str,
        club_id: str,
        payment_year: int,
        include_club_fee: bool = False,
        kyu_count: int = 0,
        kyu_infantil_count: int = 0,
        dan_count: int = 0,
        fukushidoin_count: int = 0,
        shidoin_count: int = 0,
        seguro_accidentes_count: int = 0,
        seguro_rc_count: int = 0,
        success_url: str = "",
        failure_url: str = "",
        webhook_url: str = "",
        member_assignments: Optional[List[MemberAssignment]] = None
    ) -> InitiateAnnualPaymentResult:
        """Execute the use case and return Redsys form data for annual payment."""
        # Validate at least one item is selected
        has_items = (
            include_club_fee or
            kyu_count > 0 or
            kyu_infantil_count > 0 or
            dan_count > 0 or
            fukushidoin_count > 0 or
            shidoin_count > 0 or
            seguro_accidentes_count > 0 or
            seguro_rc_count > 0
        )
        if not has_items:
            raise ValueError("Al menos un concepto debe ser seleccionado")

        # Check for duplicate club fee payment
        if include_club_fee and self.member_payment_repository:
            assigned_ids = [a.member_id for a in member_assignments] if member_assignments else []
            if assigned_ids:
                existing_club_fee = await self.member_payment_repository.find_by_member_ids_year(
                    assigned_ids, payment_year, status=MemberPaymentStatus.COMPLETED
                )
                if any(mp.payment_type == ITEM_TYPE_TO_MEMBER_PAYMENT_TYPE.get("club_fee")
                       for mp in existing_club_fee):
                    raise ValueError(
                        "La cuota de club ya ha sido pagada para este año"
                    )

        # Check for duplicate member-level payments (same member + item_type + year)
        if member_assignments and self.member_payment_repository:
            assigned_member_ids = [a.member_id for a in member_assignments]
            existing_mp = await find_completed_member_payments(
                self.member_payment_repository, assigned_member_ids, payment_year, self._clock()
            )
            # Build set of already-paid (member_id, item_type) pairs
            mp_type_to_item = {v: k for k, v in ITEM_TYPE_TO_MEMBER_PAYMENT_TYPE.items()}
            already_paid: set = set()
            for mp in existing_mp:
                for covered_type in mp.covered_types:
                    item_type = mp_type_to_item.get(covered_type)
                    if item_type:
                        already_paid.add((mp.member_id, item_type))

            # Check for conflicts
            conflicts = []
            for assignment in member_assignments:
                for ptype in assignment.payment_types:
                    if (assignment.member_id, ptype) in already_paid:
                        conflicts.append(f"{assignment.member_name} ({ptype})")

            if conflicts:
                raise ValueError(
                    f"Los siguientes miembros ya tienen pagos completados para este año: "
                    f"{', '.join(conflicts)}"
                )

        await self._refuse_what_is_being_paid(club_id, payment_year, include_club_fee, member_assignments or [])

        # Fetch prices from database
        prices = await self._get_prices()
        descriptions = await self._get_descriptions()

        # Build line items and calculate total
        line_items: List[AnnualPaymentLineItem] = []
        total_amount = 0.0

        items_config = [
            ("club_fee", 1 if include_club_fee else 0),
            ("kyu", kyu_count),
            ("kyu_infantil", kyu_infantil_count),
            ("dan", dan_count),
            ("fukushidoin", fukushidoin_count),
            ("shidoin", shidoin_count),
            ("seguro_accidentes", seguro_accidentes_count),
            ("seguro_rc", seguro_rc_count),
        ]

        for item_type, quantity in items_config:
            if quantity > 0:
                price = prices[item_type]
                description = descriptions.get(item_type, item_type)
                line_items.append(AnnualPaymentLineItem(
                    item_type=item_type,
                    description=description,
                    quantity=quantity,
                    unit_price=price,
                    total=price * quantity
                ))
                total_amount += price * quantity

        # Serialize line items to JSON for storage
        line_items_data = json.dumps([item.to_dict() for item in line_items])

        # Validate and serialize member assignments if provided
        member_assignments_data = None
        if member_assignments:
            # Validate that assignments match quantities
            self._validate_member_assignments(
                member_assignments,
                kyu_count,
                kyu_infantil_count,
                dan_count,
                fukushidoin_count,
                shidoin_count,
                seguro_accidentes_count,
                seguro_rc_count
            )
            member_assignments_data = json.dumps(
                [a.to_dict() for a in member_assignments]
            )

        # Create pending payment
        payment = Payment(
            club_id=club_id,
            payment_type=PaymentType.ANNUAL_QUOTA,
            amount=total_amount,
            status=PaymentStatus.PENDING,
            payment_year=payment_year,
            payer_name=payer_name,
            line_items_data=line_items_data,
            member_assignments=member_assignments_data,
            created_at=self._clock(),
        )
        payment = await self.payment_repository.create(payment)

        # Generate Redsys order ID
        order_id = self.redsys_service.generate_order_id(payment.id)

        # Mark as processing and store order ID
        payment.mark_as_processing()
        payment.transaction_id = order_id
        await self.payment_repository.update(payment)

        # Convert amount to cents (Redsys uses cents)
        amount_cents = int(total_amount * 100)

        # Create Redsys payment request
        description = f"Pago anual {payment_year} - {payer_name}"
        redsys_request = RedsysPaymentRequest(
            order_id=order_id,
            amount_cents=amount_cents,
            description=description,
            merchant_url=webhook_url,
            ok_url=success_url,
            ko_url=failure_url,
            product_description=description
        )

        # Generate form data
        try:
            form_data = await self.redsys_service.create_payment_form_data(redsys_request)
        except Exception:
            await self.payment_repository.claim_unfinished(payment.id, PaymentStatus.FAILED)
            raise

        return InitiateAnnualPaymentResult(
            payment_id=payment.id,
            order_id=order_id,
            total_amount=total_amount,
            line_items=line_items,
            form_data=form_data
        )

    def _validate_member_assignments(
        self,
        assignments: List[MemberAssignment],
        kyu_count: int,
        kyu_infantil_count: int,
        dan_count: int,
        fukushidoin_count: int,
        shidoin_count: int,
        seguro_accidentes_count: int,
        seguro_rc_count: int
    ) -> None:
        """Validate that member assignments match the quantities specified."""
        type_counts: Dict[str, int] = {
            "kyu": 0,
            "kyu_infantil": 0,
            "dan": 0,
            "fukushidoin": 0,
            "shidoin": 0,
            "seguro_accidentes": 0,
            "seguro_rc": 0
        }

        for assignment in assignments:
            for ptype in assignment.payment_types:
                if ptype in type_counts:
                    type_counts[ptype] += 1

        expected_counts = {
            "kyu": kyu_count,
            "kyu_infantil": kyu_infantil_count,
            "dan": dan_count,
            "fukushidoin": fukushidoin_count,
            "shidoin": shidoin_count,
            "seguro_accidentes": seguro_accidentes_count,
            "seguro_rc": seguro_rc_count
        }

        for ptype, count in type_counts.items():
            expected = expected_counts[ptype]
            if count != expected:
                raise ValueError(
                    f"El número de miembros asignados para {ptype} no coincide: "
                    f"{count} asignados, {expected} esperados"
                )
