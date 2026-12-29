"""Tests for PrefillAnnualPaymentUseCase."""

import json
import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

from src.application.use_cases.payment.prefill_annual_payment_use_case import (
    PrefillAnnualPaymentUseCase,
    PrefillResult,
    PrefillMemberAssignment,
)
from src.domain.entities.member import Member, MemberStatus
from src.domain.entities.license import (
    License,
    LicenseStatus,
    LicenseType,
    TechnicalGrade,
    InstructorCategory,
    AgeCategory,
)
from src.domain.entities.insurance import Insurance, InsuranceType, InsuranceStatus
from src.domain.entities.payment import Payment, PaymentStatus, PaymentType
from src.domain.entities.member_payment import MemberPayment, MemberPaymentStatus, MemberPaymentType


@pytest.fixture
def mock_repos():
    """Create mock repositories for testing."""
    payment_repo = AsyncMock()
    payment_repo.find_latest_annual.return_value = None
    return {
        "member_repo": AsyncMock(),
        "license_repo": AsyncMock(),
        "insurance_repo": AsyncMock(),
        "payment_repo": payment_repo,
    }


@pytest.fixture
def use_case(mock_repos):
    """Create use case instance with mocked repositories."""
    return PrefillAnnualPaymentUseCase(
        mock_repos["member_repo"],
        mock_repos["license_repo"],
        mock_repos["insurance_repo"],
        mock_repos["payment_repo"],
    )


