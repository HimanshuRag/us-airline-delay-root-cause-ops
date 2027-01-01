# US Airline Delay Root-Cause Operations

Business analyst case study on US domestic airline punctuality: how much delay is within an airline's control, how delay travels from one flight to the next through the same aircraft, and which flights become chronically late, using twelve months of flight-level data from the US Department of Transportation.

**Author:** Himanshu Raghav ([GitHub: HimanshuRag](https://github.com/HimanshuRag)) · Business Analyst & Operations

## Data source and scope

- **Dataset:** Reporting Carrier On-Time Performance (1987-present), US DOT Bureau of Transportation Statistics (BTS), TranStats ([download folder pattern and field notes](data/reference/ATTRIBUTION.md)).
- **Files:** 12 monthly files, November 2025 to October 2026: **7,074,889** scheduled domestic flights by 14 reporting carriers from 363 origin airports. **6,918,551** operated, **134,970** cancelled and **21,368** diverted.
- **Licence:** US Government work, public domain in the United States (17 U.S.C. 105). Raw files are not redistributed; [data attribution](data/reference/ATTRIBUTION.md).
- **Real data, nothing synthetic.** All historical figures come from the published files. Processes, targets, the watchlist workflow and the pilot design are proposals for this case study, not any airline's actual policies.
- **Download:** `python scripts/download_data.py` downloads each file and checks its SHA-256 checksum and row count against [the source manifest](data/reference/source_manifest.json).

## Business problem

An airline's monthly punctuality pack usually shows one number, on-time arrivals, by carrier and airport. That number mixes three different problems: delay the airline causes itself (crew, maintenance, turnaround), delay it inherits from the same aircraft's earlier flights, and delay from air traffic control and weather. Each has a different owner. Without the split, planners cannot tell whether to fix a station's turnaround, lengthen turn times in the schedule or retime a flight, and chronically late flights are found only after they repeat. The questions for this analysis:

1. How reliable is the network, and how much of the reported delay is controllable or knock-on?
2. How does delay build through an aircraft's day, and how much does the scheduled turn time absorb?
3. Which flights are chronically delayed, and does this month's list predict next month's?
4. What should a monthly root-cause process and dashboard look like, and how should a turn-buffer change be tested?

## Key findings

| Measure | Result |
|---|---:|
| Scheduled flights analysed | 7,074,889 |
| A14 on-time arrivals (operated flights) | 76.79% |
| Schedule reliability (cancellations and diversions count as failures) | 75.09% |
| Completion factor | 98.09% |
| Delay minutes from late-arriving aircraft | 40.40% |
| Delay minutes from carrier (controllable) causes | 32.58% |
| Next leg leaves 15+ min late after a late inbound aircraft | 76.89% |
| Chronic flights chronic again the next month | 29.38% |

1. **Nearly three quarters of delay minutes belong to the airline or its own aircraft.** Late-arriving aircraft caused **40.40%** of reported delay minutes and carrier causes **32.58%**; the National Aviation System caused 20.93% and extreme weather 5.94%.
2. **Delay builds through the day.** Departures scheduled 06:00-08:59 left 15+ minutes late **10.46%** of the time; departures scheduled 18:00-20:59, **35.50%**. By position in the aircraft's day, D15 rises from **12.18%** on the first leg to **35.69%** on the fifth leg and later.
3. **Short turns pass delay straight through.** Across **4,842,426** turns, the next leg left 15+ minutes late **76.89%** of the time when the inbound aircraft was 15+ minutes late, against **12.41%** when it was on time. With a scheduled turn of 35 minutes or less the knock-on rate was **95.50%**; with 61-90 minutes it was **67.61%**.
4. **A monthly chronic-flight watchlist is worth acting on.** A flight key that met the DOT chronic-delay definition in one month was chronic again the next month **29.38%** of the time, against **1.78%** for other eligible flights (16.5 times as likely). Chronic flights peaked at **1,308** in July 2026.

## Network reliability and cause mix

| Month | A14 % | Cancelled % | Late-aircraft min per scheduled flight | Carrier min per scheduled flight |
|---|---:|---:|---:|---:|
| February 2026 (best A14) | 80.24 | 2.25 | 4.96 | 5.10 |
| January 2026 (most cancellations) | 79.22 | 4.71 | 5.22 | 5.57 |
| December 2025 | 73.23 | 1.55 | 8.10 | 6.57 |
| July 2026 (worst A14) | 71.66 | 2.62 | 9.09 | 6.89 |
| October 2026 (fewest cancellations) | 79.99 | 0.48 | 5.93 | 4.55 |

Full monthly figures: [kpi_by_month.csv](outputs/tables/kpi_by_month.csv). A14 ranged from 71.66% in July 2026 to 80.24% in February 2026; the summer peak (June-August) and December holidays were the weakest months, and late-aircraft minutes per flight moved with them. January 2026 had the highest cancellation rate (4.71%) but an above-average A14 of 79.22%, because cancelled flights drop out of the A14 base; this is why schedule reliability is reported beside it.

![Monthly A14 and cancellations](outputs/charts/01_monthly_a14_cancellations.svg)

| Cause (BTS) | Delay minutes | Share |
|---|---:|---:|
| Late-arriving aircraft | 47,577,695 | 40.40% |
| Carrier (controllable) | 38,363,361 | 32.58% |
| National Aviation System | 24,649,082 | 20.93% |
| Extreme weather | 6,996,096 | 5.94% |
| Security | 167,951 | 0.14% |

On average an operated flight carried 17.02 minutes of reported delay, and a flight that arrived 15+ minutes late was 73.4 minutes late on average.

![Delay minutes by cause and month](outputs/charts/02_delay_cause_by_month.svg)

## How delay travels through the aircraft's day

| Scheduled departure | D15 % | A14 % | Late-aircraft min per flight |
|---|---:|---:|---:|
| 00:00-05:59 | 8.66% | 90.83% | 1.55 |
| 06:00-08:59 | 10.46% | 87.45% | 1.76 |
| 09:00-11:59 | 18.64% | 81.19% | 4.54 |
| 12:00-14:59 | 25.85% | 75.10% | 7.34 |
| 15:00-17:59 | 31.25% | 69.57% | 9.99 |
| 18:00-20:59 | 35.50% | 66.77% | 12.38 |
| 21:00-23:59 | 31.69% | 71.52% | 9.69 |

Carrier-caused minutes per flight stay between 4.35 and 7.70 across the day; the late-aircraft component rises from 1.76 to 12.38 minutes. The evening problem is mostly the morning's delay arriving late.

![Time of day](outputs/charts/03_time_of_day_d15.svg)

| Leg of aircraft's day | Operated legs | D15 % | Late-aircraft min per leg |
|---|---:|---:|---:|
| 1 | 1,725,473 | 12.18% | 1.79 |
| 2 | 1,594,579 | 20.00% | 5.44 |
| 3 | 1,357,303 | 25.83% | 7.51 |
| 4 | 1,066,284 | 30.95% | 9.61 |
| 5+ | 1,174,912 | 35.69% | 13.10 |

![Leg position](outputs/charts/04_leg_position_d15.svg)

**Turn buffer.** A turn is two consecutive legs by the same aircraft on the same day where the first leg's destination is the second leg's origin ([method](docs/kpi_definitions.md)). The median scheduled turn was 55 minutes. Of all late departures on these turns, 60.88% followed a late inbound aircraft.

| Scheduled turn | Turns | Late inbound turns | D15 after on-time inbound | D15 after late inbound | Pass-through of inbound delay |
|---|---:|---:|---:|---:|---:|
| 35 min or less | 559,334 | 108,370 | 20.85% | 95.50% | 127.3% |
| 36-45 min | 1,089,279 | 224,979 | 14.85% | 91.73% | 115.6% |
| 46-60 min | 1,311,348 | 251,794 | 10.27% | 83.50% | 107.5% |
| 61-90 min | 1,409,622 | 256,223 | 9.80% | 67.61% | 89.4% |
| 91-240 min | 472,843 | 130,440 | 10.53% | 41.28% | 42.2% |

Pass-through above 100% means the next departure was, in total, later than the inbound arrival: turns of 60 minutes or less did not absorb late inbound delay, they added to it. This is a correlation across all carriers and airports, not a controlled comparison; short turns are also used by different carriers and aircraft types, which is why the pilot below is needed before changing the schedule.

![Turn buffer knock-on](outputs/charts/05_turn_buffer_knock_on.svg)

## Carriers and chronically delayed flights

| Carrier | Scheduled | A14 % | Cancelled % | Carrier min/flight | Late aircraft min/flight | Chronic flight-months % |
|---|---:|---:|---:|---:|---:|---:|
| MQ Envoy Air | 325,601 | 81.13% | 2.21 | 2.85 | 6.05 | 0.46 |
| DL Delta Air Lines | 1,041,704 | 80.91% | 1.75 | 5.96 | 3.94 | 0.82 |
| AS Alaska Airlines | 327,581 | 79.75% | 1.17 | 3.40 | 3.96 | 0.81 |
| UA United Air Lines | 840,547 | 78.67% | 1.05 | 3.88 | 5.82 | 1.63 |
| WN Southwest Airlines | 1,395,047 | 74.32% | 0.95 | 3.86 | 7.06 | 3.83 |
| AA American Airlines | 998,020 | 74.15% | 2.08 | 7.42 | 10.60 | 2.37 |
| B6 JetBlue Airways | 245,947 | 71.62% | 3.59 | 6.00 | 9.92 | 5.53 |
| NK Spirit Air Lines | 70,795 | 67.44% | 5.98 | 7.74 | 7.61 | 10.14 |

Shown: the four carriers with the highest A14, the two lowest (Spirit, JetBlue) and the two largest of the rest (Southwest, American); all 14 are in [kpi_by_carrier.csv](outputs/tables/kpi_by_carrier.csv) and [kpi_chronic_by_carrier.csv](outputs/tables/kpi_chronic_by_carrier.csv). Envoy (81.13%) and Spirit (67.44%) had the highest and lowest A14. American had the highest late-aircraft minutes per flight among the large carriers (10.60), so lengthening turns would help it more than Delta (3.94).

![Carrier A14 and chronic share](outputs/charts/06_carrier_a14_chronic.svg)

**Chronic flights.** Using the DOT definition (operated 10+ times in a month, more than 30 minutes late or cancelled more than 50% of the time), chronic flight keys ranged from 147 in January 2026 to **1,308** in July 2026 (6.16% of eligible keys). October 2026 had 451 ([watchlist](outputs/tables/proposed_chronic_watchlist.csv)); 23 of them were also chronic in September. Southwest accounts for 364 of the October list: its flight numbers change often, so many of its keys sit close to the 10-operation minimum. The list should be read per carrier, not as a league table.

| Group in month m | Flight-month pairs | Chronic in m+1 | Share |
|---|---:|---:|---:|
| Chronic | 3,649 | 1,072 | 29.38% |
| Not chronic | 149,803 | 2,668 | 1.78% |

## Recommendations

1. **Report A14, schedule reliability and the cause split together.** A14 alone hid January's 4.71% cancellation rate. Show controllable (carrier) minutes per flight as the station KPI and late-aircraft minutes as the schedule-planning KPI.
2. **Protect the first wave.** First legs leave late 12.18% of the time and later legs inherit delay. Set a first-departure A14 target (85%) and put station turnaround audits on the airports with the highest carrier minutes per flight.
3. **Pilot longer turns where inbound delay passes straight through.** Turns of 45 minutes or less had a 32.28% next-leg D15 rate. Add 10 minutes on randomised rotations; **3,202** turns per arm detect a 10% relative reduction ([pilot design](docs/process_map_automation.md)).
4. **Run the chronic watchlist monthly and act on repeats.** A chronic flight is 16.5 times as likely as others to be chronic next month. Create schedule-change cases automatically and prioritise flights chronic two months in a row or late more than 80% of the time.

## Data-quality audit

| Check | Failing rows | Base | Result |
|---|---:|---:|---|
| Duplicate flight keys (date, carrier, flight, origin, destination, scheduled departure) | 0 | 7,074,889 | Pass |
| Flight date outside the 12-month window | 0 | 7,074,889 | Pass |
| Cancelled flight without cancellation code | 0 | 134,970 | Pass |
| Operated flight without arrival delay | 0 | 6,918,551 | Pass |
| Late arrival (15+) without cause minutes | 1 | 1,605,754 | Warn |
| Late arrival where cause minutes differ from the arrival delay by more than 1 minute | 176 | 1,605,754 | Warn (0.01%) |
| Missing tail number | 18,619 | 7,074,889 | Warn: all on cancelled or diverted flights |

Cause minutes are published only for arrivals 15+ minutes late, so minutes on flights 1-14 minutes late are not attributed. The full check table is [dq_checks.csv](outputs/tables/dq_checks.csv).

## Business analysis and dashboard documents

| Document | Contents |
|---|---|
| [KPI definitions](docs/kpi_definitions.md) | Formulas, grain and proposed targets for A14, schedule reliability, knock-on and chronic-flight KPIs |
| [Requirements, user stories and UAT](docs/brd_user_stories_uat.md) | Stakeholders, 10 business requirements, 7 user stories, 8 UAT scripts |
| [Process map and Power Automate spec](docs/process_map_automation.md) | As-is and to-be process, watchlist-to-case flow, data-quality alert, turn-buffer pilot |
| [BPMN 2.0 model](docs/to_be_delay_review.bpmn) | Editable to-be process with four lanes (bpmn.io or Camunda Modeler) |
| [Dashboard specification](docs/dashboard_spec.md) | Power BI star schema, DAX measures, five pages, Tableau equivalent |

## How to reproduce

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python scripts/download_data.py      # about 360 MB of ZIPs; builds Parquet extracts in data/raw/
python scripts/run_pipeline.py       # runs sql/01-04 in DuckDB, writes outputs/
pytest -q                            # recomputes headline numbers with pandas and checks README, links, charts
```

The pipeline takes about 20 seconds on a laptop after the download. Power BI users can load `outputs/bi/*.csv` directly.

## Repository structure

```text
data/reference/     Source manifest (checksums, row counts) and attribution
scripts/            Download and analysis pipeline
sql/                Staging and data-quality checks, OTP KPIs, rotation knock-on, chronic flights
docs/               KPI definitions, requirements, process map, BPMN and dashboard specification
outputs/tables/     Generated analysis tables and pipeline_summary.json
outputs/charts/     SVG charts
outputs/bi/         Star-schema extracts for Power BI or Tableau
tests/              Independent recomputation and documentation checks
```

## Limitations

- **Reporting carriers only.** BTS covers carriers with at least 0.5% of US domestic scheduled passenger revenue; regional flights appear under the operating carrier, not the brand sold to passengers.
- **Cause codes are self-reported** by airlines and cover only arrivals 15+ minutes late. Late-aircraft minutes do not say what delayed the earlier flight.
- **Turn analysis is observational.** Turn length is chosen by planners and differs by carrier, airport and aircraft; the knock-on gap shows association, not the effect of adding minutes. The pilot is designed to measure that effect.
- **Flight key approximates DOT's "flight".** Carrier + flight number + route is used because marketing schedules are not in the files; carriers that reuse or rotate flight numbers (notably Southwest) have more keys near the 10-operation threshold.
- **No cost or passenger data**, so the analysis does not estimate compensation, missed connections or aircraft-utilisation cost of longer turns.
