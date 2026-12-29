from dataclasses import dataclass, field
from datetime import datetime, date
from typing import List, Optional
from enum import Enum


class LicenseStatus(str, Enum):
    """License status enumeration."""
    ACTIVE = "active"
    EXPIRED = "expired"
    PENDING = "pending"
    REVOKED = "revoked"


class LicenseType(str, Enum):
    """License type enumeration (legacy - kept for backward compatibility)."""
    DAN = "dan"
    KYU = "kyu"
    INSTRUCTOR = "instructor"


class TechnicalGrade(str, Enum):
    """Technical grade enumeration (Dan or Kyu)."""
    DAN = "dan"
    KYU = "kyu"


class InstructorCategory(str, Enum):
    """Instructor category enumeration."""
    NONE = "none"
    FUKUSHIDOIN = "fukushidoin"  # Assistant instructor
    SHIDOIN = "shidoin"  # Instructor

    @property
    def rank(self) -> int:
        return list(InstructorCategory).index(self)


class AgeCategory(str, Enum):
    """Age category enumeration."""
    INFANTIL = "infantil"  # Children
    ADULTO = "adulto"  # Adult


GRADE_NUMBERS = {TechnicalGrade.KYU: range(1, 7), TechnicalGrade.DAN: range(1, 11)}


def end_of_year(year: int) -> datetime:
    return datetime(year, 12, 31, 23, 59, 59)


