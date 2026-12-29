"""Stored moments are naive UTC; the federation reads them on the calendar of Spain."""

from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

SPAIN = ZoneInfo("Europe/Madrid")


def date_in_spain(moment: datetime) -> date:
    return moment.replace(tzinfo=timezone.utc).astimezone(SPAIN).date()


def year_in_spain(moment: datetime) -> int:
    return date_in_spain(moment).year
