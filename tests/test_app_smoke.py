from __future__ import annotations

import os

import pytest
import yaml


def test_app_config_loads_yaml_and_env_overrides(tmp_path, monkeypatch) -> None:
    from deco_visualizer.config import AppConfig

    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        yaml.safe_dump(
            {
                "max_operating_po2_bar": 1.6,
                "show_experimental_rates": True,
            }
        ),
        encoding="utf-8",
    )

    config = AppConfig.from_sources(config_path)

    assert config.max_operating_po2_bar == pytest.approx(1.6)
    assert config.show_experimental_rates is True

    monkeypatch.setenv("DECO_VISUALIZER_MAX_PO2", "1.3")
    monkeypatch.setenv("DECO_VISUALIZER_DEBUG_RATES", "0")

    overridden = AppConfig.from_sources(config_path)

    assert overridden.max_operating_po2_bar == pytest.approx(1.3)
    assert overridden.show_experimental_rates is False


def test_app_config_parses_string_booleans() -> None:
    from deco_visualizer.config import AppConfig

    assert (
        AppConfig.from_mapping({"show_experimental_rates": "false"}).show_experimental_rates
        is False
    )
    assert (
        AppConfig.from_mapping({"show_experimental_rates": "off"}).show_experimental_rates
        is False
    )
    assert (
        AppConfig.from_mapping({"show_experimental_rates": "yes"}).show_experimental_rates
        is True
    )


def test_app_config_selects_engine_profile(monkeypatch) -> None:
    from deco_visualizer.config import AppConfig

    assert AppConfig.from_mapping({}).engine_profile == "subsurface"
    assert AppConfig.from_mapping({"engine_profile": "Truthful"}).engine_profile == "truthful"
    with pytest.raises(ValueError, match="Unknown engine_profile"):
        AppConfig.from_mapping({"engine_profile": "vpm"})

    monkeypatch.setenv("DECO_VISUALIZER_ENGINE_PROFILE", "truthful")
    assert AppConfig()._with_env_overrides().engine_profile == "truthful"


@pytest.mark.skipif(
    os.environ.get("QT_QPA_PLATFORM") != "offscreen",
    reason="Qt smoke test only runs when QT_QPA_PLATFORM=offscreen is set.",
)
def test_app_window_uses_configured_engine_profile() -> None:
    pytest.importorskip("PyQt6")
    pytest.importorskip("pyqtgraph")
    from PyQt6 import QtWidgets

    from deco_model.engine_profiles import TRUTHFUL
    from deco_visualizer.app import VisualizerWindow
    from deco_visualizer.config import AppConfig

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    assert app is not None
    window = VisualizerWindow(AppConfig(engine_profile="truthful"))

    assert window.model.profile is TRUTHFUL
    assert window.current_gas.o2 == pytest.approx(0.2095)
    window.close()