@dataclass
class License:
    """License domain entity representing a federation license.

    Note: club_id has been removed. The club association is now derived
    from the member's club_id. Use member.club_id instead.
    """
    id: Optional[str] = None
    license_number: str = ""
    member_id: Optional[str] = None
    association_id: Optional[str] = None
    license_type: LicenseType = LicenseType.KYU  # Legacy field
    grade: str = ""
    status: LicenseStatus = LicenseStatus.ACTIVE
    issue_date: Optional[datetime] = None
    expiration_date: Optional[datetime] = None
    renewal_date: Optional[datetime] = None
    is_renewed: bool = False
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    # Category fields for payment calculation (renamed to English)
    technical_grade: TechnicalGrade = TechnicalGrade.KYU
    instructor_category: InstructorCategory = InstructorCategory.NONE
    age_category: AgeCategory = AgeCategory.ADULTO
    last_payment_id: Optional[str] = None  # Track the last payment for this license
    title_given_by_payment: Optional[bool] = None
    expiration_before_payments: Optional[datetime] = None

    def __post_init__(self):
        self.created_at = self.created_at or datetime.now()
        self.updated_at = self.updated_at or datetime.now()
        """Validate the license entity."""
        if not self.license_number or not self.license_number.strip():
            raise ValueError("License number cannot be empty")
        if not self.grade or not self.grade.strip():
            raise ValueError("Grade cannot be empty")

    def renew(self, new_expiration_date: datetime) -> None:
        """Renew the license."""
        if not new_expiration_date:
            raise ValueError("Expiration date cannot be empty")
        if new_expiration_date <= datetime.now():
            raise ValueError("Expiration date must be in the future")

        self.expiration_date = new_expiration_date
        self.renewal_date = datetime.now()
        self.is_renewed = True
        self.status = LicenseStatus.ACTIVE

    def activate(self) -> None:
        """Activate license."""
        self.status = LicenseStatus.ACTIVE

    def deactivate(self) -> None:
        """Deactivate license."""
        self.status = LicenseStatus.EXPIRED

    @property
    def is_active(self) -> bool:
        """Check if license is currently active."""
        return self.status == LicenseStatus.ACTIVE and not self.is_expired()

    def is_expired(self) -> bool:
        """Check if the license is expired."""
        if self.expiration_date:
            return datetime.now() > self.expiration_date
        return False

    def update_dates(self, issue_date: Optional[datetime], expiration_date: Optional[datetime]) -> None:
        """Move its dates; validity follows them unless the licence is annulled."""
        issue = issue_date or self.issue_date
        expiration = expiration_date or self.expiration_date
        if issue and expiration and issue > expiration:
            raise ValueError("La fecha de emisión debe ser anterior a la de vencimiento")
        self.issue_date, self.expiration_date = issue, expiration
        if expiration_date is not None and self.status != LicenseStatus.REVOKED:
            self.follow_dates()

    def annul(self) -> None:
        """Withdraw the licence whatever its dates say."""
        self.status = LicenseStatus.REVOKED

    def follow_dates(self) -> None:
        """In force until its expiration date, expired after it."""
        self.status = LicenseStatus.EXPIRED if self.is_expired() else LicenseStatus.ACTIVE

    def check_and_update_status(self) -> None:
        """Check and update license status based on expiration date."""
        if self.is_expired() and self.status == LicenseStatus.ACTIVE:
            self.status = LicenseStatus.EXPIRED

    def renew_with_payment(self, payment_id: str, expiration_date: datetime) -> None:
        """Put it in force until that date, remembering what it had before being paid; one annulled starts over."""
        if self.status == LicenseStatus.REVOKED:
            self.issue_date = datetime(expiration_date.year, 1, 1)
            self.expiration_date = expiration_date
            self.expiration_before_payments = None
            self.title_given_by_payment = self.instructor_category != InstructorCategory.NONE
        else:
            if self.title_given_by_payment is None:
                self.title_given_by_payment = (
                    self.holds_only_a_title() and self.last_payment_id is not None and not self.is_renewed
                )
            if not self.title_given_by_payment and self.expiration_before_payments is None and self.expiration_date:
                self.expiration_before_payments = (
                    end_of_year(min(self.expiration_date.year, expiration_date.year) - 1)
                    if self.last_payment_id else self.expiration_date
                )
            self.expiration_date = max(expiration_date, self.expiration_date or expiration_date)
        self.renewal_date = datetime.utcnow()
        self.is_renewed = True
        self.status = LicenseStatus.ACTIVE
        self.last_payment_id = payment_id

    def expire_on(self, expiration_date: datetime) -> None:
        """Move its expiration, keeping an issue date that does not fall after that year."""
        first_day = datetime(expiration_date.year, 1, 1)
        self.update_dates(min(self.issue_date or first_day, first_day), expiration_date)

    def set_dates_by_hand(self, issue_date: Optional[datetime], expiration_date: Optional[datetime]) -> None:
        """Dates the federation vouches for: a new expiration no longer depends on any payment."""
        changes = expiration_date and (
            not self.expiration_date or expiration_date.date() != self.expiration_date.date()
        )
        self.update_dates(issue_date, expiration_date)
        if changes:
            self.expiration_before_payments = expiration_date
            self.title_given_by_payment = False

    def name_title_by_hand(self, title: InstructorCategory) -> None:
        """Set the title the federation decides: a new one was not given by any payment."""
        if title != self.instructor_category:
            self.title_given_by_payment = False
        self.instructor_category = title

    def give_up_title(self) -> None:
        """Stop holding the title: a licence that is nothing else is annulled, the rest keep their grade."""
        if self.holds_only_a_title():
            self.annul()
        else:
            self.drop_title()

    def holds_only_a_title(self) -> bool:
        """Whether the grade text is an instructor title instead of a kyu or dan."""
        return self.grade.strip().lower() in {InstructorCategory.SHIDOIN.value, InstructorCategory.FUKUSHIDOIN.value}

    def change_grade_number(self, number: int) -> None:
        """Set the kyu or dan number, keeping the kind of grade."""
        if number not in GRADE_NUMBERS[self.technical_grade]:
            raise ValueError(f"No existe el {number}.º {self.technical_grade.value.capitalize()}")
        self.update_grade(f"{number}º {self.technical_grade.value.capitalize()}")

    def update_grade(self, new_grade: str) -> None:
        """Update the license grade."""
        if not new_grade or not new_grade.strip():
            raise ValueError("Grade cannot be empty")
        self.grade = new_grade
        self.updated_at = datetime.now()

    def drop_title(self) -> None:
        """Keep the grade without the instructor title."""
        if self.holds_only_a_title():
            self.update_grade(self.technical_grade.value.capitalize())
        self.license_type = LicenseType(self.technical_grade.value)
        self.update_categories(instructor_category=InstructorCategory.NONE)
        self.title_given_by_payment = False

    def get_price_key(self) -> str:
        """Generate the price configuration key based on license categories.

        Format: technical_grade-instructor_category-age_category
        Example: "dan-shidoin-adulto", "kyu-none-infantil"
        """
        return f"{self.technical_grade.value}-{self.instructor_category.value}-{self.age_category.value}"

    def update_categories(
        self,
        technical_grade: Optional[TechnicalGrade] = None,
        instructor_category: Optional[InstructorCategory] = None,
        age_category: Optional[AgeCategory] = None
    ) -> None:
        """Update license categories.

        Args:
            technical_grade: New technical grade (Dan/Kyu).
            instructor_category: New instructor category.
            age_category: New age category.
        """
        if technical_grade is not None:
            self.technical_grade = technical_grade
        if instructor_category is not None:
            self.instructor_category = instructor_category
        if age_category is not None:
            self.age_category = age_category
        self.updated_at = datetime.now()

    def record_payment(self, payment_id: str) -> None:
        """Record a payment for this license.

        Args:
            payment_id: The ID of the payment.
        """
        self.last_payment_id = payment_id
        self.updated_at = datetime.now()


