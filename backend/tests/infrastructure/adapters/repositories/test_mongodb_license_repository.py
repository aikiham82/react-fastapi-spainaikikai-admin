"""What a licence had before its payments survives being stored, and older documents read without it."""

from datetime import datetime
from unittest.mock import patch

import pytest

from src.domain.entities.license import License
from src.infrastructure.adapters.repositories.mongodb_license_repository import MongoDBLicenseRepository

pytestmark = [pytest.mark.unit, pytest.mark.repository]


@pytest.fixture
def repository(mock_mongo_collection, mock_database):
    with patch(
        "src.infrastructure.adapters.repositories.mongodb_license_repository.get_database",
        return_value=mock_database,
    ):
        return MongoDBLicenseRepository()


def test_what_the_payments_gave_is_stored_and_read_back(repository):
    before = datetime(2025, 12, 31, 23, 59, 59)
    licence = License(
        license_number="100", member_id="m-1", grade="Shidoin", expiration_date=datetime(2027, 12, 31, 23, 59, 59),
        title_given_by_payment=True, expiration_before_payments=before,
    )

    stored = repository._to_domain(repository._to_document(licence))

    assert (stored.title_given_by_payment, stored.expiration_before_payments) == (True, before)


def test_a_licence_stored_before_those_fields_existed_reads_without_them(repository):
    document = repository._to_document(License(
        license_number="100", member_id="m-1", grade="Shidoin", expiration_date=datetime(2027, 12, 31, 23, 59, 59),
    ))
    older = {k: v for k, v in document.items() if k not in {"title_given_by_payment", "expiration_before_payments"}}

    stored = repository._to_domain(older)

    assert (stored.title_given_by_payment, stored.expiration_before_payments) == (False, None)
