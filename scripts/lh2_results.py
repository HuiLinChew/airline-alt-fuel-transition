"""LH2 on the real Ryanair day: what it takes to switch, and what it does to cost and CO2.

    uv run scripts/lh2_results.py              run every case still missing, then draw the figures
    uv run scripts/lh2_results.py --plot-only  redraw from the saved tables

Needs the 1-day Ryanair data (scripts/make_ryanair_data.py). The first full run takes about
an hour (LH2 everywhere with re-timing takes a few minutes a case); saved cases aren't rerun.

Every case: the real day (17 Sep 2025), kerosene and LH2 aircraft (as many as wanted), nobody
aboard while LH2 is loaded (Al-Timimi), LH2 sold at the busiest n airports (most Ryanair
flights first), kerosene everywhere. Re-timing is free; only its cap limits it.

Three levers, each with a low, central and high setting:
                  carbon price   airports with LH2   re-timing
    low           150 $/t        20                  none
    central       200 $/t        40                  up to 10 min
    high          300 $/t        120                 up to 20 min

Tables (outputs/slides/):
  8_lh2_results.csv     airports x carbon price, and airports x re-timing at 200 $/t: share of
                        flights on LH2, CO2 cut, cost of flying, aircraft. Each case is compared
                        with all kerosene at the same carbon price and re-timing.
  8_lh2_per_flight.csv  each flight flown by a kerosene and by an LH2 aircraft (LH2 everywhere):
                        cost without the carbon price, CO2, and its break-even carbon price
  9_lh2_scenarios.csv   cost parts, CO2 and aircraft for the low, central and high scenarios,
                        and for all kerosene at each one's carbon price and re-timing
  9_lh2_routes.csv      flights per airport pair and fuel in each scenario (for the maps)
(8_lh2_per_flight and 9_lh2_routes are built from EUROCONTROL data and kept out of git.)

Figures (slides 8 and 9, plus a backup):
  8a  cost per km of kerosene and LH2 against the carbon price: where LH2 starts to pay
  8b  flights on LH2 against airports selling it (timetable as flown)
  8c  the same with re-timing, and where each scenario's levers sit
  9a  the airline's yearly cost in the central scenario, step by step from kerosene today
  9b  each scenario's CO2 cut against its rise in operating cost (no carbon tax)
  9c  maps of the low, central and high scenarios: which flights go LH2
  title_map_central  the central map without a key, for the title slide
  8_panel_*, 9_panel_*  the same results sized for two or three to a slide
  backup_airports_both_ends   8c plus the flights with LH2 at both ends (the most that could switch)

Costs are one September day x 365. Costs and CO2 are compared with kerosene as flown today
(no re-timing): re-timing is part of the LH2 plan, as the real timetable is set by things the
model doesn't see (slots, demand), so a free kerosene re-timing saving wouldn't be real.
"""

import sys
from dataclasses import replace

import numpy as np
import pandas as pd
from matplotlib.patches import Rectangle

from altfuel import analysis, plots
from altfuel import style as s
from altfuel.scenario_config import load_scenario
from altfuel.utils import OUTPUT_DIR

OUT = OUTPUT_DIR / "slides"
TABLE = OUT / "8_lh2_results.csv"
PER_FLIGHT = OUT / "8_lh2_per_flight.csv"
SCENARIOS = OUT / "9_lh2_scenarios.csv"
ROUTES = OUT / "9_lh2_routes.csv"
EXAMPLE = OUT / "4_example_day.csv"
AIRPORTS = [5, 10, 20, 30, 40, 60, 80, 120, 160, 208]      # 208 = every airport
CARBON_PRICES = [100, 150, 200, 250, 300]                   # $ per tonne CO2
FINE_PRICES = [125, 140, 145, 160, 175]                     # near the ~150 $/t threshold...
FINE_AIRPORTS = [20, 40, 208]                               # ...for these airport counts
RETIMING = [0, 10, 20]                                      # minutes later, at most
CENTRAL_PRICE = 200
LEVERS = {"low": (150, 20, 0), "central": (200, 40, 10), "high": (300, 120, 20)}
SEQUENTIAL = ["lh2", "ch4", "ch4_e"]                        # nobody aboard while refuelling
YEAR = 365


# ---------- Cases ----------

def busiest_airports():
    """The Ryanair day's airports, most flights first."""
    legs = pd.read_csv(load_scenario("ryanair_1d").data_path / "legs.csv")
    return list(pd.concat([legs.origin, legs.destination]).value_counts().index)


def scenario(airports=0, carbon_price=CENTRAL_PRICE, retiming=0, sequential=SEQUENTIAL):
    """The real day with LH2 at the busiest `airports` (0 = kerosene only)."""
    sc = replace(load_scenario("ryanair_1d"), carbon_price=carbon_price,
                 max_delay_min=retiming, delay_step_min=5, sequential_refuel=sequential,
                 solver={"time_limit_s": 600, "mip_gap": 0.0})
    if airports == 0:
        return sc
    return replace(sc, fleet={"KER-NB": 1000, "LH2-NB": 1000}, fuel_max_tier={"lh2": 0},
                   fuel_stations={"lh2": busiest_airports()[:airports]})


def flying_cost(k):
    """Fuel, crew, maintenance and aircraft: everything except the carbon price."""
    return k["operating_cost_usd"] - k["carbon_cost_usd"] + k["ownership_cost_usd"]


def compare(k, kerosene):
    """One case against its all-kerosene day."""
    saved_t = kerosene["co2_t"] - k["co2_t"]
    extra_usd = flying_cost(k) - flying_cost(kerosene)
    return {"lh2_flights": 100 * k["share_lh2"],
            "co2_cut": 100 * saved_t / kerosene["co2_t"],
            "flying_cost": 100 * extra_usd / flying_cost(kerosene),
            "abatement_cost": extra_usd / saved_t if saved_t > 0 else float("nan"),
            "aircraft": k["aircraft"], "aircraft_kerosene": kerosene["aircraft"],
            "flights_moved": k["legs_delayed"],
            "minutes_moved": k["total_delay_min"] / max(k["legs_delayed"], 1)}


