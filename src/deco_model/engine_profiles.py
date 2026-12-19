"""Engine profiles: the environment and model choices behind a calculation.

Two built-in profiles exist:

- ``SUBSURFACE`` reproduces the choices Subsurface makes, quirks included, so
  results can be compared with Subsurface as a regression baseline.
- ``TRUTHFUL`` uses published constants and physically consistent choices.

Every difference between them is a named field, so each quirk can be switched on
or off on its own.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import StrEnum

from deco_model.buhlmann_tables import table_id_for_subsurface_label

STANDARD_GRAVITY_M_PER_S2 = 9.80665
EN13319_WATER_DENSITY_KG_PER_L = 1.020
# Dry air: 20.95% O2; the remainder is N2 plus about 0.93% argon, modelled as N2.
DRY_AIR_O2_FRACTION = 0.2095


class GfLowAnchor(StrEnum):
    """Where the gradient-factor line takes its GF low value."""

    # Subsurface: the deepest ceiling seen at any point of the dive.
    DEEPEST_CEILING = "deepest_ceiling"
    # Baker: the first decompression stop of the ascent.
    FIRST_STOP = "first_stop"


@dataclass(frozen=True)
class EngineProfile:
    id: str
    name: str
    table_id: str
    surface_pressure_bar: float
    bar_per_meter: float
    water_vapor_pressure_bar: float
    # O2 fraction of breathed air; the rest is treated as inert (N2).
    air_o2_fraction: float
    # Inert fraction used to set tissues at the start of a dive. When this equals
    # 1 - air_o2_fraction a diver at the surface is in equilibrium.
    surface_tissue_inert_fraction: float
    gf_low_anchor: GfLowAnchor

    def __post_init__(self) -> None:
        if not 0.0 < self.air_o2_fraction < 1.0:
            raise ValueError("air_o2_fraction must be between 0 and 1")
        if not 0.0 <= self.surface_tissue_inert_fraction <= 1.0:
            raise ValueError("surface_tissue_inert_fraction must be between 0 and 1")
        if self.surface_pressure_bar <= 0.0 or self.bar_per_meter <= 0.0:
            raise ValueError("surface_pressure_bar and bar_per_meter must be positive")
        if self.water_vapor_pressure_bar < 0.0:
            raise ValueError("water_vapor_pressure_bar must be non-negative")

    @property
    def air_inert_fraction(self) -> float:
        return 1.0 - self.air_o2_fraction

    def with_changes(self, **changes) -> EngineProfile:
        return replace(self, **changes)


def bar_per_meter_for_density(density_kg_per_l: float) -> float:
    return density_kg_per_l * STANDARD_GRAVITY_M_PER_S2 / 100.0


SUBSURFACE = EngineProfile(
    id="subsurface",
    name="Subsurface-compatible",
    # Subsurface labels its only Bühlmann table "ZHL-16b"; it holds ZH-L16C values.
    table_id=table_id_for_subsurface_label("ZHL-16b"),
    surface_pressure_bar=1.01325,
    bar_per_meter=0.1,
    water_vapor_pressure_bar=0.0627,
    # O2_IN_AIR 209 for breathed air ...
    air_o2_fraction=0.209,
    # ... but N2_IN_AIR 781 when tissues are reset, so they start 1% short.
    surface_tissue_inert_fraction=0.781,
    gf_low_anchor=GfLowAnchor.DEEPEST_CEILING,
)

TRUTHFUL = EngineProfile(
    id="truthful",
    name="Truthful",
    table_id="zhl16c",
    surface_pressure_bar=1.01325,
    bar_per_meter=bar_per_meter_for_density(EN13319_WATER_DENSITY_KG_PER_L),
    # Bühlmann's value (respiratory quotient 1.0).
    water_vapor_pressure_bar=0.0627,
    air_o2_fraction=DRY_AIR_O2_FRACTION,
    surface_tissue_inert_fraction=1.0 - DRY_AIR_O2_FRACTION,
    gf_low_anchor=GfLowAnchor.FIRST_STOP,
)

ENGINE_PROFILES = {profile.id: profile for profile in (SUBSURFACE, TRUTHFUL)}
DEFAULT_ENGINE_PROFILE = SUBSURFACE


def get_engine_profile(profile_id: str) -> EngineProfile:
    try:
        return ENGINE_PROFILES[profile_id]
    except KeyError:
        known = ", ".join(sorted(ENGINE_PROFILES))
        raise ValueError(f"Unknown engine profile {profile_id!r}; known: {known}") from None
