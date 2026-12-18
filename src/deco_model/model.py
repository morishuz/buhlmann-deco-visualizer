"""Compact Bühlmann ZHL-16 tissue state model."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

from deco_model.buhlmann_tables import (
    BuhlmannTable,
    TissueCompartment,
    load_buhlmann_table,
)
from deco_model.engine_profiles import DEFAULT_ENGINE_PROFILE, EngineProfile
from deco_model.physics import (
    Gas,
    ambient_pressure_bar,
    haldane_constant_pressure_update,
    inspired_inert_gas_pressures_bar,
    schreiner_depth_ramp_update,
)

DEFAULT_GF = 1.0
PressureUpdate = Callable[[float, TissueCompartment], float]


@dataclass(frozen=True)
class TissuePressures:
    n2_pressures_bar: tuple[float, ...]
    he_pressures_bar: tuple[float, ...]

    @property
    def total_pressures_bar(self) -> tuple[float, ...]:
        return tuple(
            n2 + he
            for n2, he in zip(
                self.n2_pressures_bar,
                self.he_pressures_bar,
                strict=True,
            )
        )


@dataclass
class TissueModel:
    profile: EngineProfile | None = None
    table: BuhlmannTable | None = None
    gas: Gas | None = None
    water_vapor_pressure_bar: float | None = None
    surface_pressure_bar: float | None = None
    bar_per_meter: float | None = None
    n2_pressures_bar: list[float] = field(default_factory=list)
    he_pressures_bar: list[float] = field(default_factory=list)
    elapsed_sim_min: float = 0.0

    def __post_init__(self) -> None:
        self.profile = self.profile or DEFAULT_ENGINE_PROFILE
        self.table = self.table or load_buhlmann_table(self.profile.table_id)
        if self.gas is None:
            self.gas = Gas(o2=self.profile.air_o2_fraction)
        self.water_vapor_pressure_bar = self._resolved_env_value(
            self.water_vapor_pressure_bar, self.profile.water_vapor_pressure_bar
        )
        self.surface_pressure_bar = self._resolved_env_value(
            self.surface_pressure_bar, self.profile.surface_pressure_bar
        )
        self.bar_per_meter = self._resolved_env_value(
            self.bar_per_meter, self.profile.bar_per_meter
        )

        if not self.n2_pressures_bar and not self.he_pressures_bar:
            self.reset()
        elif not self.n2_pressures_bar or not self.he_pressures_bar:
            raise ValueError(
                "n2_pressures_bar and he_pressures_bar must either both be provided "
                "or both be omitted"
            )
        self._validate_pressure_vectors()

    @staticmethod
    def _resolved_env_value(value: float | None, default: float) -> float:
        return default if value is None else value

    @property
    def compartments(self) -> tuple[TissueCompartment, ...]:
        return self.table.compartments

    @property
    def tissue_pressures_bar(self) -> list[float]:
        """Backwards-compatible N2 pressure view."""
        return self.n2_pressures_bar

    @tissue_pressures_bar.setter
    def tissue_pressures_bar(self, values: list[float]) -> None:
        self.n2_pressures_bar = values

    def reset(self) -> None:
        dry_surface_pressure = max(
            self.surface_pressure_bar - self.water_vapor_pressure_bar,
            0.0,
        )
        n2 = dry_surface_pressure * self.profile.surface_tissue_inert_fraction
        self.n2_pressures_bar = [n2 for _ in self.compartments]
        self.he_pressures_bar = [0.0 for _ in self.compartments]
        self.elapsed_sim_min = 0.0

    def pressure_state(self) -> TissuePressures:
        return TissuePressures(
            n2_pressures_bar=tuple(self.n2_pressures_bar),
            he_pressures_bar=tuple(self.he_pressures_bar),
        )

    def step(self, depth_m: float, elapsed_min: float, gas: Gas | None = None) -> list[float]:
        """Advance at constant depth and return the legacy N2 pressure list."""
        if elapsed_min < 0.0:
            raise ValueError("elapsed_min must be non-negative")
        target_n2, target_he = self._inspired_pressures(depth_m, gas)
        self._update_pressures(
            elapsed_min,
            n2_update=lambda pressure, compartment: haldane_constant_pressure_update(
                pressure, target_n2, compartment.n2_half_time_min, elapsed_min
            ),
            he_update=lambda pressure, compartment: haldane_constant_pressure_update(
                pressure, target_he, compartment.he_half_time_min, elapsed_min
            ),
        )
        return list(self.n2_pressures_bar)

    def step_depth_change(
        self,
        start_depth_m: float,
        end_depth_m: float,
        elapsed_min: float,
        gas: Gas | None = None,
    ) -> list[float]:
        """Advance over a depth ramp and return the legacy N2 pressure list."""
        if elapsed_min < 0.0:
            raise ValueError("elapsed_min must be non-negative")
        start_n2, start_he = self._inspired_pressures(start_depth_m, gas)
        end_n2, end_he = self._inspired_pressures(end_depth_m, gas)
        self._update_pressures(
            elapsed_min,
            n2_update=lambda pressure, compartment: schreiner_depth_ramp_update(
                pressure, start_n2, end_n2, compartment.n2_half_time_min, elapsed_min
            ),
            he_update=lambda pressure, compartment: schreiner_depth_ramp_update(
                pressure, start_he, end_he, compartment.he_half_time_min, elapsed_min
            ),
        )
        return list(self.n2_pressures_bar)

    def combined_ab(
        self, compartment: TissueCompartment, n2: float, he: float
    ) -> tuple[float, float]:
        total = n2 + he
        if total <= 0.0:
            return compartment.n2_a, compartment.n2_b
        a = (compartment.n2_a * n2 + compartment.he_a * he) / total
        b = (compartment.n2_b * n2 + compartment.he_b * he) / total
        return a, b

    def tolerated_ambient_pressure_bar(self, gf: float = DEFAULT_GF) -> list[float]:
        tolerated = []
        for compartment, n2, he in self._iter_tissues():
            total = n2 + he
            a, b = self.combined_ab(compartment, n2, he)
            tolerated.append((total - a * gf) / (gf / b - gf + 1.0))
        return tolerated

    def m_values_at_depth(self, depth_m: float) -> list[float]:
        ambient = ambient_pressure_bar(
            depth_m, self.surface_pressure_bar, self.bar_per_meter
        )
        values = []
        for compartment, n2, he in self._iter_tissues():
            a, b = self.combined_ab(compartment, n2, he)
            values.append(a + ambient / b)
        return values

    def _inspired_pressures(self, depth_m: float, gas: Gas | None) -> tuple[float, float]:
        return inspired_inert_gas_pressures_bar(
            depth_m,
            gas or self.gas,
            self.water_vapor_pressure_bar,
            self.surface_pressure_bar,
            self.bar_per_meter,
        )

    def _update_pressures(
        self,
        elapsed_min: float,
        *,
        n2_update: PressureUpdate,
        he_update: PressureUpdate,
    ) -> None:
        self.n2_pressures_bar = [
            n2_update(pressure, compartment)
            for pressure, compartment in zip(
                self.n2_pressures_bar, self.compartments, strict=True
            )
        ]
        self.he_pressures_bar = [
            he_update(pressure, compartment)
            for pressure, compartment in zip(
                self.he_pressures_bar, self.compartments, strict=True
            )
        ]
        self.elapsed_sim_min += elapsed_min

    def _iter_tissues(self) -> Iterator[tuple[TissueCompartment, float, float]]:
        return zip(
            self.compartments,
            self.n2_pressures_bar,
            self.he_pressures_bar,
            strict=True,
        )

    def _validate_pressure_vectors(self) -> None:
        if len(self.n2_pressures_bar) != len(self.compartments):
            raise ValueError("n2_pressures_bar must contain 16 values")
        if len(self.he_pressures_bar) != len(self.compartments):
            raise ValueError("he_pressures_bar must contain 16 values")
