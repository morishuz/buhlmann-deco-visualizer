"""Pressure, gas, and inert-gas uptake equations."""

from __future__ import annotations

from dataclasses import dataclass
from math import exp, log

SURFACE_PRESSURE_BAR = 1.01325
BAR_PER_METER = 1.0 / 10.0
WATER_VAPOR_PRESSURE_BAR = 0.0627
O2_FRACTION_AIR = 0.209
HE_FRACTION_AIR = 0.0
BREATHING_AIR_N2_FRACTION = 1.0 - O2_FRACTION_AIR - HE_FRACTION_AIR


@dataclass(frozen=True)
class Gas:
    """Open-circuit breathing gas fractions."""

    o2: float = O2_FRACTION_AIR
    he: float = HE_FRACTION_AIR

    def __post_init__(self) -> None:
        if self.o2 < 0.0 or self.he < 0.0:
            raise ValueError("gas fractions must be non-negative")
        if self.o2 + self.he > 1.0:
            raise ValueError("oxygen and helium fractions cannot exceed 1.0")

    @property
    def n2(self) -> float:
        return 1.0 - self.o2 - self.he

    @classmethod
    def air(cls) -> "Gas":
        return cls(o2=O2_FRACTION_AIR, he=0.0)


def ambient_pressure_bar(
    depth_m: float,
    surface_pressure_bar: float = SURFACE_PRESSURE_BAR,
    bar_per_meter: float = BAR_PER_METER,
) -> float:
    return surface_pressure_bar + max(depth_m, 0.0) * bar_per_meter


def inspired_inert_gas_pressures_bar(
    depth_m: float,
    gas: Gas = Gas.air(),
    water_vapor_pressure_bar: float = WATER_VAPOR_PRESSURE_BAR,
    surface_pressure_bar: float = SURFACE_PRESSURE_BAR,
    bar_per_meter: float = BAR_PER_METER,
) -> tuple[float, float]:
    dry_pressure = max(
        ambient_pressure_bar(depth_m, surface_pressure_bar, bar_per_meter)
        - water_vapor_pressure_bar,
        0.0,
    )
    return dry_pressure * gas.n2, dry_pressure * gas.he


def inspired_n2_pressure_bar(
    depth_m: float,
    n2_fraction: float = BREATHING_AIR_N2_FRACTION,
    water_vapor_pressure_bar: float = WATER_VAPOR_PRESSURE_BAR,
    surface_pressure_bar: float = SURFACE_PRESSURE_BAR,
    bar_per_meter: float = BAR_PER_METER,
) -> float:
    gas = Gas(o2=max(1.0 - n2_fraction, 0.0), he=0.0)
    return inspired_inert_gas_pressures_bar(
        depth_m, gas, water_vapor_pressure_bar, surface_pressure_bar, bar_per_meter
    )[0]


def haldane_constant_pressure_update(
    initial_pressure_bar: float,
    inspired_pressure_bar: float,
    half_time_min: float,
    elapsed_min: float,
    sat_multiplier: float = 1.0,
    desat_multiplier: float = 1.0,
) -> float:
    if elapsed_min <= 0.0:
        return initial_pressure_bar

    oversaturation = inspired_pressure_bar - initial_pressure_bar
    multiplier = sat_multiplier if oversaturation > 0.0 else desat_multiplier
    k = log(2.0) / half_time_min
    return initial_pressure_bar + multiplier * oversaturation * (1.0 - exp(-k * elapsed_min))


def schreiner_depth_ramp_update(
    initial_pressure_bar: float,
    start_inspired_pressure_bar: float,
    end_inspired_pressure_bar: float,
    half_time_min: float,
    elapsed_min: float,
) -> float:
    if elapsed_min <= 0.0:
        return initial_pressure_bar

    rate_bar_per_min = (
        end_inspired_pressure_bar - start_inspired_pressure_bar
    ) / elapsed_min
    if abs(rate_bar_per_min) < 1e-12:
        return haldane_constant_pressure_update(
            initial_pressure_bar, start_inspired_pressure_bar, half_time_min, elapsed_min
        )

    k = log(2.0) / half_time_min
    return (
        start_inspired_pressure_bar
        + rate_bar_per_min * (elapsed_min - 1.0 / k)
        - (start_inspired_pressure_bar - initial_pressure_bar - rate_bar_per_min / k)
        * exp(-k * elapsed_min)
    )