def run_cases():
    """Every airports x carbon price and airports x re-timing case. Cases already in the
    saved table are kept; the table is saved after each new case."""
    cases = [(n, price, 0) for price in CARBON_PRICES for n in AIRPORTS]
    cases += [(n, price, 0) for price in FINE_PRICES for n in FINE_AIRPORTS]
    cases += [(n, CENTRAL_PRICE, minutes) for minutes in RETIMING for n in AIRPORTS]
    table = pd.read_csv(TABLE) if TABLE.exists() else pd.DataFrame()
    done = set(zip(table.airports, table.carbon_price, table.retiming)) if len(table) else set()
    baselines = {}
    for n, price, minutes in cases:
        if (n, price, minutes) in done:
            continue
        if (price, minutes) not in baselines:
            baselines[price, minutes] = analysis.run(scenario(0, price, minutes)).kpis
        k = analysis.run(scenario(n, price, minutes)).kpis
        row = {"airports": n, "carbon_price": price, "retiming": minutes,
               **compare(k, baselines[price, minutes])}
        table = pd.concat([table, pd.DataFrame([row])], ignore_index=True)
        table.round(2).to_csv(TABLE, index=False)
        done.add((n, price, minutes))
        print(row, flush=True)
    return table


def per_flight_costs():
    """Each flight on a kerosene and on an LH2 aircraft, with LH2 at every airport: cost
    without the carbon price (fuel, crew, maintenance, and aircraft ownership spread over the
    hours a kerosene aircraft flies a day), CO2, and the carbon price at which the two cost
    the same. No optimisation needed, only the costs the optimiser would start from."""
    sc = replace(scenario(len(busiest_airports())), carbon_price=0)
    data, _, _, perf, _, ownership = analysis.prepare(sc)
    kerosene_aircraft = pd.read_csv(SCENARIOS).set_index("case").aircraft["kerosene"]   # from run_scenarios
    hours = (data.legs.arr_min - data.legs.dep_min).sum() / 60 / kerosene_aircraft
    flights = data.legs[["distance_km"]].copy()
    for ac_type, fuel in [("KER-NB", "ker"), ("LH2-NB", "lh2")]:
        p = perf.loc[ac_type]
        flights[f"{fuel}_cost"] = (p.fuel_cost_usd + p.hourly_cost_usd
                                   + ownership[ac_type] / hours * p.block_min / 60)
        flights[f"{fuel}_co2"] = p.co2_t
    flights["lh2_in_range"] = perf.loc["LH2-NB"].in_range
    saved = flights.ker_co2 - flights.lh2_co2
    flights["breakeven"] = ((flights.lh2_cost - flights.ker_cost) / saved).where(flights.lh2_in_range)
    flights.round(3).to_csv(PER_FLIGHT)
    return flights


def cost_parts(run):
    """One run's yearly-cost ingredients (per day), CO2 and aircraft."""
    k = run.kpis
    return {"fuel": k["fuel_cost_usd"], "carbon": k["carbon_cost_usd"],
            "crew_maintenance": k["operating_cost_usd"] - k["fuel_cost_usd"] - k["carbon_cost_usd"],
            "aircraft_cost": k["ownership_cost_usd"], "co2_t": k["co2_t"],
            "aircraft": k["aircraft"], "lh2_aircraft": run.result.fleet_used.get("LH2-NB", 0),
            "lh2_flights": 100 * k["share_lh2"]}


def route_counts(run):
    """Flights on each airport pair, by fuel."""
    flights = run.flown.merge(run.data.legs[["origin", "destination"]], left_on="leg_id",
                              right_index=True)
    return flights.groupby(["origin", "destination", "fuel"]).size().rename("flights").reset_index()


def run_scenarios():
    """Kerosene today, then each scenario and the all-kerosene day at its carbon price and
    re-timing. Saves the cost parts (SCENARIOS) and each scenario's flights per route (ROUTES,
    for the maps). Several minutes, mostly the high scenario."""
    costs = [{"case": "kerosene", **cost_parts(analysis.run(scenario(0, 0)))}]
    routes = []
    for name, (price, n, minutes) in LEVERS.items():
        costs.append({"case": f"{name} kerosene", **cost_parts(analysis.run(scenario(0, price, minutes)))})
        run = analysis.run(scenario(n, price, minutes))
        costs.append({"case": name, **cost_parts(run)})
        routes.append(route_counts(run).assign(scenario=name))
        print(name, flush=True)
    costs, routes = pd.DataFrame(costs), pd.concat(routes)
    costs.to_csv(SCENARIOS, index=False)
    routes.to_csv(ROUTES, index=False)
    return costs, routes


def example_day():
    """Four aircraft's day in the central scenario, for the slide on the three parts: two on
    LH2 (one with a flight moved 10 min) and two on kerosene, each with 5 or 6 flights
    between 05:00 and 24:00 UTC."""
    _, n, minutes = LEVERS["central"]
    rotations = analysis.run(scenario(n, CENTRAL_PRICE, minutes)).rotations
    days = rotations.groupby("tail_id").agg(flights=("leg_id", "size"), moved=("delay_min", "max"),
                                            first=("dep_min", "min"), last=("arr_min", "max"))
    days = days[days.flights.between(5, 6) & (days["first"] >= 240) & (days["last"] <= 1380)]
    lh2, kerosene = days[days.index.str.startswith("LH2")], days[days.index.str.startswith("KER")]
    picks = [lh2[lh2.moved == 10].index[0], lh2[lh2.moved == 0].index[0]]
    picks += list(kerosene[kerosene.moved == 0].index[:2])
    day = rotations[rotations.tail_id.isin(picks)].copy()
    day["row"] = day.tail_id.map(picks.index)
    day.to_csv(EXAMPLE, index=False)
    return day