@pytest.mark.unit
@pytest.mark.asyncio
class TestPrefillAnnualPaymentUseCase:
    """Test suite for PrefillAnnualPaymentUseCase."""

    async def test_prefill_with_members_and_licenses(self, use_case, mock_repos):
        """Test prefilling with 3 active members: KYU adulto, KYU infantil, and DAN licenses.

        Verifies:
        - kyu_count=1 for adult KYU
        - kyu_infantil_count=1 for child KYU
        - dan_count=1 for DAN
        - source="members"
        - correct member assignments
        """
        # Arrange
        club_id = "club-123"
        payment_year = 2026

        # Create 3 active members
        member1 = Member(
            id="member-1",
            first_name="John",
            last_name="Doe",
            status=MemberStatus.ACTIVE,
            club_id=club_id,
        )
        member2 = Member(
            id="member-2",
            first_name="Jane",
            last_name="Smith",
            status=MemberStatus.ACTIVE,
            club_id=club_id,
        )
        member3 = Member(
            id="member-3",
            first_name="Bob",
            last_name="Johnson",
            status=MemberStatus.ACTIVE,
            club_id=club_id,
        )

        # Create licenses: KYU adulto, KYU infantil, DAN
        license1 = License(
            id="lic-1",
            license_number="L001",
            member_id="member-1",
            grade="5th Kyu",
            status=LicenseStatus.ACTIVE,
            technical_grade=TechnicalGrade.KYU,
            instructor_category=InstructorCategory.NONE,
            age_category=AgeCategory.ADULTO,
            created_at=datetime(2025, 1, 1),
        )
        license2 = License(
            id="lic-2",
            license_number="L002",
            member_id="member-2",
            grade="4th Kyu",
            status=LicenseStatus.ACTIVE,
            technical_grade=TechnicalGrade.KYU,
            instructor_category=InstructorCategory.NONE,
            age_category=AgeCategory.INFANTIL,
            created_at=datetime(2025, 1, 1),
        )
        license3 = License(
            id="lic-3",
            license_number="L003",
            member_id="member-3",
            grade="1st Dan",
            status=LicenseStatus.ACTIVE,
            technical_grade=TechnicalGrade.DAN,
            instructor_category=InstructorCategory.NONE,
            age_category=AgeCategory.ADULTO,
            created_at=datetime(2025, 1, 1),
        )

        # Setup mocks
        mock_repos["member_repo"].find_by_club_id.return_value = [member1, member2, member3]
        mock_repos["license_repo"].find_by_member_ids.return_value = [license1, license2, license3]
        mock_repos["insurance_repo"].find_by_member_ids.return_value = []
        mock_repos["payment_repo"].find_by_club_type_year.return_value = None

        # Act
        result = await use_case.execute(club_id, payment_year, "Test Payer")

        # Assert
        assert result.source == "members"
        assert result.kyu_count == 1
        assert result.kyu_infantil_count == 1
        assert result.dan_count == 1
        assert result.fukushidoin_count == 0
        assert result.shidoin_count == 0
        assert result.seguro_accidentes_count == 0
        assert result.seguro_rc_count == 0
        assert result.payer_name == "Test Payer"
        assert result.include_club_fee is True

        # Verify member assignments
        assert len(result.member_assignments) == 3

        member1_assignment = next(a for a in result.member_assignments if a.member_id == "member-1")
        assert member1_assignment.member_name == "John Doe"
        assert member1_assignment.payment_types == ["kyu"]

        member2_assignment = next(a for a in result.member_assignments if a.member_id == "member-2")
        assert member2_assignment.member_name == "Jane Smith"
        assert member2_assignment.payment_types == ["kyu_infantil"]

        member3_assignment = next(a for a in result.member_assignments if a.member_id == "member-3")
        assert member3_assignment.member_name == "Bob Johnson"
        assert member3_assignment.payment_types == ["dan"]

        # Verify repository calls
        mock_repos["member_repo"].find_by_club_id.assert_called_once_with(club_id)
        mock_repos["license_repo"].find_by_member_ids.assert_called_once_with(
            ["member-1", "member-2", "member-3"]
        )

    async def test_prefill_with_insurances(self, use_case, mock_repos):
        """Test prefilling with 2 active members with licenses and insurances.

        Verifies:
        - seguro_accidentes_count=1 for ACCIDENT insurance
        - seguro_rc_count=1 for CIVIL_LIABILITY insurance
        - insurance types in member assignments
        """
        # Arrange
        club_id = "club-456"
        payment_year = 2026

        # Create 2 active members
        member1 = Member(
            id="member-1",
            first_name="Alice",
            last_name="Wonder",
            status=MemberStatus.ACTIVE,
            club_id=club_id,
        )
        member2 = Member(
            id="member-2",
            first_name="Bob",
            last_name="Builder",
            status=MemberStatus.ACTIVE,
            club_id=club_id,
        )

        # Create licenses for both members
        license1 = License(
            id="lic-1",
            license_number="L001",
            member_id="member-1",
            grade="3rd Kyu",
            status=LicenseStatus.ACTIVE,
            technical_grade=TechnicalGrade.KYU,
            instructor_category=InstructorCategory.NONE,
            age_category=AgeCategory.ADULTO,
            created_at=datetime(2025, 1, 1),
        )
        license2 = License(
            id="lic-2",
            license_number="L002",
            member_id="member-2",
            grade="2nd Dan",
            status=LicenseStatus.ACTIVE,
            technical_grade=TechnicalGrade.DAN,
            instructor_category=InstructorCategory.NONE,
            age_category=AgeCategory.ADULTO,
            created_at=datetime(2025, 1, 1),
        )

        # Create insurances: one ACCIDENT, one CIVIL_LIABILITY
        insurance1 = Insurance(
            id="ins-1",
            member_id="member-1",
            insurance_type=InsuranceType.ACCIDENT,
            policy_number="POL001",
            insurance_company="Insurer A",
            status=InsuranceStatus.ACTIVE,
        )
        insurance2 = Insurance(
            id="ins-2",
            member_id="member-2",
            insurance_type=InsuranceType.CIVIL_LIABILITY,
            policy_number="POL002",
            insurance_company="Insurer B",
            status=InsuranceStatus.ACTIVE,
        )

        # Setup mocks
        mock_repos["member_repo"].find_by_club_id.return_value = [member1, member2]
        mock_repos["license_repo"].find_by_member_ids.return_value = [license1, license2]
        mock_repos["insurance_repo"].find_by_member_ids.return_value = [insurance1, insurance2]
        mock_repos["payment_repo"].find_by_club_type_year.return_value = None

        # Act
        result = await use_case.execute(club_id, payment_year)

        # Assert
        assert result.source == "members"
        assert result.kyu_count == 1
        assert result.dan_count == 1
        assert result.seguro_accidentes_count == 1
        assert result.seguro_rc_count == 1

        # Verify member assignments include insurance types
        assert len(result.member_assignments) == 2

        member1_assignment = next(a for a in result.member_assignments if a.member_id == "member-1")
        assert "kyu" in member1_assignment.payment_types
        assert "seguro_accidentes" in member1_assignment.payment_types
        assert len(member1_assignment.payment_types) == 2

        member2_assignment = next(a for a in result.member_assignments if a.member_id == "member-2")
        assert "dan" in member2_assignment.payment_types
        assert "seguro_rc" in member2_assignment.payment_types
        assert len(member2_assignment.payment_types) == 2

    async def test_prefill_fukushidoin_detection(self, use_case, mock_repos):
        """Test prefilling with FUKUSHIDOIN instructor category.

        Verifies:
        - fukushidoin_count=1 for fukushidoin instructor
        - instructor classification takes precedence over technical grade
        """
        # Arrange
        club_id = "club-789"
        payment_year = 2026

        member1 = Member(
            id="member-1",
            first_name="Sensei",
            last_name="Master",
            status=MemberStatus.ACTIVE,
            club_id=club_id,
        )

        license1 = License(
            id="lic-1",
            license_number="L001",
            member_id="member-1",
            grade="3rd Dan",
            status=LicenseStatus.ACTIVE,
            technical_grade=TechnicalGrade.DAN,
            instructor_category=InstructorCategory.FUKUSHIDOIN,
            age_category=AgeCategory.ADULTO,
            created_at=datetime(2025, 1, 1),
        )

        # Setup mocks
        mock_repos["member_repo"].find_by_club_id.return_value = [member1]
        mock_repos["license_repo"].find_by_member_ids.return_value = [license1]
        mock_repos["insurance_repo"].find_by_member_ids.return_value = []
        mock_repos["payment_repo"].find_by_club_type_year.return_value = None

        # Act
        result = await use_case.execute(club_id, payment_year)

        # Assert
        assert result.source == "members"
        assert result.fukushidoin_count == 1
        assert result.shidoin_count == 0
        assert result.dan_count == 0  # Instructor category takes precedence
        assert result.kyu_count == 0

        member1_assignment = result.member_assignments[0]
        assert member1_assignment.payment_types == ["fukushidoin"]

    async def test_prefill_shidoin_detection(self, use_case, mock_repos):
        """Test prefilling with SHIDOIN instructor category.

        Verifies:
        - shidoin_count=1 for shidoin instructor
        """
        # Arrange
        club_id = "club-999"
        payment_year = 2026

        member1 = Member(
            id="member-1",
            first_name="Master",
            last_name="Chief",
            status=MemberStatus.ACTIVE,
            club_id=club_id,
        )

        license1 = License(
            id="lic-1",
            license_number="L001",
            member_id="member-1",
            grade="5th Dan",
            status=LicenseStatus.ACTIVE,
            technical_grade=TechnicalGrade.DAN,
            instructor_category=InstructorCategory.SHIDOIN,
            age_category=AgeCategory.ADULTO,
            created_at=datetime(2025, 1, 1),
        )

        # Setup mocks
        mock_repos["member_repo"].find_by_club_id.return_value = [member1]
        mock_repos["license_repo"].find_by_member_ids.return_value = [license1]
        mock_repos["insurance_repo"].find_by_member_ids.return_value = []
        mock_repos["payment_repo"].find_by_club_type_year.return_value = None

        # Act
        result = await use_case.execute(club_id, payment_year)

        # Assert
        assert result.shidoin_count == 1
        assert result.fukushidoin_count == 0
        assert result.dan_count == 0

    async def test_prefill_fallback_to_previous_payment(self, use_case, mock_repos):
        """Test fallback to previous year's payment when no active members exist.

        Verifies:
        - Counts come from previous payment's line_items_data
        - source="previous_payment"
        - member assignments from previous payment
        """
        # Arrange
        club_id = "club-empty"
        payment_year = 2026

        # Create previous year's payment with line items
        line_items = [
            {"item_type": "kyu", "quantity": 5, "price": 30.0},
            {"item_type": "dan", "quantity": 2, "price": 40.0},
            {"item_type": "seguro_accidentes", "quantity": 3, "price": 25.0},
        ]

        member_assignments = [
            {"member_id": "old-m1", "member_name": "Old Member 1", "payment_types": ["kyu"]},
            {"member_id": "old-m2", "member_name": "Old Member 2", "payment_types": ["dan", "seguro_accidentes"]},
        ]

        previous_payment = Payment(
            id="payment-2025",
            club_id=club_id,
            payment_type=PaymentType.ANNUAL_QUOTA,
            payment_year=2025,
            status=PaymentStatus.COMPLETED,
            amount=350.0,
            payer_name="Previous Payer",
            line_items_data=json.dumps(line_items),
            member_assignments=json.dumps(member_assignments),
        )

        # Setup mocks: no active members, but previous payment exists
        mock_repos["member_repo"].find_by_club_id.return_value = []
        mock_repos["payment_repo"].find_by_club_type_year.return_value = previous_payment

        # Act
        result = await use_case.execute(club_id, payment_year)

        # Assert
        assert result.source == "previous_payment"
        assert result.kyu_count == 5
        assert result.dan_count == 2
        assert result.kyu_infantil_count == 0
        assert result.fukushidoin_count == 0
        assert result.shidoin_count == 0
        assert result.seguro_accidentes_count == 3
        assert result.seguro_rc_count == 0
        assert result.payer_name == "Previous Payer"
        assert result.include_club_fee is True

        # Verify member assignments from previous payment
        assert len(result.member_assignments) == 2
        assert result.member_assignments[0].member_id == "old-m1"
        assert result.member_assignments[0].member_name == "Old Member 1"
        assert result.member_assignments[1].member_id == "old-m2"
        assert result.member_assignments[1].payment_types == ["dan", "seguro_accidentes"]

        # Verify it searched for previous year's payment
        mock_repos["payment_repo"].find_by_club_type_year.assert_called_once_with(
            club_id, PaymentType.ANNUAL_QUOTA, 2025
        )

    async def test_prefill_no_members_no_previous_payment(self, use_case, mock_repos):
        """Test when no active members and no previous payment exists.

        Verifies:
        - All counts are 0
        - source="previous_payment"
        - include_club_fee=True
        - empty member_assignments
        """
        # Arrange
        club_id = "club-new"
        payment_year = 2026

        # Setup mocks: no members, no previous payment
        mock_repos["member_repo"].find_by_club_id.return_value = []
        mock_repos["payment_repo"].find_by_club_type_year.return_value = None

        # Act
        result = await use_case.execute(club_id, payment_year, "New Payer")

        # Assert
        assert result.source == "previous_payment"
        assert result.kyu_count == 0
        assert result.kyu_infantil_count == 0
        assert result.dan_count == 0
        assert result.fukushidoin_count == 0
        assert result.shidoin_count == 0
        assert result.seguro_accidentes_count == 0
        assert result.seguro_rc_count == 0
        assert result.payer_name == "New Payer"
        assert result.include_club_fee is True
        assert len(result.member_assignments) == 0

    async def test_prefill_club_fee_already_paid(self, mock_repos):
        """Test club fee determination when CUOTA_CLUB MemberPayment exists for year.

        Verifies:
        - include_club_fee=False when a CUOTA_CLUB MemberPayment is completed
        """
        # Arrange
        club_id = "club-123"
        payment_year = 2026

        member1 = Member(
            id="member-1",
            first_name="John",
            last_name="Doe",
            status=MemberStatus.ACTIVE,
            club_id=club_id,
        )

        license1 = License(
            id="lic-1",
            license_number="L001",
            member_id="member-1",
            grade="2nd Kyu",
            status=LicenseStatus.ACTIVE,
            technical_grade=TechnicalGrade.KYU,
            instructor_category=InstructorCategory.NONE,
            age_category=AgeCategory.ADULTO,
            created_at=datetime(2025, 1, 1),
        )

        # Existing completed CUOTA_CLUB MemberPayment for this year
        cuota_club_mp = MemberPayment(
            id="mp-cuota",
            payment_id="payment-2026",
            member_id="member-1",
            payment_year=2026,
            payment_type=MemberPaymentType.CUOTA_CLUB,
            concept="Cuota de club",
            amount=50.0,
            status=MemberPaymentStatus.COMPLETED,
        )

        # Setup mock member_payment_repo
        mock_member_payment_repo = AsyncMock()
        mock_member_payment_repo.find_by_member_ids_year.return_value = [cuota_club_mp]

        # Create use case with member_payment_repository
        uc = PrefillAnnualPaymentUseCase(
            mock_repos["member_repo"],
            mock_repos["license_repo"],
            mock_repos["insurance_repo"],
            mock_repos["payment_repo"],
            mock_member_payment_repo,
        )

        # Setup mocks
        mock_repos["member_repo"].find_by_club_id.return_value = [member1]
        mock_repos["license_repo"].find_by_member_ids.return_value = [license1]
        mock_repos["insurance_repo"].find_by_member_ids.return_value = []

        # Act
        result = await uc.execute(club_id, payment_year)

        # Assert
        assert result.include_club_fee is False
        assert result.source == "members"

    async def test_prefill_club_fee_not_paid(self, use_case, mock_repos):
        """Test club fee determination when no payment for current year.

        Verifies:
        - include_club_fee=True when no completed payment for year
        """
        # Arrange
        club_id = "club-456"
        payment_year = 2026

        member1 = Member(
            id="member-1",
            first_name="Jane",
            last_name="Smith",
            status=MemberStatus.ACTIVE,
            club_id=club_id,
        )

        license1 = License(
            id="lic-1",
            license_number="L001",
            member_id="member-1",
            grade="1st Dan",
            status=LicenseStatus.ACTIVE,
            technical_grade=TechnicalGrade.DAN,
            instructor_category=InstructorCategory.NONE,
            age_category=AgeCategory.ADULTO,
            created_at=datetime(2025, 1, 1),
        )

        # Setup mocks: no payment for current year
        mock_repos["member_repo"].find_by_club_id.return_value = [member1]
        mock_repos["license_repo"].find_by_member_ids.return_value = [license1]
        mock_repos["insurance_repo"].find_by_member_ids.return_value = []
        mock_repos["payment_repo"].find_by_club_type_year.return_value = None

        # Act
        result = await use_case.execute(club_id, payment_year)

        # Assert
        assert result.include_club_fee is True

    async def test_prefill_club_fee_with_pending_payment(self, use_case, mock_repos):
        """Test club fee when payment exists but is not completed.

        Verifies:
        - include_club_fee=True when payment is PENDING (not COMPLETED)
        """
        # Arrange
        club_id = "club-789"
        payment_year = 2026

        member1 = Member(
            id="member-1",
            first_name="Test",
            last_name="User",
            status=MemberStatus.ACTIVE,
            club_id=club_id,
        )

        license1 = License(
            id="lic-1",
            license_number="L001",
            member_id="member-1",
            grade="3rd Kyu",
            status=LicenseStatus.ACTIVE,
            technical_grade=TechnicalGrade.KYU,
            instructor_category=InstructorCategory.NONE,
            age_category=AgeCategory.ADULTO,
            created_at=datetime(2025, 1, 1),
        )

        # Pending payment (not completed)
        pending_payment = Payment(
            id="payment-pending",
            club_id=club_id,
            payment_type=PaymentType.ANNUAL_QUOTA,
            payment_year=2026,
            status=PaymentStatus.PENDING,
            amount=100.0,
        )

        # Setup mocks
        mock_repos["member_repo"].find_by_club_id.return_value = [member1]
        mock_repos["license_repo"].find_by_member_ids.return_value = [license1]
        mock_repos["insurance_repo"].find_by_member_ids.return_value = []
        mock_repos["payment_repo"].find_by_club_type_year.return_value = pending_payment

        # Act
        result = await use_case.execute(club_id, payment_year)

        # Assert
        assert result.include_club_fee is True  # Not completed, so club fee still needed

    async def test_prefill_filters_inactive_members(self, use_case, mock_repos):
        """Test that only ACTIVE members are included in prefill.

        Verifies:
        - Inactive members are excluded from counts and assignments
        """
        # Arrange
        club_id = "club-mixed"
        payment_year = 2026

        active_member = Member(
            id="member-active",
            first_name="Active",
            last_name="Member",
            status=MemberStatus.ACTIVE,
            club_id=club_id,
        )

        inactive_member = Member(
            id="member-inactive",
            first_name="Inactive",
            last_name="Member",
            status=MemberStatus.INACTIVE,
            club_id=club_id,
        )

        license1 = License(
            id="lic-1",
            license_number="L001",
            member_id="member-active",
            grade="1st Kyu",
            status=LicenseStatus.ACTIVE,
            technical_grade=TechnicalGrade.KYU,
            instructor_category=InstructorCategory.NONE,
            age_category=AgeCategory.ADULTO,
            created_at=datetime(2025, 1, 1),
        )

        license2 = License(
            id="lic-2",
            license_number="L002",
            member_id="member-inactive",
            grade="2nd Dan",
            status=LicenseStatus.ACTIVE,
            technical_grade=TechnicalGrade.DAN,
            instructor_category=InstructorCategory.NONE,
            age_category=AgeCategory.ADULTO,
            created_at=datetime(2025, 1, 1),
        )

        # Setup mocks
        mock_repos["member_repo"].find_by_club_id.return_value = [active_member, inactive_member]
        mock_repos["license_repo"].find_by_member_ids.return_value = [license1, license2]
        mock_repos["insurance_repo"].find_by_member_ids.return_value = []
        mock_repos["payment_repo"].find_by_club_type_year.return_value = None

        # Act
        result = await use_case.execute(club_id, payment_year)

        # Assert
        assert result.kyu_count == 1
        assert result.dan_count == 0  # Inactive member's license not counted
        assert len(result.member_assignments) == 1
        assert result.member_assignments[0].member_id == "member-active"

    async def test_prefill_prefers_active_license_over_expired(self, use_case, mock_repos):
        """Test that active licenses are preferred over expired ones for same member.

        Verifies:
        - When a member has multiple licenses, active one is selected
        """
        # Arrange
        club_id = "club-multi-lic"
        payment_year = 2026

        member1 = Member(
            id="member-1",
            first_name="Multi",
            last_name="License",
            status=MemberStatus.ACTIVE,
            club_id=club_id,
        )

        # Older expired license
        expired_license = License(
            id="lic-expired",
            license_number="L001",
            member_id="member-1",
            grade="1st Kyu",
            status=LicenseStatus.EXPIRED,
            technical_grade=TechnicalGrade.KYU,
            instructor_category=InstructorCategory.NONE,
            age_category=AgeCategory.ADULTO,
            created_at=datetime(2024, 1, 1),
        )

        # Newer active license
        active_license = License(
            id="lic-active",
            license_number="L002",
            member_id="member-1",
            grade="2nd Dan",
            status=LicenseStatus.ACTIVE,
            technical_grade=TechnicalGrade.DAN,
            instructor_category=InstructorCategory.NONE,
            age_category=AgeCategory.ADULTO,
            created_at=datetime(2025, 1, 1),
        )

        # Setup mocks: return both licenses (expired first)
        mock_repos["member_repo"].find_by_club_id.return_value = [member1]
        mock_repos["license_repo"].find_by_member_ids.return_value = [expired_license, active_license]
        mock_repos["insurance_repo"].find_by_member_ids.return_value = []
        mock_repos["payment_repo"].find_by_club_type_year.return_value = None

        # Act
        result = await use_case.execute(club_id, payment_year)

        # Assert
        assert result.dan_count == 1
        assert result.kyu_count == 0  # Active DAN license is preferred
        assert result.member_assignments[0].payment_types == ["dan"]

    async def test_prefill_member_with_multiple_insurance_types(self, use_case, mock_repos):
        """Test member with both ACCIDENT and CIVIL_LIABILITY insurance.

        Verifies:
        - Both insurance types are counted and assigned to member
        """
        # Arrange
        club_id = "club-double-ins"
        payment_year = 2026

        member1 = Member(
            id="member-1",
            first_name="Fully",
            last_name="Insured",
            status=MemberStatus.ACTIVE,
            club_id=club_id,
        )

        license1 = License(
            id="lic-1",
            license_number="L001",
            member_id="member-1",
            grade="1st Dan",
            status=LicenseStatus.ACTIVE,
            technical_grade=TechnicalGrade.DAN,
            instructor_category=InstructorCategory.NONE,
            age_category=AgeCategory.ADULTO,
            created_at=datetime(2025, 1, 1),
        )

        insurance1 = Insurance(
            id="ins-1",
            member_id="member-1",
            insurance_type=InsuranceType.ACCIDENT,
            policy_number="POL001",
            insurance_company="Insurer A",
            status=InsuranceStatus.ACTIVE,
        )

        insurance2 = Insurance(
            id="ins-2",
            member_id="member-1",
            insurance_type=InsuranceType.CIVIL_LIABILITY,
            policy_number="POL002",
            insurance_company="Insurer B",
            status=InsuranceStatus.ACTIVE,
        )

        # Setup mocks
        mock_repos["member_repo"].find_by_club_id.return_value = [member1]
        mock_repos["license_repo"].find_by_member_ids.return_value = [license1]
        mock_repos["insurance_repo"].find_by_member_ids.return_value = [insurance1, insurance2]
        mock_repos["payment_repo"].find_by_club_type_year.return_value = None

        # Act
        result = await use_case.execute(club_id, payment_year)

        # Assert
        assert result.dan_count == 1
        assert result.seguro_accidentes_count == 1
        assert result.seguro_rc_count == 1

        member1_assignment = result.member_assignments[0]
        assert "dan" in member1_assignment.payment_types
        assert "seguro_accidentes" in member1_assignment.payment_types
        assert "seguro_rc" in member1_assignment.payment_types
        assert len(member1_assignment.payment_types) == 3

    @pytest.mark.parametrize("status, ticked", [(InsuranceStatus.CANCELLED, []), (InsuranceStatus.EXPIRED, [["seguro_rc"]])])
    async def test_an_annulled_insurance_is_not_offered_ticked(self, use_case, mock_repos, status, ticked):
        mock_repos["member_repo"].find_by_club_id.return_value = [
            Member(id="member-1", first_name="Alice", last_name="Wonder", status=MemberStatus.ACTIVE, club_id="club-1")
        ]
        mock_repos["license_repo"].find_by_member_ids.return_value = []
        mock_repos["insurance_repo"].find_by_member_ids.return_value = [
            Insurance(id="ins-1", member_id="member-1", insurance_type=InsuranceType.CIVIL_LIABILITY,
                      policy_number="POL001", insurance_company="Insurer A", status=status)
        ]

        result = await use_case.execute("club-1", 2026)

        assert [assignment.payment_types for assignment in result.member_assignments] == ticked

    async def test_prefill_member_without_license_but_with_insurance(self, use_case, mock_repos):
        """Test member who has insurance but no license.

        Verifies:
        - Insurance counts are still recorded
        - Member assignment is created with only insurance types
        """
        # Arrange
        club_id = "club-ins-only"
        payment_year = 2026

        member1 = Member(
            id="member-1",
            first_name="Insurance",
            last_name="Only",
            status=MemberStatus.ACTIVE,
            club_id=club_id,
        )

        insurance1 = Insurance(
            id="ins-1",
            member_id="member-1",
            insurance_type=InsuranceType.ACCIDENT,
            policy_number="POL001",
            insurance_company="Insurer A",
            status=InsuranceStatus.ACTIVE,
        )

        # Setup mocks: no licenses
        mock_repos["member_repo"].find_by_club_id.return_value = [member1]
        mock_repos["license_repo"].find_by_member_ids.return_value = []
        mock_repos["insurance_repo"].find_by_member_ids.return_value = [insurance1]
        mock_repos["payment_repo"].find_by_club_type_year.return_value = None

        # Act
        result = await use_case.execute(club_id, payment_year)

        # Assert
        assert result.seguro_accidentes_count == 1
        assert result.kyu_count == 0
        assert result.dan_count == 0

        member1_assignment = result.member_assignments[0]
        assert member1_assignment.payment_types == ["seguro_accidentes"]

    async def test_prefill_previous_payment_with_invalid_json(self, use_case, mock_repos):
        """Test fallback with previous payment containing invalid JSON.

        Verifies:
        - Gracefully handles JSON decode errors
        - Returns zero counts when JSON is invalid
        """
        # Arrange
        club_id = "club-bad-json"
        payment_year = 2026

        previous_payment = Payment(
            id="payment-2025",
            club_id=club_id,
            payment_type=PaymentType.ANNUAL_QUOTA,
            payment_year=2025,
            status=PaymentStatus.COMPLETED,
            amount=100.0,
            payer_name="Previous Payer",
            line_items_data="invalid json{",
            member_assignments="also invalid{",
        )

        # Setup mocks
        mock_repos["member_repo"].find_by_club_id.return_value = []
        mock_repos["payment_repo"].find_by_club_type_year.return_value = previous_payment

        # Act
        result = await use_case.execute(club_id, payment_year)

        # Assert
        assert result.source == "previous_payment"
        assert result.kyu_count == 0
        assert result.dan_count == 0
        assert len(result.member_assignments) == 0
        assert result.payer_name == "Previous Payer"  # Still uses valid fields


