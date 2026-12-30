from datetime import datetime, timedelta, timezone

import pytest

from flexmeasures_vpp.boiler import BoilerSpec, flex_model, hot_water_usage_kw

UTC = timezone.utc


def test_heat_and_temperature_are_inverse():
    spec = BoilerSpec()
    assert spec.kwh_per_degc == pytest.approx(80 * 4.186 / 3600)
    assert spec.temperature(spec.heat_kwh(55.0)) == pytest.approx(55.0)
    # boiler-monitor: an 80-litre tank holds about 2.3 kWh between 40 and 65 °C
    assert spec.usable_kwh == pytest.approx(2.33, abs=0.01)


def test_cooling_matches_measured_rate():
    spec = BoilerSpec(cooling_at_60=0.8)
    assert spec.tau_hours == pytest.approx(50.0)
    # one hour at 60 °C loses 0.8 °C worth of heat
    kept = spec.storage_efficiency(timedelta(hours=1))
    lost_degc = (1 - kept) * (60 - spec.t_ambient)
    assert lost_degc == pytest.approx(0.8, rel=0.01)
    # per quarter-hour the efficiency compounds to the hourly one
    assert spec.storage_efficiency(timedelta(minutes=15)) ** 4 == pytest.approx(kept)


def test_invalid_specs_are_refused():
    with pytest.raises(ValueError):
        BoilerSpec(t_min=70, t_max=65)
    with pytest.raises(ValueError):
        BoilerSpec(litres=0)


def test_from_attributes_ignores_other_keys():
    spec = BoilerSpec(litres=100, heater_kw=1.5)
    attrs = {**spec.to_attributes(), "plug": "0xabc", "market": "md"}
    assert BoilerSpec.from_attributes(attrs) == spec


def test_usage_takes_out_standby_losses():
    spec = BoilerSpec()
    loss = spec.loss_kw(55.0)
    assert hot_water_usage_kw([loss + 0.5, 0.0], spec, 55.0) == [pytest.approx(0.5), 0.0]


def test_flex_model_fields():
    spec = BoilerSpec()
    start = datetime(2026, 12, 9, 22, tzinfo=UTC)
    model = flex_model(spec, 50.0, usage=[(start, 0.3)], full_by=[start + timedelta(hours=20)])
    assert model["soc-at-start"] == f"{spec.heat_kwh(50.0):.4f} kWh"
    assert model["production-capacity"] == "0 kW"
    assert model["storage-efficiency"].endswith("%")
    assert model["soc-usage"][0][0] == {"start": start.isoformat(), "duration": "PT15M", "value": "0.3000 kW"}
    assert model["soc-minima"][0]["datetime"] == (start + timedelta(hours=20)).isoformat()


def test_flex_model_clamps_out_of_band_temperature():
    spec = BoilerSpec()
    assert flex_model(spec, 30.0)["soc-at-start"] == flex_model(spec, spec.t_min)["soc-at-start"]
    assert flex_model(spec, 80.0)["soc-at-start"] == flex_model(spec, spec.t_max)["soc-at-start"]


def test_keep_level_adds_a_minimum_at_the_end():
    spec = BoilerSpec()
    start = datetime(2026, 12, 9, 22, tzinfo=UTC)
    end = start + timedelta(hours=24)
    model = flex_model(spec, 50.0, full_by=[start + timedelta(hours=20)], end=end)
    assert [m["datetime"] for m in model["soc-minima"]] == [(start + timedelta(hours=20)).isoformat(), end.isoformat()]
    assert model["soc-minima"][1]["value"] == f"{spec.heat_kwh(50.0) - 1e-3:.4f} kWh"
