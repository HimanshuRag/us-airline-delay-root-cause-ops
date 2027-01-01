# Dashboard specification (Power BI; Tableau equivalent noted)

**Audience:** VP Operations, OCC duty managers, network planning, station managers. **Refresh:** monthly after the BTS release (data for month m is published around mid m+2). **Source:** the star-schema extracts in [outputs/bi/](../outputs/bi) plus the tables in [outputs/tables/](../outputs/tables).

## Data model

| Table | Grain | Key columns | Relationship |
|---|---|---|---|
| `bi_fact_carrier_origin_month` | Month x carrier x origin airport | scheduled_flights, operated_flights, on_time_arrivals, departed_flights, late_departures, cancelled_flights, diverted_flights, five cause-minute columns | Many-to-one to each dimension |
| `bi_dim_carrier` | Reporting carrier | carrier, carrier_name | One-to-many to fact |
| `bi_dim_airport` | Origin airport | airport, city | One-to-many to fact (origin) |
| `bi_dim_month` | Month | month, month_start, season | One-to-many to fact (mark month_start as date) |

Tables `kpi_leg_position`, `kpi_turn_buffer` and `proposed_chronic_watchlist` are loaded as separate, unrelated tables for the rotation and watchlist pages.

## Measures (DAX)

```DAX
Scheduled Flights   = SUM ( bi_fact_carrier_origin_month[scheduled_flights] )
Operated Flights    = SUM ( bi_fact_carrier_origin_month[operated_flights] )
On-time Arrivals    = SUM ( bi_fact_carrier_origin_month[on_time_arrivals] )
A14 %               = DIVIDE ( [On-time Arrivals], [Operated Flights] ) * 100
Schedule Reliability % = DIVIDE ( [On-time Arrivals], [Scheduled Flights] ) * 100
Completion Factor % = ( 1 - DIVIDE ( SUM ( bi_fact_carrier_origin_month[cancelled_flights] ), [Scheduled Flights] ) ) * 100
D15 %               = DIVIDE ( SUM ( bi_fact_carrier_origin_month[late_departures] ),
                               SUM ( bi_fact_carrier_origin_month[departed_flights] ) ) * 100
Cause Minutes       = SUM ( bi_fact_carrier_origin_month[carrier_delay_min] ) + SUM ( bi_fact_carrier_origin_month[late_aircraft_delay_min] )
                    + SUM ( bi_fact_carrier_origin_month[nas_delay_min] ) + SUM ( bi_fact_carrier_origin_month[weather_delay_min] )
                    + SUM ( bi_fact_carrier_origin_month[security_delay_min] )
Controllable Min per Flight = DIVIDE ( SUM ( bi_fact_carrier_origin_month[carrier_delay_min] ), [Operated Flights] )
Late Aircraft Min per Flight = DIVIDE ( SUM ( bi_fact_carrier_origin_month[late_aircraft_delay_min] ), [Operated Flights] )
Late Aircraft Share % = DIVIDE ( SUM ( bi_fact_carrier_origin_month[late_aircraft_delay_min] ), [Cause Minutes] ) * 100
A14 % vs Prior Month =
    VAR cur = [A14 %]
    VAR prev = CALCULATE ( [A14 %], DATEADD ( bi_dim_month[month_start], -1, MONTH ) )
    RETURN cur - prev
A14 Target Gap      = [A14 %] - 80
```

## Pages

| Page | Visuals | Key interaction |
|---|---|---|
| 1. Network summary | KPI cards (A14, schedule reliability, completion factor, D15, controllable min/flight) with prior-month delta; monthly A14 line with 80% target line; cause-mix stacked column | Month slicer; carrier slicer |
| 2. Carrier benchmark | Bar of A14 by carrier with chronic share tooltip; matrix of cause minutes per flight by carrier | Drill-through to station page |
| 3. Station | Top-20 origins by D15; scatter of controllable vs late-aircraft minutes per flight (size = departures) | Airport slicer; tooltip with median taxi-out |
| 4. Rotations | Leg-of-day D15 column; turn-bucket knock-on clustered column; pass-through % line | Static tables from the pipeline |
| 5. Chronic watchlist | Table of watchlist flights with conditional formatting on late30_pct; repeat flag icon; count card | Export to Excel; link to review case |

**Tableau equivalent:** same extracts as a relationship model; A14 as `SUM([on_time_arrivals]) / SUM([operated_flights])`; prior-month delta with a `LOOKUP(..., -1)` table calculation along month.

**Row-level security (if deployed in an airline):** station managers see their own origin airports; carrier filter locked to the user's airline.
