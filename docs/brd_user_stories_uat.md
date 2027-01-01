# Business requirements, user stories and UAT

Status: proposed design for a portfolio case study. The BTS files show what happened to each flight, not how airlines plan schedules or run their operations control centres. Processes, roles, targets and the pilot are proposals built on the analysis.

## Business requirements

**Objective:** give an airline's operations performance team a monthly root-cause pack that separates controllable delay from knock-on and external delay, identifies chronically delayed flights before they repeat, and tests whether longer turns on short-turn rotations reduce knock-on delay.

**Scope:** on-time, cancellation and delay-cause KPIs; aircraft rotation (tail) analysis; chronic-flight watchlist; Power BI dashboard; schedule-change case workflow; turn-buffer pilot design.

**Out of scope:** crew rostering, passenger connection data, costs and compensation, real-time operations control tools.

| Stakeholder | Interest |
|---|---|
| VP Operations | Network A14, completion factor and controllable delay trend |
| Operations Control Centre (OCC) duty managers | Which rotations cascade delay during the day |
| Network / schedule planning | Turn-time standards and retiming of chronic flights |
| Station (airport) managers | Station controllable delay and taxi-out |
| Customer and regulatory compliance | Chronically delayed flights under 14 CFR 399.81 |
| Data / BI analyst | A reliable, tested pipeline and dashboard |

| ID | Requirement | Priority |
|---|---|---|
| BR01 | Download each monthly BTS file, verify its SHA-256 checksum and row count, and stop the refresh if a critical data-quality check fails. | Must |
| BR02 | Report A14, schedule reliability, completion factor and D15 by month, carrier, origin airport and departure time block. | Must |
| BR03 | Split reported delay minutes into the five BTS causes and show controllable (carrier) minutes per operated flight. | Must |
| BR04 | Sequence each aircraft's legs by day and report D15 by leg position. | Must |
| BR05 | For each turn, measure scheduled turn time and the inbound delay passed to the next departure (knock-on rate and pass-through %). | Must |
| BR06 | Flag chronically delayed flights each month using the DOT definition and publish a watchlist with the previous month's status. | Must |
| BR07 | Create a schedule-change case for each watchlist flight approved by the analyst, with the evidence attached. | Should |
| BR08 | Track piloted rotations against matched control rotations and report the pilot KPI weekly. | Should |
| BR09 | Log data-quality warnings (cause minutes not matching arrival delay, missing tail numbers) with counts each refresh. | Should |
| BR10 | Provide Power BI extracts that reconcile to the pipeline totals. | Must |

## User stories and acceptance criteria

| ID | As a... | I want... | So that... | Acceptance criteria |
|---|---|---|---|---|
| US01 | VP Operations | A14 and schedule reliability side by side | cancellations cannot make A14 look better | Both KPIs show on one card; the network values match `kpi_overall.csv` |
| US02 | Station manager | controllable minutes per flight for my airport | I can see what my team can fix | Filtering to one origin shows carrier minutes / operated flights for that origin |
| US03 | OCC duty manager | D15 by leg of day and by turn length | I know which rotations to protect first | Leg 1 and leg 5+ D15 match `kpi_leg_position.csv` |
| US04 | Schedule planner | a list of flights chronic this month, marked if also chronic last month | I retime the flights that will repeat | Watchlist row count equals chronic flight keys for the month; repeat flag matches the previous month |
| US05 | Compliance lead | a monthly count of chronic flights by carrier | I can spot regulatory exposure early | Counts match `kpi_chronic_by_carrier.csv` |
| US06 | Data analyst | the refresh to stop on a bad file | the pack never shows partial data | A file with a wrong checksum or row count stops `download_data.py` with an error |
| US07 | Pilot owner | a sample-size estimate and weekly progress | I know when the pilot can be read | `pilot_sample_size.csv` shows turns per arm and the daily turn volume |

## UAT scripts

| Test | Steps | Expected result | Result on this data |
|---|---|---|---|
| UAT01 Checksums | Run `python scripts/download_data.py --verify` | 12 files verified | Pass |
| UAT02 Reconciliation | Sum `scheduled_flights` in `bi_fact_carrier_origin_month.csv` | 7,074,889, equal to `kpi_overall.csv` | Pass (automated test) |
| UAT03 A14 recompute | Recompute A14 with pandas from the Parquet files | 76.79% | Pass (automated test) |
| UAT04 Leg position | Recompute leg 1 and leg 5+ D15 with pandas | 12.18% and 35.69% | Pass (automated test) |
| UAT05 Chronic count | Recompute October 2026 chronic flights with pandas | 451, equal to the watchlist rows | Pass (automated test) |
| UAT06 DQ fail checks | Open `dq_checks.csv` | Every `fail` check shows 0 failing rows | Pass |
| UAT07 Dashboard filter | In Power BI, select carrier NK | A14 card shows 67.44% | To run in Power BI |
| UAT08 Case creation | Approve one watchlist flight in the review list | One schedule-change case with evidence link; no duplicate on re-run | To run in Power Automate |
