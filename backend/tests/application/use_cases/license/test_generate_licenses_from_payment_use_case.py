"""Tests for GenerateLicensesFromPaymentUseCase."""

import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

from src.domain.entities.license import (
    License, LicenseType, LicenseStatus,
    TechnicalGrade, InstructorCategory, AgeCategory,
    current_licences, payable_licence_items, title_among,
)
from src.domain.entities.member_payment import MemberPayment, MemberPaymentType, MemberPaymentStatus
from src.application.use_cases.license.generate_licenses_from_payment_use_case import (
    GenerateLicensesFromPaymentUseCase,
    PAYMENT_TYPE_TO_LICENSE_ATTRS
)


@pytest.fixture
def mock_license_repository():
    """Mock license repository for use case testing."""
    mock_repo = MagicMock()
    mock_repo.find_active_by_member_year = AsyncMock(return_value=None)
    mock_repo.find_by_member_id = AsyncMock(return_value=[])
    mock_repo.count_by_license_number_prefix = AsyncMock(return_value=0)
    mock_repo.create = AsyncMock()
    mock_repo.update = AsyncMock()
    return mock_repo


@pytest.fixture
def sample_member_payment():
    """Sample member payment entity for testing."""
    return MemberPayment(
        id="mp123",
        payment_id="payment123",
        member_id="member123",
        payment_year=2026,
        payment_type=MemberPaymentType.LICENCIA_KYU,
        concept="Licencia Kyu",
        amount=50.0,
        status=MemberPaymentStatus.COMPLETED,
        created_at=datetime(2026, 1, 1, 10, 0, 0),
        updated_at=datetime(2026, 1, 1, 10, 0, 0)
    )


@pytest.fixture
def sample_license():
    """Sample license entity for testing."""
    return License(
        id="lic123",
        license_number="LIC-2026-0001",
        member_id="member123",
        license_type=LicenseType.KYU,
        grade="Kyu",
        status=LicenseStatus.ACTIVE,
        issue_date=datetime(2026, 1, 1),
        expiration_date=datetime(2026, 12, 31, 23, 59, 59),
        technical_grade=TechnicalGrade.KYU,
        instructor_category=InstructorCategory.NONE,
        age_category=AgeCategory.ADULTO,
        last_payment_id="payment123"
    )