@pytest.mark.skipif(
    os.environ.get("QT_QPA_PLATFORM") != "offscreen",
    reason="Qt smoke test only runs when QT_QPA_PLATFORM=offscreen is set.",
)
def test_app_window_constructs_offscreen() -> None:
    pytest.importorskip("PyQt6")
    pytest.importorskip("pyqtgraph")

    from PyQt6 import QtWidgets

    from deco_visualizer.app import (
        MAX_DEPTH_M,
        READOUT_WIDTHS,
        VisualizerWindow,
    )

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    window = VisualizerWindow()

    assert window.windowTitle() == "Bühlmann Tissue Saturation Visualizer"
    assert window.model.tissue_pressures_bar
    assert window.current_gas.o2 == pytest.approx(0.209)
    assert window.current_gas.he == pytest.approx(0.0)
    assert window.current_gas.n2 == pytest.approx(0.791)
    assert not hasattr(window, "combined_radio")
    assert not hasattr(window, "n2_radio")
    assert not hasattr(window, "he_radio")
    assert not hasattr(window, "trail_label")
    assert not hasattr(window, "gas_label")
    assert window.plot.getAxis("bottom").labelText == "Ambient pressure"
    assert window.plot.getAxis("left").labelText == "Combined inert gas tissue pressure"
    assert window.supersaturation_line.getData()[1] == pytest.approx(
        window.ambient_pressures
    )
    assert window.m_lines_checkbox.isChecked()
    assert window.compartment_table.rowCount() == 16
    assert window.compartment_table.columnCount() == 7
    assert window.compartment_table.horizontalHeaderItem(5).text() == "GF%"
    assert window.compartment_table.horizontalHeaderItem(6).text() == "dP/min"
    assert not window.compartment_table.horizontalHeader().stretchLastSection()
    assert all(window.compartment_table.item(row, 5).text() == "0%" for row in range(16))
    assert len(window._compartment_pressure_rates_bar_per_min()) == 16
    assert len(window.experimental_pressure_rates_bar_per_min) == 16
    assert all(
        rate == pytest.approx(0.0) for rate in window.experimental_pressure_rates_bar_per_min
    )
    assert all(
        "/" not in window.compartment_table.item(row, 6).text()
        for row in range(16)
    )
    assert window.gf_label.text() == "max 0% / avg 0%"
    assert window.elapsed_label.minimumWidth() == READOUT_WIDTHS["elapsed"]
    assert window.elapsed_label.maximumWidth() == READOUT_WIDTHS["elapsed"]
    assert not window.elapsed_label.font().fixedPitch()
    assert window.depth_label.minimumWidth() == READOUT_WIDTHS["depth"]
    assert window.depth_label.maximumWidth() == READOUT_WIDTHS["depth"]
    assert not window.depth_label.font().fixedPitch()
    assert window.mod_line.isVisible()
    assert window.oxygen_toxicity_region.isVisible()
    assert window.oxygen_toxicity_region.getRegion() == pytest.approx(
        (
            window._mod_ambient_pressure_bar(),
            window._ambient_pressure_bar(MAX_DEPTH_M),
        )
    )
    assert not window.min_gas_line.isVisible()
    assert window._mod_ambient_pressure_bar() == pytest.approx(
        window.config.max_operating_po2_bar / 0.209
    )
    assert "MOD:" in window.gas_limits_label.text()

    window.close()
    app.quit()


@pytest.mark.skipif(
    os.environ.get("QT_QPA_PLATFORM") != "offscreen",
    reason="Qt smoke test only runs when QT_QPA_PLATFORM=offscreen is set.",
)
def test_debug_config_shows_experimental_pressure_rates_offscreen() -> None:
    pytest.importorskip("PyQt6")
    pytest.importorskip("pyqtgraph")

    from PyQt6 import QtWidgets

    from deco_visualizer.app import AppConfig, VisualizerWindow

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    window = VisualizerWindow(AppConfig(show_experimental_rates=True))

    assert window.compartment_table.horizontalHeaderItem(6).text() == "dP/min A/E"
    assert all(
        "/" in window.compartment_table.item(row, 6).text()
        for row in range(16)
    )

    window.close()
    app.quit()


@pytest.mark.skipif(
    os.environ.get("QT_QPA_PLATFORM") != "offscreen",
    reason="Qt smoke test only runs when QT_QPA_PLATFORM=offscreen is set.",
)
def test_max_po2_config_updates_mod_boundary_offscreen() -> None:
    pytest.importorskip("PyQt6")
    pytest.importorskip("pyqtgraph")

    from PyQt6 import QtWidgets

    from deco_visualizer.app import MAX_DEPTH_M, AppConfig, VisualizerWindow

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    window = VisualizerWindow(AppConfig(max_operating_po2_bar=1.6))

    assert window.config.max_operating_po2_bar == pytest.approx(1.6)
    assert window._mod_ambient_pressure_bar() == pytest.approx(1.6 / 0.209)
    assert not window.mod_line.isVisible()
    assert not window.oxygen_toxicity_region.isVisible()

    window.o2_spin.setValue(50.0)

    assert window.mod_line.isVisible()
    assert window._mod_ambient_pressure_bar() == pytest.approx(3.2)
    assert window.oxygen_toxicity_region.isVisible()
    assert window.oxygen_toxicity_region.getRegion() == pytest.approx(
        (
            window._mod_ambient_pressure_bar(),
            window._ambient_pressure_bar(MAX_DEPTH_M),
        )
    )

    window.close()
    app.quit()


