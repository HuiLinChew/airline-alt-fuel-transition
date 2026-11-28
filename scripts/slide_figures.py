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
          "Jun": ("June 2025", s.APRICOT_INK, s.APRICOT_INK)}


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
                    textcoords="offset points", fontsize=19, color=s.TEXT, fontweight="semibold", zorder=4)
    plots.europe_map(ax, airports)

    # key under the map, so it hides no routes
    ax.plot([], [], color=s.AXIS, lw=2.5, label="Route flown")
    ax.scatter([], [], s=12, facecolor="white", edgecolor=s.MUTED, lw=0.9, label="No aircraft based")
    for n in [5, 15, 30]:   # say "aircraft" once so the sizes read on their own (no title)
        ax.scatter([], [], s=n * BUBBLE, color=s.MUTED, alpha=0.75, edgecolor="white",
                   label=f"{n} aircraft" if n == 5 else f"{n}")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.01), ncol=3, frameon=False,
              fontsize=19, handlelength=1.4, handletextpad=0.6, columnspacing=1.4, borderpad=0.8)
    s.save(fig, OUT / "1_ryanair_network.png", crop=True)


def validation_scatter():
    """Slide 7: aircraft based at each airport, Ryanair against the model, in every test
    (September and June 2025; single days and 4- and 7-day stretches). The overall result
    (model within 1% of Ryanair's aircraft) goes on the slide."""
    bases = pd.read_csv(VALIDATION / "validation_bases.csv")
    days = pd.read_csv(VALIDATION / "validation_days.csv")
    fig, ax = s.figure([0.17, 0.16, 0.78, 0.8], size=(5.3, 5.0))   # square: both axes count aircraft
    top = int(np.ceil(bases[["ryanair", "model"]].max().max() / 5) * 5) + 2
    ax.plot([0, top], [0, top], color=s.AXIS, lw=1.2, ls=(0, (3, 3)), zorder=1)
    # Most airports have the same counts in many tests, so dots sit on top of each other: nudge
    # September left and June right (by 0.25 of an aircraft) so both months stay visible
    for (month, (name, colour, ink)), nudge in zip(MONTHS.items(), [-0.25, 0.25]):
        # each (Ryanair, model) pair drawn once, solid: overlapping see-through dots looked
        # like a third, darker series
        b = bases[bases.month == month].drop_duplicates(["ryanair", "model"])
        ax.scatter(b.ryanair + nudge, b.model, s=42, color=colour, edgecolor="white", lw=0.6, zorder=2)
    # direct labels instead of a legend: one line per month, with its number of tests
    for i, (month, (name, colour, ink)) in enumerate(MONTHS.items()):
        y = top * (0.94 - 0.07 * i)
        ax.scatter([top * 0.05], [y], s=60, color=colour, zorder=3)
        ax.text(top * 0.09, y, f"{name}: {(days.month == month).sum()} tests", va="center",
                fontsize=15, color=ink, fontweight="semibold")
    ax.set_xlim(0, top)
    ax.set_ylim(0, top)
    ax.set_xlabel("Aircraft based at each airport: Ryanair", labelpad=10)
    ax.set_ylabel("Aircraft based at each airport: model", labelpad=10)
    s.finish(ax, "both")
    s.save(fig, OUT / "7_validation.png")


def arrow(ax, x0, y0, x1, y1, colour, ls="-"):
    """A flight: a line (solid or dashed) with a solid arrowhead at the end."""
    ax.plot([x0, x1], [y0, y1], color=colour, lw=2.5, ls=ls, solid_capstyle="butt", zorder=2)
    ax.annotate("", (x1, y1), (x1 - 0.02 * (x1 - x0), y1 - 0.02 * (y1 - y0)),
                arrowprops=dict(arrowstyle="-|>", color=colour, lw=2.5, shrinkA=0, shrinkB=0, mutation_scale=18))


