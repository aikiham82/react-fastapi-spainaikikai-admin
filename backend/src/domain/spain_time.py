"""Stored moments are naive UTC; the federation reads them on the calendar of Spain."""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

SPAIN = ZoneInfo("Europe/Madrid")


def year_in_spain(moment: datetime) -> int:
    return moment.replace(tzinfo=timezone.utc).astimezone(SPAIN).year