def current_licences(licences: List[License]) -> List[License]:
    """The licences that speak for a member: the active ones, else the ones not annulled, else the annulled grades."""
    return (
        [licence for licence in licences if licence.status == LicenseStatus.ACTIVE]
        or [licence for licence in licences if licence.status != LicenseStatus.REVOKED]
        or [licence for licence in licences if not licence.holds_only_a_title()]
    )


def grade_licence_among(licences: List[License]) -> Optional[License]:
    """The licence that carries a member's grade: one holding a grade over a title, then the latest."""
    if not licences:
        return None
    return max(licences, key=lambda l: (
        not l.holds_only_a_title(),
        l.expiration_date or l.created_at or l.issue_date or l.updated_at or datetime.min,
    ))


def title_among(licences: List[License]) -> InstructorCategory:
    """The highest instructor title held on any of the licences."""
    return max((l.instructor_category for l in licences), key=lambda c: c.rank, default=InstructorCategory.NONE)


CHILD_MAX_AGE = 14
GRADE_ITEMS = frozenset({"kyu", "kyu_infantil", "dan"})
TITLE_ITEMS = frozenset({"fukushidoin", "shidoin"})
LICENCE_ITEMS = GRADE_ITEMS | TITLE_ITEMS


def _is_child(licence: License, birth_date: Optional[datetime], today: datetime) -> bool:
    if birth_date is None:
        return "infantil" in licence.grade.lower()
    birthday_pending = (today.month, today.day) < (birth_date.month, birth_date.day)
    return today.year - birth_date.year - birthday_pending <= CHILD_MAX_AGE


def _grade_item(licence: License, birth_date: Optional[datetime], today: datetime) -> str:
    if licence.technical_grade == TechnicalGrade.DAN:
        return "dan"
    return "kyu_infantil" if _is_child(licence, birth_date, today) else "kyu"


def payable_licence_items(
    licences: List[License], birth_date: Optional[datetime], today: datetime, identified: bool = False
) -> frozenset:
    """Licence and title items a member may pay, the same ones the payment screen offers.

    A member without licence gets a title only when identified by DNI, so a club cannot register again someone
    who already holds a licence and make them an instructor.
    """
    current = current_licences(licences)
    if not current:
        return LICENCE_ITEMS if identified else GRADE_ITEMS
    title = title_among(current)
    if title != InstructorCategory.NONE:
        return frozenset({title.value})
    return frozenset({_grade_item(grade_licence_among(current), birth_date, today), "dan"})


def payable_licence_items_for_year(
    licences: List[License], birth_date: Optional[datetime], today: datetime, payment_year: int, identified: bool = False
) -> frozenset:
    """A past year may record the grade the member had then, which today's licences no longer show; never a title."""
    payable = payable_licence_items(licences, birth_date, today, identified)
    if payment_year >= today.year:
        return payable
    return payable | GRADE_ITEMS if current_licences(licences) else GRADE_ITEMS


def payable_licence_items_for_new_payment(
    licences: List[License], birth_date: Optional[datetime], today: datetime, payment_year: int, identified: bool = False
) -> frozenset:
    """A member with a title may also be paid their own grade, which takes the title away when it completes.

    Only for new payments: turning a paid title line into a grade would lower its price and keep the title and its RC.
    """
    payable = payable_licence_items_for_year(licences, birth_date, today, payment_year, identified)
    current = current_licences(licences)
    if not current:
        return payable
    return payable | {_grade_item(grade_licence_among(current), birth_date, today)}