@pytest.mark.unit
@pytest.mark.asyncio
class TestGenerateLicensesFromPaymentUseCase:
    """Test suite for GenerateLicensesFromPaymentUseCase."""

    async def test_execute_creates_kyu_license_successfully(self, mock_license_repository, sample_member_payment, sample_license):
        """Test that execute creates a KYU license successfully for a valid payment."""
        # Arrange
        member_payments = [sample_member_payment]
        payment_id = "payment123"
        payment_year = 2026

        mock_license_repository.find_active_by_member_year.return_value = None
        mock_license_repository.count_by_license_number_prefix.return_value = 0
        mock_license_repository.create.return_value = sample_license

        use_case = GenerateLicensesFromPaymentUseCase(mock_license_repository)

        # Act
        result = await use_case.execute(member_payments, payment_id, payment_year)

        # Assert
        assert len(result) == 1
        assert result[0] == sample_license
        mock_license_repository.find_active_by_member_year.assert_called_once()
        mock_license_repository.count_by_license_number_prefix.assert_called_once_with("LIC-2026-")
        mock_license_repository.create.assert_called_once()

        # Verify the created license attributes
        created_license = mock_license_repository.create.call_args[0][0]
        assert created_license.license_number == "LIC-2026-0001"
        assert created_license.member_id == "member123"
        assert created_license.grade == "Kyu"
        assert created_license.technical_grade == TechnicalGrade.KYU
        assert created_license.instructor_category == InstructorCategory.NONE
        assert created_license.age_category == AgeCategory.ADULTO
        assert created_license.license_type == LicenseType.KYU
        assert created_license.status == LicenseStatus.ACTIVE
        assert created_license.issue_date == datetime(2026, 1, 1)
        assert created_license.expiration_date == datetime(2026, 12, 31, 23, 59, 59)
        assert created_license.last_payment_id == "payment123"

    async def test_execute_creates_kyu_infantil_license_successfully(self, mock_license_repository):
        """Test that execute creates a KYU_INFANTIL license with correct age category."""
        # Arrange
        member_payment = MemberPayment(
            payment_id="payment123",
            member_id="member456",
            payment_year=2026,
            payment_type=MemberPaymentType.LICENCIA_KYU_INFANTIL,
            concept="Licencia Kyu Infantil",
            amount=30.0,
            status=MemberPaymentStatus.COMPLETED
        )

        expected_license = License(
            id="lic456",
            license_number="LIC-2026-0001",
            member_id="member456",
            license_type=LicenseType.KYU,
            grade="Kyu Infantil",
            status=LicenseStatus.ACTIVE,
            issue_date=datetime(2026, 1, 1),
            expiration_date=datetime(2026, 12, 31, 23, 59, 59),
            technical_grade=TechnicalGrade.KYU,
            instructor_category=InstructorCategory.NONE,
            age_category=AgeCategory.INFANTIL,
            last_payment_id="payment123"
        )

        mock_license_repository.create.return_value = expected_license
        use_case = GenerateLicensesFromPaymentUseCase(mock_license_repository)

        # Act
        result = await use_case.execute([member_payment], "payment123", 2026)

        # Assert
        assert len(result) == 1
        created_license = mock_license_repository.create.call_args[0][0]
        assert created_license.age_category == AgeCategory.INFANTIL
        assert created_license.grade == "Kyu Infantil"

    async def test_execute_creates_dan_license_successfully(self, mock_license_repository):
        """Test that execute creates a DAN license with correct technical grade."""
        # Arrange
        member_payment = MemberPayment(
            payment_id="payment123",
            member_id="member789",
            payment_year=2026,
            payment_type=MemberPaymentType.LICENCIA_DAN,
            concept="Licencia Dan",
            amount=100.0,
            status=MemberPaymentStatus.COMPLETED
        )

        expected_license = License(
            id="lic789",
            license_number="LIC-2026-0001",
            member_id="member789",
            license_type=LicenseType.DAN,
            grade="Dan",
            status=LicenseStatus.ACTIVE,
            issue_date=datetime(2026, 1, 1),
            expiration_date=datetime(2026, 12, 31, 23, 59, 59),
            technical_grade=TechnicalGrade.DAN,
            instructor_category=InstructorCategory.NONE,
            age_category=AgeCategory.ADULTO,
            last_payment_id="payment123"
        )

        mock_license_repository.create.return_value = expected_license
        use_case = GenerateLicensesFromPaymentUseCase(mock_license_repository)

        # Act
        result = await use_case.execute([member_payment], "payment123", 2026)

        # Assert
        assert len(result) == 1
        created_license = mock_license_repository.create.call_args[0][0]
        assert created_license.technical_grade == TechnicalGrade.DAN
        assert created_license.license_type == LicenseType.DAN
        assert created_license.grade == "Dan"

    async def test_execute_creates_fukushidoin_license_successfully(self, mock_license_repository):
        """Test that execute creates a FUKUSHIDOIN instructor license with correct categories."""
        # Arrange
        member_payment = MemberPayment(
            payment_id="payment123",
            member_id="member999",
            payment_year=2026,
            payment_type=MemberPaymentType.TITULO_FUKUSHIDOIN,
            concept="Título Fukushidoin",
            amount=150.0,
            status=MemberPaymentStatus.COMPLETED
        )

        expected_license = License(
            id="lic999",
            license_number="LIC-2026-0001",
            member_id="member999",
            license_type=LicenseType.INSTRUCTOR,
            grade="Fukushidoin",
            status=LicenseStatus.ACTIVE,
            issue_date=datetime(2026, 1, 1),
            expiration_date=datetime(2026, 12, 31, 23, 59, 59),
            technical_grade=TechnicalGrade.DAN,
            instructor_category=InstructorCategory.FUKUSHIDOIN,
            age_category=AgeCategory.ADULTO,
            last_payment_id="payment123"
        )

        mock_license_repository.create.return_value = expected_license
        use_case = GenerateLicensesFromPaymentUseCase(mock_license_repository)

        # Act
        result = await use_case.execute([member_payment], "payment123", 2026)

        # Assert
        assert len(result) == 1
        created_license = mock_license_repository.create.call_args[0][0]
        assert created_license.technical_grade == TechnicalGrade.DAN
        assert created_license.instructor_category == InstructorCategory.FUKUSHIDOIN
        assert created_license.license_type == LicenseType.INSTRUCTOR
        assert created_license.grade == "Fukushidoin"

    async def test_execute_skips_license_if_already_exists_for_member_year_type(self, mock_license_repository, sample_member_payment):
        """Test idempotency: skips license creation if one already exists for the member+year+type."""
        # Arrange
        existing_license = License(
            id="existing_lic",
            license_number="LIC-2026-0001",
            member_id="member123",
            license_type=LicenseType.KYU,
            grade="Kyu",
            status=LicenseStatus.ACTIVE,
            issue_date=datetime(2026, 1, 1),
            expiration_date=datetime(2026, 12, 31, 23, 59, 59),
            technical_grade=TechnicalGrade.KYU,
            instructor_category=InstructorCategory.NONE,
            age_category=AgeCategory.ADULTO
        )

        mock_license_repository.find_active_by_member_year.return_value = existing_license
        use_case = GenerateLicensesFromPaymentUseCase(mock_license_repository)

        # Act
        result = await use_case.execute([sample_member_payment], "payment123", 2026)

        # Assert
        assert len(result) == 0  # No new licenses created
        mock_license_repository.find_active_by_member_year.assert_called_once()
        mock_license_repository.count_by_license_number_prefix.assert_not_called()
        mock_license_repository.create.assert_not_called()

    async def test_execute_creates_shidoin_license_successfully(self, mock_license_repository):
        """Test that execute creates a SHIDOIN instructor license with correct categories."""
        # Arrange
        member_payment = MemberPayment(
            payment_id="payment123",
            member_id="member123",
            payment_year=2026,
            payment_type=MemberPaymentType.TITULO_SHIDOIN,
            concept="Título Shidoin",
            amount=200.0,
            status=MemberPaymentStatus.COMPLETED
        )

        def create_side_effect(license):
            return license

        mock_license_repository.create.side_effect = create_side_effect
        mock_license_repository.count_by_license_number_prefix.return_value = 0
        use_case = GenerateLicensesFromPaymentUseCase(mock_license_repository)

        # Act
        result = await use_case.execute([member_payment], "payment123", 2026)

        # Assert
        assert len(result) == 1
        created_license = mock_license_repository.create.call_args[0][0]
        assert created_license.technical_grade == TechnicalGrade.DAN
        assert created_license.instructor_category == InstructorCategory.SHIDOIN
        assert created_license.license_type == LicenseType.INSTRUCTOR
        assert created_license.grade == "Shidoin"

    async def test_execute_skips_unrecognized_payment_types(self, mock_license_repository):
        """Test that execute skips payment types not in the mapping (insurance types)."""
        # Arrange
        member_payment = MemberPayment(
            payment_id="payment123",
            member_id="member123",
            payment_year=2026,
            payment_type=MemberPaymentType.SEGURO_ACCIDENTES,
            concept="Seguro Accidentes",
            amount=20.0,
            status=MemberPaymentStatus.COMPLETED
        )

        use_case = GenerateLicensesFromPaymentUseCase(mock_license_repository)

        # Act
        result = await use_case.execute([member_payment], "payment123", 2026)

        # Assert
        assert len(result) == 0
        mock_license_repository.find_active_by_member_year.assert_not_called()
        mock_license_repository.count_by_license_number_prefix.assert_not_called()
        mock_license_repository.create.assert_not_called()

    async def test_execute_returns_empty_list_for_empty_member_payments(self, mock_license_repository):
        """Test that execute returns empty list when no member payments provided."""
        # Arrange
        use_case = GenerateLicensesFromPaymentUseCase(mock_license_repository)

        # Act
        result = await use_case.execute([], "payment123", 2026)

        # Assert
        assert result == []
        mock_license_repository.find_active_by_member_year.assert_not_called()
        mock_license_repository.count_by_license_number_prefix.assert_not_called()
        mock_license_repository.create.assert_not_called()

    async def test_execute_generates_sequential_license_numbers(self, mock_license_repository):
        """Test that execute generates sequential license numbers for multiple members."""
        # Arrange
        member_payments = [
            MemberPayment(
                payment_id="payment123",
                member_id=f"member{i}",
                payment_year=2026,
                payment_type=MemberPaymentType.LICENCIA_KYU,
                concept="Licencia Kyu",
                amount=50.0,
                status=MemberPaymentStatus.COMPLETED
            )
            for i in range(3)
        ]

        # Mock count to return incrementing values
        call_count = [0]

        def count_side_effect(prefix):
            result = call_count[0]
            call_count[0] += 1
            return result

        mock_license_repository.count_by_license_number_prefix.side_effect = count_side_effect

        # Mock create to return license with the same number
        def create_side_effect(license):
            return license

        mock_license_repository.create.side_effect = create_side_effect

        use_case = GenerateLicensesFromPaymentUseCase(mock_license_repository)

        # Act
        result = await use_case.execute(member_payments, "payment123", 2026)

        # Assert
        assert len(result) == 3
        assert result[0].license_number == "LIC-2026-0001"
        assert result[1].license_number == "LIC-2026-0002"
        assert result[2].license_number == "LIC-2026-0003"

    async def test_execute_uses_correct_year_in_license_number_and_dates(self, mock_license_repository):
        """Test that execute uses the payment_year correctly in license number and validity dates."""
        # Arrange
        payment_year = 2027
        member_payment = MemberPayment(
            payment_id="payment123",
            member_id="member123",
            payment_year=payment_year,
            payment_type=MemberPaymentType.LICENCIA_KYU,
            concept="Licencia Kyu",
            amount=50.0,
            status=MemberPaymentStatus.COMPLETED
        )

        expected_license = License(
            id="lic123",
            license_number="LIC-2027-0005",
            member_id="member123",
            license_type=LicenseType.KYU,
            grade="Kyu",
            status=LicenseStatus.ACTIVE,
            issue_date=datetime(2027, 1, 1),
            expiration_date=datetime(2027, 12, 31, 23, 59, 59),
            technical_grade=TechnicalGrade.KYU,
            instructor_category=InstructorCategory.NONE,
            age_category=AgeCategory.ADULTO,
            last_payment_id="payment123"
        )

        mock_license_repository.count_by_license_number_prefix.return_value = 4  # Next should be 0005
        mock_license_repository.create.return_value = expected_license
        use_case = GenerateLicensesFromPaymentUseCase(mock_license_repository)

        # Act
        result = await use_case.execute([member_payment], "payment123", payment_year)

        # Assert
        assert len(result) == 1
        mock_license_repository.count_by_license_number_prefix.assert_called_once_with("LIC-2027-")

        created_license = mock_license_repository.create.call_args[0][0]
        assert created_license.license_number == "LIC-2027-0005"
        assert created_license.issue_date == datetime(2027, 1, 1)
        assert created_license.expiration_date == datetime(2027, 12, 31, 23, 59, 59)

    async def test_execute_handles_multiple_payment_types_in_single_call(self, mock_license_repository):
        """Test that execute handles multiple different payment types in a single call."""
        # Arrange
        member_payments = [
            MemberPayment(
                payment_id="payment123",
                member_id="member1",
                payment_year=2026,
                payment_type=MemberPaymentType.LICENCIA_KYU,
                concept="Licencia Kyu",
                amount=50.0,
                status=MemberPaymentStatus.COMPLETED
            ),
            MemberPayment(
                payment_id="payment123",
                member_id="member2",
                payment_year=2026,
                payment_type=MemberPaymentType.LICENCIA_DAN,
                concept="Licencia Dan",
                amount=100.0,
                status=MemberPaymentStatus.COMPLETED
            ),
            MemberPayment(
                payment_id="payment123",
                member_id="member3",
                payment_year=2026,
                payment_type=MemberPaymentType.TITULO_FUKUSHIDOIN,
                concept="Título Fukushidoin",
                amount=150.0,
                status=MemberPaymentStatus.COMPLETED
            )
        ]

        def create_side_effect(license):
            return license

        mock_license_repository.create.side_effect = create_side_effect
        mock_license_repository.count_by_license_number_prefix.return_value = 0

        use_case = GenerateLicensesFromPaymentUseCase(mock_license_repository)

        # Act
        result = await use_case.execute(member_payments, "payment123", 2026)

        # Assert
        assert len(result) == 3
        assert result[0].technical_grade == TechnicalGrade.KYU
        assert result[1].technical_grade == TechnicalGrade.DAN
        assert result[2].instructor_category == InstructorCategory.FUKUSHIDOIN

    async def test_execute_propagates_repository_exceptions_from_find(self, mock_license_repository, sample_member_payment):
        """Test that execute propagates repository exceptions from find_active_by_member_year."""
        # Arrange
        repository_error = Exception("Database connection failed")
        mock_license_repository.find_active_by_member_year.side_effect = repository_error
        use_case = GenerateLicensesFromPaymentUseCase(mock_license_repository)

        # Act & Assert
        with pytest.raises(Exception) as exc_info:
            await use_case.execute([sample_member_payment], "payment123", 2026)

        assert str(exc_info.value) == "Database connection failed"

    async def test_execute_propagates_repository_exceptions_from_count(self, mock_license_repository, sample_member_payment):
        """Test that execute propagates repository exceptions from count_by_license_number_prefix."""
        # Arrange
        repository_error = Exception("Count operation failed")
        mock_license_repository.count_by_license_number_prefix.side_effect = repository_error
        use_case = GenerateLicensesFromPaymentUseCase(mock_license_repository)

        # Act & Assert
        with pytest.raises(Exception) as exc_info:
            await use_case.execute([sample_member_payment], "payment123", 2026)

        assert str(exc_info.value) == "Count operation failed"

    async def test_execute_propagates_repository_exceptions_from_create(self, mock_license_repository, sample_member_payment):
        """Test that execute propagates repository exceptions from create operation."""
        # Arrange
        repository_error = Exception("Insert operation failed")
        mock_license_repository.create.side_effect = repository_error
        use_case = GenerateLicensesFromPaymentUseCase(mock_license_repository)

        # Act & Assert
        with pytest.raises(Exception) as exc_info:
            await use_case.execute([sample_member_payment], "payment123", 2026)

        assert str(exc_info.value) == "Insert operation failed"

    async def test_execute_verifies_license_number_format_with_four_digit_padding(self, mock_license_repository):
        """Test that license numbers are correctly formatted with four-digit padding."""
        # Arrange
        member_payment = MemberPayment(
            payment_id="payment123",
            member_id="member123",
            payment_year=2026,
            payment_type=MemberPaymentType.LICENCIA_KYU,
            concept="Licencia Kyu",
            amount=50.0,
            status=MemberPaymentStatus.COMPLETED
        )

        mock_license_repository.count_by_license_number_prefix.return_value = 999  # Next is 1000

        def create_side_effect(license):
            return license

        mock_license_repository.create.side_effect = create_side_effect
        use_case = GenerateLicensesFromPaymentUseCase(mock_license_repository)

        # Act
        result = await use_case.execute([member_payment], "payment123", 2026)

        # Assert
        assert len(result) == 1
        assert result[0].license_number == "LIC-2026-1000"  # Should have exactly 4 digits

    async def test_execute_processes_mixed_recognized_and_unrecognized_types(self, mock_license_repository):
        """Test that execute processes recognized types and skips unrecognized ones."""
        # Arrange
        member_payments = [
            MemberPayment(
                payment_id="payment123",
                member_id="member1",
                payment_year=2026,
                payment_type=MemberPaymentType.LICENCIA_KYU,
                concept="Licencia Kyu",
                amount=50.0,
                status=MemberPaymentStatus.COMPLETED
            ),
            MemberPayment(
                payment_id="payment123",
                member_id="member2",
                payment_year=2026,
                payment_type=MemberPaymentType.TITULO_SHIDOIN,
                concept="Título Shidoin",
                amount=200.0,
                status=MemberPaymentStatus.COMPLETED
            ),
            MemberPayment(
                payment_id="payment123",
                member_id="member3",
                payment_year=2026,
                payment_type=MemberPaymentType.SEGURO_ACCIDENTES,  # Not in license mapping
                concept="Seguro Accidentes",
                amount=20.0,
                status=MemberPaymentStatus.COMPLETED
            )
        ]

        def create_side_effect(license):
            return license

        mock_license_repository.create.side_effect = create_side_effect
        mock_license_repository.count_by_license_number_prefix.return_value = 0

        use_case = GenerateLicensesFromPaymentUseCase(mock_license_repository)

        # Act
        result = await use_case.execute(member_payments, "payment123", 2026)

        # Assert
        assert len(result) == 2  # KYU and SHIDOIN processed, SEGURO skipped
        assert mock_license_repository.create.call_count == 2

    async def test_execute_renews_existing_license_instead_of_skipping(self, mock_license_repository):
        """Test that when an older license exists for a member, it renews it."""
        # Arrange
        member_payment = MemberPayment(
            payment_id="new_payment_456",
            member_id="member123",
            payment_year=2026,
            payment_type=MemberPaymentType.LICENCIA_KYU,
            concept="Licencia Kyu",
            amount=50.0,
            status=MemberPaymentStatus.COMPLETED
        )

        existing_license = License(
            id="existing_lic_id",
            license_number="LIC-2025-0001",
            member_id="member123",
            license_type=LicenseType.KYU,
            grade="Kyu",
            status=LicenseStatus.EXPIRED,
            issue_date=datetime(2025, 1, 1),
            expiration_date=datetime(2025, 12, 31, 23, 59, 59),
            technical_grade=TechnicalGrade.KYU,
            instructor_category=InstructorCategory.NONE,
            age_category=AgeCategory.ADULTO,
            last_payment_id="old_payment_123"
        )

        mock_license_repository.find_active_by_member_year.return_value = None
        mock_license_repository.find_by_member_id.return_value = [existing_license]
        mock_license_repository.update = AsyncMock(side_effect=lambda lic: lic)

        use_case = GenerateLicensesFromPaymentUseCase(mock_license_repository)

        # Act
        result = await use_case.execute([member_payment], "new_payment_456", 2026)

        # Assert — license was renewed, not created
        assert len(result) == 1
        mock_license_repository.create.assert_not_called()
        mock_license_repository.update.assert_called_once()

        renewed = mock_license_repository.update.call_args[0][0]
        assert renewed.id == "existing_lic_id"
        assert renewed.expiration_date == datetime(2026, 12, 31, 23, 59, 59)
        assert renewed.status == LicenseStatus.ACTIVE
        assert renewed.is_renewed is True
        assert renewed.last_payment_id == "new_payment_456"

    async def test_paying_an_earlier_year_never_shortens_a_later_expiration(self, mock_license_repository, sample_license):
        """A club that paid 2026 and then pays 2025 keeps its licences valid to the end of 2026."""
        late_payment = MemberPayment(
            payment_id="payment_2025",
            member_id="member123",
            payment_year=2025,
            payment_type=MemberPaymentType.LICENCIA_KYU,
            concept="Licencia Kyu",
            amount=15.0,
            status=MemberPaymentStatus.COMPLETED,
        )
        mock_license_repository.find_by_member_id.return_value = [sample_license]
        mock_license_repository.update = AsyncMock(side_effect=lambda lic: lic)

        await GenerateLicensesFromPaymentUseCase(mock_license_repository).execute(
            [late_payment], "payment_2025", 2025
        )

        renewed = mock_license_repository.update.call_args[0][0]
        assert renewed.expiration_date == datetime(2026, 12, 31, 23, 59, 59)

    async def test_execute_creates_new_license_when_no_existing_license_for_member(self, mock_license_repository, sample_member_payment, sample_license):
        """Test that when no license exists at all for the member, a new one is created."""
        # Arrange
        mock_license_repository.find_active_by_member_year.return_value = None
        mock_license_repository.find_by_member_id.return_value = []
        mock_license_repository.count_by_license_number_prefix.return_value = 0
        mock_license_repository.create.return_value = sample_license

        use_case = GenerateLicensesFromPaymentUseCase(mock_license_repository)

        # Act
        result = await use_case.execute([sample_member_payment], "payment123", 2026)

        # Assert
        assert len(result) == 1
        mock_license_repository.create.assert_called_once()


