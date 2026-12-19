"""Cross-check the C++ core against the Python engine.

The C++ tests run when the core has been built (cmake -S core -B core/build) or
when DECO_CORE_CLI points at a deco_cli binary. Otherwise they are skipped.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from deco_model.engine_profiles import ENGINE_PROFILES
from deco_model.model import TissueModel
from deco_model.physics import Gas
from deco_model.profiles import ProfileSegment, replay_profile

ROOT = Path(__file__).resolve().parents[1]
CLI_CANDIDATES = [ROOT / "core" / "build" / "deco_cli", ROOT / "core" / "build" / "deco_cli.exe"]

AIR = Gas(o2=0.21)
EAN50 = Gas(o2=0.50)
TX_18_45 = Gas(o2=0.18, he=0.45)

DIVES = {
    "air_30m_20min": [
        ProfileSegment(30.0, 1.5, AIR),
        ProfileSegment(30.0, 20.0, AIR),
        ProfileSegment(0.0, 3.0, AIR),
    ],
    "trimix_60m_with_switch": [
        ProfileSegment(60.0, 3.0, TX_18_45),
        ProfileSegment(60.0, 25.0, TX_18_45),
        ProfileSegment(21.0, 4.3, TX_18_45),
        ProfileSegment(21.0, 0.0, EAN50),
        ProfileSegment(21.0, 2.0, EAN50),
        ProfileSegment(0.0, 7.0, EAN50),
    ],
    "multilevel_fractional": [
        ProfileSegment(25.0, 1.25, AIR),
        ProfileSegment(25.0, 10.4, AIR),
        ProfileSegment(12.0, 1.7, AIR),
        ProfileSegment(12.0, 33.3, AIR),
        ProfileSegment(5.0, 0.9, AIR),
    ],
}


def _cli() -> Path | None:
    env = os.environ.get("DECO_CORE_CLI")
    if env:
        return Path(env)
    return next((path for path in CLI_CANDIDATES if path.exists()), None)


def test_generated_core_constants_are_up_to_date() -> None:
    result = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "gen_core_tables.py"), "--check"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("profile_id", sorted(ENGINE_PROFILES))
@pytest.mark.parametrize("table_id", ["", "zhl16b"])
@pytest.mark.parametrize("dive", sorted(DIVES))
def test_core_matches_python_engine(profile_id: str, table_id: str, dive: str) -> None:
    cli = _cli()
    if cli is None:
        pytest.skip("C++ core not built; see core/README.md")

    segments = DIVES[dive]
    script = [f"profile {profile_id}", "interval 1"]
    if table_id:
        script.append(f"table {table_id}")
    script += [
        f"segment {s.end_depth_m!r} {s.elapsed_min!r} {s.gas.o2!r} {s.gas.he!r}" for s in segments
    ]
    result = subprocess.run(
        [str(cli)], input="\n".join(script), capture_output=True, text=True, check=True
    )
    core = json.loads(result.stdout)

    from deco_model.buhlmann_tables import load_buhlmann_table

    model = TissueModel(
        profile=ENGINE_PROFILES[profile_id],
        table=load_buhlmann_table(table_id) if table_id else None,
    )
    python = replay_profile(segments, sample_interval_min=1.0, model=model)

    assert len(core["samples"]) == len(python)
    for c, p in zip(core["samples"], python, strict=True):
        assert c["time_min"] == pytest.approx(p.time_min, abs=1e-9)
        assert c["depth_m"] == pytest.approx(p.depth_m, abs=1e-9)
        assert c["n2_bar"] == pytest.approx(list(p.n2_pressures_bar), abs=1e-12)
        assert c["he_bar"] == pytest.approx(list(p.he_pressures_bar), abs=1e-12)
