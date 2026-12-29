"""MemberPayment domain entity for tracking individual member payments."""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional
from enum import Enum

from src.domain.entities.insurance import insurance_season_year


class MemberPaymentStatus(str, Enum):
    """Member payment status enumeration."""
    PENDING = "pending"
    COMPLETED = "completed"
    REFUNDED = "refunded"


class MemberPaymentType(str, Enum):
    """Types of member payments mapped to annual payment categories."""
    LICENCIA_KYU = "licencia_kyu"
    LICENCIA_KYU_INFANTIL = "licencia_kyu_infantil"
    LICENCIA_DAN = "licencia_dan"
    TITULO_FUKUSHIDOIN = "titulo_fukushidoin"
    TITULO_SHIDOIN = "titulo_shidoin"
    SEGURO_ACCIDENTES = "seguro_accidentes"
    SEGURO_RC = "seguro_rc"
    CUOTA_CLUB = "cuota_club"
    EXAMEN_DAN_1_HOMBU = "examen_dan_1_hombu"
    EXAMEN_DAN_1 = "examen_dan_1"
    EXAMEN_DAN_2 = "examen_dan_2"
    EXAMEN_DAN_3 = "examen_dan_3"
    EXAMEN_DAN_4 = "examen_dan_4"
    EXAMEN_DAN_5 = "examen_dan_5"
    EXAMEN_DAN_6 = "examen_dan_6"


# Mapping from annual payment item types to member payment types
ITEM_TYPE_TO_MEMBER_PAYMENT_TYPE = {
    "kyu": MemberPaymentType.LICENCIA_KYU,
    "kyu_infantil": MemberPaymentType.LICENCIA_KYU_INFANTIL,
    "dan": MemberPaymentType.LICENCIA_DAN,
    "fukushidoin": MemberPaymentType.TITULO_FUKUSHIDOIN,
    "shidoin": MemberPaymentType.TITULO_SHIDOIN,
    "seguro_accidentes": MemberPaymentType.SEGURO_ACCIDENTES,
    "seguro_rc": MemberPaymentType.SEGURO_RC,
    "club_fee": MemberPaymentType.CUOTA_CLUB,
}
MEMBER_PAYMENT_TYPE_TO_ITEM = {line_type.value: item for item, line_type in ITEM_TYPE_TO_MEMBER_PAYMENT_TYPE.items()}

PAYMENT_TYPE_LABELS = {
    "licencia_kyu": "Licencia KYU",
    "licencia_kyu_infantil": "Licencia KYU Infantil",
    "licencia_dan": "Licencia DAN",
    "titulo_fukushidoin": "Título Fukushidoin",
    "titulo_shidoin": "Título Shidoin",
    "seguro_accidentes": "Seguro Accidentes",
    "seguro_rc": "Seguro RC",
    "cuota_club": "Cuota Club",
    "examen_dan_1_hombu": "Examen 1.er Dan (con nº Hombu)",
    "examen_dan_1": "Examen 1.er Dan (sin nº Hombu)",
    "examen_dan_2": "Examen 2.º Dan",
    "examen_dan_3": "Examen 3.er Dan",
    "examen_dan_4": "Examen 4.º Dan",
    "examen_dan_5": "Examen 5.º Dan",
    "examen_dan_6": "Examen 6.º Dan",
}

IMPORTED_PAYMENT_PREFIX = "import_"
INSURANCE_PAYMENT_TYPES = frozenset({MemberPaymentType.SEGURO_ACCIDENTES, MemberPaymentType.SEGURO_RC})
TITLE_PAYMENT_TYPES = frozenset({MemberPaymentType.TITULO_FUKUSHIDOIN, MemberPaymentType.TITULO_SHIDOIN})
EXAM_ORDER = (
    MemberPaymentType.EXAMEN_DAN_1_HOMBU,
    MemberPaymentType.EXAMEN_DAN_1,
    MemberPaymentType.EXAMEN_DAN_2,
    MemberPaymentType.EXAMEN_DAN_3,
    MemberPaymentType.EXAMEN_DAN_4,
    MemberPaymentType.EXAMEN_DAN_5,
    MemberPaymentType.EXAMEN_DAN_6,
)
EXAM_PAYMENT_TYPES = frozenset(EXAM_ORDER)
ANNUAL_PAYMENT_TYPES = tuple(line_type for line_type in MemberPaymentType if line_type not in EXAM_PAYMENT_TYPES)
LINE_TYPE_OF_ITEM = {**ITEM_TYPE_TO_MEMBER_PAYMENT_TYPE, **{exam.value: exam for exam in EXAM_ORDER}}


