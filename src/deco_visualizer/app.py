"""PyQt desktop app for the Bühlmann tissue saturation visualizer."""

from __future__ import annotations

from dataclasses import dataclass
from time import monotonic

try:  # pragma: no cover - import branch depends on installed Qt binding.
    from PyQt6 import QtCore, QtGui, QtWidgets
except ModuleNotFoundError:  # pragma: no cover
    try:
        from PyQt5 import QtCore, QtGui, QtWidgets
    except ModuleNotFoundError as exc:
        raise ModuleNotFoundError(
            "Install PyQt6 or PyQt5 to run the visualizer UI."
        ) from exc

import pyqtgraph as pg

from deco_model.model import TissueModel
from deco_model.buhlmann_tables import TissueCompartment
from deco_model.physics import (
    Gas,
    ambient_pressure_bar,
    inspired_inert_gas_pressures_bar,
)
from deco_visualizer.calculations import (
    CompartmentDisplayState,
    ceiling_state,
    compartment_display_states,
    compartment_gf_percent,
    compartment_gf_percentages,
    compartment_pressure_rate_bar_per_min,
    compartment_pressure_rates_bar_per_min,
    depth_from_ambient_pressure_bar,
    experimental_pressure_rates_bar_per_min,
    minimum_gas_ambient_pressure_bar,
    mod_ambient_pressure_bar,
    total_tissue_pressures_bar,
    zero_pressure_rates,
)
from deco_visualizer.config import (
    AppConfig,
)
from deco_visualizer.trails import (
    MAX_TRAIL_ALPHA,
    MIN_TRAIL_ALPHA,
    TRAIL_DISTANCE_THRESHOLD,
    TrailPoint,
    should_add_trail_point,
    trail_pressure,
    trail_segment_alpha,
)

MAX_DEPTH_M = 60
TICK_MS = 100
RATE_SLIDER_SCALE = 100
MAX_ASCENT_RATE_M_PER_MIN = 18.0
MAX_DESCENT_RATE_M_PER_MIN = 30.0
RATE_SPRING = 0.35
RATE_SPRING_DEADBAND = 3
DEFAULT_TRAIL_SECONDS = 10.0
MIN_TRAIL_WIDTH = 1.0
MAX_TRAIL_WIDTH = 3.4
BASE_COMPARTMENT_TABLE_HEADERS = ("C", "", "N2", "He", "Total", "GF%")
PRESSURE_RATE_HEADER = "dP/min"
DEBUG_PRESSURE_RATE_HEADER = "dP/min A/E"
READOUT_WIDTHS = {
    "elapsed": 78,
    "rate": 82,
    "depth": 136,
    "target": 68,
    "ceiling": 132,
    "gf": 106,
    "limits": 148,
}
COL_COMPARTMENT = 0
COL_COLOR = 1
COL_N2 = 2
COL_HE = 3
COL_TOTAL = 4
COL_GF = 5
COL_PRESSURE_RATE = 6
HORIZONTAL = getattr(QtCore.Qt, "Orientation", QtCore.Qt).Horizontal
NO_FOCUS = getattr(QtCore.Qt, "FocusPolicy", QtCore.Qt).NoFocus
ALIGN_CENTER = getattr(QtCore.Qt, "AlignmentFlag", QtCore.Qt).AlignCenter
NO_EDIT_TRIGGERS = getattr(
    QtWidgets.QAbstractItemView, "EditTrigger", QtWidgets.QAbstractItemView
).NoEditTriggers
NO_SELECTION = getattr(
    QtWidgets.QAbstractItemView, "SelectionMode", QtWidgets.QAbstractItemView
).NoSelection
RESIZE_TO_CONTENTS = getattr(
    QtWidgets.QHeaderView, "ResizeMode", QtWidgets.QHeaderView
).ResizeToContents


@dataclass(frozen=True)
class MetricReadoutSpec:
    key: str
    title: str
    row: int
    column: int


READOUT_SPECS = (
    MetricReadoutSpec("elapsed", "Sim", 0, 0),
    MetricReadoutSpec("rate", "Rate", 0, 1),
    MetricReadoutSpec("depth", "Depth", 0, 2),
    MetricReadoutSpec("target", "Target", 0, 3),
    MetricReadoutSpec("ceiling", "Ceiling", 1, 0),
    MetricReadoutSpec("gf", "GF", 1, 1),
    MetricReadoutSpec("limits", "Limits", 1, 2),
)


