"""Trail point helpers for the tissue-pressure plot."""

from __future__ import annotations

from dataclasses import dataclass

TRAIL_DISTANCE_THRESHOLD = 0.015
MIN_TRAIL_ALPHA = 0
MAX_TRAIL_ALPHA = 220


@dataclass
class TrailPoint:
    ambient_pressure_bar: float
    n2_pressure_bar: float
    he_pressure_bar: float
    wall_time_sec: float


def trail_pressure(point: TrailPoint) -> float:
    return point.n2_pressure_bar + point.he_pressure_bar


def should_add_trail_point(
    trail: list[TrailPoint],
    point: TrailPoint,
    distance_threshold: float = TRAIL_DISTANCE_THRESHOLD,
) -> bool:
    if not trail:
        return True
    previous = trail[-1]
    dx = previous.ambient_pressure_bar - point.ambient_pressure_bar
    dy = trail_pressure(previous) - trail_pressure(point)
    return dx * dx + dy * dy >= distance_threshold * distance_threshold


def trail_segment_alpha(
    point: TrailPoint,
    now: float,
    horizon: float,
) -> int:
    horizon = max(horizon, 1e-9)
    age_fraction = max(0.0, min((now - point.wall_time_sec) / horizon, 1.0))
    return int(
        round(
            MAX_TRAIL_ALPHA
            - (MAX_TRAIL_ALPHA - MIN_TRAIL_ALPHA) * age_fraction
        )
    )
