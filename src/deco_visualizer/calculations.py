"""Pure calculations used by the visualizer UI."""

from __future__ import annotations

from dataclasses import dataclass
from math import log
from typing import Protocol

from deco_model.buhlmann_tables import TissueCompartment
from deco_model.physics import Gas

MIN_BREATHABLE_PO2_BAR = 0.16


class TissueState(Protocol):
    n2_pressures_bar: list[float]
    he_pressures_bar: list[float]

    def combined_ab(
        self,
        compartment: TissueCompartment,
        n2: float,
        he: float,
    ) -> tuple[float, float]: ...


@dataclass(frozen=True)
class CompartmentDisplayState:
    n2_pressure_bar: float
    he_pressure_bar: float
    total_pressure_bar: float
    gf_percent: float
    analytic_rate_bar_per_min: float
    experimental_rate_bar_per_min: float


@dataclass(frozen=True)
class CeilingState:
    ceiling_ambient_pressure_bar: float | None
    leading_compartment_index: int | None


def total_tissue_pressures_bar(model: TissueState) -> list[float]:
    return [
        n2_pressure + he_pressure
        for n2_pressure, he_pressure in zip(
            model.n2_pressures_bar,
            model.he_pressures_bar,
            strict=True,
        )
    ]


def ceiling_state(
    tolerated_ambient_pressures_bar: list[float],
    surface_pressure_bar: float,
) -> CeilingState:
    if not tolerated_ambient_pressures_bar:
        return CeilingState(None, None)

    leading_index = max(
        range(len(tolerated_ambient_pressures_bar)),
        key=lambda index: tolerated_ambient_pressures_bar[index],
    )
    ceiling = tolerated_ambient_pressures_bar[leading_index]
    if ceiling <= 0.0:
        return CeilingState(None, None)
    if ceiling <= surface_pressure_bar:
        return CeilingState(ceiling, None)
    return CeilingState(ceiling, leading_index)


def compartment_display_states(
    *,
    model: TissueState,
    compartments: tuple[TissueCompartment, ...],
    ambient_pressure_bar: float,
    inspired_n2_pressure_bar: float,
    inspired_he_pressure_bar: float,
    experimental_pressure_rates_bar_per_min: list[float],
) -> list[CompartmentDisplayState]:
    gf_percentages = compartment_gf_percentages(
        model,
        compartments,
        ambient_pressure_bar,
    )
    analytic_rates = compartment_pressure_rates_bar_per_min(
        compartments,
        model.n2_pressures_bar,
        model.he_pressures_bar,
        inspired_n2_pressure_bar,
        inspired_he_pressure_bar,
    )
    return [
        CompartmentDisplayState(
            n2_pressure_bar=n2_pressure,
            he_pressure_bar=he_pressure,
            total_pressure_bar=n2_pressure + he_pressure,
            gf_percent=gf_percent,
            analytic_rate_bar_per_min=analytic_rate,
            experimental_rate_bar_per_min=experimental_rate,
        )
        for (
            n2_pressure,
            he_pressure,
            gf_percent,
            analytic_rate,
            experimental_rate,
        ) in zip(
            model.n2_pressures_bar,
            model.he_pressures_bar,
            gf_percentages,
            analytic_rates,
            experimental_pressure_rates_bar_per_min,
            strict=True,
        )
    ]


def compartment_gf_percentages(
    model: TissueState,
    compartments: tuple[TissueCompartment, ...],
    ambient_pressure_bar: float,
) -> list[float]:
    return [
        compartment_gf_percent(
            model,
            compartment,
            n2_pressure,
            he_pressure,
            ambient_pressure_bar,
        )
        for compartment, n2_pressure, he_pressure in zip(
            compartments,
            model.n2_pressures_bar,
            model.he_pressures_bar,
            strict=True,
        )
    ]


def compartment_gf_percent(
    model: TissueState,
    compartment: TissueCompartment,
    n2_pressure: float,
    he_pressure: float,
    ambient_pressure_bar: float,
) -> float:
    total_pressure = n2_pressure + he_pressure
    a, b = model.combined_ab(compartment, n2_pressure, he_pressure)
    m_value = a + ambient_pressure_bar / b
    denominator = m_value - ambient_pressure_bar
    if denominator <= 0.0:
        return 0.0
    return max(0.0, 100.0 * (total_pressure - ambient_pressure_bar) / denominator)