@pytest.mark.unit
class TestPaymentTypeToLicenseAttrsMapping:
    """Test suite for the PAYMENT_TYPE_TO_LICENSE_ATTRS mapping constant."""

    def test_mapping_contains_all_expected_license_payment_types(self):
        """Test that the mapping contains all expected license-related payment types."""
        expected_types = [
            MemberPaymentType.LICENCIA_KYU,
            MemberPaymentType.LICENCIA_KYU_INFANTIL,
            MemberPaymentType.LICENCIA_DAN,
            MemberPaymentType.TITULO_FUKUSHIDOIN,
            MemberPaymentType.TITULO_SHIDOIN,
        ]

        for payment_type in expected_types:
            assert payment_type in PAYMENT_TYPE_TO_LICENSE_ATTRS, \
                f"{payment_type.value} should be in the mapping"

    def test_mapping_kyu_has_correct_attributes(self):
        """Test that KYU mapping has correct attributes."""
        attrs = PAYMENT_TYPE_TO_LICENSE_ATTRS[MemberPaymentType.LICENCIA_KYU]

        assert attrs["technical_grade"] == TechnicalGrade.KYU
        assert attrs["instructor_category"] == InstructorCategory.NONE
        assert attrs["age_category"] == AgeCategory.ADULTO
        assert attrs["license_type"] == LicenseType.KYU
        assert attrs["grade"] == "Kyu"

    def test_mapping_kyu_infantil_has_correct_attributes(self):
        """Test that KYU_INFANTIL mapping has correct attributes."""
        attrs = PAYMENT_TYPE_TO_LICENSE_ATTRS[MemberPaymentType.LICENCIA_KYU_INFANTIL]

        assert attrs["technical_grade"] == TechnicalGrade.KYU
        assert attrs["instructor_category"] == InstructorCategory.NONE
        assert attrs["age_category"] == AgeCategory.INFANTIL
        assert attrs["license_type"] == LicenseType.KYU
        assert attrs["grade"] == "Kyu Infantil"

    def test_mapping_dan_has_correct_attributes(self):
        """Test that DAN mapping has correct attributes."""
        attrs = PAYMENT_TYPE_TO_LICENSE_ATTRS[MemberPaymentType.LICENCIA_DAN]

        assert attrs["technical_grade"] == TechnicalGrade.DAN
        assert attrs["instructor_category"] == InstructorCategory.NONE
        assert attrs["age_category"] == AgeCategory.ADULTO
        assert attrs["license_type"] == LicenseType.DAN
        assert attrs["grade"] == "Dan"

    def test_mapping_fukushidoin_has_correct_attributes(self):
        """Test that FUKUSHIDOIN mapping has correct attributes."""
        attrs = PAYMENT_TYPE_TO_LICENSE_ATTRS[MemberPaymentType.TITULO_FUKUSHIDOIN]

        assert attrs["technical_grade"] == TechnicalGrade.DAN
        assert attrs["instructor_category"] == InstructorCategory.FUKUSHIDOIN
        assert attrs["age_category"] == AgeCategory.ADULTO
        assert attrs["license_type"] == LicenseType.INSTRUCTOR
        assert attrs["grade"] == "Fukushidoin"

    def test_mapping_shidoin_has_correct_attributes(self):
        """Test that SHIDOIN mapping has correct attributes."""
        attrs = PAYMENT_TYPE_TO_LICENSE_ATTRS[MemberPaymentType.TITULO_SHIDOIN]

        assert attrs["technical_grade"] == TechnicalGrade.DAN
        assert attrs["instructor_category"] == InstructorCategory.SHIDOIN
        assert attrs["age_category"] == AgeCategory.ADULTO
        assert attrs["license_type"] == LicenseType.INSTRUCTOR
        assert attrs["grade"] == "Shidoin"

    def test_mapping_does_not_contain_insurance_payment_types(self):
        """Test that insurance payment types are not in the license mapping."""
        insurance_types = [
            MemberPaymentType.SEGURO_ACCIDENTES,
            MemberPaymentType.SEGURO_RC,
        ]

        for payment_type in insurance_types:
            assert payment_type not in PAYMENT_TYPE_TO_LICENSE_ATTRS, \
                f"{payment_type.value} should not be in the license mapping"