@dataclass
class MemberPayment:
    """Domain entity representing an individual member's payment record.

    This entity tracks payments at the member level, providing traceability
    for all federative fees per member. It links to the parent club payment
    that was processed through Redsys.

    Note: club_id has been removed. To filter by club, look up the member_id
    and get the club_id from the member entity.
    """
    id: Optional[str] = None
    payment_id: str = ""          # Parent club payment ID
    member_id: str = ""           # Individual member
    payment_year: int = 0
    payment_type: MemberPaymentType = MemberPaymentType.LICENCIA_KYU
    concept: str = ""             # Human-readable description
    amount: float = 0.0
    status: MemberPaymentStatus = MemberPaymentStatus.PENDING
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    def __post_init__(self):
        """Validate member payment entity."""
        self.created_at = self.created_at or datetime.now()
        self.updated_at = self.updated_at or datetime.now()

        if not self.payment_id:
            raise ValueError("Parent payment ID is required")
        if not self.member_id:
            raise ValueError("Member ID is required")
        if self.payment_year < 1900 or self.payment_year > 2100:
            raise ValueError("Payment year must be between 1900 and 2100")
        if self.amount < 0:
            raise ValueError("Amount cannot be negative")

    def complete(self) -> None:
        """Mark payment as completed."""
        if self.status != MemberPaymentStatus.PENDING:
            raise ValueError("Only pending payments can be completed")
        self.status = MemberPaymentStatus.COMPLETED
        self.updated_at = datetime.now()

    def refund(self) -> None:
        """Mark payment as refunded."""
        if self.status != MemberPaymentStatus.COMPLETED:
            raise ValueError("Only completed payments can be refunded")
        self.status = MemberPaymentStatus.REFUNDED
        self.updated_at = datetime.now()

    @property
    def is_imported(self) -> bool:
        """Uploaded from the panel's Excel import, which leaves no transaction behind."""
        return self.payment_id.startswith(IMPORTED_PAYMENT_PREFIX)

    @property
    def is_completed(self) -> bool:
        """Check if payment is completed."""
        return self.status == MemberPaymentStatus.COMPLETED

    @property
    def covered_types(self) -> frozenset:
        """What this line pays for: a shidoin or fukushidoin title also includes the RC insurance."""
        if self.payment_type in TITLE_PAYMENT_TYPES:
            return frozenset({self.payment_type, MemberPaymentType.SEGURO_RC})
        return frozenset({self.payment_type})

    @property
    def covers_insurance(self) -> bool:
        return bool(self.covered_types & INSURANCE_PAYMENT_TYPES)

    @property
    def season_covered(self) -> int:
        """Season its insurance covers: the line's year, or for the RC of a title the one in force the day it was paid."""
        return self.payment_year if self.is_insurance_payment else insurance_season_year(self.created_at)

    @property
    def is_license_payment(self) -> bool:
        """Check if this is a license-related payment."""
        return self.payment_type in [
            MemberPaymentType.LICENCIA_KYU,
            MemberPaymentType.LICENCIA_KYU_INFANTIL,
            MemberPaymentType.LICENCIA_DAN,
            MemberPaymentType.TITULO_FUKUSHIDOIN,
            MemberPaymentType.TITULO_SHIDOIN,
        ]

    @property
    def is_insurance_payment(self) -> bool:
        """Check if this is an insurance-related payment."""
        return self.payment_type in INSURANCE_PAYMENT_TYPES
