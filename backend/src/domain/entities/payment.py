from dataclasses import dataclass
from datetime import datetime
from typing import Optional
from enum import Enum

from src.domain.exceptions.payment import InvalidPaymentDataError, InvalidRefundAmountError

EXCEL_IMPORT_PREFIX = "EXCEL_IMPORT_"


class PaymentStatus(str, Enum):
    """Payment status enumeration."""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    REFUNDED = "refunded"
    CANCELLED = "cancelled"


class PaymentType(str, Enum):
    """Payment type enumeration."""
    LICENSE = "license"
    ACCIDENT_INSURANCE = "accident_insurance"
    CIVIL_LIABILITY_INSURANCE = "civil_liability_insurance"
    ANNUAL_QUOTA = "annual_quota"
    SEMINAR = "seminar"
    SEMINAR_OFICIALIDAD = "seminar_oficialidad"
    EXAM_FEE = "exam_fee"


PAYMENT_TYPE_LABELS = {
    PaymentType.LICENSE: "Licencia",
    PaymentType.ACCIDENT_INSURANCE: "Seguro de accidentes",
    PaymentType.CIVIL_LIABILITY_INSURANCE: "Seguro RC",
    PaymentType.ANNUAL_QUOTA: "Pago anual",
    PaymentType.SEMINAR: "Seminario",
    PaymentType.SEMINAR_OFICIALIDAD: "Oficialidad de seminario",
    PaymentType.EXAM_FEE: "Tasa de examen",
}

UNFINISHED_PAYMENT_STATUSES = (PaymentStatus.PENDING, PaymentStatus.PROCESSING)
CONFIRMABLE_PAYMENT_TYPES = (PaymentType.ANNUAL_QUOTA, PaymentType.SEMINAR_OFICIALIDAD, PaymentType.EXAM_FEE)


class PaymentMethod(str, Enum):
    """Payment method enumeration."""
    REDSYS = "redsys"
    CASH = "cash"
    TRANSFER = "transfer"
    OTHER = "other"


@dataclass
class Payment:
    """Payment domain entity representing a payment transaction."""
    id: Optional[str] = None
    member_id: Optional[str] = None
    club_id: Optional[str] = None
    payment_type: PaymentType = PaymentType.ANNUAL_QUOTA
    amount: float = 0.0
    status: PaymentStatus = PaymentStatus.PENDING
    payment_date: Optional[datetime] = None
    transaction_id: Optional[str] = None
    redsys_response: Optional[str] = None
    error_message: Optional[str] = None
    refund_amount: Optional[float] = None
    refund_date: Optional[datetime] = None
    related_entity_id: Optional[str] = None  # license_id, seminar_id, etc.
    payment_year: Optional[int] = None  # Year the payment covers (for multi-year support)
    payer_name: Optional[str] = None  # Name of the payer (for annual payments)
    payment_method: PaymentMethod = PaymentMethod.REDSYS
    line_items_data: Optional[str] = None  # JSON string for line items storage
    member_assignments: Optional[str] = None  # JSON string for member payment assignments
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    def __post_init__(self):
        """Validate payment entity."""
        self.created_at = self.created_at or datetime.now()
        self.updated_at = self.updated_at or datetime.now()
        # Default payment_year to current year if not provided
        if self.payment_year is None:
            self.payment_year = datetime.now().year
        # Validate payment_year range
        if self.payment_year < 1900 or self.payment_year > 2100:
            raise ValueError("Payment year must be between 1900 and 2100")
        if self.amount < 0:
            raise ValueError("Payment amount cannot be negative")
        if self.refund_amount and self.refund_amount < 0:
            raise ValueError("Refund amount cannot be negative")
        # Coerce payment_method string to enum
        if isinstance(self.payment_method, str):
            try:
                self.payment_method = PaymentMethod(self.payment_method)
            except ValueError:
                raise InvalidPaymentDataError(
                    f"Invalid payment_method: '{self.payment_method}'"
                )

    def mark_as_processing(self) -> None:
        """Mark payment as processing."""
        if self.status != PaymentStatus.PENDING:
            raise ValueError("Only pending payments can be marked as processing")
        self.status = PaymentStatus.PROCESSING

    def complete_payment(self, transaction_id: str, redsys_response: str) -> None:
        """Complete the payment."""
        if self.status != PaymentStatus.PROCESSING:
            raise ValueError("Only processing payments can be completed")
        if not transaction_id:
            raise ValueError("Transaction ID cannot be empty")
        self.status = PaymentStatus.COMPLETED
        self.transaction_id = transaction_id
        self.redsys_response = redsys_response
        self.payment_date = datetime.now()

    def confirm_received(self, payment_method: "PaymentMethod") -> None:
        """Complete an unfinished payment that was received outside Redsys."""
        if self.status not in UNFINISHED_PAYMENT_STATUSES:
            raise ValueError("Only unfinished payments can be confirmed")
        self.status = PaymentStatus.COMPLETED
        self.payment_method = payment_method
        self.payment_date = datetime.utcnow()

    def fail_payment(self, error_message: str) -> None:
        """Mark payment as failed."""
        if self.status not in [PaymentStatus.PROCESSING, PaymentStatus.PENDING]:
            raise ValueError("Only processing or pending payments can fail")
        self.status = PaymentStatus.FAILED
        self.error_message = error_message

    def cancel_payment(self) -> None:
        """Cancel the payment."""
        if self.status not in [PaymentStatus.PENDING, PaymentStatus.PROCESSING]:
            raise ValueError("Only pending or processing payments can be cancelled")
        self.status = PaymentStatus.CANCELLED

    def ensure_covers_refund(self, amount: float) -> None:
        lowers_the_amount = amount < self.amount
        if self.refund_amount and lowers_the_amount and amount < self.refund_amount:
            raise InvalidPaymentDataError("El importe no puede ser menor que lo ya reembolsado")

    def refund_payment(self, refund_amount: Optional[float] = None) -> None:
        """Refund the payment."""
        if self.status != PaymentStatus.COMPLETED:
            raise ValueError("Only completed payments can be refunded")
        if refund_amount is not None and refund_amount <= 0:
            raise InvalidRefundAmountError("El reembolso debe ser mayor que cero")
        if refund_amount is not None and refund_amount > self.amount:
            raise InvalidRefundAmountError("El reembolso no puede superar el importe del pago")

        self.status = PaymentStatus.REFUNDED
        self.refund_amount = refund_amount if refund_amount is not None else self.amount
        self.refund_date = datetime.utcnow()

    @property
    def is_excel_import(self) -> bool:
        """Placeholder the Excel sync wrote: its payment_date is the day of the import, not of the charge."""
        return (self.transaction_id or "").startswith(EXCEL_IMPORT_PREFIX)

    @property
    def charged_at(self) -> Optional[datetime]:
        """When the money really came in, or None if it did not or nobody stored the day."""
        return self.payment_date if self.status == PaymentStatus.COMPLETED and not self.is_excel_import else None

    @property
    def is_received_by_card(self) -> bool:
        return self.payment_method == PaymentMethod.REDSYS and self.status in (
            PaymentStatus.COMPLETED,
            PaymentStatus.REFUNDED,
        )

    def is_refundable(self) -> bool:
        """Check if payment can be refunded."""
        return self.status == PaymentStatus.COMPLETED

    def get_refundable_amount(self) -> float:
        """Get refundable amount."""
        if not self.is_refundable():
            return 0.0
        if self.refund_amount:
            return self.amount - self.refund_amount
        return self.amount
