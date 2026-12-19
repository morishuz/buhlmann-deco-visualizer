from __future__ import annotations

import pytest

from deco_visualizer.calculations import depth_ramp_segments


def test_ramp_inside_limits_is_one_segment() -> None:
    assert depth_ramp_segments(10.0, 9.0, 1.0, 60.0) == [(10.0, 19.0, 1.0)]


def test_ascent_past_surface_splits_into_ramp_and_surface_time() -> None:
    segments = depth_ramp_segments(4.5, -9.0, 1.0, 60.0)

    assert segments == pytest.approx([(4.5, 0.0, 0.5), (0.0, 0.0, 0.5)])


def test_descent_past_max_depth_splits_at_max_depth() -> None:
    segments = depth_ramp_segments(55.0, 20.0, 1.0, 60.0)

    assert segments == pytest.approx([(55.0, 60.0, 0.25), (60.0, 60.0, 0.75)])


def test_ascent_at_surface_stays_at_surface() -> None:
    assert depth_ramp_segments(0.0, -9.0, 1.0, 60.0) == [(0.0, 0.0, 1.0)]


def test_zero_elapsed_time_has_no_segments() -> None:
    assert depth_ramp_segments(10.0, 9.0, 0.0, 60.0) == []