# ---------- Figures ----------

def lh2_line(table, minutes, price=CENTRAL_PRICE):
    """Flights on LH2 against airports, starting from none at no airports."""
    rows = table[(table.carbon_price == price) & (table.retiming == minutes)].sort_values("airports")
    return np.r_[0, rows.airports], np.r_[0, rows.lh2_flights]


def lh2_share(table, airports, minutes, price=CENTRAL_PRICE):
    """Flights on LH2 (%) in one case."""
    rows = table[(table.carbon_price == price) & (table.retiming == minutes) & (table.airports == airports)]
    return rows.lh2_flights.iloc[0]


def carbon_price_crossover(flights):
    """8a: cost per km of the flights LH2 can reach, kerosene against LH2, as the carbon
    price rises. LH2 burns no carbon (green hydrogen), so its line is flat."""
    fig, ax = s.figure(s.LINE_FRAME)
    ok = flights[flights.lh2_in_range]
    km = ok.distance_km.sum()
    price = np.arange(301)
    kerosene = (ok.ker_cost.sum() + price * ok.ker_co2.sum()) / km
    lh2 = (ok.lh2_cost.sum() + price * ok.lh2_co2.sum()) / km
    even = (ok.lh2_cost.sum() - ok.ker_cost.sum()) / (ok.ker_co2.sum() - ok.lh2_co2.sum())
    cheaper = price >= even

    ax.fill_between(price[cheaper], lh2[cheaper], kerosene[cheaper], color=s.BLUE_TINT, lw=0, zorder=1)
    ax.plot(price, kerosene, color=s.GREY, lw=3, zorder=3, solid_capstyle="round")
    ax.plot(price, lh2, color=s.BLUE, lw=3, zorder=3, solid_capstyle="round")
    ax.text(305, kerosene[-1], "Kerosene", color=s.GREY_INK, fontsize=14, fontweight="semibold", va="center")
    ax.text(305, lh2[-1], "LH₂", color=s.BLUE_INK, fontsize=14, fontweight="semibold", va="center")
    # label in the middle of the shaded triangle
    ax.text((even + 600) / 3 + 8, (2 * lh2[-1] + kerosene[-1]) / 3, "LH₂ cheaper",
            color=s.BLUE_INK, fontsize=14, ha="center", va="center")

    y_even = np.interp(even, price, lh2)
    ax.scatter([even], [y_even], s=70, color=s.TEXT, zorder=6)
    ax.text(even - 6, y_even + 0.25, f"Break-even ≈ {even:.0f} $/t", ha="right", va="bottom",
            fontsize=13.5, color=s.TEXT)

    # how much cheaper LH2 is at the central price
    gap = 100 * (1 - lh2[CENTRAL_PRICE] / kerosene[CENTRAL_PRICE])
    ax.annotate("", xy=(CENTRAL_PRICE, kerosene[CENTRAL_PRICE]), xytext=(CENTRAL_PRICE, lh2[CENTRAL_PRICE]),
                arrowprops=dict(arrowstyle="<->", color=s.BLUE_INK, lw=1.3, shrinkA=6, shrinkB=0))
    ax.text(CENTRAL_PRICE + 4, (lh2[CENTRAL_PRICE] + kerosene[CENTRAL_PRICE]) / 2, f"−{gap:.0f}%",
            fontsize=13, color=s.BLUE_INK, va="center", fontweight="semibold")

    # the three scenarios' carbon prices
    for name, (x, _, _) in LEVERS.items():
        ax.axvline(x, color=s.GUIDE, lw=1, ls=(0, (2, 3)), zorder=2)
        central = name == "central"
        ax.text(x, 14.55, name.capitalize(), ha="right" if x == 300 else "center", fontsize=12.5,
                color=s.BLUE_INK if central else s.MUTED, fontweight="semibold" if central else "normal")

    ax.set_xlim(0, 300)
    ax.set_ylim(8, 14.5)
    ax.set_xticks(range(0, 301, 50))
    ax.set_xlabel("Carbon price ($ per tonne CO₂)", labelpad=10)
    ax.set_ylabel("Cost per km flown, incl. carbon price ($)", labelpad=10)
    s.finish(ax)
    s.save(fig, OUT / "8a_carbon_price.png")


