# KPI definitions

All KPIs are calculated in [sql/02_otp_kpis.sql](../sql/02_otp_kpis.sql), [sql/03_propagation.sql](../sql/03_propagation.sql) and [sql/04_chronic_delays.sql](../sql/04_chronic_delays.sql) from the BTS Reporting Carrier On-Time Performance files. "Scheduled" means every row in the files (operated, cancelled or diverted). "Operated" means not cancelled and not diverted.

| KPI | Definition | Grain | Direction | Proposed target (case study) |
|---|---|---|---|---|
| A14 on-time arrival % | Operated flights arriving less than 15 minutes after scheduled arrival (`ArrDel15 = 0`) / operated flights | Flight | Higher is better | 80% network, 85% for first departures of the day |
| Schedule reliability % | On-time arrivals / scheduled flights (cancelled and diverted count as failures) | Flight | Higher is better | Report next to A14 so cancellations cannot flatter A14 |
| Completion factor % | 1 - cancelled / scheduled | Flight | Higher is better | 99% |
| D15 late departure % | Departed flights (not cancelled) leaving 15+ minutes late / departed flights | Flight | Lower is better | 15% for legs 2+ |
| Delay minutes per operated flight | Sum of the five cause fields / operated flights | Flight | Lower is better | Trend, no fixed target |
| Cause share % | Minutes for one cause / minutes across all five causes. Causes are reported only for arrivals 15+ min late | Cause | - | - |
| Controllable delay minutes per flight | `CarrierDelay` minutes / operated flights. BTS "carrier" cause = within the airline's control (crew, maintenance, cleaning, baggage, fuelling) | Carrier, airport, month | Lower is better | -10% year on year |
| Late-aircraft minutes per flight | `LateAircraftDelay` minutes / operated flights: delay caused by the same aircraft arriving late from its previous leg | Carrier, airport, time block | Lower is better | -15% on piloted rotations |
| Leg of day | Position of a flight in its aircraft's day: rows ordered by carrier, tail number and scheduled departure date, then scheduled departure time | Leg | - | - |
| Scheduled turn (minutes) | Next leg scheduled departure - previous leg scheduled arrival, at the same airport (local clock); pairs kept only when both legs operated and the previous destination is the next origin; 0-240 minutes | Turn | - | - |
| Knock-on rate % | Next-leg D15 % where the inbound leg arrived 15+ minutes late | Turn bucket | Lower is better | Below 80% for 36-45 min turns |
| Pass-through % | Sum of next-leg departure delay (negative set to 0) / sum of inbound arrival delay, for late inbound turns. Above 100% means the turn added delay | Turn bucket | Lower is better | Below 100% for every bucket |
| Chronically delayed flight | Flight key (carrier, flight number, origin, destination) operated 10+ times in a month and more than 30 minutes late or cancelled on more than 50% of them (US DOT definition, 14 CFR 399.81) | Flight-month | Fewer is better | Zero flights chronic 2 months in a row |
| Chronic persistence % | Of eligible flight keys chronic in month m and operated 10+ times in m+1, share chronic again in m+1 | Month pair | Lower is better | Trend |

## Notes

- Times in the files are local clock times at each airport; turn times are measured at one airport, so no time-zone conversion is needed. Turns that cross midnight are excluded.
- A14 follows the BTS on-time definition (arrival within 14 minutes of schedule). BTS monthly press releases report "on-time" as a share of scheduled operations; that corresponds to schedule reliability here.
- Regional carriers (SkyWest, Envoy, PSA, Republic) fly under partner brands such as American Eagle, Delta Connection and United Express. BTS reports them under the operating carrier.