@pytest.mark.skipif(
    os.environ.get("QT_QPA_PLATFORM") != "offscreen",
    reason="Qt smoke test only runs when QT_QPA_PLATFORM=offscreen is set.",
)
def test_combined_view_uses_total_inert_gas_offscreen() -> None:
    pytest.importorskip("PyQt6")
    pytest.importorskip("pyqtgraph")

    from PyQt6 import QtWidgets

    from deco_visualizer.app import VisualizerWindow

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    window = VisualizerWindow()

    combined_m_line = list(window.m_lines[0].getData()[1])

    assert window._current_tissue_pressures() == pytest.approx(
        [
            n2_pressure + he_pressure
            for n2_pressure, he_pressure in zip(
                window.model.n2_pressures_bar,
                window.model.he_pressures_bar,
                strict=True,
            )
        ]
    )
    assert window.inspired_line.getData()[1] == pytest.approx(
        [window._current_inspired_pressure_bar(depth) for depth in window.depths]
    )
    assert all(item.isVisible() for item in window.m_lines)

    window.o2_spin.setValue(18.0)
    window.he_spin.setValue(45.0)
    window.rate_slider.setValue(100)
    window._advance_simulation(1.0, 1000.0)

    assert max(window.model.he_pressures_bar) > 0.0
    assert window._current_tissue_pressures() == pytest.approx(
        [
            n2_pressure + he_pressure
            for n2_pressure, he_pressure in zip(
                window.model.n2_pressures_bar,
                window.model.he_pressures_bar,
                strict=True,
            )
        ]
    )
    assert all(item.isVisible() for item in window.m_lines)
    assert window.inspired_line.getData()[1] == pytest.approx(
        [window._current_inspired_pressure_bar(depth) for depth in window.depths]
    )
    assert window.m_lines[0].getData()[1] != pytest.approx(combined_m_line)

    window.close()
    app.quit()


@pytest.mark.skipif(
    os.environ.get("QT_QPA_PLATFORM") != "offscreen",
    reason="Qt smoke test only runs when QT_QPA_PLATFORM=offscreen is set.",
)
def test_rate_slider_updates_depth_and_clamps_offscreen() -> None:
    pytest.importorskip("PyQt6")
    pytest.importorskip("pyqtgraph")

    from PyQt6 import QtWidgets

    from deco_visualizer.app import MAX_DEPTH_M, VisualizerWindow

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    window = VisualizerWindow()

    assert window.rate_slider.value() == 0
    assert window.current_rate_m_per_min == pytest.approx(0.0)
    assert window.trail_seconds_spin.value() == pytest.approx(10.0)

    now = 1000.0

    window.rate_slider.setValue(100)
    assert window.current_rate_m_per_min == pytest.approx(30.0)
    start = window.current_depth_m
    window._advance_simulation(1.0, now)
    assert window.current_depth_m > start

    window.rate_slider.setValue(-100)
    assert window.current_rate_m_per_min == pytest.approx(-18.0)
    start = window.current_depth_m
    window._advance_simulation(1.0, now + 1.0)
    assert window.current_depth_m < start

    window.rate_slider.setValue(-100)
    window._advance_simulation(60.0, now + 2.0)
    assert window.current_depth_m == pytest.approx(0.0)
    window.rate_slider.setValue(100)
    window._advance_simulation(60.0, now + 3.0)
    assert window.current_depth_m == pytest.approx(float(MAX_DEPTH_M))

    window.trail_seconds_spin.setValue(25.0)
    assert window.trail_seconds_spin.value() == pytest.approx(25.0)

    window.close()
    app.quit()


@pytest.mark.skipif(
    os.environ.get("QT_QPA_PLATFORM") != "offscreen",
    reason="Qt smoke test only runs when QT_QPA_PLATFORM=offscreen is set.",
)
def test_trail_alpha_fades_by_age_offscreen() -> None:
    pytest.importorskip("PyQt6")
    pytest.importorskip("pyqtgraph")

    from PyQt6 import QtWidgets

    from deco_visualizer.app import (
        MAX_TRAIL_ALPHA,
        MIN_TRAIL_ALPHA,
        TrailPoint,
        VisualizerWindow,
    )

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    window = VisualizerWindow()

    window.trail_seconds_spin.setValue(10.0)

    fresh = TrailPoint(1.0, 0.7, 0.0, 100.0)
    halfway = TrailPoint(1.0, 0.7, 0.0, 95.0)
    old = TrailPoint(1.0, 0.7, 0.0, 90.0)
    older_than_horizon = TrailPoint(1.0, 0.7, 0.0, 85.0)

    assert window._trail_segment_alpha(fresh, 100.0) == MAX_TRAIL_ALPHA
    assert window._trail_segment_alpha(halfway, 100.0) < MAX_TRAIL_ALPHA
    assert window._trail_segment_alpha(halfway, 100.0) > MIN_TRAIL_ALPHA
    assert window._trail_segment_alpha(old, 100.0) == MIN_TRAIL_ALPHA
    assert window._trail_segment_alpha(older_than_horizon, 100.0) == MIN_TRAIL_ALPHA
    assert window._trail_segment_pen(0, MAX_TRAIL_ALPHA).color().alpha() == MAX_TRAIL_ALPHA
    assert window._trail_segment_pen(0, MIN_TRAIL_ALPHA).color().alpha() == MIN_TRAIL_ALPHA
    assert window._trail_segment_pen(0, MAX_TRAIL_ALPHA).widthF() > window._trail_segment_pen(
        0,
        MIN_TRAIL_ALPHA,
    ).widthF()

    window.close()
    app.quit()