@pytest.mark.unit
@pytest.mark.asyncio
async def test_prefill_leaves_out_members_who_joined_after_the_year(use_case, mock_repos):
    old = Member(id="m1", first_name="Ana", status=MemberStatus.ACTIVE, registration_date=datetime(2024, 1, 1))
    new = Member(id="m2", first_name="Ben", status=MemberStatus.ACTIVE, registration_date=datetime(2026, 3, 1))
    mock_repos["member_repo"].find_by_club_id.return_value = [old, new]
    mock_repos["license_repo"].find_by_member_ids.return_value = [
        License(member_id=mid, license_number=f"L-{mid}", grade="5º Kyu", technical_grade=TechnicalGrade.KYU,
                age_category=AgeCategory.ADULTO, status=LicenseStatus.ACTIVE)
        for mid in ("m1", "m2")
    ]
    mock_repos["insurance_repo"].find_by_member_ids.return_value = []

    result = await use_case.execute("club-123", 2025)

    assert result.kyu_count == 1
    assert [a.member_id for a in result.member_assignments] == ["m1"]


def _completed_member_payment(member_id, payment_type, payment_year=2026):
    return MemberPayment(
        id=f"mp-{member_id}-{payment_type.value}",
        payment_id="payment-1",
        member_id=member_id,
        payment_year=payment_year,
        payment_type=payment_type,
        concept=payment_type.value,
        amount=20.0,
        status=MemberPaymentStatus.COMPLETED,
    )


