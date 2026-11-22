"""Can the Ryanair validation fail? Rerun it with deliberately wrong settings.

    uv run scripts/ryanair_checks.py

With the right settings the model needs about as many aircraft as Ryanair used. If the test
has teeth, a wrong turn time or a day that has to repeat should miss clearly. Needs the
1-day and 4-day Ryanair data (scripts/make_ryanair_data.py). Saves outputs/ryanair/checks.csv.
"""

from dataclasses import replace

import pandas as pd

from altfuel import analysis, validation
from altfuel.scenario_config import load_scenario
from altfuel.utils import OUTPUT_DIR


def aircraft_needed(sc):
    """Aircraft the model needs, or the solver status if it can't fly the timetable at all."""
    k = analysis.run(sc).kpis
    return k["aircraft"] if k["status"] in analysis.SOLVED else k["status"]


def main():
    rows = []
    for name in ["ryanair_1d", "ryanair_4d"]:
        sc = load_scenario(name)
        real = validation.real_rotations(analysis.run(sc)).aircraft.nunique()
        checks = {"right settings (20-min turn)": sc}
        for turn in [15, 25, 30, 40]:
            checks[f"{turn}-min turn"] = replace(sc, aircraft_overrides={"KER-NB": {"turn_min": turn}})
        checks["nights anywhere"] = replace(sc, overnight_at_bases=False)
        checks["day has to repeat"] = replace(sc, repeat=True)
        for check, changed in checks.items():
            model = aircraft_needed(changed)
            rows.append({"stretch": name, "check": check, "ryanair": real, "model": model})
            print(f"{name}  {check:30s} Ryanair {real}  model {model}", flush=True)
    pd.DataFrame(rows).to_csv(OUTPUT_DIR / "ryanair" / "checks.csv", index=False)


if __name__ == "__main__":
    main()