@pytest.mark.skipif(
    os.environ.get("QT_QPA_PLATFORM") != "offscreen",
    reason="Qt smoke test only runs when QT_QPA_PLATFORM=offscreen is set.",
)
def test_combined_view_shows_ceiling_region_offscreen() -> None:
    pytest.importorskip("PyQt6")
    pytest.importorskip("pyqtgraph")

    from PyQt6 import QtWidgets

    from deco_model.physics import Gas
    from deco_visualizer.app import VisualizerWindow

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    window = VisualizerWindow()

    assert not window.ceiling_region.isVisible()
    assert window.ceiling_label.text() == "clear"
    assert window.leading_compartment_index is None

    window.m_lines_checkbox.setChecked(False)

    assert all(not item.isVisible() for item in window.m_lines)

    initial_total = window.compartment_table.item(0, 4).text()
    initial_gf_percentages = window._compartment_gf_percentages()

    window.model.step(60.0, 30.0, Gas.air())
    window._update_plot()

    ceiling = window._ceiling_ambient_pressure_bar()
    surface = window._ambient_pressure_bar(0.0)
    ceilings = window.model.tolerated_ambient_pressure_bar()
    expected_leading = max(range(len(ceilings)), key=lambda index: ceilings[index])

    assert ceiling is not None
    assert ceiling > surface
    assert window.leading_compartment_index == expected_leading
    assert window.ceiling_region.isVisible()
    assert window.ceiling_region.getRegion() == pytest.approx((surface, ceiling))
    assert "bar" in window.ceiling_label.text()
    assert f"C{expected_leading + 1}" in window.ceiling_label.text()
    assert sum(item.isVisible() for item in window.m_lines) == 1
    assert window.m_lines[expected_leading].isVisible()
    assert window.point_items[expected_leading].data["size"][0] == pytest.approx(15.0)
    leading_item = window.compartment_table.item(expected_leading, 0)
    assert leading_item.background().color().name() == "#fff3cd"
    assert window.compartment_table.item(0, 4).text() != initial_total
    gf_percentages = window._compartment_gf_percentages()
    max_gf = max(gf_percentages)
    avg_gf = sum(gf_percentages) / len(gf_percentages)
    assert max(gf_percentages) > max(initial_gf_percentages)
    assert window.compartment_table.item(expected_leading, 5).text().endswith("%")
    assert window.gf_label.text() == f"max {max_gf:.0f}% / avg {avg_gf:.0f}%"
    assert window.compartment_table.item(expected_leading, 6).text() == (
        window._pressure_rate_text(
            window._compartment_display_states()[expected_leading]
        )
    )

    window.m_lines_checkbox.setChecked(True)

    assert all(item.isVisible() for item in window.m_lines)

    window.close()
    app.quit()


