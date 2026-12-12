# Bühlmann Visualizer

Interactive Bühlmann ZHL-16 tissue saturation visualizer.

This is an educational/research tool only. It is not validated dive-planning
software and must not be used to plan or execute dives.

![Deco Visualizer GUI](images/gui_screenshot.png)

## What it shows

- 16 Bühlmann ZHL-16 tissue compartments using loadable YAML model tables.
- Default `zhl16b` constants. A second `zhl16c` table is bundled for use from
  the `deco_model` API (`TissueModel(table=load_buhlmann_table("zhl16c"))`);
  the app always uses the default table.
- Table names follow Subsurface, which this model was validated against.
  Subsurface calls the default constants "ZHL-16b", but many other references
  publish those N2 `a` values as ZHL-16C, and the bundled `zhl16c` values as
  ZHL-16B.
- Combined inert-gas pressure visualization, with N2/He tissue pressures shown
  in the compartment table.
- Ambient pressure on the x-axis and tissue inert-gas pressure in bar on the
  y-axis.
- A moving point for each compartment at the current ambient pressure.
- Faint trails for recent compartment movement.
- Inspired/equilibrium inert gas pressure line and supersaturation threshold.
- Bühlmann M-lines, leading-compartment highlighting, and a ceiling region.

The model starts at surface equilibrium. Changing ascent/descent rate changes
ambient pressure over time, while tissue compartments move toward the inspired
inert gas target according to their half-times.

## Run

```bash
uv sync --extra dev
uv run deco-visualizer
```

GUI settings live in `config.yaml`:

- `max_operating_po2_bar`: PO2 limit for the oxygen toxicity/MOD region
- `show_experimental_rates`: show finite-difference dP/min beside analytic dP/min

The app reads `config.yaml` from the current directory, or from the repository
root when started elsewhere.

Environment variables can still override these for one-off runs:
`DECO_VISUALIZER_MAX_PO2=1.6` and `DECO_VISUALIZER_DEBUG_RATES=1`.

If Qt cannot start on the current machine, the model tests can still be run:

```bash
uv run pytest
```

To also run the GUI smoke tests headless:

```bash
QT_QPA_PLATFORM=offscreen uv run pytest
uv run ruff check src tests
```

## Controls

- Drag the rate slider for a short burst: it springs back to zero when released.
- Type a rate in the m/min box to hold that rate until you change it.

## Approximation notes

The model intentionally keeps the environment simple:

- ambient pressure is `1.01325 + depth_m / 10.0` bar
- surface tissues initialize with actual air N2 fraction, `0.781`
- inspired open-circuit air nitrogen uses the non-O2/non-He inert remainder,
  so it uses `(ambient_pressure - 0.0627) * 0.791`
- depth changes are treated as linear pressure ramps; a ramp that reaches the
  surface or 60 m part-way through a tick stops there for the rest of the tick
- ceilings use raw M-values (GF 100/100); gradient factors are not applied

The Bühlmann equations are isolated in `deco_model.model`; coefficient
tables live in `deco_model/tables/*.yaml`.
