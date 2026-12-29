"""Tests for the member payment lines read for several members at once."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.infrastructure.adapters.repositories.mongodb_member_payment_repository import MongoDBMemberPaymentRepository


@pytest.mark.unit
@pytest.mark.repository
@pytest.mark.asyncio
async def test_find_by_member_ids_reads_every_year_and_status(mock_mongo_collection, mock_database):
    with patch(
        "src.infrastructure.adapters.repositories.mongodb_member_payment_repository.get_database",
        return_value=mock_database,
    ):
        repository = MongoDBMemberPaymentRepository()
    document = {"_id": "line-1", "payment_id": "payment-1", "member_id": "member-1", "payment_year": 2025}
    repository.collection.find = MagicMock(return_value=MagicMock(to_list=AsyncMock(return_value=[document])))

    lines = await repository.find_by_member_ids(["member-1", "member-2"])

    repository.collection.find.assert_called_once_with({"member_id": {"$in": ["member-1", "member-2"]}})
    assert [(line.id, line.payment_year) for line in lines] == [("line-1", 2025)]
