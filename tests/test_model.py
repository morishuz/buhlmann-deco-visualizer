from __future__ import annotations

import pytest
import yaml

from deco_model.buhlmann_tables import (
    COMPARTMENTS,
    DEFAULT_TABLE,
    DEFAULT_TABLE_ID,
    buhlmann_table_from_dict,
    load_buhlmann_table,
    load_buhlmann_table_from_path,
    table_id_for_subsurface_label,
)
from deco_model.engine_profiles import SUBSURFACE, TRUTHFUL, get_engine_profile
from deco_model.model import TissueModel
from deco_model.physics import (
    BREATHING_AIR_N2_FRACTION,
    WATER_VAPOR_PRESSURE_BAR,
    Gas,
    ambient_pressure_bar,
    haldane_constant_pressure_update,
    inspired_n2_pressure_bar,
    schreiner_depth_ramp_update,
)
from deco_model.profiles import ProfileSegment, replay_profile


def test_default_buhlmann_table_loads() -> None:
    table = load_buhlmann_table(DEFAULT_TABLE_ID)

    assert table.id == "zhl16c"
    assert table.n2_half_times_min[0] == pytest.approx(5.0)
    assert table.n2_a[0] == pytest.approx(1.1696)
    assert len(table.compartments) == 16


def test_zhl16b_table_loads_as_alternative() -> None:
    table = load_buhlmann_table("zhl16b")

    assert table.id == "zhl16b"
    assert table.n2_half_times_min[0] == pytest.approx(5.0)
    assert table.n2_a[4] == pytest.approx(0.6667)
    assert table.compartments[4] != DEFAULT_TABLE.compartments[4]


def test_invalid_table_shape_raises_clear_error() -> None:
    valid = {
        "id": "broken",
        "name": "Broken",
        "n2_half_times_min": [5.0] * 15,
        "n2_a": [1.0] * 16,
        "n2_b": [0.5] * 16,
        "he_half_times_min": [2.0] * 16,
        "he_a": [1.0] * 16,
        "he_b": [0.5] * 16,
    }

    with pytest.raises(ValueError, match="exactly 16"):
        buhlmann_table_from_dict(valid)


def test_table_loader_can_read_custom_path(tmp_path) -> None:
    table_path = tmp_path / "custom.yaml"
    source = load_buhlmann_table(DEFAULT_TABLE_ID).constants_json()
    source.update({"id": "custom", "name": "Custom"})

    table_path.write_text(yaml.safe_dump(source), encoding="utf-8")

    table = load_buhlmann_table_from_path(table_path)

    assert table.id == "custom"
    assert table.name == "Custom"
    assert len(table.compartments) == 16


def test_invalid_gas_fraction_raises_clear_error() -> None:
    with pytest.raises(ValueError, match="cannot exceed"):
        Gas(o2=0.8, he=0.3)

    with pytest.raises(ValueError, match="non-negative"):
        Gas(o2=-0.1, he=0.0)


def test_zero_elapsed_time_does_not_change_pressure() -> None:
    pressure = 0.79
    assert (
        haldane_constant_pressure_update(
            initial_pressure_bar=pressure,
            inspired_pressure_bar=2.0,
            half_time_min=4.0,
            elapsed_min=0.0,
        )
        == pressure
    )


def test_one_half_time_moves_halfway_to_target() -> None:
    updated = haldane_constant_pressure_update(
        initial_pressure_bar=1.0,
        inspired_pressure_bar=3.0,
        half_time_min=8.0,
        elapsed_min=8.0,
    )
    assert updated == pytest.approx(2.0)


def test_inspired_n2_uses_water_vapor_correction() -> None:
    expected = (
        ambient_pressure_bar(0.0) - WATER_VAPOR_PRESSURE_BAR
    ) * BREATHING_AIR_N2_FRACTION
    assert inspired_n2_pressure_bar(0.0) == pytest.approx(expected)


def test_surface_initialization_uses_profile_tissue_inert_fraction() -> None:
    model = TissueModel()
    expected = (
        ambient_pressure_bar(0.0) - WATER_VAPOR_PRESSURE_BAR
    ) * SUBSURFACE.surface_tissue_inert_fraction

    assert model.n2_pressures_bar == pytest.approx([expected] * 16)
    assert model.he_pressures_bar == pytest.approx([0.0] * 16)