def _use_case_with_paid(mock_repos, members, member_payments):
    member_payment_repo = AsyncMock()
    member_payment_repo.find_by_member_ids_year.return_value = member_payments
    mock_repos["member_repo"].find_by_club_id.return_value = members
    mock_repos["license_repo"].find_by_member_ids.return_value = []
    mock_repos["insurance_repo"].find_by_member_ids.return_value = []
    return PrefillAnnualPaymentUseCase(
        mock_repos["member_repo"],
        mock_repos["license_repo"],
        mock_repos["insurance_repo"],
        mock_repos["payment_repo"],
        member_payment_repo,
        clock=lambda: datetime(2026, 5, 1),
    ), member_payment_repo


def _active_member(member_id, first_name):
    return Member(
        id=member_id,
        first_name=first_name,
        last_name="Example",
        status=MemberStatus.ACTIVE,
        club_id="club-1",
    )


@pytest.mark.unit
@pytest.mark.asyncio
async def test_prefill_returns_paid_assignments_for_completed_payments(mock_repos):
    uc, _ = _use_case_with_paid(
        mock_repos,
        [_active_member("member-1", "Ana"), _active_member("member-2", "Luis")],
        [
            _completed_member_payment("member-1", MemberPaymentType.SEGURO_ACCIDENTES),
            _completed_member_payment("member-1", MemberPaymentType.LICENCIA_KYU),
        ],
    )

    result = await uc.execute("club-1", 2026)

    assert len(result.paid_assignments) == 1
    paid = result.paid_assignments[0]
    assert paid.member_id == "member-1"
    assert paid.member_name == "Ana Example"
    assert sorted(paid.payment_types) == ["kyu", "seguro_accidentes"]