@pytest.mark.skipif(
    os.environ.get("QT_QPA_PLATFORM") != "offscreen",
    reason="Qt smoke test only runs when QT_QPA_PLATFORM=offscreen is set.",
)
def test_compartment_pressure_rates_show_loading_and_offgassing_offscreen() -> None:
    pytest.importorskip("PyQt6")
    pytest.importorskip("pyqtgraph")

    from PyQt6 import QtWidgets

    from deco_model.physics import Gas
    from deco_visualizer.app import AppConfig, VisualizerWindow

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    window = VisualizerWindow()

    window.current_depth_m = 30.0
    window._update_plot()

    air_rates = window._compartment_pressure_rates_bar_per_min()

    assert len(air_rates) == 16
    assert air_rates[0] > 0.0
    assert max(air_rates) > 0.0
    assert window.compartment_table.item(0, 6).text() == f"{air_rates[0]:+.3f}"

    start_pressures = window._current_tissue_pressures()
    window._advance_simulation(1.0, 1000.0)
    end_pressures = window._current_tissue_pressures()
    experimental_air_rates = [
        end - start for start, end in zip(start_pressures, end_pressures, strict=True)
    ]

    assert window.experimental_pressure_rates_bar_per_min == pytest.approx(
        experimental_air_rates
    )
    assert window.experimental_pressure_rates_bar_per_min[0] > 0.0
    assert window.compartment_table.item(0, 6).text() == (
        f"{window._compartment_pressure_rates_bar_per_min()[0]:+.3f}"
    )

    window.model.step(30.0, 30.0, Gas.air())
    window.current_depth_m = 6.0
    window.current_gas = Gas(o2=1.0, he=0.0)
    start_pressures = window._current_tissue_pressures()
    window._advance_simulation(1.0, 1001.0)
    end_pressures = window._current_tissue_pressures()

    oxygen_rates = window._compartment_pressure_rates_bar_per_min()
    experimental_oxygen_rates = [
        end - start for start, end in zip(start_pressures, end_pressures, strict=True)
    ]

    assert min(oxygen_rates) < 0.0
    assert oxygen_rates[0] < 0.0
    assert window.experimental_pressure_rates_bar_per_min == pytest.approx(
        experimental_oxygen_rates
    )
    assert window.experimental_pressure_rates_bar_per_min[0] < 0.0
    assert window.compartment_table.item(0, 6).text() == f"{oxygen_rates[0]:+.3f}"

    debug_window = VisualizerWindow(AppConfig(show_experimental_rates=True))
    debug_window.current_depth_m = 30.0
    debug_window._advance_simulation(1.0, 1000.0)
    debug_state = debug_window._compartment_display_states()[0]

    assert debug_window.compartment_table.item(0, 6).text() == (
        debug_window._pressure_rate_pair_text(
            debug_state.analytic_rate_bar_per_min,
            debug_state.experimental_rate_bar_per_min,
        )
    )

    debug_window.close()

    window.close()
    app.quit()


@pytest.mark.skipif(
    os.environ.get("QT_QPA_PLATFORM") != "offscreen",
    reason="Qt smoke test only runs when QT_QPA_PLATFORM=offscreen is set.",
)
def test_rate_slider_springs_fully_to_zero_offscreen() -> None:
    pytest.importorskip("PyQt6")
    pytest.importorskip("pyqtgraph")

    from PyQt6 import QtWidgets

    from deco_visualizer.app import VisualizerWindow

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    window = VisualizerWindow()

    window.rate_slider.setValue(100)
    for _ in range(10):
        window._spring_rate_slider()

    assert window.rate_slider.value() == 0
    assert window.current_rate_m_per_min == pytest.approx(0.0)

    window.close()
    app.quit()


@pytest.mark.skipif(
    os.environ.get("QT_QPA_PLATFORM") != "offscreen",
    reason="Qt smoke test only runs when QT_QPA_PLATFORM=offscreen is set.",
)
def test_escape_key_closes_window_offscreen() -> None:
    pytest.importorskip("PyQt6")
    pytest.importorskip("pyqtgraph")

    from PyQt6 import QtCore, QtGui, QtWidgets

    from deco_visualizer.app import VisualizerWindow

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    window = VisualizerWindow()
    window.show()

    event = QtGui.QKeyEvent(
        QtCore.QEvent.Type.KeyPress,
        QtCore.Qt.Key.Key_Escape,
        QtCore.Qt.KeyboardModifier.NoModifier,
    )
    window.keyPressEvent(event)

    assert not window.isVisible()

    window.close()
    app.quit()