class VisualizerWindow(QtWidgets.QMainWindow):
    def __init__(self, config: AppConfig | None = None) -> None:
        super().__init__()
        self.setWindowTitle("Bühlmann Tissue Saturation Visualizer")
        self.resize(1180, 760)

        self.config = config or AppConfig.from_sources()
        self.model = TissueModel()
        self.compartments = self.model.compartments
        self.current_gas = Gas.air()
        self.current_depth_m = 0.0
        self.current_rate_m_per_min = 0.0
        self.leading_compartment_index: int | None = None
        self.ceiling_ambient_pressure_bar: float | None = None
        self.last_wall_time = monotonic()
        self.experimental_pressure_rates_bar_per_min = self._zero_pressure_rates()
        self.trails: list[list[TrailPoint]] = [[] for _ in self.compartments]

        self._build_ui()
        self._build_plot_items()
        self._reset_trails()
        self._update_plot()

        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self._on_tick)
        self.timer.start(TICK_MS)

    def keyPressEvent(self, event) -> None:
        key_escape = getattr(QtCore.Qt, "Key", QtCore.Qt).Key_Escape
        if event.key() == key_escape:
            self.close()
            return
        super().keyPressEvent(event)

    def _build_ui(self) -> None:
        central = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(central)
        layout.setContentsMargins(12, 12, 12, 10)
        layout.setSpacing(10)

        disclaimer = QtWidgets.QLabel(
            "Educational/research visualization only. Not validated dive-planning software."
        )
        disclaimer.setStyleSheet("color: #666;")

        self.plot = self._build_plot()
        self.compartment_table = self._build_compartment_table()
        content = QtWidgets.QHBoxLayout()
        content.setSpacing(10)
        content.addWidget(self.plot, stretch=1)
        content.addWidget(self.compartment_table)

        layout.addLayout(self._build_controls())
        layout.addLayout(self._build_readouts())
        layout.addLayout(content, stretch=1)
        layout.addWidget(disclaimer)
        self.setCentralWidget(central)

    def _build_controls(self) -> QtWidgets.QHBoxLayout:
        controls = QtWidgets.QHBoxLayout()
        controls.setSpacing(12)

        self._build_rate_controls()
        self.speed_combo = self._build_speed_combo()
        self.trail_seconds_spin = self._build_trail_seconds_spin()
        self.m_lines_checkbox = self._build_m_lines_checkbox()
        self.o2_spin = self._build_gas_fraction_spin("% O2", self.current_gas.o2)
        self.he_spin = self._build_gas_fraction_spin("% He", self.current_gas.he)
        self._update_gas_spin_limits()

        reset_button = QtWidgets.QPushButton("Reset")
        reset_button.clicked.connect(self._on_reset)

        controls.addWidget(QtWidgets.QLabel("Ascent / descent rate"))
        controls.addWidget(self.rate_slider, stretch=1)
        controls.addWidget(self.rate_spin)
        controls.addWidget(QtWidgets.QLabel("Speed"))
        controls.addWidget(self.speed_combo)
        controls.addWidget(QtWidgets.QLabel("Trace"))
        controls.addWidget(self.trail_seconds_spin)
        controls.addWidget(self.m_lines_checkbox)
        controls.addWidget(QtWidgets.QLabel("Gas"))
        controls.addWidget(self._build_gas_controls())
        controls.addWidget(reset_button)
        return controls

    def _build_rate_controls(self) -> None:
        self.rate_slider = QtWidgets.QSlider(HORIZONTAL)
        self.rate_slider.setRange(-RATE_SLIDER_SCALE, RATE_SLIDER_SCALE)
        self.rate_slider.setSingleStep(1)
        self.rate_slider.setPageStep(10)
        self.rate_slider.setValue(0)
        self.rate_slider.valueChanged.connect(self._on_rate_slider_changed)

        self.rate_spin = QtWidgets.QDoubleSpinBox()
        self.rate_spin.setRange(-MAX_ASCENT_RATE_M_PER_MIN, MAX_DESCENT_RATE_M_PER_MIN)
        self.rate_spin.setSingleStep(1.0)
        self.rate_spin.setSuffix(" m/min")
        self.rate_spin.valueChanged.connect(self._on_rate_spin_changed)

    def _build_speed_combo(self) -> QtWidgets.QComboBox:
        combo = QtWidgets.QComboBox()
        for label, multiplier in (
            ("Paused", 0.0),
            ("1x", 1.0),
            ("10x", 10.0),
            ("60x", 60.0),
            ("300x", 300.0),
        ):
            combo.addItem(label, multiplier)
        combo.setCurrentText("10x")
        return combo

    def _build_trail_seconds_spin(self) -> QtWidgets.QDoubleSpinBox:
        spin = QtWidgets.QDoubleSpinBox()
        spin.setRange(2.0, 60.0)
        spin.setSingleStep(1.0)
        spin.setSuffix(" s")
        spin.setValue(DEFAULT_TRAIL_SECONDS)
        spin.valueChanged.connect(self._on_trail_seconds_changed)
        return spin

    def _build_m_lines_checkbox(self) -> QtWidgets.QCheckBox:
        checkbox = QtWidgets.QCheckBox("M-lines")
        checkbox.setChecked(True)
        checkbox.stateChanged.connect(self._on_m_lines_toggled)
        return checkbox

    def _build_gas_fraction_spin(
        self,
        suffix: str,
        fraction: float,
    ) -> QtWidgets.QDoubleSpinBox:
        spin = QtWidgets.QDoubleSpinBox()
        spin.setRange(0.0, 100.0)
        spin.setSingleStep(1.0)
        spin.setDecimals(1)
        spin.setSuffix(suffix)
        spin.setValue(fraction * 100.0)
        spin.valueChanged.connect(self._on_gas_changed)
        return spin

    def _build_gas_controls(self) -> QtWidgets.QWidget:
        gas_controls = QtWidgets.QWidget()
        gas_layout = QtWidgets.QVBoxLayout(gas_controls)
        gas_layout.setContentsMargins(0, 0, 0, 0)
        gas_layout.setSpacing(4)
        gas_layout.addWidget(self.o2_spin)
        gas_layout.addWidget(self.he_spin)
        return gas_controls

    def _build_readouts(self) -> QtWidgets.QGridLayout:
        readouts = QtWidgets.QGridLayout()
        readouts.setHorizontalSpacing(14)
        readouts.setVerticalSpacing(3)
        self.readout_labels = {}
        for spec in READOUT_SPECS:
            self.readout_labels[spec.key] = self._add_metric_readout(
                readouts,
                spec.title,
                READOUT_WIDTHS[spec.key],
                spec.row,
                spec.column,
            )
        self.elapsed_label = self.readout_labels["elapsed"]
        self.rate_label = self.readout_labels["rate"]
        self.depth_label = self.readout_labels["depth"]
        self.target_label = self.readout_labels["target"]
        self.ceiling_label = self.readout_labels["ceiling"]
        self.gf_label = self.readout_labels["gf"]
        self.gas_limits_label = self.readout_labels["limits"]
        readouts.setColumnStretch(4, 1)
        return readouts

    def _build_plot(self) -> pg.PlotWidget:
        plot = pg.PlotWidget()
        plot.setBackground("w")
        plot.showGrid(x=True, y=True, alpha=0.22)
        plot.setLabel("bottom", "Ambient pressure", units="bar")
        plot.setLabel("left", "Combined inert gas tissue pressure", units="bar")
        plot.setXRange(
            self._ambient_pressure_bar(0.0),
            self._ambient_pressure_bar(MAX_DEPTH_M),
        )
        plot.setYRange(0, 9)
        plot.addLegend(offset=(10, 10))
        return plot

    def _add_metric_readout(
        self,
        layout: QtWidgets.QGridLayout,
        title: str,
        value_width: int,
        row: int,
        column: int,
    ) -> QtWidgets.QLabel:
        container = QtWidgets.QWidget()
        metric_layout = QtWidgets.QHBoxLayout(container)
        metric_layout.setContentsMargins(0, 0, 0, 0)
        metric_layout.setSpacing(3)

        title_label = QtWidgets.QLabel(title)
        title_font = title_label.font()
        title_font.setBold(True)
        title_label.setFont(title_font)
        title_label.setStyleSheet("color: #333;")

        value_label = QtWidgets.QLabel()
        value_label.setFixedWidth(value_width)
        value_label.setStyleSheet("color: #111;")

        metric_layout.addWidget(title_label)
        metric_layout.addWidget(value_label)
        layout.addWidget(container, row, column)
        return value_label

    def _build_compartment_table(self):
        table = QtWidgets.QTableWidget(
            len(self.compartments),
            len(self._compartment_table_headers()),
        )
        table.setHorizontalHeaderLabels(list(self._compartment_table_headers()))
        table.verticalHeader().setVisible(False)
        table.setEditTriggers(NO_EDIT_TRIGGERS)
        table.setSelectionMode(NO_SELECTION)
        table.setFocusPolicy(NO_FOCUS)
        table.setAlternatingRowColors(True)
        table.setMinimumWidth(300)
        table.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Maximum,
            QtWidgets.QSizePolicy.Policy.Expanding,
        )

        header = table.horizontalHeader()
        for column in range(table.columnCount()):
            header.setSectionResizeMode(column, RESIZE_TO_CONTENTS)
        header.setStretchLastSection(False)

        for row, compartment in enumerate(self.compartments):
            for col in range(table.columnCount()):
                item = QtWidgets.QTableWidgetItem("")
                item.setTextAlignment(ALIGN_CENTER)
                table.setItem(row, col, item)
            table.item(row, COL_COMPARTMENT).setText(f"C{compartment.index}")

        return table

    def _build_plot_items(self) -> None:
        self.depths = [float(depth) for depth in range(MAX_DEPTH_M + 1)]
        self.ambient_pressures = [
            self._ambient_pressure_bar(depth) for depth in self.depths
        ]
        self.palette = [
            pg.intColor(i, hues=len(self.compartments), values=1)
            for i in range(len(self.compartments))
        ]

        self.inspired_line = self.plot.plot(
            self.ambient_pressures,
            [self._current_inspired_pressure_bar(depth) for depth in self.depths],
            pen=pg.mkPen("#1f77b4", width=3),
            name="Inspired inert target",
        )
        supersaturation_pen = pg.mkPen("#111111", width=1.8)
        supersaturation_pen.setDashPattern([9, 7])
        self.supersaturation_line = self.plot.plot(
            self.ambient_pressures,
            self.ambient_pressures,
            pen=supersaturation_pen,
            name="Supersaturation threshold",
        )

        self.mod_line = pg.InfiniteLine(
            angle=90,
            movable=False,
            pen=pg.mkPen("#1f77b4", width=2),
        )
        self.min_gas_line = pg.InfiniteLine(
            angle=90,
            movable=False,
            pen=pg.mkPen("#2ca02c", width=2),
        )
        self.plot.addItem(self.mod_line)
        self.plot.addItem(self.min_gas_line)
        self.mod_line.setZValue(20)
        self.min_gas_line.setZValue(20)

        self.oxygen_toxicity_region = pg.LinearRegionItem(
            values=(
                self._ambient_pressure_bar(MAX_DEPTH_M),
                self._ambient_pressure_bar(MAX_DEPTH_M),
            ),
            orientation="vertical",
            movable=False,
            brush=pg.mkBrush(31, 119, 180, 35),
        )
        for line in self.oxygen_toxicity_region.lines:
            line.setPen(pg.mkPen(31, 119, 180, 0))
        self.oxygen_toxicity_region.setZValue(-20)
        self.oxygen_toxicity_region.setVisible(False)
        self.plot.addItem(self.oxygen_toxicity_region)
        self._update_gas_limit_lines()

        self.ceiling_region = pg.LinearRegionItem(
            values=(self._ambient_pressure_bar(0.0), self._ambient_pressure_bar(0.0)),
            orientation="vertical",
            movable=False,
            brush=pg.mkBrush(214, 39, 40, 40),
        )
        for line in self.ceiling_region.lines:
            line.setPen(pg.mkPen(214, 39, 40, 0))
        self.ceiling_region.setZValue(-30)
        self.ceiling_region.setVisible(False)
        self.plot.addItem(self.ceiling_region)

        self.m_lines = []
        for i, compartment in enumerate(self.compartments):
            color = self.palette[i]
            pressures = [
                self._m_value_bar(compartment, ambient_pressure)
                for ambient_pressure in self.ambient_pressures
            ]
            item = self.plot.plot(
                self.ambient_pressures,
                pressures,
                pen=pg.mkPen(color, width=1, alpha=70),
            )
            self.m_lines.append(item)
        self._update_legend_labels()

        self.trail_segment_items = []
        self.point_items = []
        for i, compartment in enumerate(self.compartments):
            color = self.palette[i]
            point = pg.ScatterPlotItem(
                size=10,
                brush=pg.mkBrush(color),
                pen=pg.mkPen("#222", width=0.6),
            )
            self.plot.addItem(point)
            self.trail_segment_items.append([])
            self.point_items.append(point)

    def _on_rate_slider_changed(self, value: int) -> None:
        self.current_rate_m_per_min = self._rate_from_slider_value(value)
        if abs(self.rate_spin.value() - self.current_rate_m_per_min) > 0.01:
            self.rate_spin.blockSignals(True)
            self.rate_spin.setValue(self.current_rate_m_per_min)
            self.rate_spin.blockSignals(False)

    def _on_rate_spin_changed(self, value: float) -> None:
        slider_value = self._slider_value_from_rate(float(value))
        if self.rate_slider.value() != slider_value:
            self.rate_slider.blockSignals(True)
            self.rate_slider.setValue(slider_value)
            self.rate_slider.blockSignals(False)
        self.current_rate_m_per_min = self._rate_from_slider_value(slider_value)

    def _on_trail_seconds_changed(self, _value: float) -> None:
        self._prune_trails(monotonic())
        self._update_plot()

    def _on_m_lines_toggled(self, _state: int) -> None:
        self._update_m_lines()

    def _on_gas_changed(self, _value: float) -> None:
        o2_fraction = self.o2_spin.value() / 100.0
        he_fraction = self.he_spin.value() / 100.0
        if o2_fraction + he_fraction > 1.0:
            sender = self.sender()
            if sender is self.o2_spin:
                he_fraction = 1.0 - o2_fraction
                self._set_spin_value_silently(self.he_spin, he_fraction * 100.0)
            else:
                o2_fraction = 1.0 - he_fraction
                self._set_spin_value_silently(self.o2_spin, o2_fraction * 100.0)
        self.current_gas = Gas(o2=o2_fraction, he=he_fraction)
        self._update_gas_spin_limits()
        self._update_gas_lines()
        self._update_m_lines()
        self._update_plot()

    def _on_reset(self) -> None:
        self.model.reset()
        self.current_depth_m = 0.0
        self.current_rate_m_per_min = 0.0
        self.experimental_pressure_rates_bar_per_min = self._zero_pressure_rates()
        self._set_rate_slider_value(0)
        self._reset_trails()
        self.last_wall_time = monotonic()
        self._update_plot()

    def _on_tick(self) -> None:
        now = monotonic()
        wall_elapsed_min = (now - self.last_wall_time) / 60.0
        self.last_wall_time = now

        multiplier = float(self.speed_combo.currentData())
        sim_elapsed_min = wall_elapsed_min * multiplier
        self._advance_simulation(sim_elapsed_min, now)

    def _advance_simulation(self, sim_elapsed_min: float, now: float) -> None:
        start_depth_m = self.current_depth_m
        end_depth_m = self._clamp_depth(
            start_depth_m + self.current_rate_m_per_min * sim_elapsed_min
        )
        start_pressures = self._current_tissue_pressures()
        self.model.step_depth_change(
            start_depth_m, end_depth_m, sim_elapsed_min, self.current_gas
        )
        self.experimental_pressure_rates_bar_per_min = (
            self._experimental_pressure_rates_bar_per_min(
                start_pressures,
                self._current_tissue_pressures(),
                sim_elapsed_min,
            )
        )
        self.current_depth_m = end_depth_m
        self._append_trails(now)
        self._spring_rate_slider()
        self._update_plot()

    def _reset_trails(self) -> None:
        now = monotonic()
        ambient = self._ambient_pressure_bar(self.current_depth_m)
        for trail, n2_pressure, he_pressure in zip(
            self.trails,
            self.model.n2_pressures_bar,
            self.model.he_pressures_bar,
            strict=True,
        ):
            trail.clear()
            trail.append(TrailPoint(ambient, n2_pressure, he_pressure, now))

    def _append_trails(self, now: float) -> None:
        ambient = self._ambient_pressure_bar(self.current_depth_m)
        for trail, n2_pressure, he_pressure in zip(
            self.trails,
            self.model.n2_pressures_bar,
            self.model.he_pressures_bar,
            strict=True,
        ):
            next_point = TrailPoint(ambient, n2_pressure, he_pressure, now)
            if self._should_add_trail_point(trail, next_point):
                trail.append(next_point)
        self._prune_trails(now)

    def _update_plot(self) -> None:
        depth = self.current_depth_m
        ambient = self._ambient_pressure_bar(depth)
        pressures = self._current_tissue_pressures()
        self._refresh_ceiling_state()
        self._update_m_lines()
        self._update_points_and_trails(ambient, pressures, monotonic())
        self._update_readouts(depth, ambient)
        self._update_ceiling_region()
        self._update_compartment_table()
        self._update_gf_readout()
        self.gas_limits_label.setText(self._gas_limits_text())

    def _update_points_and_trails(
        self,
        ambient_pressure_bar: float,
        pressures: list[float],
        now: float,
    ) -> None:
        for i, (trail, point, pressure) in enumerate(
            zip(self.trails, self.point_items, pressures, strict=True)
        ):
            self._update_trail_segments(i, trail, now)
            is_leading = i == self.leading_compartment_index
            point.setData(
                [
                    {
                        "pos": (ambient_pressure_bar, pressure),
                        "data": i,
                        "size": 15 if is_leading else 10,
                        "brush": pg.mkBrush(self.palette[i]),
                        "pen": pg.mkPen("#111", width=2.4 if is_leading else 0.6),
                    }
                ]
            )

    def _update_readouts(self, depth_m: float, ambient_pressure_bar: float) -> None:
        self.elapsed_label.setText(f"{self.model.elapsed_sim_min:.2f} min")
        self.rate_label.setText(f"{self.current_rate_m_per_min:+.1f} m/min")
        self.depth_label.setText(f"{depth_m:.1f} m / {ambient_pressure_bar:.2f} bar")
        self.target_label.setText(
            f"{self._current_inspired_pressure_bar(depth_m):.2f} bar"
        )

    def _ambient_pressure_bar(self, depth_m: float) -> float:
        return ambient_pressure_bar(
            depth_m,
            self.model.surface_pressure_bar,
            self.model.bar_per_meter,
        )

    def _rate_from_slider_value(self, value: int) -> float:
        fraction = value / RATE_SLIDER_SCALE
        if fraction >= 0.0:
            return fraction * MAX_DESCENT_RATE_M_PER_MIN
        return fraction * MAX_ASCENT_RATE_M_PER_MIN

    def _slider_value_from_rate(self, rate_m_per_min: float) -> int:
        if rate_m_per_min >= 0.0:
            fraction = rate_m_per_min / MAX_DESCENT_RATE_M_PER_MIN
        else:
            fraction = rate_m_per_min / MAX_ASCENT_RATE_M_PER_MIN
        return int(round(fraction * RATE_SLIDER_SCALE))

    def _set_rate_slider_value(self, value: int) -> None:
        if self.rate_slider.value() == value:
            return
        self.rate_slider.blockSignals(True)
        self.rate_slider.setValue(value)
        self.rate_slider.blockSignals(False)
        self.rate_spin.blockSignals(True)
        self.rate_spin.setValue(self._rate_from_slider_value(value))
        self.rate_spin.blockSignals(False)

    def _set_spin_value_silently(self, spin: QtWidgets.QDoubleSpinBox, value: float) -> None:
        spin.blockSignals(True)
        spin.setValue(value)
        spin.blockSignals(False)

    def _update_gas_spin_limits(self) -> None:
        self.o2_spin.setMaximum((1.0 - self.current_gas.he) * 100.0)
        self.he_spin.setMaximum((1.0 - self.current_gas.o2) * 100.0)

    def _update_gas_lines(self) -> None:
        self.inspired_line.setData(
            self.ambient_pressures,
            [self._current_inspired_pressure_bar(depth) for depth in self.depths],
        )
        self._update_gas_limit_lines()

    def _update_m_lines(self) -> None:
        show_m_lines = self.m_lines_checkbox.isChecked()
        for i, (item, compartment) in enumerate(
            zip(self.m_lines, self.compartments, strict=True)
        ):
            is_leading = i == self.leading_compartment_index
            item.setData(
                self.ambient_pressures,
                [
                    self._m_value_bar(compartment, ambient_pressure)
                    for ambient_pressure in self.ambient_pressures
                ],
            )
            item.setVisible(show_m_lines or is_leading)
            item.setPen(
                pg.mkPen(
                    self.palette[i],
                    width=3 if is_leading else 1,
                    alpha=235 if is_leading else 70,
                )
            )
            item.setZValue(10 if is_leading else 0)

    def _update_legend_labels(self) -> None:
        self._set_legend_label(self.inspired_line, self._inspired_label())

    def _set_legend_label(self, item, text: str) -> None:
        legend = self.plot.plotItem.legend
        if legend is None:
            return
        for sample, label in legend.items:
            if getattr(sample, "item", None) is item:
                label.setText(text)
                return

    def _update_gas_limit_lines(self) -> None:
        mod_ambient = self._mod_ambient_pressure_bar()
        min_ambient = self._minimum_gas_ambient_pressure_bar()
        self._set_vertical_line(self.mod_line, mod_ambient)
        self._update_oxygen_toxicity_region(mod_ambient)
        self._set_vertical_line(self.min_gas_line, min_ambient)

    def _update_oxygen_toxicity_region(self, mod_ambient_pressure: float | None) -> None:
        surface = self._ambient_pressure_bar(0.0)
        max_ambient = self._ambient_pressure_bar(MAX_DEPTH_M)
        visible = (
            mod_ambient_pressure is not None
            and surface <= mod_ambient_pressure < max_ambient
        )
        self.oxygen_toxicity_region.setVisible(visible)
        if visible:
            self.oxygen_toxicity_region.setRegion((mod_ambient_pressure, max_ambient))
        else:
            self.oxygen_toxicity_region.setRegion((max_ambient, max_ambient))

    def _update_ceiling_region(self) -> None:
        ceiling = self._ceiling_ambient_pressure_bar()
        surface = self._ambient_pressure_bar(0.0)
        max_ambient = self._ambient_pressure_bar(MAX_DEPTH_M)
        visible = (
            ceiling is not None
            and ceiling > surface
        )
        self.ceiling_region.setVisible(visible)
        if visible:
            self.ceiling_region.setRegion((surface, min(ceiling, max_ambient)))
        else:
            self.ceiling_region.setRegion((surface, surface))
        self.ceiling_label.setText(self._ceiling_text(ceiling))

    def _update_compartment_table(self) -> None:
        for row, state in enumerate(self._compartment_display_states()):
            color = QtGui.QColor(self.palette[row])
            self.compartment_table.item(row, COL_COLOR).setBackground(color)
            self.compartment_table.item(row, COL_N2).setText(
                f"{state.n2_pressure_bar:.2f}"
            )
            self.compartment_table.item(row, COL_HE).setText(
                f"{state.he_pressure_bar:.2f}"
            )
            self.compartment_table.item(row, COL_TOTAL).setText(
                f"{state.total_pressure_bar:.2f}"
            )
            self.compartment_table.item(row, COL_GF).setText(f"{state.gf_percent:.0f}%")
            self.compartment_table.item(row, COL_PRESSURE_RATE).setText(
                self._pressure_rate_text(state)
            )
            self._set_table_row_highlight(row, row == self.leading_compartment_index)

    def _set_table_row_highlight(self, row: int, highlighted: bool) -> None:
        background = (
            QtGui.QColor("#fff3cd")
            if highlighted
            else QtGui.QColor("transparent")
        )
        font = self.compartment_table.font()
        font.setBold(highlighted)
        for col in (
            COL_COMPARTMENT,
            COL_N2,
            COL_HE,
            COL_TOTAL,
            COL_GF,
            COL_PRESSURE_RATE,
        ):
            item = self.compartment_table.item(row, col)
            item.setBackground(background)
            item.setFont(font)
        self.compartment_table.item(row, COL_COLOR).setFont(font)

    def _update_gf_readout(self) -> None:
        gf_percentages = self._compartment_gf_percentages()
        max_gf = max(gf_percentages, default=0.0)
        avg_gf = sum(gf_percentages) / len(gf_percentages) if gf_percentages else 0.0
        self.gf_label.setText(f"max {max_gf:.0f}% / avg {avg_gf:.0f}%")

    def _set_vertical_line(self, line, ambient_pressure: float | None) -> None:
        visible = (
            ambient_pressure is not None
            and self._ambient_pressure_bar(0.0)
            <= ambient_pressure
            <= self._ambient_pressure_bar(MAX_DEPTH_M)
        )
        line.setVisible(visible)
        if visible:
            line.setValue(ambient_pressure)

    def _ceiling_ambient_pressure_bar(self) -> float | None:
        return self.ceiling_ambient_pressure_bar

    def _leading_compartment_index(self) -> int | None:
        return self.leading_compartment_index

    def _refresh_ceiling_state(self) -> None:
        state = ceiling_state(
            self.model.tolerated_ambient_pressure_bar(),
            self._ambient_pressure_bar(0.0),
        )
        self.ceiling_ambient_pressure_bar = state.ceiling_ambient_pressure_bar
        self.leading_compartment_index = state.leading_compartment_index

    def _ceiling_text(self, ceiling_ambient_pressure_bar: float | None) -> str:
        surface = self._ambient_pressure_bar(0.0)
        if ceiling_ambient_pressure_bar is None:
            return "--"
        if ceiling_ambient_pressure_bar <= surface:
            return "clear"
        compartment = ""
        if self.leading_compartment_index is not None:
            compartment = f", C{self.leading_compartment_index + 1}"
        return (
            f"{ceiling_ambient_pressure_bar:.2f} bar / "
            f"{self._depth_from_ambient_pressure_bar(ceiling_ambient_pressure_bar):.1f} m"
            f"{compartment}"
        )

    def _spring_rate_slider(self) -> None:
        if self.rate_slider.isSliderDown():
            return
        current = self.rate_slider.value()
        sprung = int(round((1.0 - RATE_SPRING) * current))
        if abs(sprung) <= RATE_SPRING_DEADBAND:
            sprung = 0
        self._set_rate_slider_value(sprung)
        self.current_rate_m_per_min = self._rate_from_slider_value(sprung)

    def _clamp_depth(self, depth_m: float) -> float:
        return max(0.0, min(float(MAX_DEPTH_M), depth_m))

    def _should_add_trail_point(self, trail: list[TrailPoint], point: TrailPoint) -> bool:
        return should_add_trail_point(trail, point, TRAIL_DISTANCE_THRESHOLD)

    def _prune_trails(self, now: float) -> None:
        horizon = self.trail_seconds_spin.value()
        for trail in self.trails:
            while len(trail) > 1 and now - trail[0].wall_time_sec > horizon:
                trail.pop(0)

    def _update_trail_segments(
        self,
        index: int,
        trail: list[TrailPoint],
        now: float,
    ) -> None:
        items = self.trail_segment_items[index]
        segment_count = max(0, len(trail) - 1)
        while len(items) < segment_count:
            item = self.plot.plot([], [])
            item.setZValue(-10)
            items.append(item)

        for segment_index, item in enumerate(items):
            if segment_index >= segment_count:
                item.setData([], [])
                continue
            start = trail[segment_index]
            end = trail[segment_index + 1]
            alpha = self._trail_segment_alpha(end, now)
            item.setData(
                [start.ambient_pressure_bar, end.ambient_pressure_bar],
                [self._trail_pressure(start), self._trail_pressure(end)],
                pen=self._trail_segment_pen(index, alpha),
            )

    def _trail_segment_alpha(self, point: TrailPoint, now: float) -> int:
        return trail_segment_alpha(point, now, self.trail_seconds_spin.value())

    def _trail_segment_pen(self, index: int, alpha: int):
        alpha_fraction = alpha / max(MAX_TRAIL_ALPHA, 1)
        color = QtGui.QColor(self.palette[index])
        color.setAlpha(alpha)
        width = MIN_TRAIL_WIDTH + (MAX_TRAIL_WIDTH - MIN_TRAIL_WIDTH) * alpha_fraction
        return pg.mkPen(color, width=width)

    def _current_tissue_pressures(self) -> list[float]:
        return total_tissue_pressures_bar(self.model)

    def _current_inspired_pressure_bar(self, depth_m: float) -> float:
        return (
            self._inspired_n2_pressure_bar(depth_m)
            + self._inspired_he_pressure_bar(depth_m)
        )

    def _trail_pressure(self, point: TrailPoint) -> float:
        return trail_pressure(point)

    def _m_value_bar(
        self,
        compartment: TissueCompartment,
        ambient_pressure_bar: float,
    ) -> float:
        n2_pressure, he_pressure = self._compartment_pressures_bar(compartment.index - 1)
        a, b = self.model.combined_ab(compartment, n2_pressure, he_pressure)
        return a + ambient_pressure_bar / b

    def _compartment_display_states(self) -> list[CompartmentDisplayState]:
        return compartment_display_states(
            model=self.model,
            compartments=self.compartments,
            ambient_pressure_bar=self._ambient_pressure_bar(self.current_depth_m),
            inspired_n2_pressure_bar=self._inspired_n2_pressure_bar(self.current_depth_m),
            inspired_he_pressure_bar=self._inspired_he_pressure_bar(self.current_depth_m),
            experimental_pressure_rates_bar_per_min=(
                self.experimental_pressure_rates_bar_per_min
            ),
        )

    def _compartment_pressures_bar(self, index: int) -> tuple[float, float]:
        return self.model.n2_pressures_bar[index], self.model.he_pressures_bar[index]

    def _compartment_gf_percentages(self) -> list[float]:
        return compartment_gf_percentages(
            self.model,
            self.compartments,
            self._ambient_pressure_bar(self.current_depth_m),
        )

    def _compartment_gf_percent(
        self,
        compartment: TissueCompartment,
        n2_pressure: float,
        he_pressure: float,
        ambient_pressure_bar: float,
    ) -> float:
        return compartment_gf_percent(
            self.model,
            compartment,
            n2_pressure,
            he_pressure,
            ambient_pressure_bar,
        )

    def _compartment_pressure_rates_bar_per_min(self) -> list[float]:
        return compartment_pressure_rates_bar_per_min(
            self.compartments,
            self.model.n2_pressures_bar,
            self.model.he_pressures_bar,
            self._inspired_n2_pressure_bar(self.current_depth_m),
            self._inspired_he_pressure_bar(self.current_depth_m),
        )

    def _compartment_pressure_rate_bar_per_min(
        self,
        compartment,
        n2_pressure: float,
        he_pressure: float,
        inspired_n2_pressure_bar: float,
        inspired_he_pressure_bar: float,
    ) -> float:
        return compartment_pressure_rate_bar_per_min(
            compartment,
            n2_pressure,
            he_pressure,
            inspired_n2_pressure_bar,
            inspired_he_pressure_bar,
        )

    def _experimental_pressure_rates_bar_per_min(
        self,
        start_pressures_bar: list[float],
        end_pressures_bar: list[float],
        elapsed_min: float,
    ) -> list[float]:
        return experimental_pressure_rates_bar_per_min(
            start_pressures_bar,
            end_pressures_bar,
            elapsed_min,
        )

    def _zero_pressure_rates(self) -> list[float]:
        return zero_pressure_rates(len(self.compartments))

    def _compartment_table_headers(self) -> tuple[str, ...]:
        pressure_rate_header = (
            DEBUG_PRESSURE_RATE_HEADER
            if self.config.show_experimental_rates
            else PRESSURE_RATE_HEADER
        )
        return (*BASE_COMPARTMENT_TABLE_HEADERS, pressure_rate_header)

    def _pressure_rate_text(self, state: CompartmentDisplayState) -> str:
        if self.config.show_experimental_rates:
            return self._pressure_rate_pair_text(
                state.analytic_rate_bar_per_min,
                state.experimental_rate_bar_per_min,
            )
        return f"{state.analytic_rate_bar_per_min:+.3f}"

    def _pressure_rate_pair_text(
        self,
        analytic_rate_bar_per_min: float,
        experimental_rate_bar_per_min: float,
    ) -> str:
        return f"{analytic_rate_bar_per_min:+.3f}/{experimental_rate_bar_per_min:+.3f}"

    def _inspired_label(self) -> str:
        return "Inspired inert target"

    def _inspired_n2_pressure_bar(self, depth_m: float) -> float:
        return self._inspired_inert_pressures_bar(depth_m)[0]

    def _inspired_he_pressure_bar(self, depth_m: float) -> float:
        return self._inspired_inert_pressures_bar(depth_m)[1]

    def _inspired_inert_pressures_bar(self, depth_m: float) -> tuple[float, float]:
        return inspired_inert_gas_pressures_bar(
            depth_m,
            self.current_gas,
            self.model.water_vapor_pressure_bar,
            self.model.surface_pressure_bar,
            self.model.bar_per_meter,
        )

    def _mod_ambient_pressure_bar(self) -> float | None:
        return mod_ambient_pressure_bar(
            self.current_gas,
            self.config.max_operating_po2_bar,
        )

    def _minimum_gas_ambient_pressure_bar(self) -> float | None:
        return minimum_gas_ambient_pressure_bar(
            self.current_gas,
            self.model.surface_pressure_bar,
        )

    def _depth_from_ambient_pressure_bar(self, pressure_bar: float) -> float:
        return depth_from_ambient_pressure_bar(
            pressure_bar,
            self.model.surface_pressure_bar,
            self.model.bar_per_meter,
        )

    def _gas_limits_text(self) -> str:
        mod_ambient = self._mod_ambient_pressure_bar()
        min_ambient = self._minimum_gas_ambient_pressure_bar()
        mod_text = "MOD: --"
        min_text = "Min: surface OK"
        if mod_ambient is not None:
            mod_text = f"MOD: {self._depth_from_ambient_pressure_bar(mod_ambient):.1f} m"
        if min_ambient is not None:
            min_text = f"Min: {self._depth_from_ambient_pressure_bar(min_ambient):.1f} m"
        return f"{mod_text} / {min_text}"


def main() -> int:
    app = QtWidgets.QApplication([])
    pg.setConfigOptions(antialias=True)
    window = VisualizerWindow(AppConfig.from_sources())
    window.show()
    exec_app = app.exec if hasattr(app, "exec") else app.exec_
    return exec_app()


if __name__ == "__main__":
    raise SystemExit(main())
