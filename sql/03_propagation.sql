-- 03_propagation.sql
-- How delay travels through an aircraft's day. Legs are sequenced per tail number and scheduled
-- departure date by scheduled departure time. A pair (inbound leg -> next leg) is kept only when
-- both legs operated, the inbound destination equals the next origin (continuity), and the
-- scheduled turn is 0-240 minutes (both times are local at the connecting airport).

CREATE OR REPLACE TABLE fct_rotation_legs AS
SELECT
    f.*,
    ROW_NUMBER() OVER w                        AS leg_of_day,
    LAG(dest) OVER w                           AS prev_dest,
    LAG(crs_arr_min) OVER w                    AS prev_crs_arr_min,
    LAG(crs_dep_min) OVER w                    AS prev_crs_dep_min,
    LAG(arr_delay) OVER w                      AS prev_arr_delay,
    LAG(cancelled OR diverted) OVER w          AS prev_not_operated
FROM stg_flights f
WHERE tail_number IS NOT NULL
WINDOW w AS (PARTITION BY carrier, tail_number, flight_date ORDER BY crs_dep_min, crs_arr_min, flight_number, origin, dest);

CREATE OR REPLACE TABLE fct_turns AS
SELECT
    *,
    crs_dep_min - prev_crs_arr_min AS sched_turn_min,
    CASE WHEN crs_dep_min - prev_crs_arr_min <= 35 THEN '1: <=35 min'
         WHEN crs_dep_min - prev_crs_arr_min <= 45 THEN '2: 36-45 min'
         WHEN crs_dep_min - prev_crs_arr_min <= 60 THEN '3: 46-60 min'
         WHEN crs_dep_min - prev_crs_arr_min <= 90 THEN '4: 61-90 min'
         ELSE '5: 91-240 min' END AS turn_bucket
FROM fct_rotation_legs
WHERE leg_of_day > 1
  AND prev_dest = origin
  AND NOT prev_not_operated
  AND NOT cancelled AND NOT diverted
  AND prev_arr_delay IS NOT NULL AND dep_delay IS NOT NULL
  AND crs_dep_min - prev_crs_arr_min BETWEEN 0 AND 240;

-- Departure punctuality by the leg's position in the aircraft's day.
CREATE OR REPLACE TABLE kpi_leg_position AS
SELECT
    CASE WHEN leg_of_day >= 5 THEN '5+' ELSE CAST(leg_of_day AS VARCHAR) END AS leg_of_day,
    COUNT(*) AS operated_legs,
    ROUND(100.0 * AVG(dep_late15::INT), 2) AS d15_pct,
    ROUND(AVG(GREATEST(dep_delay, 0)), 2) AS avg_dep_delay_min,
    ROUND(SUM(late_aircraft_delay) / COUNT(*), 2) AS late_aircraft_min_per_leg
FROM fct_rotation_legs
WHERE NOT cancelled AND NOT diverted AND dep_delay IS NOT NULL
GROUP BY 1 ORDER BY 1;

-- Knock-on: after a late inbound (arrived 15+ min late), how often the next leg leaves 15+ late,
-- and how many inbound minutes the turn absorbed, by scheduled turn length.
CREATE OR REPLACE TABLE kpi_turn_buffer AS
SELECT
    turn_bucket,
    COUNT(*) AS turns,
    COUNT(*) FILTER (WHERE prev_arr_delay >= 15) AS late_inbound_turns,
    ROUND(100.0 * AVG(dep_late15::INT) FILTER (WHERE prev_arr_delay < 15), 2) AS d15_pct_after_on_time_inbound,
    ROUND(100.0 * AVG(dep_late15::INT) FILTER (WHERE prev_arr_delay >= 15), 2) AS d15_pct_after_late_inbound,
    ROUND(AVG(prev_arr_delay) FILTER (WHERE prev_arr_delay >= 15), 1) AS avg_inbound_delay_min,
    ROUND(AVG(GREATEST(dep_delay, 0)) FILTER (WHERE prev_arr_delay >= 15), 1) AS avg_outbound_dep_delay_min,
    ROUND(100.0 * SUM(GREATEST(dep_delay, 0)) FILTER (WHERE prev_arr_delay >= 15)
          / SUM(prev_arr_delay) FILTER (WHERE prev_arr_delay >= 15), 1) AS pass_through_pct
FROM fct_turns GROUP BY turn_bucket ORDER BY turn_bucket;

CREATE OR REPLACE TABLE kpi_propagation_overall AS
SELECT
    COUNT(*) AS turns,
    ROUND(100.0 * AVG((prev_arr_delay >= 15)::INT), 2) AS late_inbound_pct,
    ROUND(100.0 * AVG(dep_late15::INT) FILTER (WHERE prev_arr_delay >= 15), 2) AS d15_pct_after_late_inbound,
    ROUND(100.0 * AVG(dep_late15::INT) FILTER (WHERE prev_arr_delay < 15), 2) AS d15_pct_after_on_time_inbound,
    ROUND(100.0 * COUNT(*) FILTER (WHERE prev_arr_delay >= 15 AND dep_late15) / COUNT(*) FILTER (WHERE dep_late15), 2) AS late_departures_with_late_inbound_pct,
    ROUND(MEDIAN(sched_turn_min), 0) AS median_sched_turn_min
FROM fct_turns;