def test_tissue_model_accepts_zhl16b_table() -> None:
    model = TissueModel(table=load_buhlmann_table("zhl16b"))

    assert model.compartments[4].n2_a == pytest.approx(0.6667)
    assert model.compartments[4] != COMPARTMENTS[4]


def test_long_exposure_approaches_target_without_overshoot() -> None:
    target = inspired_n2_pressure_bar(30.0)
    model = TissueModel()

    for _ in range(20):
        model.step(depth_m=30.0, elapsed_min=60.0)

    for pressure in model.tissue_pressures_bar:
        assert pressure <= target
        assert pressure > inspired_n2_pressure_bar(0.0)


def test_fast_compartment_changes_more_than_slow_compartment() -> None:
    model = TissueModel()
    initial = list(model.tissue_pressures_bar)

    model.step(depth_m=30.0, elapsed_min=5.0)

    fast_change = model.tissue_pressures_bar[0] - initial[0]
    slow_change = model.tissue_pressures_bar[-1] - initial[-1]
    assert fast_change > slow_change


def test_helium_tissues_load_independently_from_nitrogen() -> None:
    model = TissueModel()
    trimix = Gas(o2=0.18, he=0.45)

    model.step(depth_m=60.0, elapsed_min=5.0, gas=trimix)

    assert model.he_pressures_bar[0] > model.he_pressures_bar[-1]
    assert model.he_pressures_bar[0] > 0.0
    assert model.n2_pressures_bar[0] > model.n2_pressures_bar[-1]


def test_pressure_state_exposes_n2_he_and_total_pressures() -> None:
    model = TissueModel()
    model.step(depth_m=45.0, elapsed_min=5.0, gas=Gas(o2=0.18, he=0.45))

    state = model.pressure_state()

    assert state.n2_pressures_bar == pytest.approx(model.n2_pressures_bar)
    assert state.he_pressures_bar == pytest.approx(model.he_pressures_bar)
    assert state.total_pressures_bar == pytest.approx(
        [
            n2_pressure + he_pressure
            for n2_pressure, he_pressure in zip(
                model.n2_pressures_bar,
                model.he_pressures_bar,
                strict=True,
            )
        ]
    )


def test_gas_switch_changes_inspired_targets() -> None:
    model = TissueModel()
    model.step(depth_m=30.0, elapsed_min=20.0, gas=Gas.air())
    before = model.n2_pressures_bar[0]

    model.step(depth_m=6.0, elapsed_min=5.0, gas=Gas(o2=0.80, he=0.0))

    assert model.n2_pressures_bar[0] < before


def test_m_values_increase_with_ambient_pressure() -> None:
    shallow_ambient = ambient_pressure_bar(0.0)
    deep_ambient = ambient_pressure_bar(30.0)

    for compartment in COMPARTMENTS:
        assert compartment.m_value_bar(deep_ambient) > compartment.m_value_bar(
            shallow_ambient
        )


def test_model_rejects_negative_elapsed_time() -> None:
    model = TissueModel()

    with pytest.raises(ValueError):
        model.step(depth_m=10.0, elapsed_min=-1.0)


def test_depth_ramp_matches_constant_depth_when_rate_is_zero() -> None:
    target = inspired_n2_pressure_bar(30.0)
    ramp = schreiner_depth_ramp_update(
        initial_pressure_bar=1.0,
        start_inspired_pressure_bar=target,
        end_inspired_pressure_bar=target,
        half_time_min=8.0,
        elapsed_min=5.0,
    )
    constant = haldane_constant_pressure_update(
        initial_pressure_bar=1.0,
        inspired_pressure_bar=target,
        half_time_min=8.0,
        elapsed_min=5.0,
    )
    assert ramp == pytest.approx(constant)


def test_mixed_m_values_and_tolerated_ambient_are_available() -> None:
    model = TissueModel()
    model.step(depth_m=45.0, elapsed_min=10.0, gas=Gas(o2=0.21, he=0.35))

    m_values = model.m_values_at_depth(30.0)
    tolerated = model.tolerated_ambient_pressure_bar()

    assert len(m_values) == 16
    assert len(tolerated) == 16
    assert all(value > 0.0 for value in m_values)


def test_profile_replay_samples_each_minute_and_segment_boundary() -> None:
    samples = replay_profile(
        [
            ProfileSegment(end_depth_m=30.0, elapsed_min=2.0),
            ProfileSegment(end_depth_m=30.0, elapsed_min=3.0),
        ],
        sample_interval_min=1.0,
    )

    assert [sample.time_min for sample in samples] == pytest.approx(
        [0.0, 1.0, 2.0, 3.0, 4.0, 5.0]
    )
    assert samples[-1].depth_m == pytest.approx(30.0)
    assert len(samples[-1].tissue_pressures_bar) == 16


