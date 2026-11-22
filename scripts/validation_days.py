"""Repeat the Ryanair validation on many days, in September and in June (peak summer).

    uv run scripts/validation_days.py path/to/folder/with/Flights/files

For each test (month file, first day, number of days) this builds the data the same way as
scripts/make_ryanair_data.py, into data/validation/<date>_<days>d/, runs the kerosene-only
model and compares it with Ryanair: aircraft needed overall, and aircraft based at each airport.
Saves outputs/ryanair/validation_days.csv (one row per test) and validation_bases.csv (one row
per airport per test), which slide_figures.py plots.
"""

import sys
from dataclasses import replace
from pathlib import Path

import pandas as pd

from altfuel import analysis, validation
from altfuel.scenario_config import load_scenario
from altfuel.utils import OUTPUT_DIR, ROOT

sys.path.insert(0, str(Path(__file__).parent))
import make_ryanair_data as make  # the data builder, a script in this folder

FILES = {"Sep": "Flights_20250901_20250930.csv", "Jun": "Flights_20250601_20250630.csv"}
# Wednesdays plus a Saturday in each month; the middle Wednesday also over 4 and 7 days
TESTS = [("Sep", "2025-09-17", 1), ("Sep", "2025-09-17", 4), ("Sep", "2025-09-17", 7),
         ("Sep", "2025-09-03", 1), ("Sep", "2025-09-10", 1), ("Sep", "2025-09-20", 1),
         ("Sep", "2025-09-24", 1),
         ("Jun", "2025-06-18", 1), ("Jun", "2025-06-18", 4), ("Jun", "2025-06-18", 7),
         ("Jun", "2025-06-04", 1), ("Jun", "2025-06-11", 1), ("Jun", "2025-06-21", 1),
         ("Jun", "2025-06-25", 1)]


def run_test(flights, airports, month, date, days):
    """Build one test's data, run the model, and compare it with Ryanair."""
    folder = ROOT / "data" / "validation" / f"{date}_{days}d"
    make.build(flights, airports, date, days, folder)
    sc = replace(load_scenario(f"ryanair_{days}d"), name=f"validation_{date}_{days}d",
                 data_dir=str(folder.relative_to(ROOT)))
    run = analysis.run(sc)
    real = validation.real_rotations(run)
    bases = pd.DataFrame({"ryanair": validation.aircraft_per_base(real, "aircraft"),
                          "model": validation.aircraft_per_base(run.rotations, "tail_id")})
    bases = bases.fillna(0).astype(int).rename_axis("airport").reset_index()
    test = {"month": month, "date": date, "days": days}
    total = {**test, "flights": len(run.data.legs),
             "ryanair": real.aircraft.nunique(), "model": run.kpis["aircraft"]}
    print(f"{date} {days}d: Ryanair {total['ryanair']}, model {total['model']}", flush=True)
    return total, bases.assign(**test)


def main():
    folder = Path(sys.argv[1])
    airports = make.load_airports()
    totals, bases = [], []
    for month, name in FILES.items():
        flights = make.load_flights(folder / name)
        for m, date, days in TESTS:
            if m == month:
                total, per_base = run_test(flights, airports, month, date, days)
                totals.append(total)
                bases.append(per_base)
    out = OUTPUT_DIR / "ryanair"
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(totals).to_csv(out / "validation_days.csv", index=False)
    pd.concat(bases).to_csv(out / "validation_bases.csv", index=False)


if __name__ == "__main__":
    main()
