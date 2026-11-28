# Alternative-Fuel Fleet Transition: An Airline Network Perspective

[![tests](https://github.com/HuiLinChew/airline-alt-fuel-transition/actions/workflows/tests.yml/badge.svg)](https://github.com/HuiLinChew/airline-alt-fuel-transition/actions/workflows/tests.yml)

Cambridge MEng research project (Part IIB, 2026–27) · Hui Lin Chew · Supervisor: Dr Maria Vera-Morales, Whittle Laboratory

As airlines introduce hydrogen and methane aircraft, which flights should they fly, which
airports need the fuel, and at what cost? This project addresses these questions with a
mixed-integer optimisation model of an airline's fleet, built in Python and validated on a real
day of Ryanair's European network. It builds on the airport-side models of Henry Sanford and
Hasan Al-Timimi.

**Tools:** Python · pandas · NumPy · PuLP · HiGHS (MILP solver) · matplotlib · pytest · uv

## Highlights

- **Real data pipeline:** 968,854 EUROCONTROL flight records (September 2025) filtered to
  Ryanair, chained into each aircraft's day, missing positioning flights filled in and
  incomplete aircraft dropped: one clean day of 3,281 flights, 559 aircraft, 208 airports.
- **Validated against reality:** on kerosene the model needs 555 aircraft where Ryanair flew 559,
  and stays within 1% in all 14 validation tests (September and June, 1- to 7-day stretches).
- **Results:** in the central case (a 200 $/t carbon tax, hydrogen at Europe's 40 busiest
  airports, flights moved by up to 10 min), 29% of flights switch to hydrogen, cutting CO₂ by
  29% for 5.4% more operating cost: about 145 $ per tonne of CO₂ saved.
- **Engineering:** a Python package of 13 modules; 41 automated tests that check the maths, not
  just that the code runs (e.g. the optimiser against brute force on a small case); scenarios
  as YAML files; pinned environment with `uv`.
- **Performance:** model build about 9× faster on 2,000 flights (12.9 s → 1.4 s) by replacing
  list searches with hash lookups and binary search, and vectorising the cost terms.

Research in progress: the liquid hydrogen (LH₂) results are illustrative (placeholder aircraft
data, 2050 LH₂ price). Next: methane aircraft, and a stock-flow model of how the fleet turns
over year by year.

<table>
<tr>
<td width="50%"><img src="outputs/slides/1_ryanair_network.png"></td>
<td width="50%"><img src="outputs/slides/7_validation.png"></td>
</tr>
<tr>
<td>One day of Ryanair: every route flown, bubbles sized by aircraft based at each airport</td>
<td>Aircraft based at each airport: model against Ryanair, 14 tests</td>
</tr>
<tr>
<td><img src="outputs/slides/9_panel_cost_steps.png"></td>
<td><img src="outputs/slides/9_panel_co2.png"></td>
</tr>
<tr>
<td>Yearly cost, central case: +5.4% without a carbon tax, 1.7% cheaper with a 200 $/t tax</td>
<td>CO₂ cut against cost rise in three scenarios: about 145 $ per tonne each time</td>
</tr>
</table>

## How it works

1. **Flight data:** each flight's airports, times, distance and passengers; optional
   re-timed copies of each flight (every 5 min, up to a set delay).
2. **Airports and aircraft:** which airports sell each fuel; for every aircraft type on every
   flight, the fuel, CO₂, block time and turnaround (LH₂ refuels with nobody aboard), and
   whether it can fly it at all (range, fuel at origin, seats, curfews).
3. **Costs:** fuel, carbon tax, crew and maintenance per flight; aircraft ownership per day.
4. **Time-space network:** each airport is a timeline of departures and aircraft becoming
   ready; arcs are flights and aircraft waiting on the ground.
5. **Optimiser:** picks one aircraft type for every flight to minimise flying plus ownership
   cost (or energy, or CO₂), with aircraft flow conserved at every node and the fleet counted
   across midnight. Daily rotations for each aircraft follow from the solution.

## Quick start

```bash
uv sync                           # install the pinned environment
uv run scripts/run_scenarios.py   # run all scenarios, write outputs/
uv run pytest                     # model checks
```

Step-by-step (installing, running one scenario, your own scenarios, the Ryanair day): `docs/running.md`.

## Model details

A fleet assignment model (Hane et al. 1995, via Sherali et al. 2006) on a
time-space network per aircraft type: each timed leg is assigned one aircraft
type (or dropped), subject to aircraft flow balance and the fleet available.
Range and fuel availability decide which types can fly which legs.

In short, with $x_{kl} = 1$ if aircraft type $k$ flies flight $l$, $g$ the aircraft waiting on
the ground between events, and $n_k$ the aircraft of type $k$ needed:

$$\min \sum_{k,l} c_{kl}\,x_{kl} + \sum_k o_k\,n_k$$

subject to each flight being flown by exactly one type (or dropped, at the cost of its lost
fares), aircraft in = aircraft out at every node of each type's network (flights plus $g$), and $n_k$ = aircraft on the ground overnight or still flying at midnight
(at most the fleet available). $c_{kl}$ is the cost of the flight (or its energy, or CO₂) and
$o_k$ the daily cost of owning an aircraft.

Modules, in the order the pipeline runs:

| # | Module | File |
|---|---|---|
| 0 | Scenario config | `scenario_config.py` + `scenarios/<timetable>/*.yaml` |
| 1 | Data layer | `data_layer.py` |
| 2 | Airport capability | `airport_capability.py` |
| 3 | Aircraft performance | `aircraft_performance.py` |
| 4 | Fleet over time (stock-flow) | planned |
| 5 | Cost/revenue | `cost_revenue.py` |
| 6 | Network builder | `network_builder.py` |
| 7 | Optimiser | `optimiser.py` |
| 8 | Rotation checker | `rotation_checker.py` |
| 9 | Analysis and figures | `analysis.py`, `plots.py`, `style.py` |
| – | Validation against Ryanair | `validation.py` |
| – | Shared helpers | `utils.py` |

Full walk-through and every scenario setting: `docs/code_guide.md`. Sources for every method and number: `docs/methods.md`.

**Possible extension, tankering:** an LH₂ aircraft carrying enough fuel for its return flight
could serve airports that don't sell LH₂. That needs the fuel on board as part of the model:
a time-space-fuel network (Randeraad et al.), where each node also records the range left on
board, in bands, and LH₂ boil-off limits how long fuel can be held. Designed in
`docs/future_work.md`, not built yet.

## Repository layout

| Folder | What's in it |
|---|---|
| `src/altfuel/` | The model, one module per step (table above) |
| `scripts/` | Running scenarios, building the Ryanair data, validation, figures |
| `scenarios/` | YAML scenario files, one folder per timetable |
| `data/` | Dummy networks (the Ryanair data is not in git, see below) |
| `tests/` | 41 tests: `uv run pytest` |
| `docs/` | `running.md` (how to run), `code_guide.md` (walk-through), `methods.md` (sources for every number), `ryanair_validation.md`, `future_work.md` |
| `outputs/` | Results and figures |

**Data:** the Ryanair days come from EUROCONTROL's Aviation Data Repository for Research
(research use only), so the flight data and per-flight outputs are not in this repository.
Everything else runs on the dummy networks in `data/`.

## Results on the real network: Ryanair (September 2025)

`scripts/make_ryanair_data.py` builds real days of Ryanair flying from EUROCONTROL's Aviation
Data Repository for Research (every commercial flight in Europe, with registrations and gate
times; research use only, so `data/ryanair_*/` is not in git). An aircraft's flights are joined
in order; where it lands at A and next leaves from B, a positioning flight is missing from the
data and one is added in the gap. Aircraft are kept if every turn is at least 20 min (gate time,
assuming 5 min taxiing in). The days are run as a one-off stretch (`repeat: false`): aircraft
start and end where they really did, and every night in between is at a real night stop.

| Stretch (from Wed 17 Sep) | Aircraft kept (of ~595) | Flights | Aircraft needed: Ryanair / model | Same next flight where only one aircraft was waiting |
|---|---|---|---|---|
| 1 day | 559 (94%) | 3,281 | 559 / 555 | 100% |
| 4 days | 513 (86%) | 12,013 | 513 / 510 | 100% |
| 7 days | 431 (72%) | 17,447 | 431 / 428 | 100% |

Ryanair's real rotations are one valid answer, so the model can't need more aircraft; it needs
under 1% fewer. Where several aircraft were waiting, any of them could take the next flight
(Ryanair picks by crew and maintenance), so those turns can't be compared tail by tail (about
half match). 13 other tests (4 more September days, 7 in June 2025 peak summer, 4- and 7-day
stretches; `scripts/validation_days.py`) give the same picture: never more aircraft, at most
0.9% fewer. Passengers are 189 seats × 94%. Details: `docs/ryanair_validation.md`.

**LH₂ on the real network** (`scripts/lh2_results.py`, figures and tables in `outputs/slides/8*`, `9*`).
The real day with kerosene and LH₂ aircraft, nobody aboard while LH₂ is loaded, LH₂ sold at the
busiest N airports. Each case is compared with the all-kerosene day at the same carbon price and
re-timing; cost of flying leaves out the carbon price (a payment, not a cost of flying).

| CO₂ cut vs all kerosene | 20 airports | 40 | 80 | all 208 |
|---|---|---|---|---|
| 150 $/t, timetable as flown | 7% | 21% | 38% | 50% |
| 200 $/t, timetable as flown | 10% | 26% | 50% | 68% |
| 300 $/t, timetable as flown | 11% | 31% | 60% | 84% |
| 200 $/t, departures up to 10 min later | 12% | 29% | 57% | 88% |
| 200 $/t, up to 20 min later | 12% | 30% | 59% | 90% |

- When LH₂ pays (`8a_carbon_price.png`): per km flown, LH₂ beats kerosene above about 149 $/t
  (break-even; 90% of flights between about 145 and 156 $/t). At 200 $/t it's about 5% cheaper.
  Nothing switches below about 140 $/t.
- Airports, then turnarounds (`8b`, `8c`): with LH₂ at the 40 busiest airports, 38% of flights
  have LH₂ at both ends and 26% switch; with LH₂ everywhere, 97% could and 68% do. Up to about
  40 airports the limit is the airports; beyond that the longer LH₂ turns. Moving one in seven
  departures by about 7 minutes takes the all-airport case from 68% to 88%.
- Three scenarios (carbon price / airports / re-timing): low 150 $/t, 20, none; central 200 $/t,
  40, ≤ 10 min; high 300 $/t, 120, ≤ 20 min. Compared with kerosene as flown today:

| Scenario | CO₂ cut | Operating cost, no carbon tax | Per tonne saved | Aircraft (of which LH₂) |
|---|---|---|---|---|
| Low | 7% | +1.4% | ≈ 146 $ | 555 (38) |
| Central | 29% | +5.4% (+0.77 bn a year) | ≈ 143 $ | 551 (154) |
| High | 77% | +14.8% | ≈ 146 $ | 552 (412) |

- In the central case the airline's yearly cost with the carbon price is 0.31 bn below staying
  on kerosene (`9a_cost_waterfall.png`): it spends about 145 $ to avoid each 200 $ tonne. Every
  scenario sits on one line of about 145 $ per tonne (`9b_cost_vs_co2.png`); with real fuel
  curves the cost per tonne should rise for deeper cuts. Yearly figures are one September day × 365.
- Maps of which flights go LH₂ in each scenario: `9c_map_low/central/high.png`.
- At 250–300 $/t, with no re-timing, the airline adds aircraft (up to +54) to fit LH₂'s longer turns.
- Illustrative numbers: placeholder aircraft data, 2050 LH₂ price, re-timing free (capped).

## Test networks (dummy data)

The model was built and tested on small dummy networks first. Results kept for reference:

<details>
<summary>Dummy-network results</summary>


Methane = fossil LNG (e-methane available as a switch). LH₂ is sold at three airports
(LHR, CDG, MAD; `fuel_stations`), LNG at all five.

| Scenario | Aircraft | Legs: kerosene / LH₂ / LNG | CO₂ vs baseline | Total cost vs baseline |
|---|---|---|---|---|
| `baseline` (kerosene) | 9 | 100 / 0 / 0% | — | — |
| `alt_min_energy` | 9 | 100 / 0 / 0% | 0% | 0% |
| `alt_carbon_200` | 9 | 5 / 20 / 75% | −38% | +20% |
| `alt_carbon_200_emethane` (methane aircraft on e-methane) | 9 | 70 / 30 / 0% | −33% | +22% |
| `alt_carbon_200_spill` (150-seat LH₂, spill allowed) | 9 | 5 / 0 / 95% | −17% | +21% |
| `alt_carbon_200_drop` (legs may be dropped) | 5 | 0 / 31 / 69% | −62% | +7% |
| `alt_min_co2` | 9 | 0 / 30 / 70% | −44% | +7% |

Total cost = operating cost + aircraft ownership + revenue lost to spilled passengers and dropped legs.
No fleet caps: the model may use as many aircraft of each type as it wants (`fleet` = 100 each).
Scenarios sit in one folder per timetable (`scenarios/out_and_back/`, `chains/`, `lcc/`,
`lcc_week/`), and so do their results (`outputs/<folder>/`, figures in `outputs/<folder>/figures/`).
`scenarios/stress_tests/` (random timetables used by the tests) isn't part of the main run.

- Minimising fuel burn never picks LH₂ or methane, because they need more energy per flight.
- LNG aircraft cost +9% (Raab et al. 2024 ratio to LH₂) and refuel like LH₂ (9 min to connect,
  10.4 kg/s per pump; no LNG-specific data). With no carbon price LNG still takes 15% of legs
  (unlimited fleets: premium 0% → 100%, +5% → 65%, +7.1% → 35%, +9% → 15%, +12% → 0%), and
  65–75% from 50 USD/t.
- LH₂ takes some legs from LNG as the carbon price rises: 20% of legs at 200 USD/t, 30% from
  250 USD/t, limited by having LH₂ at only three airports. The switch point is sensitive to
  placeholder costs: LH₂'s +11% maintenance (Hoelzen et al. 2022, not applied yet) would move it
  past 200 USD/t.
- e-methane (29 USD/GJ) costs more than LH₂ (21 USD/GJ), so it isn't chosen at these prices.
- Airport capacity doesn't bind on this network.
- A second timetable, `data/dummy_chains/` (`chains_*` scenarios), has aircraft ending the
  day away from where they started: rotations then take up to 8 days to get back home.
  The fleet assignment handles this unchanged (it only needs each airport balanced each night).
- Stress tests (`scenarios/stress_tests/`): `data/dummy_irregular/` has 60 smaller flights
  at random times. Letting legs leave up to 60 min late (`max_delay_min: 60`) cuts the
  aircraft needed from 22 to 19 (kerosene only, 4 legs delayed) and, at 200 USD/t, moves
  kerosene legs to LH₂ and LNG (CO₂ −4%, cost −5%). Delays are free, but only kept where they
  help (a second solve minimises delay minutes).
- `data/dummy_lcc/` (`lcc_*` scenarios) is low-cost-carrier style: aircraft based
  at DUB and MAD (`overnight_at_bases: true`), every line starts and ends at a base, 25-min
  turns, curfews at LHR and AMS. The timetable is built for kerosene turns. At 200 USD/t, with
  LH₂ and LNG refuelled with no passengers on board (Al-Timimi's safety-zone rule, about 12 min
  longer turns), they fly nothing at fixed times (100% kerosene); letting legs leave up to 30 min
  late, LH₂ flies 10%, LNG 34% and kerosene 56% (CO₂ 739 → 609 t). If only LH₂ needs the rule,
  LNG flies most legs (0 / 10 / 90% with 30 min); if neither does (`sequential_refuel: []`,
  Mangold et al.), there's no lock-out at all (0 / 10 / 90% at fixed times).
- `data/dummy_lcc_week/` (`lcc_week_*`) runs the same timetable as a week (`period_min: 10080`)
  with fewer flights at the weekend: same 9 aircraft and a similar fuel mix, every aircraft at a base
  every night; the Gantt chart shows the whole week.
- The drop, spill and capacity results only show the mechanisms work: crew and
  maintenance costs and the airline's capacity share are still placeholders.


</details>