def airports_figure(table, name, with_delays=False, both_ends=False):
    """8b/8c: flights on LH2 against airports selling it, at 200 $/t. With delays, the lines
    for up to 10 and 20 min of re-timing and where each scenario's levers sit (on the 200 $/t
    curves). Both figures share one plot area so 8c lays exactly over 8b on the slide."""
    fig, ax = s.figure(s.LINE_FRAME)
    x0, y0 = lh2_line(table, 0)
    if both_ends:
        folder = load_scenario("ryanair_1d").data_path
        legs = pd.read_csv(folder / "legs.csv")
        lh2_range = pd.read_csv(folder / "aircraft_types.csv").set_index("type").range_km["LH2-NB"]
        busiest = busiest_airports()
        share = [0] + [100 * (legs.origin.isin(busiest[:n]) & legs.destination.isin(busiest[:n])
                              & (legs.distance_km <= lh2_range)).mean() for n in AIRPORTS]
        ax.plot([0, *AIRPORTS], share, color=s.AXIS, lw=2, ls=(0, (2, 2.5)), zorder=2)
        ax.text(84, 77, "Flights with LH₂ at both ends\n(the most that could switch)", ha="right",
                va="bottom", fontsize=13, color=s.MUTED, linespacing=1.2)
    if with_delays:
        x10, y10 = lh2_line(table, 10)
        x20, y20 = lh2_line(table, 20)
        ax.fill_between(x0, y0, y20, color=s.BLUE_TINT, lw=0, zorder=1)
        ax.plot(x20, y20, color=s.BLUE_DARK, lw=3, zorder=3, solid_capstyle="round")
        ax.plot(x10, y10, color=s.BLUE_MID, lw=3, zorder=3, solid_capstyle="round")
        ax.text(213, y20[-1] + 1.5, "≤ 20 min delay", color=s.BLUE_DARK, fontsize=14, va="center",
                fontweight="semibold")
        ax.text(213, y10[-1] - 1.5, "≤ 10 min delay", color=s.BLUE_MID, fontsize=14, va="center",
                fontweight="semibold")
    ax.plot(x0, y0, color=s.BLUE, lw=3, zorder=3, solid_capstyle="round")
    ax.text(213, y0[-1], "No delay", color=s.BLUE_LABEL, fontsize=14, va="center", fontweight="semibold")

    if with_delays:
        # label offsets (airports, % of flights) and alignment, placed by eye
        for scenario_name, colour, dx, dy in [("low", s.BLUE_INK, 4, -5), ("central", s.BLUE_MID, 4, -6),
                                              ("high", s.BLUE_DARK, 4, -8.5)]:
            _, n, minutes = LEVERS[scenario_name]
            y = lh2_share(table, n, minutes)
            s.ring(ax, n, y, colour)
            ax.text(n + dx, y + dy, scenario_name.capitalize(), fontsize=13.5, color=s.TEXT,
                    fontweight="semibold" if scenario_name == "central" else "normal")
    else:
        y = lh2_share(table, 40, 0)
        s.ring(ax, 40, y)
        ax.text(44, y - 6, f"40 airports: {y:.0f}%", fontsize=13.5, color=s.TEXT)

    ax.set_xlim(0, 208)
    ax.set_ylim(0, 100)
    ax.set_xticks([0, 25, 50, 75, 100, 125, 150, 175, 208],
                  ["0", "25", "50", "75", "100", "125", "150", "175", "All (208)"])
    ax.set_yticks(range(0, 101, 20), [f"{v}%" for v in range(0, 101, 20)])
    ax.set_xlabel("Airports selling LH₂ (busiest first)", labelpad=10)
    ax.set_ylabel("Flights flown on LH₂", labelpad=10)
    s.finish(ax)
    s.save(fig, OUT / f"{name}.png")


def total_cost(q):
    """Yearly cost of one scenario row ($bn): fuel, carbon, crew, maintenance and aircraft."""
    return (q.fuel + q.carbon + q.crew_maintenance + q.aircraft_cost) * YEAR / 1e9


def cost_waterfall(scenarios):
    """9a: the airline's yearly cost in the central scenario, from kerosene today."""
    k0, kk, c = scenarios.loc["kerosene"], scenarios.loc["central kerosene"], scenarios.loc["central"]
    bn = YEAR / 1e9
    today = total_cost(k0)
    taxed = today + kk.carbon * bn
    steps = [("Kerosene\ntoday", today, "total"),
             ("Carbon\nprice", kk.carbon * bn, "step"),
             ("Kerosene +\ncarbon price", taxed, "total"),
             ("LH₂ fuel", (c.fuel - k0.fuel) * bn, "step"),
             ("LH₂\naircraft", (c.aircraft_cost - k0.aircraft_cost) * bn, "step"),
             ("Carbon price\navoided", (c.carbon - kk.carbon) * bn, "step"),
             ("With LH₂", total_cost(c), "total")]

    fig, ax = s.figure(s.BAR_FRAME)
    level = 0
    for i, (_, value, kind) in enumerate(steps):
        if kind == "total":
            colour, ink = (s.BLUE, s.BLUE_INK) if i == len(steps) - 1 else (s.GREY, s.GREY_INK)
            ax.bar(i, value, color=colour, width=0.62)
            ax.text(i, value + 0.12, f"{value:.1f}", ha="center", fontsize=15, fontweight="semibold", color=ink)
            level = value
        else:
            colour, ink = (s.ROSE, s.ROSE_INK) if value > 0 else (s.GREEN, s.GREEN_INK)
            ax.bar(i, abs(value), bottom=min(level, level + value), color=colour, width=0.62)
            ax.text(i, level + max(value, 0) + 0.12, f"{value:+.2f}".replace("-", "−"), ha="center",
                    fontsize=14, color=ink, fontweight="semibold")
            level += value
        if i < len(steps) - 1:   # dotted line from the top of each bar to the next
            ax.plot([i + 0.31, i + 0.69], [level, level], color=s.AXIS, lw=1, ls=(0, (2, 2)))
    ax.set_xticks(range(len(steps)), [step[0] for step in steps], fontsize=13)
    ax.set_xlim(-0.5, len(steps) - 0.5)
    ax.set_ylim(12, 19.3)
    ax.set_ylabel("Airline's cost ($bn per year)", labelpad=10)
    s.finish(ax)
    s.save(fig, OUT / "9a_cost_waterfall.png")