def time_space_network(by_aircraft=True):
    """Slide 5: a small time-space network. Each airport is a timeline; flights go between
    timelines; aircraft wait along them. by_aircraft=False draws it as the optimiser sees it:
    flights and nodes only, no aircraft yet. True shows each aircraft's day (the rotations):
    two inks of the same weight (slate and brown, a colour no fuel uses), so neither looks
    less important."""
    stations = {"Dublin": 2, "London": 1, "Madrid": 0}
    turn = 0.5
    BROWN = "#7A4A2A"
    aircraft = [(s.SLATE, [("Dublin", "London", 6.0, 7.2), ("London", "Madrid", 8.0, 10.4),
                       ("Madrid", "London", 11.2, 13.6), ("London", "Dublin", 15.0, 16.2)]),
                (BROWN, [("Madrid", "Dublin", 7.0, 9.6), ("Dublin", "Madrid", 10.5, 13.1),
                          ("Madrid", "Dublin", 16.5, 19.1)])]

    fig, ax = s.figure([0.12, 0.31, 0.86, 0.68], size=(12, 4.8))
    for name, y in stations.items():
        ax.plot([5, 21], [y, y], color=s.GRID, lw=6, solid_capstyle="round", zorder=0)
        ax.text(4.8, y, name, ha="right", va="center", fontsize=21, color=s.TEXT)
    for colour, flights in aircraft:
        if not by_aircraft:
            colour = s.SLATE
        for o, d, dep, arr in flights:
            arrow(ax, dep, stations[o], arr, stations[d], colour)
            ax.plot([arr, arr + turn], [stations[d]] * 2, color=s.APRICOT, lw=6, zorder=1)
        departures = [(dep, stations[o]) for o, _, dep, _ in flights]
        ax.scatter(*zip(*departures), s=40, color=colour, zorder=3)
        if by_aircraft:
            for (_, d, _, arr), (o, _, dep, _) in zip(flights, flights[1:]):
                ax.plot([arr + turn, dep], [stations[d]] * 2, color=s.AXIS, lw=2, ls=":", zorder=1)
        else:
            # nodes: a departure, or an aircraft ready again (arrival + turn)
            ready = [(arr + turn, stations[d]) for _, d, _, arr in flights]
            ax.scatter(*zip(*ready), s=40, color="white", edgecolor=s.SLATE, lw=1.5, zorder=3)

    if not by_aircraft:
        # ground arcs: each node to the next one at the same airport, as network_builder does
        flights = [f for _, legs in aircraft for f in legs]
        for name, y in stations.items():
            times = sorted({dep for o, _, dep, _ in flights if o == name}
                           | {arr + turn for _, d, _, arr in flights if d == name})
            for t0, t1 in zip(times, times[1:]):
                ax.annotate("", (t1, y), (t0, y), arrowprops=dict(arrowstyle="-|>", color=s.AXIS, lw=1.2,
                                                                  shrinkA=5, shrinkB=5, mutation_scale=10))
        note = dict(fontsize=20, color=s.TEXT, arrowprops=dict(arrowstyle="-", color=s.MUTED, lw=0.8))
        ax.annotate("Node: a departure", (6.0, 2), (6.0, 2.5), ha="center", va="center", **note)
        ax.annotate("Node: aircraft ready (arrival + turn)", (16.7, 2), (16.7, 2.5), ha="center", va="center", **note)
        ax.text(15.05, -0.07, "Ground arc: wait", ha="center", va="top", fontsize=20, color=s.TEXT)
        ax.text(11.45, 1.45, "Flight arc", ha="left", va="center", fontsize=20, color=s.TEXT)

    if by_aircraft:
        ax.plot([], [], color=s.SLATE, lw=2.5, label="Aircraft 1")
        ax.plot([], [], color=BROWN, lw=2.5, label="Aircraft 2")
        ax.plot([], [], color=s.APRICOT, lw=6, label="Turn")
        ax.plot([], [], color=s.AXIS, lw=2, ls=":", label="Waiting")
    else:
        ax.plot([], [], color=s.SLATE, lw=2.5, label="Flight")
        ax.plot([], [], color=s.APRICOT, lw=6, label="Turn")
        ax.scatter([], [], s=40, color="white", edgecolor=s.SLATE, lw=1.5, label="Aircraft ready")
        ax.plot([], [], color=s.GRID, lw=6, label="Wait time")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.27), ncol=4, frameon=False, fontsize=20,
              columnspacing=1.2, handlelength=1.6)
    ax.set_xlim(4, 21.5)
    ax.set_ylim(-0.6, 2.65)   # the same in both versions, so the slide doesn't jump
    ax.set_xticks(range(6, 22, 3), [f"{h:02d}:00" for h in range(6, 22, 3)])
    ax.set_xlabel("Time of day", labelpad=10, fontsize=20)
    ax.set_yticks([])
    ax.spines["left"].set_visible(False)
    ax.tick_params(length=0, pad=8, labelsize=19)
    name = "6_time_space_network.png" if by_aircraft else "6_time_space_network_plain.png"
    s.save(fig, OUT / name)   # fixed frame: the two versions line up on the slide