def _kyu_licence(age=AgeCategory.ADULTO, instructor=InstructorCategory.NONE):
    return License(
        id="lic-kyu",
        license_number="LIC-2024-0042",
        member_id="member123",
        license_type=LicenseType.KYU,
        grade="1º Kyu",
        status=LicenseStatus.EXPIRED,
        issue_date=datetime(2024, 1, 1),
        expiration_date=datetime(2026, 12, 31, 23, 59, 59),
        technical_grade=TechnicalGrade.KYU,
        instructor_category=instructor,
        age_category=age,
    )


def _dan_payment():
    return MemberPayment(
        id="mp-dan",
        payment_id="payment-dan",
        member_id="member123",
        payment_year=2027,
        payment_type=MemberPaymentType.LICENCIA_DAN,
        concept="Licencia Dan",
        amount=25.0,
        status=MemberPaymentStatus.COMPLETED,
    )


@pytest.mark.unit
@pytest.mark.asyncio
class TestAKyuMemberPayingLicenciaDanIsPromoted:
    @pytest.mark.parametrize(
        "age, instructor",
        [
            (AgeCategory.ADULTO, InstructorCategory.NONE),
            (AgeCategory.INFANTIL, InstructorCategory.NONE),
        ],
    )
    async def test_the_same_licence_becomes_first_dan_and_is_renewed(self, mock_license_repository, age, instructor):
        licence = _kyu_licence(age, instructor)
        mock_license_repository.find_by_member_id.return_value = [licence]
        mock_license_repository.update.side_effect = lambda lic: lic

        result = await GenerateLicensesFromPaymentUseCase(mock_license_repository).execute([_dan_payment()], "payment-dan", 2027)

        mock_license_repository.create.assert_not_called()
        promoted = mock_license_repository.update.call_args.args[0]
        assert promoted.id == "lic-kyu"
        assert promoted.license_number == "LIC-2024-0042"
        assert promoted.technical_grade == TechnicalGrade.DAN
        assert promoted.license_type == LicenseType.DAN
        assert promoted.grade == "1º Dan"
        assert promoted.age_category == age
        assert promoted.instructor_category == instructor
        assert promoted.status == LicenseStatus.ACTIVE
        assert promoted.expiration_date == datetime(2027, 12, 31, 23, 59, 59)
        assert result == [promoted]

    async def test_paying_the_same_dan_licence_twice_never_creates_a_second_licence(self, mock_license_repository):
        stored = [_kyu_licence()]
        mock_license_repository.find_by_member_id.side_effect = lambda _member_id: list(stored)

        def save(licence):
            stored[0] = licence
            return licence

        mock_license_repository.update.side_effect = save
        use_case = GenerateLicensesFromPaymentUseCase(mock_license_repository)

        await use_case.execute([_dan_payment()], "payment-dan", 2027)
        await use_case.execute([_dan_payment()], "payment-dan", 2027)

        mock_license_repository.create.assert_not_called()
        assert stored[0].grade == "1º Dan"

    async def test_a_dan_member_paying_dan_keeps_their_grade(self, mock_license_repository):
        licence = _kyu_licence()
        licence.technical_grade = TechnicalGrade.DAN
        licence.license_type = LicenseType.DAN
        licence.grade = "3º Dan"
        mock_license_repository.find_by_member_id.return_value = [licence]
        mock_license_repository.update.side_effect = lambda lic: lic

        await GenerateLicensesFromPaymentUseCase(mock_license_repository).execute([_dan_payment()], "payment-dan", 2027)

        assert mock_license_repository.update.call_args.args[0].grade == "3º Dan"

    async def test_an_old_kyu_licence_is_left_alone_when_the_member_already_holds_a_dan_licence(self, mock_license_repository):
        old_kyu = _kyu_licence()
        instructor_dan = _kyu_licence(instructor=InstructorCategory.SHIDOIN)
        instructor_dan.id = "lic-dan"
        instructor_dan.technical_grade = TechnicalGrade.DAN
        instructor_dan.license_type = LicenseType.DAN
        instructor_dan.grade = "5º Dan"
        mock_license_repository.find_by_member_id.return_value = [old_kyu, instructor_dan]
        mock_license_repository.update.side_effect = lambda lic: lic

        await GenerateLicensesFromPaymentUseCase(mock_license_repository).execute([_dan_payment()], "payment-dan", 2027)

        assert old_kyu.technical_grade == TechnicalGrade.KYU
        assert old_kyu.grade == "1º Kyu"
        assert [call.args[0].id for call in mock_license_repository.update.call_args_list] == ["lic-dan"]

    async def test_a_kyu_licence_with_an_instructor_title_loses_the_title_but_is_not_promoted(self, mock_license_repository):
        odd = _kyu_licence(instructor=InstructorCategory.SHIDOIN)
        mock_license_repository.find_by_member_id.return_value = [odd]
        mock_license_repository.create.side_effect = lambda lic: lic
        mock_license_repository.update.side_effect = lambda lic: lic

        await GenerateLicensesFromPaymentUseCase(mock_license_repository).execute([_dan_payment()], "payment-dan", 2027)

        [kept] = [call.args[0] for call in mock_license_repository.update.call_args_list]
        assert (kept.id, kept.grade, kept.instructor_category) == ("lic-kyu", "1º Kyu", InstructorCategory.NONE)
        assert mock_license_repository.create.call_args.args[0].technical_grade == TechnicalGrade.DAN

    async def test_a_failed_save_leaves_the_kyu_licence_untouched(self, mock_license_repository):
        licence = _kyu_licence()
        mock_license_repository.find_by_member_id.return_value = [licence]
        mock_license_repository.update.side_effect = RuntimeError("database down")

        with pytest.raises(RuntimeError):
            await GenerateLicensesFromPaymentUseCase(mock_license_repository).execute([_dan_payment()], "payment-dan", 2027)

        assert licence.technical_grade == TechnicalGrade.KYU
        assert licence.grade == "1º Kyu"


