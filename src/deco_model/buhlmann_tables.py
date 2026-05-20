"""Bühlmann coefficient table loading and validation."""

from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property
from importlib import resources
from importlib.resources.abc import Traversable
from pathlib import Path
from typing import Any

import yaml

DEFAULT_TABLE_ID = "zhl16b"
TABLE_PACKAGE = "deco_model.tables"


@dataclass(frozen=True)
class TissueCompartment:
    index: int
    n2_half_time_min: float
    he_half_time_min: float
    n2_a: float
    n2_b: float
    he_a: float
    he_b: float

    def m_value_bar(self, ambient_pressure_bar: float) -> float:
        """N2-only Bühlmann M-value helper."""
        return self.n2_a + ambient_pressure_bar / self.n2_b


@dataclass(frozen=True)
class BuhlmannTable:
    id: str
    name: str
    source: str
    description: str
    surface_pressure_bar: float
    bar_per_meter: float
    water_vapor_pressure_bar: float
    surface_initial_n2_fraction: float
    breathing_air_o2_fraction: float
    breathing_air_he_fraction: float
    n2_half_times_min: tuple[float, ...]
    n2_a: tuple[float, ...]
    n2_b: tuple[float, ...]
    he_half_times_min: tuple[float, ...]
    he_a: tuple[float, ...]
    he_b: tuple[float, ...]

    @property
    def breathing_air_n2_fraction(self) -> float:
        return max(
            1.0 - self.breathing_air_o2_fraction - self.breathing_air_he_fraction,
            0.0,
        )

    @cached_property
    def compartments(self) -> tuple[TissueCompartment, ...]:
        return tuple(
            TissueCompartment(
                index=i + 1,
                n2_half_time_min=n2_ht,
                he_half_time_min=he_ht,
                n2_a=n2_a,
                n2_b=n2_b,
                he_a=he_a,
                he_b=he_b,
            )
            for i, (n2_ht, he_ht, n2_a, n2_b, he_a, he_b) in enumerate(
                zip(
                    self.n2_half_times_min,
                    self.he_half_times_min,
                    self.n2_a,
                    self.n2_b,
                    self.he_a,
                    self.he_b,
                    strict=True,
                )
            )
        )

    def metadata(self) -> dict[str, Any]:
        return {
            "table_id": self.id,
            "table_name": self.name,
            "source": self.source,
            "description": self.description,
            "surface_pressure_bar": self.surface_pressure_bar,
            "bar_per_meter": self.bar_per_meter,
            "water_vapor_pressure_bar": self.water_vapor_pressure_bar,
            "surface_initial_n2_fraction": self.surface_initial_n2_fraction,
            "breathing_air_o2_fraction": self.breathing_air_o2_fraction,
            "breathing_air_he_fraction": self.breathing_air_he_fraction,
            "breathing_air_n2_fraction": self.breathing_air_n2_fraction,
        }

    def constants_json(self) -> dict[str, Any]:
        return {
            **self.metadata(),
            "n2_half_times_min": list(self.n2_half_times_min),
            "he_half_times_min": list(self.he_half_times_min),
            "n2_a": list(self.n2_a),
            "n2_b": list(self.n2_b),
            "he_a": list(self.he_a),
            "he_b": list(self.he_b),
        }


def _as_float_tuple(data: dict[str, Any], key: str) -> tuple[float, ...]:
    values = data.get(key)
    if not isinstance(values, list):
        raise ValueError(f"Bühlmann table field {key!r} must be a list")
    try:
        return tuple(float(value) for value in values)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Bühlmann table field {key!r} must contain numbers") from exc


def _validate_table(table: BuhlmannTable) -> None:
    arrays = {
        "n2_half_times_min": table.n2_half_times_min,
        "n2_a": table.n2_a,
        "n2_b": table.n2_b,
        "he_half_times_min": table.he_half_times_min,
        "he_a": table.he_a,
        "he_b": table.he_b,
    }
    bad_lengths = {key: len(values) for key, values in arrays.items() if len(values) != 16}
    if bad_lengths:
        raise ValueError(
            f"Bühlmann table {table.id!r} must contain exactly 16 values per array: "
            f"{bad_lengths}"
        )
    for key, values in arrays.items():
        if any(value <= 0.0 for value in values):
            raise ValueError(f"Bühlmann table {table.id!r} has non-positive values in {key!r}")
    gas_total = table.breathing_air_o2_fraction + table.breathing_air_he_fraction
    if gas_total > 1.0:
        raise ValueError(f"Bühlmann table {table.id!r} has invalid breathing-air fractions")


def buhlmann_table_from_dict(data: dict[str, Any]) -> BuhlmannTable:
    try:
        table = BuhlmannTable(
            id=str(data["id"]),
            name=str(data["name"]),
            source=str(data.get("source", "")),
            description=str(data.get("description", "")),
            surface_pressure_bar=float(data["surface_pressure_bar"]),
            bar_per_meter=float(data["bar_per_meter"]),
            water_vapor_pressure_bar=float(data["water_vapor_pressure_bar"]),
            surface_initial_n2_fraction=float(data["surface_initial_n2_fraction"]),
            breathing_air_o2_fraction=float(data["breathing_air_o2_fraction"]),
            breathing_air_he_fraction=float(data["breathing_air_he_fraction"]),
            n2_half_times_min=_as_float_tuple(data, "n2_half_times_min"),
            n2_a=_as_float_tuple(data, "n2_a"),
            n2_b=_as_float_tuple(data, "n2_b"),
            he_half_times_min=_as_float_tuple(data, "he_half_times_min"),
            he_a=_as_float_tuple(data, "he_a"),
            he_b=_as_float_tuple(data, "he_b"),
        )
    except KeyError as exc:
        raise ValueError(f"Bühlmann table is missing required field {exc.args[0]!r}") from exc
    _validate_table(table)
    return table


def _load_table_yaml(path: Path | Traversable, label: str) -> BuhlmannTable:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Bühlmann table {label!r} must contain a YAML mapping")
    return buhlmann_table_from_dict(data)


def load_buhlmann_table(table_id: str = DEFAULT_TABLE_ID) -> BuhlmannTable:
    filename = table_id if table_id.endswith(".yaml") else f"{table_id}.yaml"
    table_path = resources.files(TABLE_PACKAGE).joinpath(filename)
    if not table_path.is_file():
        raise ValueError(f"Unknown Bühlmann table {table_id!r}")
    return _load_table_yaml(table_path, table_id)


def load_buhlmann_table_from_path(path: Path) -> BuhlmannTable:
    return _load_table_yaml(path, str(path))


DEFAULT_TABLE = load_buhlmann_table()
COMPARTMENTS = DEFAULT_TABLE.compartments