@pytest.mark.unit
@pytest.mark.asyncio
async def test_prefill_paid_assignments_include_implicit_rc_for_instructors(mock_repos):
    uc, _ = _use_case_with_paid(
        mock_repos,
        [_active_member("member-1", "Ana")],
        [_completed_member_payment("member-1", MemberPaymentType.TITULO_SHIDOIN)],
    )

    result = await uc.execute("club-1", 2026)

    assert sorted(result.paid_assignments[0].payment_types) == ["seguro_rc", "shidoin"]


@pytest.mark.unit
@pytest.mark.asyncio
async def test_prefill_paid_assignments_ignore_other_years(mock_repos):
    uc, member_payment_repo = _use_case_with_paid(
        mock_repos, [_active_member("member-1", "Ana")], []
    )

    result = await uc.execute("club-1", 2026)

    assert result.paid_assignments == []
    calls = member_payment_repo.find_by_member_ids_year.call_args_list
    assert calls[0].args[1] == 2026
    assert {call.kwargs["status"] for call in calls} == {MemberPaymentStatus.COMPLETED}


def _annual_payment(status, assignments, club_fee=False, payer_name="Club Example"):
    line_items = [{"item_type": "club_fee", "quantity": 1}] if club_fee else []
    return Payment(
        created_at=datetime(2026, 4, 1),
        id=f"payment-{status.value}",
        club_id="club-1",
        payment_type=PaymentType.ANNUAL_QUOTA,
        amount=100.0,
        status=status,
        payment_year=2026,
        payer_name=payer_name,
        line_items_data=json.dumps(line_items),
        member_assignments=json.dumps([
            {"member_id": member_id, "member_name": member_id, "payment_types": types}
            for member_id, types in assignments.items()
        ]),
    )


