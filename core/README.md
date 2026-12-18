# deco-core

C++20 Bühlmann ZH-L16 engine shared by the web UI (as WebAssembly) and, later,
other front ends. It mirrors the Python `deco_model` package, which stays the
reference implementation while the core is built out.

## Layout

- `include/deco/` public headers: tables, engine profiles, physics, tissue model, profile replay
- `src/generated_constants.cpp` tables and engine profiles generated from the
  Python sources by `tools/gen_core_tables.py`; do not edit by hand
- `cli/deco_cli.cpp` replays a profile from stdin and prints JSON (used by the parity tests)
- `wasm/bindings.cpp` Embind bindings for the web UI
- `tests/core_tests.cpp` unit tests

## Build and test

```bash
cmake -S core -B core/build -DCMAKE_BUILD_TYPE=Release
cmake --build core/build -j
ctest --test-dir core/build --output-on-failure

# Compare every sample of several dives with the Python engine (1e-12 bar):
uv run pytest tests/test_core_parity.py
```

After changing a YAML table or `deco_model/engine_profiles.py`, regenerate the
constants with `uv run python tools/gen_core_tables.py`. A test fails if you forget.

## WebAssembly

With the [Emscripten SDK](https://emscripten.org/docs/getting_started/downloads.html) active:

```bash
cd web && npm run build:wasm
```