@pytest.mark.skipif(
    os.environ.get("QT_QPA_PLATFORM") != "offscreen",
    reason="Qt smoke test only runs when QT_QPA_PLATFORM=offscreen is set.",
)
def test_trimix_controls_update_current_gas_offscreen() -> None:
    pytest.importorskip("PyQt6")
    pytest.importorskip("pyqtgraph")

    from PyQt6 import QtWidgets

    from deco_visualizer.app import VisualizerWindow

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    window = VisualizerWindow()

    window.o2_spin.setValue(18.0)
    window.he_spin.setValue(45.0)

    assert window.current_gas.o2 == pytest.approx(0.18)
    assert window.current_gas.he == pytest.approx(0.45)
    assert window.current_gas.n2 == pytest.approx(0.37)
    assert not hasattr(window, "gas_label")
    assert window.inspired_line.getData()[1][-1] == pytest.approx(
        window._inspired_n2_pressure_bar(window.depths[-1])
        + window._inspired_he_pressure_bar(window.depths[-1])
    )

    assert window.inspired_line.getData()[1][-1] > 0.0

    window.he_spin.setValue(90.0)

    assert window.current_gas.o2 + window.current_gas.he <= 1.0
    assert window.current_gas.n2 >= 0.0

    window.close()
    app.quit()


@pytest.mark.skipif(
    os.environ.get("QT_QPA_PLATFORM") != "offscreen",
    reason="Qt smoke test only runs when QT_QPA_PLATFORM=offscreen is set.",
)
def test_hypoxic_gas_shows_minimum_depth_line_offscreen() -> None:
    pytest.importorskip("PyQt6")
    pytest.importorskip("pyqtgraph")

    from PyQt6 import QtWidgets

    from deco_visualizer.app import VisualizerWindow

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    window = VisualizerWindow()

    window.o2_spin.setValue(10.0)

    assert window.current_gas.o2 == pytest.approx(0.10)
    assert window.min_gas_line.isVisible()
    assert window.min_gas_line.value() == pytest.approx(1.6)
    assert "Min:" in window.gas_limits_label.text()
    assert not window.mod_line.isVisible()
    assert not window.oxygen_toxicity_region.isVisible()

    window.close()
    app.quit()


@pytest.mark.skipif(
    os.environ.get("QT_QPA_PLATFORM") != "offscreen",
    reason="Qt smoke test only runs when QT_QPA_PLATFORM=offscreen is set.",
)
def test_typed_rate_is_held_and_slider_rate_springs_offscreen() -> None:
    pytest.importorskip("PyQt6")
    pytest.importorskip("pyqtgraph")

    from PyQt6 import QtWidgets

    from deco_visualizer.app import VisualizerWindow

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    window = VisualizerWindow()

    window.rate_spin.setValue(-9.0)
    for _ in range(10):
        window._spring_rate_slider()
    assert window.current_rate_m_per_min == pytest.approx(-9.0)

    window.rate_slider.setValue(50)
    for _ in range(10):
        window._spring_rate_slider()
    assert window.current_rate_m_per_min == pytest.approx(0.0)

    window.close()
    app.quit()


@pytest.mark.skipif(
    os.environ.get("QT_QPA_PLATFORM") != "offscreen",
    reason="Qt smoke test only runs when QT_QPA_PLATFORM=offscreen is set.",
)
def test_gas_without_oxygen_is_flagged_offscreen() -> None:
    pytest.importorskip("PyQt6")
    pytest.importorskip("pyqtgraph")

    from PyQt6 import QtWidgets

    from deco_visualizer.app import VisualizerWindow

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    window = VisualizerWindow()

    window.o2_spin.setValue(0.0)

    assert "Min: no O2" in window.gas_limits_label.text()
    assert "surface OK" not in window.gas_limits_label.text()

    window.close()
    app.quit()


@pytest.mark.skipif(
    os.environ.get("QT_QPA_PLATFORM") != "offscreen",
    reason="Qt smoke test only runs when QT_QPA_PLATFORM=offscreen is set.",
)
def test_trail_plot_items_do_not_grow_with_trail_length_offscreen() -> None:
    pytest.importorskip("PyQt6")
    pytest.importorskip("pyqtgraph")

    from PyQt6 import QtWidgets

    from deco_visualizer.app import TRAIL_ALPHA_BANDS, VisualizerWindow

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    window = VisualizerWindow()
    window.trail_seconds_spin.setValue(60.0)
    item_count = len(window.plot.plotItem.items)

    window.rate_spin.setValue(9.0)
    for tick in range(200):
        window._advance_simulation(0.05, 1000.0 + tick * 0.1)

    assert max(len(trail) for trail in window.trails) > TRAIL_ALPHA_BANDS
    assert len(window.plot.plotItem.items) == item_count
    assert all(len(items) == TRAIL_ALPHA_BANDS for items in window.trail_segment_items)

    window.close()
    app.quit()
