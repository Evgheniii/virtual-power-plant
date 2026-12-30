"""An electric boiler as a heat store, expressed as a FlexMeasures storage flex-model.

The tank is a thermal buffer. Its state of charge (SoC) is the heat it holds above the air around it:

    SoC = litres * 4.186 kJ/(kg K) * (T - T_ambient) / 3600   [kWh]

Measuring heat from the ambient temperature (not from the cold-water temperature) makes standby
losses exactly proportional to the SoC (Newton's law of cooling), so they map onto FlexMeasures'
``storage-efficiency``: each step keeps exp(-step / tau) of the heat, where tau is the tank's cooling
time constant. Hot water drawn (and replaced by cold water) is ``soc-usage``.

The defaults follow the measurements in boiler-monitor (docs/NOTES.md): an 80-litre tank, a 2 kW
element, 40-65 °C allowed, cooling about 0.8 °C/h at 60 °C with 20 °C around the boiler.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, fields
from datetime import datetime, timedelta
from typing import Iterable

WATER_KJ_PER_KG_K = 4.186


@dataclass(frozen=True)
class BoilerSpec:
    litres: float = 80.0
    heater_kw: float = 2.0
    t_min: float = 40.0  # °C, never colder than this (comfort)
    t_max: float = 65.0  # °C, never hotter than this (thermostat / safety)
    t_ambient: float = 20.0  # °C around the tank
    cooling_at_60: float = 0.8  # °C per hour lost at 60 °C without heating or use

    def __post_init__(self):
        if self.litres <= 0 or self.heater_kw <= 0:
            raise ValueError("litres and heater_kw must be positive")
        if not self.t_ambient < self.t_min < self.t_max:
            raise ValueError("need t_ambient < t_min < t_max")
        if self.cooling_at_60 <= 0:
            raise ValueError("cooling_at_60 must be positive")

    # Construction from / to asset attributes
    def to_attributes(self) -> dict:
        return asdict(self)

    @classmethod
    def from_attributes(cls, attributes: dict) -> "BoilerSpec":
        names = {f.name for f in fields(cls)}
        return cls(**{k: float(v) for k, v in attributes.items() if k in names})

    # Physics
    @property
    def kwh_per_degc(self) -> float:
        return self.litres * WATER_KJ_PER_KG_K / 3600

    @property
    def tau_hours(self) -> float:
        """Cooling time constant: the tank loses (T - T_ambient) / tau °C per hour."""
        return (60.0 - self.t_ambient) / self.cooling_at_60

    def heat_kwh(self, temperature: float) -> float:
        return self.kwh_per_degc * (temperature - self.t_ambient)

    def temperature(self, heat_kwh: float) -> float:
        return self.t_ambient + heat_kwh / self.kwh_per_degc

    def loss_kw(self, temperature: float) -> float:
        """Standby loss at a given tank temperature."""
        return self.heat_kwh(temperature) / self.tau_hours

    def storage_efficiency(self, resolution: timedelta) -> float:
        """Share of the heat kept over one scheduling step."""
        return math.exp(-(resolution / timedelta(hours=1)) / self.tau_hours)

    @property
    def usable_kwh(self) -> float:
        """Heat that can be shifted: from the coldest to the hottest allowed temperature."""
        return self.heat_kwh(self.t_max) - self.heat_kwh(self.t_min)


def hot_water_usage_kw(consumption_kw: Iterable[float], spec: BoilerSpec, usual_temperature: float) -> list[float]:
    """Estimate hot-water draws from a boiler's usual consumption profile.

    A boiler run by its own thermostat buys draws plus standby losses. The flex-model models the
    losses separately (``storage-efficiency``), so they are taken out here, at the tank's usual
    temperature, to avoid counting them twice.
    """
    loss = spec.loss_kw(usual_temperature)
    return [max(0.0, c - loss) for c in consumption_kw]


def flex_model(
    spec: BoilerSpec,
    temperature_now: float,
    resolution: timedelta = timedelta(minutes=15),
    usage: list[tuple[datetime, float]] | None = None,
    full_by: list[datetime] | None = None,
    end: datetime | None = None,
) -> dict:
    """Build the StorageScheduler flex-model for one boiler.

    :param temperature_now: measured (or estimated) tank temperature at the start of the schedule
    :param usage: expected hot-water draws as (slot start, kW) pairs, one per scheduling step
    :param full_by: moments by which the tank must be at ``t_max`` (e.g. before the evening showers)
    :param end: if given, the tank must hold at least its starting heat again at this moment, so a
                schedule cannot save money by simply leaving the next day a colder tank
    """
    # A measurement outside the allowed band would make the problem infeasible; the scheduler can
    # only bring the tank back inside, so start from the nearest allowed temperature.
    start = min(max(temperature_now, spec.t_min), spec.t_max)
    model = {
        "soc-at-start": f"{spec.heat_kwh(start):.4f} kWh",
        "soc-min": f"{spec.heat_kwh(spec.t_min):.4f} kWh",
        "soc-max": f"{spec.heat_kwh(spec.t_max):.4f} kWh",
        "power-capacity": f"{spec.heater_kw} kW",
        "consumption-capacity": f"{spec.heater_kw} kW",
        "production-capacity": "0 kW",
        "storage-efficiency": f"{100 * spec.storage_efficiency(resolution):.6f}%",
    }
    if usage:
        model["soc-usage"] = [
            [
                {
                    "start": slot.isoformat(),
                    "duration": _iso_duration(resolution),
                    "value": f"{kw:.4f} kW",
                }
                for slot, kw in usage
            ]
        ]
    minima = [(moment, spec.heat_kwh(spec.t_max) - 1e-3) for moment in full_by or []]
    if end is not None:
        minima.append((end, spec.heat_kwh(start) - 1e-3))
    if minima:
        model["soc-minima"] = [
            {"datetime": moment.isoformat(), "value": f"{kwh:.4f} kWh"} for moment, kwh in sorted(minima)
        ]
    return model


def _iso_duration(td: timedelta) -> str:
    minutes = int(td.total_seconds() // 60)
    return f"PT{minutes // 60}H{minutes % 60}M" if minutes >= 60 else f"PT{minutes}M"
