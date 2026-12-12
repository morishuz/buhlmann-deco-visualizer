"""Configuration loading for the visualizer app."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import yaml

DEFAULT_MAX_OPERATING_PO2_BAR = 1.4
DEFAULT_CONFIG_PATH = Path("config.yaml")
# The repository root, for source checkouts run from another directory.
PROJECT_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config.yaml"
DEBUG_RATES_ENV_VAR = "DECO_VISUALIZER_DEBUG_RATES"
MAX_PO2_ENV_VAR = "DECO_VISUALIZER_MAX_PO2"
TRUE_VALUES = {"1", "true", "yes", "on"}
FALSE_VALUES = {"0", "false", "no", "off"}


@dataclass(frozen=True)
class AppConfig:
    show_experimental_rates: bool = False
    max_operating_po2_bar: float = DEFAULT_MAX_OPERATING_PO2_BAR

    @classmethod
    def from_sources(cls, path: Path | None = None) -> AppConfig:
        """Load config from ``path``, else ./config.yaml, else the repo's config.yaml."""
        if path is None:
            path = DEFAULT_CONFIG_PATH if DEFAULT_CONFIG_PATH.exists() else PROJECT_CONFIG_PATH
        return cls.from_file(path)._with_env_overrides()

    @classmethod
    def from_file(cls, path: Path) -> AppConfig:
        if not path.exists():
            return cls()
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if not isinstance(data, dict):
            raise ValueError(f"App config {path} must contain a YAML mapping")
        return cls.from_mapping(data)

    @classmethod
    def from_mapping(cls, data: dict) -> AppConfig:
        return cls(
            show_experimental_rates=_bool_value(
                data.get("show_experimental_rates", False)
            ),
            max_operating_po2_bar=_positive_float(
                data.get("max_operating_po2_bar"),
                DEFAULT_MAX_OPERATING_PO2_BAR,
            ),
        )

    def _with_env_overrides(self) -> AppConfig:
        return AppConfig(
            show_experimental_rates=_env_flag(
                DEBUG_RATES_ENV_VAR,
                self.show_experimental_rates,
            ),
            max_operating_po2_bar=_env_float(
                MAX_PO2_ENV_VAR,
                self.max_operating_po2_bar,
            ),
        )


def _env_flag(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    return _bool_value(value, default)


def _bool_value(value, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in TRUE_VALUES:
            return True
        if normalized in FALSE_VALUES:
            return False
        return default
    if isinstance(value, (int, float)):
        return bool(value)
    return default


def _env_float(name: str, default: float) -> float:
    value = os.environ.get(name)
    if value is None:
        return default
    return _positive_float(value, default)


def _positive_float(value, default: float) -> float:
    if value is None:
        return default
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return default
    return parsed if parsed > 0.0 else default