def _titled_dan(title=InstructorCategory.SHIDOIN):
    licence = _kyu_licence(instructor=title)
    licence.id = "lic-title"
    licence.technical_grade = TechnicalGrade.DAN
    licence.license_type = LicenseType.INSTRUCTOR
    licence.grade = "3º Dan"
    licence.status = LicenseStatus.ACTIVE
    return licence


@pytest.mark.unit
@pytest.mark.asyncio
class TestAMemberWithATitlePayingTheirGrade:
    @pytest.mark.parametrize("title", [InstructorCategory.SHIDOIN, InstructorCategory.FUKUSHIDOIN])
    async def test_the_same_licence_is_renewed_without_the_title(self, mock_license_repository, title):
        mock_license_repository.find_by_member_id.return_value = [_titled_dan(title)]
        mock_license_repository.update.side_effect = lambda lic: lic

        await GenerateLicensesFromPaymentUseCase(mock_license_repository).execute([_dan_payment()], "payment-dan", 2027)

        mock_license_repository.create.assert_not_called()
        renewed = mock_license_repository.update.call_args.args[0]
        assert (renewed.id, renewed.grade, renewed.license_type) == ("lic-title", "3º Dan", LicenseType.DAN)
        assert renewed.instructor_category == InstructorCategory.NONE
        assert renewed.expiration_date == datetime(2027, 12, 31, 23, 59, 59)
        assert renewed.last_payment_id == "payment-dan"

    async def test_a_kyu_holder_with_a_title_goes_back_to_their_kyu(self, mock_license_repository):
        mock_license_repository.find_by_member_id.return_value = [_kyu_licence(instructor=InstructorCategory.SHIDOIN)]
        mock_license_repository.update.side_effect = lambda lic: lic
        payment = _dan_payment()
        payment.payment_type = MemberPaymentType.LICENCIA_KYU

        await GenerateLicensesFromPaymentUseCase(mock_license_repository).execute([payment], "payment-kyu", 2027)

        mock_license_repository.create.assert_not_called()
        renewed = mock_license_repository.update.call_args.args[0]
        assert (renewed.id, renewed.grade, renewed.instructor_category) == ("lic-kyu", "1º Kyu", InstructorCategory.NONE)

    async def test_a_past_year_never_removes_a_title(self, mock_license_repository):
        held = _titled_dan()
        mock_license_repository.find_by_member_id.return_value = [held]

        await GenerateLicensesFromPaymentUseCase(mock_license_repository).execute([_dan_payment()], "payment-dan", 2020)

        mock_license_repository.update.assert_not_called()
        mock_license_repository.create.assert_not_called()
        assert held.instructor_category == InstructorCategory.SHIDOIN

    async def test_a_failed_save_leaves_the_title_untouched(self, mock_license_repository):
        held = _titled_dan()
        mock_license_repository.find_by_member_id.return_value = [held]
        mock_license_repository.update.side_effect = RuntimeError("database down")

        with pytest.raises(RuntimeError):
            await GenerateLicensesFromPaymentUseCase(mock_license_repository).execute([_dan_payment()], "payment-dan", 2027)

        assert held.instructor_category == InstructorCategory.SHIDOIN


