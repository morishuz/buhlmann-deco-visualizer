# Bühlmann Visualizer

Interactive Bühlmann ZHL-16 tissue saturation visualizer.

This is an educational/research tool only. It is not validated dive-planning
software and must not be used to plan or execute dives.

![Deco Visualizer GUI](images/gui_screenshot.png)

## What it shows

- 16 Bühlmann ZHL-16 tissue compartments using loadable YAML model tables.
- Default `zhl16b` constants, plus a bundled `zhl16c` table for comparison.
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

Environment variables can still override these for one-off runs:
`DECO_VISUALIZER_MAX_PO2=1.6` and `DECO_VISUALIZER_DEBUG_RATES=1`.

If Qt cannot start on the current machine, the model tests can still be run:

```bash
uv run pytest
```

## Approximation notes

The model intentionally keeps the environment simple:

- ambient pressure is `1.01325 + depth_m / 10.0` bar
- surface tissues initialize with actual air N2 fraction, `0.781`
- inspired open-circuit air nitrogen uses the non-O2/non-He inert remainder,
  so it uses `(ambient_pressure - 0.0627) * 0.791`
- depth changes are treated as linear pressure ramps

The Bühlmann equations are isolated in `deco_model.model`; coefficient
tables live in `deco_model/tables/*.yaml`.