def compartment_pressure_rates_bar_per_min(
    compartments: tuple[TissueCompartment, ...],
    n2_pressures_bar: list[float],
    he_pressures_bar: list[float],
    inspired_n2_pressure_bar: float,
    inspired_he_pressure_bar: float,
) -> list[float]:
    return [
        compartment_pressure_rate_bar_per_min(
            compartment,
            n2_pressure,
            he_pressure,
            inspired_n2_pressure_bar,
            inspired_he_pressure_bar,
        )
        for compartment, n2_pressure, he_pressure in zip(
            compartments,
            n2_pressures_bar,
            he_pressures_bar,
            strict=True,
        )
    ]


def compartment_pressure_rate_bar_per_min(
    compartment: TissueCompartment,
    n2_pressure: float,
    he_pressure: float,
    inspired_n2_pressure_bar: float,
    inspired_he_pressure_bar: float,
) -> float:
    n2_k = log(2.0) / compartment.n2_half_time_min
    he_k = log(2.0) / compartment.he_half_time_min
    n2_rate = n2_k * (inspired_n2_pressure_bar - n2_pressure)
    he_rate = he_k * (inspired_he_pressure_bar - he_pressure)
    return n2_rate + he_rate


def experimental_pressure_rates_bar_per_min(
    start_pressures_bar: list[float],
    end_pressures_bar: list[float],
    elapsed_min: float,
) -> list[float]:
    if elapsed_min <= 0.0:
        return zero_pressure_rates(len(start_pressures_bar))
    return [
        (end - start) / elapsed_min
        for start, end in zip(start_pressures_bar, end_pressures_bar, strict=True)
    ]


def zero_pressure_rates(count: int) -> list[float]:
    return [0.0 for _ in range(count)]


def depth_ramp_segments(
    start_depth_m: float,
    rate_m_per_min: float,
    elapsed_min: float,
    max_depth_m: float,
    min_depth_m: float = 0.0,
) -> list[tuple[float, float, float]]:
    """Split a constant-rate depth change at the depth limits.

    Returns ``(start_depth_m, end_depth_m, elapsed_min)`` segments. When the
    ramp reaches the surface or the maximum depth part-way through, the rest of
    the time is spent at that limit, so the ramp keeps its real rate instead of
    being stretched over the whole interval.
    """
    if elapsed_min <= 0.0:
        return []
    start = max(min_depth_m, min(max_depth_m, start_depth_m))
    unclamped_end = start + rate_m_per_min * elapsed_min
    if min_depth_m <= unclamped_end <= max_depth_m or rate_m_per_min == 0.0:
        return [(start, unclamped_end, elapsed_min)]
    limit = max_depth_m if rate_m_per_min > 0.0 else min_depth_m
    ramp_min = (limit - start) / rate_m_per_min
    segments = []
    if ramp_min > 0.0:
        segments.append((start, limit, ramp_min))
    remaining_min = elapsed_min - max(ramp_min, 0.0)
    if remaining_min > 0.0:
        segments.append((limit, limit, remaining_min))
    return segments


def mod_ambient_pressure_bar(gas: Gas, max_operating_po2_bar: float) -> float | None:
    if gas.o2 <= 0.0:
        return None
    return max_operating_po2_bar / gas.o2


def minimum_gas_ambient_pressure_bar(
    gas: Gas,
    surface_pressure_bar: float,
    min_breathable_po2_bar: float = MIN_BREATHABLE_PO2_BAR,
) -> float | None:
    if gas.o2 <= 0.0:
        return None
    surface_po2 = gas.o2 * surface_pressure_bar
    if surface_po2 >= min_breathable_po2_bar:
        return None
    return min_breathable_po2_bar / gas.o2


def depth_from_ambient_pressure_bar(
    pressure_bar: float,
    surface_pressure_bar: float,
    bar_per_meter: float,
) -> float:
    return max(0.0, (pressure_bar - surface_pressure_bar) / bar_per_meter)