def retiming_example():
    """Backup: re-timing. Each flight gets copies a few minutes later; the optimiser flies one.
    Here the 08:40 can't wait for the aircraft that lands at 08:30 (ready 09:00), so on time it
    needs a second aircraft; the +20 min copy lets one aircraft fly both."""
    h = lambda hh, mm: hh + mm / 60
    stations = {"Dublin": 1, "London": 0}
    fig, ax = s.figure([0.13, 0.3, 0.84, 0.68], size=(12, 4.8))
    for name, y in stations.items():
        ax.plot([h(7, 0), h(10, 30)], [y, y], color=s.GRID, lw=6, solid_capstyle="round", zorder=0)
        ax.text(h(6, 54), y, name, ha="right", va="center", fontsize=17, color=s.TEXT)

    arrow(ax, h(7, 20), 1, h(8, 30), 0, s.SLATE)                       # Dublin 07:20 -> London 08:30
    ax.scatter([h(7, 20)], [1], s=40, color=s.SLATE, zorder=3)
    ax.plot([h(8, 30), h(9, 0)], [0, 0], color=s.APRICOT, lw=6, zorder=1)
    flight = h(1, 10)
    for delay in (0, 10):                                               # copies it can't use
        dep = h(8, 40 + delay)
        ax.plot([dep, dep + flight], [0, 1], color=s.AXIS, lw=2, ls=(0, (3, 2)), zorder=1)
        ax.scatter([dep], [0], s=30, color=s.AXIS, zorder=3)
    arrow(ax, h(9, 0), 0, h(9, 0) + flight, 1, s.SLATE)                # the +20 copy, flown
    ax.scatter([h(9, 0)], [0], s=60, color="white", edgecolor=s.SLATE, lw=1.5, zorder=4)

    note = dict(fontsize=16, color=s.TEXT, arrowprops=dict(arrowstyle="-", color=s.MUTED, lw=0.8))
    ax.annotate("Lands 08:30, ready 09:00", (h(8, 45), 0), (h(8, 5), -0.45), ha="center", va="center", **note)
    ax.annotate("08:40 on time and 08:50 (+10): not ready, not used", (h(9, 47), 0.96), (h(8, 50), 1.32),
                ha="center", va="center", **note)
    ax.annotate("09:00 (+20): flown", (h(9, 0), 0), (h(9, 40), -0.45), ha="center", va="center", **note)

    ax.plot([], [], color=s.SLATE, lw=2.5, label="Flight flown")
    ax.plot([], [], color=s.AXIS, lw=2, ls=(0, (3, 2)), label="Copy not used")
    ax.plot([], [], color=s.APRICOT, lw=6, label="Turn")
    ax.scatter([], [], s=60, color="white", edgecolor=s.SLATE, lw=1.5, label="Aircraft ready")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=4, frameon=False, fontsize=15)
    ax.set_xlim(h(6, 30), h(10, 40))
    ax.set_ylim(-0.7, 1.45)
    ax.set_xticks([7, 8, 9, 10], ["07:00", "08:00", "09:00", "10:00"])
    ax.set_yticks([])
    ax.spines["left"].set_visible(False)
    ax.tick_params(length=0, pad=8, labelsize=15)
    s.save(fig, OUT / "backup_retiming.png")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    ryanair_network()
    time_space_network()
    time_space_network(by_aircraft=False)
    retiming_example()
    validation_scatter()
    print(f"saved in {OUT}")
