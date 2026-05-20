"""Profile replay helpers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from deco_model.physics import Gas


@dataclass(frozen=True)
class ProfileSegment:
    end_depth_m: float
    elapsed_min: float
    gas: Gas = Gas.air()


@dataclass(frozen=True)
class ProfileSample:
    time_min: float
    depth_m: float
    gas: Gas
    n2_pressures_bar: tuple[float, ...]
    he_pressures_bar: tuple[float, ...]

    @property
    def tissue_pressures_bar(self) -> tuple[float, ...]:
        return self.n2_pressures_bar


class ReplayModel(Protocol):
    n2_pressures_bar: list[float]
    he_pressures_bar: list[float]

    def step_depth_change(
        self,
        start_depth_m: float,
        end_depth_m: float,
        elapsed_min: float,
        gas: Gas | None = None,
    ) -> list[float]: ...


def replay_profile(
    segments: list[ProfileSegment],
    sample_interval_min: float = 1.0,
    model: ReplayModel | None = None,
) -> list[ProfileSample]:
    from deco_model.model import TissueModel

    if sample_interval_min <= 0.0:
        raise ValueError("sample_interval_min must be positive")

    tissue_model = model or TissueModel()
    samples = [_profile_sample(0.0, 0.0, Gas.air(), tissue_model)]
    current_depth_m = 0.0
    current_time_min = 0.0

    for segment in segments:
        if segment.elapsed_min < 0.0:
            raise ValueError("segment elapsed_min must be non-negative")
        if segment.elapsed_min == 0.0:
            current_depth_m = segment.end_depth_m
            samples.append(
                _profile_sample(current_time_min, current_depth_m, segment.gas, tissue_model)
            )
            continue

        segment_start_time_min = current_time_min
        segment_start_depth_m = current_depth_m
        segment_end_time_min = current_time_min + segment.elapsed_min

        while current_time_min < segment_end_time_min - 1e-12:
            next_boundary = (
                (int(current_time_min / sample_interval_min) + 1)
                * sample_interval_min
            )
            step_min = min(
                segment_end_time_min - current_time_min,
                next_boundary - current_time_min,
            )
            if step_min <= 1e-12:
                step_min = segment_end_time_min - current_time_min

            next_time_min = current_time_min + step_min
            progress = (next_time_min - segment_start_time_min) / segment.elapsed_min
            next_depth_m = segment_start_depth_m + (
                segment.end_depth_m - segment_start_depth_m
            ) * progress

            tissue_model.step_depth_change(
                current_depth_m, next_depth_m, step_min, segment.gas
            )

            current_depth_m = next_depth_m
            current_time_min = next_time_min
            samples.append(
                _profile_sample(current_time_min, current_depth_m, segment.gas, tissue_model)
            )

    return samples


def _profile_sample(
    time_min: float,
    depth_m: float,
    gas: Gas,
    model: ReplayModel,
) -> ProfileSample:
    return ProfileSample(
        time_min=round(time_min, 10),
        depth_m=depth_m,
        gas=gas,
        n2_pressures_bar=tuple(model.n2_pressures_bar),
        he_pressures_bar=tuple(model.he_pressures_bar),
    )
