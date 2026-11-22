"""Figures for the presentation that aren't results: the network, the method and the validation.

    uv run scripts/slide_figures.py

Needs the 1-day Ryanair data (scripts/make_ryanair_data.py) and the validation tables from
scripts/validation_days.py. Saves PNGs in outputs/slides/, numbered by slide. The LH2 results
(slides 8 and 9) come from scripts/lh2_results.py. Colours and layout: altfuel.style.
"""

import numpy as np
import pandas as pd

from altfuel import plots, validation
from altfuel import style as s
from altfuel.data_layer import load_data
from altfuel.scenario_config import load_scenario
from altfuel.utils import OUTPUT_DIR

OUT = OUTPUT_DIR / "slides"
VALIDATION = OUTPUT_DIR / "ryanair"
BUBBLE = 14   # marker area per aircraft based at an airport (network map)
MONTHS = {"Sep": ("September 2025", s.GREY_INK, s.GREY_INK),   # name, dot colour, label colour
          "Jun": ("June 2025", s.APRICOT, s.APRICOT_INK)}


def ryanair_network():
    """Slide 1: every route Ryanair's kept aircraft flew on 17 Sep 2025. Bubble area =
    aircraft that start the day there (on the ground at 01:00 UTC). Kerosene today, so grey.
    The date and source go in the slide caption."""
    sc = load_scenario("ryanair_1d")
    data = load_data(sc.data_path)
    airports, legs = data.airports, data.legs
    real = pd.read_csv(sc.data_path / "real_rotations.csv").join(legs, on="leg_id")
    based = validation.aircraft_per_base(real, "aircraft")

    fig, ax = s.map_figure()
    pairs = legs[["origin", "destination"]].drop_duplicates()
    plots.straight_routes(ax, airports, zip(pairs.origin, pairs.destination), s.AXIS)
    # bubble area = aircraft based there; airports with none are small hollow dots, drawn only
    # where there's no bubble, so bubbles have no dot in the middle
    none = airports.index.difference(based.index)
    ax.scatter(airports.lon[none], airports.lat[none], s=12, facecolor="white", edgecolor=s.MUTED,
               lw=0.9, zorder=2)
    ax.scatter(airports.lon[based.index], airports.lat[based.index], s=based * BUBBLE, color=s.MUTED,
               alpha=0.75, edgecolor="white", lw=1, zorder=3)
    for station in based.index[:6]:
        ax.annotate(station, (airports.lon[station], airports.lat[station]), xytext=(9, 7),
                    textcoords="offset points", fontsize=12.5, color=s.TEXT, fontweight="semibold", zorder=4)
    plots.europe_map(ax, airports)

    # key under the map, so it hides no routes
    ax.plot([], [], color=s.AXIS, lw=2.5, label="Route flown")
    ax.scatter([], [], s=12, facecolor="white", edgecolor=s.MUTED, lw=0.9, label="No aircraft based")
    for n in [5, 15, 30]:   # say "aircraft" once so the sizes read on their own (no title)
        ax.scatter([], [], s=n * BUBBLE, color=s.MUTED, alpha=0.75, edgecolor="white",
                   label=f"{n} aircraft" if n == 5 else f"{n}")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.01), ncol=5, frameon=False,
              fontsize=12.5, handlelength=1.4, handletextpad=0.6, columnspacing=1.8, borderpad=0.8)
    s.save(fig, OUT / "1_ryanair_network.png", crop=True)


