"""Day-ahead prices from OPEM (Moldova) and OPCOM (Romania).

Ported from boiler-monitor (mqttClient/views.py). The parsers are pure functions so they can be
tested without network access; ``fetch_day`` downloads one delivery day.
"""

from __future__ import annotations

import csv
import io
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import Callable
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class PricePoint:
    start: datetime  # UTC
    duration: timedelta
    price: float  # in the market's currency per MWh


def _local_midnight_utc(day: date, tz: ZoneInfo) -> datetime:
    # Intervals count from local midnight; step in UTC so DST days (23 or 25 hours) stay correct
    return datetime.combine(day, time.min, tz).astimezone(timezone.utc)


def parse_opcom_csv(text: str, day: date) -> list[PricePoint]:
    """OPCOM PZU export: rows like "Romania","<interval>","<price EUR/MWh>",...,"PT15M"."""
    midnight = _local_midnight_utc(day, ZoneInfo("Europe/Bucharest"))
    points = []
    for rec in csv.reader(io.StringIO(text)):
        if len(rec) >= 3 and rec[0] == "Romania" and rec[1].isdigit():
            last = rec[-1]
            minutes = int(last[2:-1]) if last.startswith("PT") and last.endswith("M") else 15
            start = midnight + timedelta(minutes=minutes * (int(rec[1]) - 1))
            points.append(PricePoint(start, timedelta(minutes=minutes), float(rec[2])))
    return points


def parse_opem_csv(text: str, day: date) -> list[PricePoint]:
    """OPEM PZU export: rows like <hour interval>,"<price MDL/MWh, with thousands commas>",..."""
    midnight = _local_midnight_utc(day, ZoneInfo("Europe/Chisinau"))
    points = []
    for rec in csv.reader(io.StringIO(text.lstrip("\ufeff"))):
        if len(rec) >= 2 and rec[0].strip().isdigit():
            start = midnight + timedelta(hours=int(rec[0]) - 1)
            points.append(PricePoint(start, timedelta(hours=1), float(rec[1].replace(",", ""))))
    return points


@dataclass(frozen=True)
class Market:
    code: str
    operator: str
    description: str
    currency: str
    resolution: timedelta
    url: str
    parse: Callable[[str, date], list[PricePoint]]

    @property
    def unit(self) -> str:
        return f"{self.currency}/MWh"

    def url_for(self, day: date) -> str:
        return self.url.format(day=day.day, month=day.month, year=day.year, date=day.isoformat())


MARKETS = {
    "md": Market(
        code="md",
        operator="OPEM",
        description="OPEM day-ahead market (PZU), Moldova",
        currency="MDL",
        resolution=timedelta(hours=1),
        url="https://www.opem.md/tranzactionare-rezultate/RezultatePZU/export/csv?Data={date}&lang=en",
        parse=parse_opem_csv,
    ),
    "ro": Market(
        code="ro",
        operator="OPCOM",
        description="OPCOM day-ahead market (PZU), Romania",
        currency="EUR",
        resolution=timedelta(minutes=15),
        url="https://www.opcom.ro/rapoarte-pzu-raportPIP-export-csv/{day}/{month}/{year}/en?resolution=15",
        parse=parse_opcom_csv,
    ),
}


def fetch_day(market: Market, day: date, timeout: float = 15) -> list[PricePoint]:
    """Download and parse one delivery day. An empty list means "not published (yet)"."""
    req = urllib.request.Request(market.url_for(day), headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        text = resp.read().decode("utf-8-sig", "replace")
    return market.parse(text, day)
