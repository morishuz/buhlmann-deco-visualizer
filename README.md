# Bühlmann Visualizer

Interactive Bühlmann ZHL-16 tissue saturation visualizer.

This is an educational/research tool only. It is not validated dive-planning
software and must not be used to plan or execute dives.

![Deco Visualizer GUI](images/gui_screenshot.png)

## What it shows

- 16 Bühlmann ZHL-16 tissue compartments using loadable YAML model tables.
- Default `zhl16c` constants (ZH-L16C with compartment 1b). A `zhl16b` table
  is bundled for use from the `deco_model` API
  (`TissueModel(table=load_buhlmann_table("zhl16b"))`).
- Tables carry their published names. Subsurface ships the ZH-L16C constants
  but labels them "ZHL-16b"; `table_id_for_subsurface_label("ZHL-16b")` maps
  that label to `zhl16c`.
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

## Repository layout

- `src/deco_model`: Python reference engine (tables, engine profiles, tissue model)
- `src/deco_visualizer`: PyQt tissue visualizer
- `core/`: C++20 engine that mirrors `deco_model`, checked sample by sample
  against it ([core/README.md](core/README.md))
- `web/`: browser UI running the C++ core as WebAssembly ([web/README.md](web/README.md))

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

## Engine profiles

Environment and model choices live in an engine profile
(`deco_model.engine_profiles`), selected with `engine_profile` in `config.yaml`:

| Setting | `subsurface` (default) | `truthful` |
| --- | --- | --- |
| Table | `zhl16c` (Subsurface's "ZHL-16b") | `zhl16c` |
| Pressure per metre | 0.1 bar | 0.10003 bar (EN 13319, 1.020 kg/l) |
| O2 in breathed air | 20.9% | 20.95% |
| Inert fraction when tissues reset | 78.1% (start slightly undersaturated) | 79.05% (equilibrium) |
| Water vapour | 0.0627 bar | 0.0627 bar |
| GF low anchor (for the planner) | deepest ceiling of the dive | first stop |

The `subsurface` profile reproduces Subsurface's choices for comparison; the
`truthful` profile uses published constants and physically consistent choices.
Each difference is a separate field, so a single quirk can be switched on or off.

## Approximation notes

- surface pressure is 1.01325 bar and density is fixed per profile (no altitude
  or salinity setting yet)
- depth changes are treated as linear pressure ramps; a ramp that reaches the
  surface or 60 m part-way through a tick stops there for the rest of the tick
- ceilings use raw M-values (GF 100/100); gradient factors are not applied

The Bühlmann equations are isolated in `deco_model.model`; coefficient
tables live in `deco_model/tables/*.yaml`.
