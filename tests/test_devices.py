import json
from datetime import datetime, timezone

from flexmeasures_vpp import devices

UTC = timezone.utc


def test_zigbee2mqtt_reading():
    r = devices.parse_zigbee2mqtt(b'{"energy": 2712.67, "last_seen": "2026-09-29T13:58:00.123Z", "state": "ON"}')
    assert r == devices.MeterReading(datetime(2026, 9, 29, 13, 58, tzinfo=UTC), 2712.67)


def test_zigbee2mqtt_ignores_other_messages():
    assert devices.parse_zigbee2mqtt(b'{"linkquality": 80}') is None
    assert devices.parse_zigbee2mqtt(b"not json") is None


def test_temperature_formats():
    assert devices.parse_temperature(b"55.3") == 55.3
    assert devices.parse_temperature('{"temperature": 48}') == 48.0
    assert devices.parse_temperature(b"true") is None
    assert devices.parse_temperature(b"n/a") is None


def test_average_power():
    a = devices.MeterReading(datetime(2026, 1, 1, 0, 0, tzinfo=UTC), 100.0)
    b = devices.MeterReading(datetime(2026, 1, 1, 0, 30, tzinfo=UTC), 101.0)
    assert devices.average_power_kw(a, b) == 2.0
    assert devices.average_power_kw(b, a) is None  # out of order
    assert devices.average_power_kw(a, devices.MeterReading(b.at, 1.0)) is None  # meter reset


def test_commands():
    assert devices.command_for(1.0, 2.0) == "ON"
    assert devices.command_for(0.9, 2.0) == "OFF"
    assert devices.set_topic("0xabc") == "zigbee2mqtt/0xabc/set"
    assert json.loads(devices.set_payload("ON")) == {"state": "ON"}
