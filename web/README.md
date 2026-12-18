# Web UI

Browser front end for the C++ deco core, compiled to WebAssembly. It runs
entirely in the browser.

Current features:

- Engine profile (truthful or Subsurface-compatible), table and gradient factor
- Editable dive segments with presets
- Depth and ceiling chart, with the ceiling from a second profile overlaid for comparison
- Tissue pressure for all 16 compartments; hover to scrub through the dive and
  see each compartment's loading and the leading compartment at that moment

## Run

Needs Node 22 and an active [Emscripten SDK](https://emscripten.org/docs/getting_started/downloads.html).

```bash
cd web
npm install
npm run build:wasm   # builds core/ as WebAssembly into src/wasm/
npm run dev          # http://localhost:5173
npm run build        # static site in dist/
```

Research and teaching tool only: not validated dive-planning software.