def validation_scatter():
    """Slide 7: aircraft based at each airport, Ryanair against the model, in every test
    (September and June 2025; single days and 4- and 7-day stretches). The overall result
    (model within 1% of Ryanair's aircraft) goes on the slide."""
    bases = pd.read_csv(VALIDATION / "validation_bases.csv")
    days = pd.read_csv(VALIDATION / "validation_days.csv")
    fig, ax = s.figure([0.15, 0.14, 0.8, 0.82], size=(7, 6.6))   # square: both axes count aircraft
    top = int(np.ceil(bases[["ryanair", "model"]].max().max() / 5) * 5) + 2
    ax.plot([0, top], [0, top], color=s.AXIS, lw=1.2, ls=(0, (3, 3)), zorder=1)
    # Most airports have the same counts in many tests, so dots sit on top of each other: nudge
    # September left and June right (by 0.25 of an aircraft) so both months stay visible
    for (month, (name, colour, ink)), nudge in zip(MONTHS.items(), [-0.25, 0.25]):
        b = bases[bases.month == month]
        ax.scatter(b.ryanair + nudge, b.model, s=34, color=colour, alpha=0.55, edgecolor="white",
                   lw=0.6, zorder=2)
    # direct labels instead of a legend: one line per month, with its number of tests
    for i, (month, (name, colour, ink)) in enumerate(MONTHS.items()):
        y = top * (0.94 - 0.07 * i)
        ax.scatter([top * 0.05], [y], s=60, color=colour, zorder=3)
        ax.text(top * 0.09, y, f"{name}: {(days.month == month).sum()} tests", va="center",
                fontsize=13.5, color=ink, fontweight="semibold")
    ax.set_xlim(0, top)
    ax.set_ylim(0, top)
    ax.set_xlabel("Aircraft based at each airport: Ryanair", labelpad=10)
    ax.set_ylabel("Aircraft based at each airport: model", labelpad=10)
    s.finish(ax, "both")
    s.save(fig, OUT / "7_validation.png")


def time_space_network():
    """Slide 6: a small time-space network. Each airport is a timeline; flights go between
    timelines; aircraft wait along them."""
    stations = {"Dublin": 2, "London": 1, "Madrid": 0}
    turn = 0.5
    aircraft = {s.SLATE: [("Dublin", "London", 6.0, 7.2), ("London", "Madrid", 8.0, 10.4),
                             ("Madrid", "London", 11.2, 13.6), ("London", "Dublin", 15.0, 16.2)],
                s.AXIS: [("Madrid", "Dublin", 7.0, 9.6), ("Dublin", "Madrid", 10.5, 13.1),
                         ("Madrid", "Dublin", 16.5, 19.1)]}

    fig, ax = s.figure([0.12, 0.25, 0.86, 0.72], size=(12, 4.8))
    for name, y in stations.items():
        ax.plot([5, 21], [y, y], color=s.GRID, lw=6, solid_capstyle="round", zorder=0)
        ax.text(4.8, y, name, ha="right", va="center", fontsize=14, color=s.TEXT)
    for colour, flights in aircraft.items():
        for o, d, dep, arr in flights:
            ax.annotate("", (arr, stations[d]), (dep, stations[o]),
                        arrowprops=dict(arrowstyle="-|>", color=colour, lw=2.5, shrinkA=0, shrinkB=0))
            ax.plot([arr, arr + turn], [stations[d]] * 2, color=s.APRICOT, lw=6, zorder=1)
        for (_, d, _, arr), (o, _, dep, _) in zip(flights, flights[1:]):
            ax.plot([arr + turn, dep], [stations[d]] * 2, color=colour, lw=2, ls=":", zorder=1)
        departures = [(dep, stations[o]) for o, _, dep, _ in flights]
        ax.scatter(*zip(*departures), s=40, color=colour, zorder=3)

    ax.plot([], [], color=s.SLATE, lw=2.5, label="Flight (aircraft 1)")
    ax.plot([], [], color=s.AXIS, lw=2.5, label="Flight (aircraft 2)")
    ax.plot([], [], color=s.APRICOT, lw=6, label="Turn (unload, refuel, board)")
    ax.plot([], [], color=s.MUTED, lw=2, ls=":", label="Waiting on the ground")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=4, frameon=False, fontsize=12.5)
    ax.set_xlim(4, 21.5)
    ax.set_ylim(-0.4, 2.3)
    ax.set_xticks(range(6, 22, 3), [f"{h:02d}:00" for h in range(6, 22, 3)])
    ax.set_xlabel("Time of day", labelpad=10)
    ax.set_yticks([])
    ax.spines["left"].set_visible(False)
    ax.tick_params(length=0, pad=8)
    s.save(fig, OUT / "6_time_space_network.png", crop=True)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    ryanair_network()
    time_space_network()
    validation_scatter()
    print(f"saved in {OUT}")