def _dan(licence_id, text="3º Dan", title=InstructorCategory.NONE, expires=datetime(2026, 12, 31), status=LicenseStatus.ACTIVE):
    return License(
        id=licence_id, license_number=licence_id.upper(), member_id="member123", license_type=LicenseType.DAN, grade=text,
        status=status, expiration_date=expires, technical_grade=TechnicalGrade.DAN, instructor_category=title,
    )


@pytest.fixture
def stored_licences(mock_license_repository):
    stored = {}

    def save(licence):
        stored[licence.id] = licence
        return licence

    mock_license_repository.find_by_member_id.side_effect = lambda _member_id: list(stored.values())
    mock_license_repository.update.side_effect = save
    return stored


SHIDOIN = InstructorCategory.SHIDOIN
FUKUSHIDOIN = InstructorCategory.FUKUSHIDOIN


@pytest.mark.unit
@pytest.mark.asyncio
class TestAMemberWithSeveralLicencesPayingTheirGrade:
    @pytest.mark.parametrize(
        ("held", "renewed_id"),
        [
            pytest.param([_dan("grade"), _dan("both", title=SHIDOIN, expires=datetime(2025, 12, 31))], "grade", id="dan and an older dan with the title"),
            pytest.param([_dan("grade", expires=datetime(2025, 12, 31)), _dan("both", title=SHIDOIN)], "both", id="dan and a newer dan with the title"),
            pytest.param([_dan("grade", expires=datetime(2025, 12, 31)), _dan("title", "Shidoin", SHIDOIN)], "grade", id="dan and only a title"),
            pytest.param([_dan("both", title=SHIDOIN), _dan("other", title=FUKUSHIDOIN, expires=datetime(2025, 12, 31))], "both", id="two dans with a title"),
            pytest.param([_dan("grade"), _dan("both", title=SHIDOIN, expires=datetime(2025, 12, 31)), _dan("title", "Fukushidoin", FUKUSHIDOIN)], "grade", id="dan and two titles"),
        ],
    )
    async def test_one_grade_is_renewed_and_no_title_is_left(self, mock_license_repository, stored_licences, held, renewed_id):
        stored_licences.update({licence.id: licence for licence in held})
        use_case = GenerateLicensesFromPaymentUseCase(mock_license_repository)

        await use_case.execute([_dan_payment()], "payment-dan", 2027)
        once = {i: (l.grade, l.status, l.expiration_date, l.instructor_category) for i, l in stored_licences.items()}
        await use_case.execute([_dan_payment()], "payment-dan", 2027)

        mock_license_repository.create.assert_not_called()
        assert {i: (l.grade, l.status, l.expiration_date, l.instructor_category) for i, l in stored_licences.items()} == once
        renewed = [l for l in stored_licences.values() if l.expiration_date == datetime(2027, 12, 31, 23, 59, 59)]
        assert [(l.id, l.grade) for l in renewed] == [(renewed_id, "3º Dan")]
        assert title_among(current_licences(list(stored_licences.values()))) == InstructorCategory.NONE
        assert payable_licence_items(list(stored_licences.values()), None, datetime(2026, 12, 28)) == {"dan"}

    async def test_a_licence_that_is_only_a_title_is_annulled(self, mock_license_repository, stored_licences):
        stored_licences.update({"grade": _dan("grade"), "title": _dan("title", "Shidoin", SHIDOIN)})

        await GenerateLicensesFromPaymentUseCase(mock_license_repository).execute([_dan_payment()], "payment-dan", 2027)

        assert (stored_licences["title"].status, stored_licences["title"].grade) == (LicenseStatus.REVOKED, "Shidoin")

    async def test_the_title_goes_even_when_a_dan_of_that_year_already_exists(self, mock_license_repository, stored_licences):
        existing = _dan("grade", expires=datetime(2027, 12, 31))
        stored_licences.update({"grade": existing, "both": _dan("both", title=SHIDOIN)})
        mock_license_repository.find_active_by_member_year.return_value = existing

        await GenerateLicensesFromPaymentUseCase(mock_license_repository).execute([_dan_payment()], "payment-dan", 2027)

        assert stored_licences["both"].instructor_category == InstructorCategory.NONE

    async def test_an_annulled_licence_is_never_touched(self, mock_license_repository, stored_licences):
        annulled = _dan("annulled", "5º Dan", SHIDOIN, datetime(2028, 12, 31), LicenseStatus.REVOKED)
        stored_licences.update({"annulled": annulled, "both": _dan("both", title=SHIDOIN)})

        await GenerateLicensesFromPaymentUseCase(mock_license_repository).execute([_dan_payment()], "payment-dan", 2027)

        assert [call.args[0].id for call in mock_license_repository.update.call_args_list] == ["both"]
        assert annulled.instructor_category == SHIDOIN

    async def test_a_title_paid_together_with_the_grade_is_kept(self, mock_license_repository, stored_licences):
        stored_licences.update({"grade": _dan("grade"), "title": _dan("title", "Shidoin", SHIDOIN)})
        title_payment = _dan_payment()
        title_payment.payment_type = MemberPaymentType.TITULO_SHIDOIN

        await GenerateLicensesFromPaymentUseCase(mock_license_repository).execute([title_payment, _dan_payment()], "payment-both", 2027)

        assert title_among(current_licences(list(stored_licences.values()))) == SHIDOIN
        assert {l.expiration_date.year for l in stored_licences.values()} == {2027}

    async def test_the_annulled_title_does_not_speak_again_when_the_grade_expires(self, mock_license_repository, stored_licences):
        stored_licences.update({"grade": _dan("grade"), "title": _dan("title", "Shidoin", SHIDOIN)})

        await GenerateLicensesFromPaymentUseCase(mock_license_repository).execute([_dan_payment()], "payment-dan", 2027)
        stored_licences["grade"].status = LicenseStatus.EXPIRED

        assert title_among(current_licences(list(stored_licences.values()))) == InstructorCategory.NONE

    async def test_an_expired_title_the_payer_was_not_shown_is_left_alone(self, mock_license_repository, stored_licences):
        stored_licences.update({
            "grade": _dan("grade"),
            "title": _dan("title", "Shidoin", SHIDOIN, datetime(2025, 12, 31), LicenseStatus.EXPIRED),
        })

        await GenerateLicensesFromPaymentUseCase(mock_license_repository).execute([_dan_payment()], "payment-dan", 2027)

        assert [call.args[0].id for call in mock_license_repository.update.call_args_list] == ["grade"]
        assert (stored_licences["title"].status, stored_licences["title"].instructor_category) == (LicenseStatus.EXPIRED, SHIDOIN)
