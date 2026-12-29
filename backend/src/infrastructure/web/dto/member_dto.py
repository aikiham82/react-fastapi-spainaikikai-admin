"""Member DTOs for request/response validation."""

from pydantic import StrictInt, AfterValidator, BaseModel, EmailStr, Field, field_validator
from typing import Annotated, List, Literal, Optional
from datetime import datetime, timedelta

from src.infrastructure.web.dto.naive_datetime import NaiveDatetime, as_naive_utc


def naive_past_registration_date(value: datetime) -> datetime:
    if not 1900 <= value.year <= 9998:
        raise ValueError("Fecha de alta no válida")
    value = as_naive_utc(value)
    # ponytail: allows one day past UTC so Spain's today passes after its midnight
    if value.date() > (datetime.utcnow() + timedelta(days=1)).date():
        raise ValueError("La fecha de alta no puede ser futura")
    return value


RegistrationDate = Annotated[datetime, AfterValidator(naive_past_registration_date)]


class MemberBase(BaseModel):
    """Base Member DTO."""
    first_name: str
    email: Optional[str] = None
    last_name: Optional[str] = None
    dni: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    province: Optional[str] = None
    postal_code: Optional[str] = None
    country: str = "Spain"
    club_id: Optional[str] = None

    @field_validator('email', mode='before')
    @classmethod
    def validate_email(cls, v):
        """Allow empty strings and validate non-empty emails."""
        if v is None or v == '':
            return None
        if '@' not in v:
            raise ValueError('Invalid email format')
        return v


class MemberCreate(MemberBase):
    """DTO for creating a new member."""
    birth_date: Optional[datetime] = None
    registration_date: Optional[RegistrationDate] = None


class MemberUpdate(BaseModel):
    """DTO for updating a member."""
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    dni: Optional[str] = Field(default=None, max_length=20)
    email: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    province: Optional[str] = None
    postal_code: Optional[str] = None
    country: Optional[str] = None
    birth_date: Optional[NaiveDatetime] = None
    club_id: Optional[str] = None
    registration_date: Optional[RegistrationDate] = None

    @field_validator('email', mode='before')
    @classmethod
    def validate_email(cls, v):
        """Allow empty strings and validate non-empty emails."""
        if v is None or v == '':
            return None
        if '@' not in v:
            raise ValueError('Invalid email format')
        return v


class MemberStatusChange(BaseModel):
    """DTO for changing a member's status."""
    status: str

    @field_validator('status')
    @classmethod
    def validate_status(cls, v):
        allowed = {'active', 'inactive'}
        if v not in allowed:
            raise ValueError(f"Status must be one of: {', '.join(allowed)}")
        return v


class LicenseSummary(BaseModel):
    """Summary of a member's primary license."""
    grade: Optional[str] = None
    technical_grade: Optional[str] = None
    instructor_category: Optional[str] = None
    status: Optional[str] = None
    expiration_date: Optional[datetime] = None


class InsuranceSummary(BaseModel):
    """Summary of a member's insurance status."""
    has_accident: bool = False
    accident_status: Optional[str] = None
    has_rc: bool = False
    rc_status: Optional[str] = None


class MemberStatusRowResponse(BaseModel):
    """One member on the status board: the licence of the year paid next to what is in force."""
    member_id: str
    first_name: str
    last_name: str
    club_id: Optional[str] = None
    club_name: Optional[str] = None
    member_status: str
    license_summary: Optional[LicenseSummary] = None
    insurance_summary: Optional[InsuranceSummary] = None
    license_paid: bool = False
    license_payment_id: Optional[str] = None
    license_payment_type: Optional[str] = None
    licence_item: Optional[str] = None
    accident_insurance_id: Optional[str] = None
    accident_insurance_annulled: bool = False
    rc_insurance_id: Optional[str] = None
    rc_insurance_annulled: bool = False
    accident_season_paid: bool = False
    rc_season_paid: bool = False


class MemberResponse(MemberBase):
    """DTO for member response."""
    id: str
    birth_date: Optional[datetime] = None
    status: str
    club_role: str = "member"
    club_name: Optional[str] = None
    registration_date: Optional[datetime] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    license_summary: Optional[LicenseSummary] = None
    insurance_summary: Optional[InsuranceSummary] = None
    has_own_email: Optional[bool] = None

    class Config:
        from_attributes = True


class GrantMemberAccessDTO(BaseModel):
    """Email the member will sign in with, and whether they manage the club."""
    email: EmailStr
    club_admin: bool = False


class ChangeGradeDTO(BaseModel):
    """The kyu or dan number a member now holds."""
    grade_number: StrictInt


class SetClubRoleDTO(BaseModel):
    """Whether the member manages the club."""
    club_role: Literal["admin", "member"]