def cost_vs_co2(scenarios):
    """9b: each scenario's CO2 cut against its rise in operating cost, leaving the carbon
    tax out (fuel and aircraft only), both against kerosene today. The slope is the cost
    per tonne of CO2 saved."""
    fig, ax = s.figure(s.BAR_FRAME)
    k0 = scenarios.loc["kerosene"]
    today = (k0.fuel + k0.crew_maintenance + k0.aircraft_cost) * YEAR   # no carbon tax
    points = []
    for name in LEVERS:
        q = scenarios.loc[name]
        extra = ((q.fuel - k0.fuel) + (q.aircraft_cost - k0.aircraft_cost)) * YEAR
        saved = (k0.co2_t - q.co2_t) * YEAR
        points.append((name.capitalize(), 100 * saved / (k0.co2_t * YEAR), 100 * extra / today, extra / saved))

    slope = np.mean([cost / cut for _, cut, cost, _ in points])
    ax.plot([0, 100], [0, 100 * slope], color=s.AXIS, lw=1.5, ls=(0, (3, 3)), zorder=2)
    per_tonne = np.mean([p for *_, p in points])
    ax.text(47, 47 * slope + 0.6, f"≈ {per_tonne:.0f} $ per tonne CO₂", ha="right", va="bottom",
            fontsize=13, color=s.MUTED)
    # labels on the open side of the line, placed by eye: (dx, dy, alignment)
    place = {"Low": (2.5, -0.45, "left"), "Central": (2.5, -0.9, "left"), "High": (-2.5, 0.9, "right")}
    for name, cut, cost, _ in points:
        s.ring(ax, cut, cost)
        dx, dy, ha = place[name]
        ax.text(cut + dx, cost + dy, f"{name}: −{cut:.0f}% CO₂, +{cost:.1f}% cost", ha=ha, va="center",
                fontsize=13.5, color=s.TEXT, fontweight="semibold" if name == "Central" else "normal")
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 18)
    ax.set_xticks(range(0, 101, 25), [f"{v}%" for v in range(0, 101, 25)])
    ax.set_yticks(range(0, 19, 3), [f"{v}%" for v in range(0, 19, 3)])
    ax.set_xlabel("Reduction in CO₂ emissions", labelpad=10)
    ax.set_ylabel("Increase in operating cost (no carbon tax)", labelpad=10)
    s.finish(ax, "both")
    s.save(fig, OUT / "9b_cost_vs_co2.png")


def scenario_map(routes, name, with_key=True):
    """9c: which routes go LH2 in one scenario. Blue = most flights on the route are LH2,
    grey = most are kerosene, rings = airports selling LH2. Same frame as the network map on
    slide 1. The scenario's settings and its share of flights on LH2 go in the slide caption;
    with_key=False drops the key too (title slide)."""
    _, n, _ = LEVERS[name]
    airports = pd.read_csv(load_scenario("ryanair_1d").data_path / "airports.csv").set_index("station")
    routes = routes[routes.scenario == name]
    fig, ax = s.map_figure()
    # one line per airport pair (both directions), blue if most of its flights are on LH2
    pair = [tuple(sorted(od)) for od in zip(routes.origin, routes.destination)]
    flights = routes.assign(pair=pair).pivot_table(index="pair", columns="fuel", values="flights",
                                                   aggfunc="sum", fill_value=0)
    mostly_lh2 = flights.get("lh2", 0) > flights.get("kerosene", 0)
    plots.straight_routes(ax, airports, flights.index[~mostly_lh2], s.ROUTE_GREY)
    plots.straight_routes(ax, airports, flights.index[mostly_lh2], s.BLUE, lw=0.7, alpha=0.8, zorder=2)
    lh2 = busiest_airports()[:n]
    ax.scatter(airports.lon, airports.lat, s=6, color=s.MUTED, zorder=3)
    ax.scatter(airports.lon[lh2], airports.lat[lh2], s=55, facecolor="white", edgecolor=s.BLUE_INK,
               lw=1.8, zorder=4)
    plots.europe_map(ax, airports)

    if with_key:   # under the map, so it hides no routes
        ax.plot([], [], color=s.BLUE, lw=2.5, label="LH₂ route")
        ax.plot([], [], color=s.ROUTE_GREY, lw=2.5, label="Kerosene route")
        ax.scatter([], [], s=55, facecolor="white", edgecolor=s.BLUE_INK, lw=1.8, label="Sells LH₂")
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.01), ncol=3, frameon=False,
                  fontsize=12.5, handlelength=1.6, columnspacing=2, borderpad=0.8)
    file = f"9c_map_{name}" if with_key else f"title_map_{name}"
    s.save(fig, OUT / f"{file}.png", crop=True)


# ---------- Panels: the same results, two or three to a slide ----------

HALF_FRAME = [0.155, 0.17, 0.80, 0.79]


def carbon_price_panel(flights):
    """8a as half a slide: line labels inside the plot, faint guides at the scenarios' prices."""
    fig, ax = s.panel_figure(s.HALF, HALF_FRAME)
    ok = flights[flights.lh2_in_range]
    km = ok.distance_km.sum()
    price = np.arange(301)
    kerosene = (ok.ker_cost.sum() + price * ok.ker_co2.sum()) / km
    lh2 = (ok.lh2_cost.sum() + price * ok.lh2_co2.sum()) / km
    even = (ok.lh2_cost.sum() - ok.ker_cost.sum()) / (ok.ker_co2.sum() - ok.lh2_co2.sum())
    cheaper = price >= even
    ax.fill_between(price[cheaper], lh2[cheaper], kerosene[cheaper], color=s.BLUE_TINT, lw=0)
    for name, (x, _, _) in LEVERS.items():      # low, central and high carbon prices
        ax.axvline(x, ymax=0.9, color=s.GUIDE, lw=1, ls=(0, (2, 3)), zorder=1)
        ax.text(x, 13.5, name.capitalize(), ha="right" if x == 300 else "center", va="bottom",
                fontsize=14, color=s.TEXT if name == "central" else s.MUTED,
                fontweight="semibold" if name == "central" else "normal")
    ax.plot(price, kerosene, color=s.GREY, lw=2.6)
    ax.plot(price, lh2, color=s.BLUE, lw=2.6)
    ax.text(8, kerosene[8] - 0.35, "Kerosene", color=s.GREY_INK, fontsize=15, fontweight="semibold", va="top")
    ax.text(8, lh2[8] + 0.15, "LH₂", color=s.BLUE_INK, fontsize=15, fontweight="semibold", va="bottom")
    y = np.interp(even, price, lh2)
    ax.scatter([even], [y], s=50, color=s.TEXT, zorder=5)
    ax.text(even - 6, y + 0.3, f"Break-even\n≈ {even:.0f} $/t", fontsize=14.5, color=s.TEXT, ha="right", va="bottom",
            linespacing=1.15)   # left of the point, clear of the scenario guides
    ax.set_xlim(0, 300); ax.set_ylim(8, 14)
    ax.set_xticks(range(0, 301, 100))
    ax.set_xlabel("Carbon tax ($ per t CO₂)", labelpad=8)
    ax.set_ylabel("Cost per km, incl. tax ($)", labelpad=8)
    s.finish(ax)
    s.save(fig, OUT / "8_panel_carbon_price.png")