def _kyu_licence(member_id):
    return License(member_id=member_id, license_number=f"L-{member_id}", grade="5º Kyu",
                   technical_grade=TechnicalGrade.KYU, age_category=AgeCategory.ADULTO,
                   status=LicenseStatus.ACTIVE)


def _member_created(member_id, first_name, created_at):
    member = _active_member(member_id, first_name)
    member.created_at = created_at
    return member


def _use_case_with_latest(mock_repos, latest, member_payments=(), newcomer=None):
    members = [_member_created("member-1", "Ana", datetime(2025, 1, 1)),
               _member_created("member-2", "Luis", datetime(2025, 1, 1))]
    uc, _ = _use_case_with_paid(mock_repos, members + ([newcomer] if newcomer else []), list(member_payments))
    mock_repos["license_repo"].find_by_member_ids.return_value = [
        _kyu_licence(m) for m in ("member-1", "member-2", "member-3")
    ]
    mock_repos["payment_repo"].find_latest_annual.return_value = latest
    return uc


@pytest.mark.unit
@pytest.mark.asyncio
async def test_prefill_resume_ticks_the_pending_items_of_members_who_joined_after_it(mock_repos):
    uc = _use_case_with_latest(
        mock_repos,
        _annual_payment(PaymentStatus.FAILED, {"member-1": ["kyu"]}),
        newcomer=_member_created("member-3", "Eva", datetime(2026, 5, 1)),
    )

    result = await uc.execute("club-1", 2026)

    assert result.source == "unfinished_payment"
    assert [a.member_id for a in result.member_assignments] == ["member-1", "member-3"]
    assert result.kyu_count == 2