# Published Bühlmann N2 "a" coefficients (Bühlmann, Tauchmedizin 2002; Baker's
# gfdeco.f; DecoTengu). Subsurface's deco.cpp holds the ZH-L16C set but labels it
# "ZHL-16b".
ZHL16C_N2_A = [
    1.1696, 1.0, 0.8618, 0.7562, 0.62, 0.5043, 0.441, 0.4,
    0.375, 0.35, 0.3295, 0.3065, 0.2835, 0.261, 0.248, 0.2327,
]
ZHL16B_N2_A = [
    1.1696, 1.0, 0.8618, 0.7562, 0.6667, 0.56, 0.4947, 0.45,
    0.4187, 0.3798, 0.3497, 0.3223, 0.2850, 0.2737, 0.2523, 0.2327,
]
ZHL16_N2_B = [
    0.5578, 0.6514, 0.7222, 0.7825, 0.8126, 0.8434, 0.8693, 0.8910,
    0.9092, 0.9222, 0.9319, 0.9403, 0.9477, 0.9544, 0.9602, 0.9653,
]


def test_zhl16c_matches_published_coefficients() -> None:
    table = load_buhlmann_table("zhl16c")

    assert list(table.n2_a) == pytest.approx(ZHL16C_N2_A)
    assert list(table.n2_b) == pytest.approx(ZHL16_N2_B)


def test_zhl16b_matches_published_coefficients() -> None:
    table = load_buhlmann_table("zhl16b")

    assert list(table.n2_a) == pytest.approx(ZHL16B_N2_A)
    assert list(table.n2_b) == pytest.approx(ZHL16_N2_B)


def test_tables_share_half_times_and_helium_coefficients() -> None:
    first = load_buhlmann_table("zhl16b")
    second = load_buhlmann_table("zhl16c")

    assert first.n2_half_times_min == second.n2_half_times_min
    assert first.he_a == second.he_a
    assert first.he_b == second.he_b
    assert first.he_half_times_min == second.he_half_times_min


def test_subsurface_label_maps_to_zhl16c() -> None:
    assert table_id_for_subsurface_label("ZHL-16b") == "zhl16c"
    assert SUBSURFACE.table_id == "zhl16c"
    with pytest.raises(ValueError, match="Subsurface label"):
        table_id_for_subsurface_label("ZHL-16a")


def test_default_gas_comes_from_profile_air() -> None:
    assert TissueModel().gas == Gas(o2=0.209)
    assert TissueModel(profile=TRUTHFUL).gas == Gas(o2=0.2095)


def test_truthful_profile_starts_in_equilibrium_with_surface_air() -> None:
    model = TissueModel(profile=TRUTHFUL)
    before = list(model.n2_pressures_bar)

    model.step(depth_m=0.0, elapsed_min=600.0)

    assert model.n2_pressures_bar == pytest.approx(before, abs=1e-12)


def test_subsurface_profile_tissues_on_gas_at_the_surface() -> None:
    model = TissueModel(profile=SUBSURFACE)
    before = model.n2_pressures_bar[0]

    model.step(depth_m=0.0, elapsed_min=600.0)

    # 0.791 breathed vs 0.781 at reset: about 0.0095 bar of on-gassing.
    assert model.n2_pressures_bar[0] - before == pytest.approx(
        (1.01325 - 0.0627) * 0.010, rel=1e-3
    )


def test_truthful_profile_uses_en13319_density() -> None:
    assert TRUTHFUL.bar_per_meter == pytest.approx(0.1000278, rel=1e-6)
    assert get_engine_profile("truthful") is TRUTHFUL
    with pytest.raises(ValueError, match="Unknown engine profile"):
        get_engine_profile("vpm")


def test_schreiner_ramp_matches_fine_haldane_steps() -> None:
    ramp = TissueModel()
    stepped = TissueModel()
    steps = 4000

    ramp.step_depth_change(0.0, 40.0, 4.0)
    for i in range(steps):
        stepped.step(40.0 * (i + 0.5) / steps, 4.0 / steps)

    assert ramp.n2_pressures_bar == pytest.approx(stepped.n2_pressures_bar, abs=1e-6)