def airports_panel(table, with_delays=False):
    """8b / 8c as half a slide, with a key instead of line labels. b rings the central number
    of airports; c rings each scenario's airports and delay (on the 200 $/t lines). Both have
    the same frame so c can be shown on top of b."""
    fig, ax = s.panel_figure(s.HALF, HALF_FRAME)
    x0, y0 = lh2_line(table, 0)
    if with_delays:
        x10, y10 = lh2_line(table, 10)
        x20, y20 = lh2_line(table, 20)
        ax.fill_between(x0, y0, y20, color=s.BLUE_TINT, lw=0)
        ax.plot(x20, y20, color=s.BLUE_DARK, lw=2.6, label="≤ 20 min delay allowed")
        ax.plot(x10, y10, color=s.BLUE_MID, lw=2.6, label="≤ 10 min delay allowed")
    ax.plot(x0, y0, color=s.BLUE, lw=2.6, label="No delay allowed")
    _, central, minutes = LEVERS["central"]
    if with_delays:
        # label offsets (airports, % of flights), placed by eye
        colours = {0: s.BLUE_INK, 10: s.BLUE_MID, 20: s.BLUE_DARK}
        place = {"low": (6, -1), "central": (6, -2), "high": (6, -3)}
        for name, (_, n, m) in LEVERS.items():
            y = lh2_share(table, n, m)
            s.ring(ax, n, y, colours[m])
            dx, dy = place[name]
            label = f"Central: {y:.0f}%" if name == "central" else name.capitalize()
            ax.text(n + dx, y + dy, label, fontsize=14, color=s.TEXT, va="top",
                    fontweight="semibold" if name == "central" else "normal")
    else:
        y = lh2_share(table, central, 0)
        s.ring(ax, central, y, s.BLUE_INK)
        ax.text(central + 8, y - 2, f"{central} airports: {y:.0f}%", fontsize=14, color=s.TEXT, va="top")
    if with_delays:
        handles, labels = ax.get_legend_handles_labels()
        ax.legend(handles[::-1], labels[::-1], loc="upper left", frameon=False, fontsize=14, handlelength=1.4)
    ax.set_xlim(0, 208); ax.set_ylim(0, 100)
    ax.set_xticks([0, 50, 100, 150, 208], ["0", "50", "100", "150", "All"])
    ax.set_yticks(range(0, 101, 25), [f"{v}%" for v in range(0, 101, 25)])
    ax.set_xlabel("Airports selling LH₂", labelpad=8)
    ax.set_ylabel("Flights flown on LH₂", labelpad=8)
    s.finish(ax)
    s.save(fig, OUT / ("8_panel_delays.png" if with_delays else "8_panel_airports.png"))


def cost_panel(scenarios):
    """9a as half a slide, with shorter bar labels."""
    fig, ax = s.panel_figure(s.HALF, HALF_FRAME)
    k0, kk, c = scenarios.loc["kerosene"], scenarios.loc["central kerosene"], scenarios.loc["central"]
    bn = YEAR / 1e9
    today = total_cost(k0)
    steps = [("Kerosene\ntoday", today, "total"), ("Carbon\nprice", kk.carbon * bn, "step"),
             ("Kerosene +\ncarbon", today + kk.carbon * bn, "total"), ("LH₂\nfuel", (c.fuel - k0.fuel) * bn, "step"),
             ("LH₂\naircraft", (c.aircraft_cost - k0.aircraft_cost) * bn, "step"),
             ("Carbon\navoided", (c.carbon - kk.carbon) * bn, "step"), ("With\nLH₂", total_cost(c), "total")]
    level = 0
    for i, (_, v, kind) in enumerate(steps):
        if kind == "total":
            colour, ink = (s.BLUE, s.BLUE_INK) if i == len(steps) - 1 else (s.GREY, s.GREY_INK)
            ax.bar(i, v, color=colour, width=0.64)
            ax.text(i, v + 0.1, f"{v:.1f}", ha="center", fontsize=12.5, fontweight="semibold", color=ink)
            level = v
        else:
            colour, ink = (s.ROSE, s.ROSE_INK) if v > 0 else (s.GREEN, s.GREEN_INK)
            ax.bar(i, abs(v), bottom=min(level, level + v), color=colour, width=0.64)
            ax.text(i, level + max(v, 0) + 0.1, f"{v:+.2f}".replace("-", "−"), ha="center", fontsize=12, color=ink, fontweight="semibold")
            level += v
        if i < len(steps) - 1:
            ax.plot([i + 0.32, i + 0.68], [level, level], color=s.AXIS, lw=1, ls=(0, (2, 2)))
    ax.set_xticks(range(len(steps)), [st[0] for st in steps], fontsize=11.5)
    ax.set_xlim(-0.5, len(steps) - 0.5); ax.set_ylim(12, 19.3)
    ax.set_ylabel("Airline's cost ($bn per year)", labelpad=8)
    s.finish(ax)
    s.save(fig, OUT / "9_panel_cost.png")