@pytest.mark.unit
@pytest.mark.asyncio
async def test_prefill_falls_back_when_the_unfinished_payment_cannot_be_read(mock_repos):
    broken = _annual_payment(PaymentStatus.FAILED, {})
    broken.member_assignments = "not json"
    uc = _use_case_with_latest(mock_repos, broken)

    result = await uc.execute("club-1", 2026)

    assert result.source == "members"


@pytest.mark.unit
@pytest.mark.asyncio
async def test_prefill_resume_never_returns_the_payer_stored_on_the_payment(mock_repos):
    uc = _use_case_with_latest(
        mock_repos, _annual_payment(PaymentStatus.FAILED, {"member-1": ["kyu"]}, payer_name="admin@example.com")
    )

    result = await uc.execute("club-1", 2026, payer_name="Dojo Example")

    assert result.payer_name == "Dojo Example"


@pytest.mark.unit
@pytest.mark.asyncio
@pytest.mark.parametrize("status", [PaymentStatus.PENDING, PaymentStatus.PROCESSING, PaymentStatus.FAILED])
async def test_prefill_resumes_the_latest_unfinished_selection(mock_repos, status):
    uc = _use_case_with_latest(mock_repos, _annual_payment(status, {"member-2": ["kyu"]}))

    result = await uc.execute("club-1", 2026)

    assert result.source == "unfinished_payment"
    assert [(a.member_id, a.payment_types) for a in result.member_assignments] == [("member-2", ["kyu"])]
    assert result.member_assignments[0].member_name == "Luis Example"
    assert result.kyu_count == 1
    assert result.include_club_fee is False
    mock_repos["payment_repo"].find_latest_annual.assert_awaited_once_with("club-1", 2026)


