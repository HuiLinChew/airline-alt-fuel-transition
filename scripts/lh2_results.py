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
  backup_airports_both_ends   8c plus the flights with LH2 at both ends (the most that could switch)

Costs are one September day x 365. Costs and CO2 are compared with kerosene as flown today
(no re-timing): re-timing is part of the LH2 plan, as the real timetable is set by things the
model doesn't see (slots, demand), so a free kerosene re-timing saving wouldn't be real.
"""

import sys
from dataclasses import replace

import numpy as np
import pandas as pd

from altfuel import analysis, plots
from altfuel import style as s
from altfuel.scenario_config import load_scenario
from altfuel.utils import OUTPUT_DIR

OUT = OUTPUT_DIR / "slides"
TABLE = OUT / "8_lh2_results.csv"
PER_FLIGHT = OUT / "8_lh2_per_flight.csv"
SCENARIOS = OUT / "9_lh2_scenarios.csv"
ROUTES = OUT / "9_lh2_routes.csv"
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
    for name in LEVERS:
        scenario_map(routes, name)
    scenario_map(routes, "central", with_key=False)   # for the title slide
    print(f"saved in {OUT}")


if __name__ == "__main__":
    main()