def cost_steps_panel(scenarios):
    """9a as a waterfall in two stages: the cost of switching without the carbon tax (to the
    +x% subtotal), then the tax added, next to kerosene with the tax for comparison."""
    fig, ax = s.panel_figure(s.HALF, [0.12, 0.17, 0.86, 0.72])
    k0, kk, c = scenarios.loc["kerosene"], scenarios.loc["central kerosene"], scenarios.loc["central"]
    bn = YEAR / 1e9
    kerosene = total_cost(k0)
    with_lh2 = total_cost(c) - c.carbon * bn
    steps = [("Kerosene", kerosene, "total", s.GREY, s.GREY_INK),
             ("LH₂\nfuel", (c.fuel - k0.fuel) * bn, "step", s.ROSE, s.ROSE_INK),
             ("LH₂\naircraft", (c.aircraft_cost - k0.aircraft_cost) * bn, "step", s.ROSE, s.ROSE_INK),
             ("With\nLH₂", with_lh2, "total", s.BLUE, s.BLUE_INK),
             ("Carbon\ntax", c.carbon * bn, "step", s.ROSE, s.ROSE_INK),
             ("LH₂ +\ntax", total_cost(c), "total", s.BLUE, s.BLUE_INK),
             ("Kerosene\n+ tax", kerosene + kk.carbon * bn, "total", s.GREY, s.GREY_INK)]
    level = 0
    for i, (_, v, kind, colour, ink) in enumerate(steps):
        if i == len(steps) - 1:
            # kerosene + tax is only there to compare with, so an outline, not a step
            ax.bar(i, v, width=0.64, fill=False, edgecolor=s.GREY_INK, lw=1.6, ls=(0, (4, 3)))
            ax.text(i, v + 0.22, f"{v:.1f}", ha="center", fontsize=14, fontweight="semibold", color=ink)
        elif kind == "total":
            ax.bar(i, v, color=colour, width=0.64)
            ax.text(i, v + 0.12, f"{v:.1f}", ha="center", fontsize=14, fontweight="semibold", color=ink)
            level = v
        else:
            ax.bar(i, v, bottom=level, color=colour, width=0.64)
            ax.text(i, level + v + 0.12, f"+{v:.2f}", ha="center", fontsize=13, fontweight="semibold", color=ink)
            level += v
        if i < len(steps) - 2:
            ax.plot([i + 0.32, i + 0.68], [level, level], color=s.AXIS, lw=1, ls=(0, (2, 2)))

    def bracket(x0, x1, y, text, ink):
        """A bracket over two bars with the change between them on top."""
        ax.plot([x0, x0, x1, x1], [y - 0.22, y, y, y - 0.22], color=ink, lw=1.4)
        ax.text((x0 + x1) / 2, y + 0.08, text, ha="center", va="bottom", fontsize=16, fontweight="bold", color=ink)

    # The two answers, and a line between the stages
    ax.axvline(3.5, color=s.GUIDE, lw=1.2)
    top = 19.9
    ax.text(1.5, top, "Without carbon tax", ha="center", fontsize=14, color=s.MUTED)
    ax.text(5, top, "With 200 $/t tax", ha="center", fontsize=14, color=s.MUTED)
    kerosene_tax = kerosene + kk.carbon * bn
    bracket(0, 3, with_lh2 + 0.8, f"+{100 * (with_lh2 / kerosene - 1):.1f}%", s.ROSE_INK)
    bracket(5, 6, kerosene_tax + 0.85, f"−{100 * (1 - total_cost(c) / kerosene_tax):.1f}%", s.GREEN_INK)

    ax.set_xticks(range(len(steps)), [st[0] for st in steps], fontsize=14)
    ax.set_xlim(-0.5, len(steps) - 0.5); ax.set_ylim(12, 20.6)
    ax.set_yticks(range(12, 19, 2))
    ax.set_ylabel("Airline's cost ($bn per year)", labelpad=8)
    s.finish(ax)
    s.save(fig, OUT / "9_panel_cost_steps.png")


def co2_panel(scenarios):
    """9b as half a slide."""
    fig, ax = s.panel_figure(s.HALF, HALF_FRAME)
    k0 = scenarios.loc["kerosene"]
    today = (k0.fuel + k0.crew_maintenance + k0.aircraft_cost) * YEAR
    points = []
    for name in LEVERS:
        q = scenarios.loc[name]
        extra = ((q.fuel - k0.fuel) + (q.aircraft_cost - k0.aircraft_cost)) * YEAR
        saved = (k0.co2_t - q.co2_t) * YEAR
        points.append((name.capitalize(), 100 * saved / (k0.co2_t * YEAR), 100 * extra / today, extra / saved))
    slope = np.mean([c / x for _, x, c, _ in points])
    ax.plot([0, 100], [0, 100 * slope], color=s.AXIS, lw=1.4, ls=(0, (3, 3)))
    ax.text(52, 52 * slope + 0.7, f"≈ {np.mean([p for *_, p in points]):.0f} $ per tonne CO₂", ha="right", fontsize=14, color=s.MUTED)
    place = {"Low": (3, -0.5, "left"), "Central": (3, -1.0, "left"), "High": (-3, 1.0, "right")}
    for name, x, y, _ in points:
        s.ring(ax, x, y)
        dx, dy, ha = place[name]
        ax.text(x + dx, y + dy, f"{name}: −{x:.0f}% CO₂, +{y:.1f}% cost", ha=ha, va="center", fontsize=14,
                color=s.TEXT, fontweight="semibold" if name == "Central" else "normal")
    ax.set_xlim(0, 100); ax.set_ylim(0, 18)
    ax.set_xticks(range(0, 101, 25), [f"{v}%" for v in range(0, 101, 25)])
    ax.set_yticks(range(0, 19, 6), [f"{v}%" for v in range(0, 19, 6)])
    ax.set_xlabel("Reduction in CO₂ emissions", labelpad=8)
    ax.set_ylabel("Cost rise without carbon tax", labelpad=8)
    s.finish(ax, "both")
    s.save(fig, OUT / "9_panel_co2.png")


# ---------- The project in three parts ----------

PART = (5.2, 3.0)
PART_FRAME = [0.03, 0.17, 0.94, 0.80]


def clock(minutes):
    """Schedule minutes (from 01:00 UTC) to hours of the day."""
    return 1 + minutes / 60