@pytest.mark.unit
@pytest.mark.asyncio
@pytest.mark.parametrize("status", [PaymentStatus.COMPLETED, PaymentStatus.CANCELLED, PaymentStatus.REFUNDED])
async def test_prefill_ignores_a_latest_payment_that_is_not_unfinished(mock_repos, status):
    uc = _use_case_with_latest(mock_repos, _annual_payment(status, {"member-2": ["kyu"]}))

    result = await uc.execute("club-1", 2026)

    assert result.source == "members"
    assert sorted(a.member_id for a in result.member_assignments) == ["member-1", "member-2"]


@pytest.mark.unit
@pytest.mark.asyncio
async def test_prefill_resumes_without_what_was_paid_since(mock_repos):
    uc = _use_case_with_latest(
        mock_repos,
        _annual_payment(PaymentStatus.FAILED, {"member-1": ["kyu"], "member-2": ["kyu", "seguro_accidentes"]}, club_fee=True),
        [_completed_member_payment("member-1", MemberPaymentType.LICENCIA_KYU),
         _completed_member_payment("member-2", MemberPaymentType.LICENCIA_KYU)],
    )

    result = await uc.execute("club-1", 2026)

    assert result.source == "unfinished_payment"
    assert [(a.member_id, a.payment_types) for a in result.member_assignments] == [("member-2", ["seguro_accidentes"])]
    assert result.kyu_count == 0
    assert result.seguro_accidentes_count == 1
    assert result.include_club_fee is True


@pytest.mark.unit
@pytest.mark.asyncio
async def test_prefill_resumes_only_members_still_active(mock_repos):
    uc = _use_case_with_latest(
        mock_repos, _annual_payment(PaymentStatus.FAILED, {"member-gone": ["kyu"], "member-1": ["kyu"]})
    )

    result = await uc.execute("club-1", 2026)

    assert [a.member_id for a in result.member_assignments] == ["member-1"]


@pytest.mark.unit
@pytest.mark.asyncio
async def test_prefill_falls_back_when_the_unfinished_selection_is_all_paid(mock_repos):
    uc = _use_case_with_latest(
        mock_repos,
        _annual_payment(PaymentStatus.FAILED, {"member-1": ["kyu"]}, club_fee=True),
        [_completed_member_payment("member-1", MemberPaymentType.LICENCIA_KYU),
         _completed_member_payment("member-1", MemberPaymentType.CUOTA_CLUB)],
    )

    result = await uc.execute("club-1", 2026)

    assert result.source == "members"
    assert [a.member_id for a in result.member_assignments] == ["member-2"]


def _dan_licence(licence_id, grade, title, status=LicenseStatus.ACTIVE, created_at=datetime(2024, 1, 1)):
    return License(
        id=licence_id, license_number=licence_id, member_id="member-1", license_type=LicenseType.DAN, grade=grade, status=status,
        technical_grade=TechnicalGrade.DAN, instructor_category=title, expiration_date=datetime(2026, 12, 31), created_at=created_at,
    )


@pytest.mark.unit
@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("title_status", "ticked"), [(LicenseStatus.ACTIVE, "shidoin"), (LicenseStatus.EXPIRED, "dan")], ids=["title in force", "expired title"]
)
async def test_prefill_ticks_the_title_held_on_another_licence(mock_repos, title_status, ticked):
    uc, _ = _use_case_with_paid(mock_repos, [_active_member("member-1", "Ana")], [])
    mock_repos["license_repo"].find_by_member_ids.return_value = [
        _dan_licence("title", "Shidoin", InstructorCategory.SHIDOIN, title_status),
        _dan_licence("grade", "5º Dan", InstructorCategory.NONE, created_at=datetime(2025, 1, 1)),
    ]

    result = await uc.execute("club-1", 2026)

    assert [assignment.payment_types for assignment in result.member_assignments] == [[ticked]]
