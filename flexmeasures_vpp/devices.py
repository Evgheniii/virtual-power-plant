"""Messages to and from the devices over MQTT (zigbee2mqtt smart plugs, ESP32 tank sensor)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass(frozen=True)
class MeterReading:
    at: datetime  # UTC
    energy_kwh: float  # cumulative meter value


def parse_zigbee2mqtt(payload: bytes | str, received_at: datetime | None = None) -> MeterReading | None:
    """A zigbee2mqtt plug state message, e.g. {"energy": 2712.67, "last_seen": "...", "state": "ON"}."""
    try:
        data = json.loads(payload)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None
    if not isinstance(data, dict) or "energy" not in data:
        return None
    at = received_at or datetime.now(timezone.utc)
    if data.get("last_seen"):
        try:
            at = datetime.fromisoformat(str(data["last_seen"]).replace("Z", "+00:00"))
        except ValueError:
            pass
    if at.tzinfo is None:
        at = at.replace(tzinfo=timezone.utc)
    return MeterReading(at.astimezone(timezone.utc).replace(microsecond=0), float(data["energy"]))


def parse_temperature(payload: bytes | str) -> float | None:
    """The ESP32 tank sensor: a bare number ("55.3") or JSON with a "temperature" field."""
    text = payload.decode() if isinstance(payload, bytes) else payload
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        return None
    if isinstance(value, dict):
        value = value.get("temperature")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def average_power_kw(previous: MeterReading, current: MeterReading) -> float | None:
    """Average power between two cumulative readings; None if they can't be compared."""
    hours = (current.at - previous.at).total_seconds() / 3600
    delta = current.energy_kwh - previous.energy_kwh
    if hours <= 0 or delta < 0:  # out of order, or the meter was reset
        return None
    return delta / hours


def command_for(planned_kw: float, heater_kw: float) -> str:
    """Switch the plug on when the schedule plans at least half the heater's power in this slot.

    A 15-minute slot planned at, say, 1 kW on a 2 kW heater means "heat half of the slot"; switching
    on for the whole slot buys a bit more than planned, which the next schedule then corrects.
    """
    return "ON" if planned_kw >= 0.5 * heater_kw else "OFF"


def set_topic(device: str) -> str:
    return f"zigbee2mqtt/{device}/set"


def set_payload(command: str) -> str:
    return json.dumps({"state": command})