def timetable(day, by_fuel=False):
    """Part 1 (the data): four aircraft's real day in grey. Part 2 (the optimiser): the same
    day with each aircraft's fuel and the flight it moved."""
    fig, ax = s.panel_figure(PART, PART_FRAME)
    for f in day.itertuples():
        moved = f.delay_min if by_fuel else 0
        start, hours = clock(f.dep_min - f.delay_min + moved), (f.arr_min - f.dep_min) / 60
        lh2 = by_fuel and f.type.startswith("LH2")
        colour = s.BLUE if lh2 else s.GREY
        ax.barh(f.row, hours, left=start, height=0.56, color=colour, edgecolor="white", lw=1.5)
        if hours > 1.3:
            ax.text(start + hours / 2, f.row, f.destination, ha="center", va="center", fontsize=10,
                    color="white" if lh2 else s.TEXT)
        if moved:   # where it was timetabled, and an arrow to where it went
            ax.barh(f.row, hours, left=start - moved / 60, height=0.56, fill=False,
                    edgecolor=s.BLUE_INK, lw=1.2, ls=(0, (2, 1.5)), zorder=4)
            ax.annotate(f"+{moved} min", xy=(start + 0.1, f.row - 0.34), xytext=(start - 1.6, f.row - 0.62),
                        fontsize=10, color=s.BLUE_INK, va="center", ha="right",
                        arrowprops=dict(arrowstyle="-|>", color=s.BLUE_INK, lw=1, mutation_scale=9))
    for row, flights in day.groupby("row"):      # home airport at the start of each row
        first = flights.sort_values("dep_min").iloc[0]
        ax.text(clock(first.dep_min - first.delay_min) - 0.25, row, first.origin, ha="right",
                va="center", fontsize=10, color=s.MUTED)
    if by_fuel:   # mark one turn on the ground
        flights = day[day.row == 3].sort_values("dep_min")
        a, b = clock(flights.arr_min.iloc[1]), clock(flights.dep_min.iloc[2])
        ax.annotate("", xy=(a, 3.42), xytext=(b, 3.42), arrowprops=dict(arrowstyle="|-|", color=s.MUTED,
                    lw=0.9, mutation_scale=2.5))
        ax.text((a + b) / 2, 3.52, "turn", ha="center", va="top", fontsize=10, color=s.MUTED)
    ax.set_ylim(3.9, -0.85)
    ax.set_xlim(3, 23.5)
    ax.set_xticks([6, 12, 18], ["06:00", "12:00", "18:00"])
    ax.set_yticks([])
    ax.spines["left"].set_visible(False)
    s.finish(ax, "x")
    s.save(fig, OUT / ("4_optimiser_timetable.png" if by_fuel else "4_data_timetable.png"))


def fleet_sketch():
    """Part 3 (not built yet): how the fleet might change year by year. Made-up shape, so no
    numbers on the axes."""
    fig, ax = s.panel_figure(PART, PART_FRAME)
    years = np.linspace(2025, 2050, 200)
    lh2 = 1 / (1 + np.exp(-(years - 2040) / 3.2))
    ax.stackplot(years, 1 - lh2, lh2, colors=[s.GREY, s.BLUE], alpha=0.45, lw=0)
    ax.plot(years, 1 - lh2, color="white", lw=2)
    ax.text(2027, 0.45, "Kerosene", fontsize=11, color=s.TEXT, fontweight="semibold")
    ax.text(2048.5, 0.45, "LH₂", fontsize=11, color=s.BLUE_INK, fontweight="semibold", ha="right")
    ax.text(2044, 0.86, "↑ buy LH₂ aircraft", fontsize=10, color=s.BLUE_INK, ha="center")
    ax.text(2031, 0.10, "↓ retire kerosene", fontsize=10, color=s.GREY_INK, ha="center")
    ax.set_xlim(2025, 2050); ax.set_ylim(0, 1)
    ax.set_xticks([2025, 2050]); ax.set_yticks([])
    for label, ha in zip(ax.get_xticklabels(), ["left", "right"]):
        label.set_ha(ha)
    for side in ["left", "bottom"]:
        ax.spines[side].set_visible(False)
    ax.add_patch(Rectangle((0, 0), 1, 1, transform=ax.transAxes, fill=False, ec=s.AXIS, lw=1.2,
                           ls=(0, (4, 3)), clip_on=False))
    ax.tick_params(length=0, pad=8)
    s.save(fig, OUT / "4_fleet_sketch.png")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    if "--plot-only" in sys.argv:
        table, scenarios, flights = pd.read_csv(TABLE), pd.read_csv(SCENARIOS), pd.read_csv(PER_FLIGHT)
        routes = pd.read_csv(ROUTES)
    else:
        table = run_cases()
        if SCENARIOS.exists() and ROUTES.exists():
            scenarios, routes = pd.read_csv(SCENARIOS), pd.read_csv(ROUTES)
        else:
            scenarios, routes = run_scenarios()
        flights = per_flight_costs()   # needs SCENARIOS (aircraft in the kerosene day)
    scenarios = scenarios.set_index("case")
    carbon_price_crossover(flights)
    airports_figure(table, "8b_airports")
    airports_figure(table, "8c_airports_delays", with_delays=True)
    airports_figure(table, "backup_airports_both_ends", with_delays=True, both_ends=True)
    cost_waterfall(scenarios)
    cost_vs_co2(scenarios)
    carbon_price_panel(flights)
    airports_panel(table)
    airports_panel(table, with_delays=True)
    cost_panel(scenarios)
    cost_steps_panel(scenarios)
    co2_panel(scenarios)
    day = pd.read_csv(EXAMPLE) if EXAMPLE.exists() else example_day()
    timetable(day)
    timetable(day, by_fuel=True)
    fleet_sketch()
    for name in LEVERS:
        scenario_map(routes, name)
    scenario_map(routes, "central", with_key=False)   # for the title slide
    print(f"saved in {OUT}")


if __name__ == "__main__":
    main()
