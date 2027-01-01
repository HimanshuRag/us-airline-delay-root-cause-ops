-- 02_otp_kpis.sql
-- On-time performance, completion and delay-cause KPIs. Definitions: docs/kpi_definitions.md.

-- Cause minutes are reported only for arrivals 15+ minutes late; they are summed as published.
CREATE OR REPLACE MACRO cause_total(c, w, n, s, l) AS COALESCE(c,0) + COALESCE(w,0) + COALESCE(n,0) + COALESCE(s,0) + COALESCE(l,0);

CREATE OR REPLACE TABLE kpi_overall AS
SELECT
    COUNT(*)                                                             AS scheduled_flights,
    COUNT(*) FILTER (WHERE NOT cancelled AND NOT diverted)               AS operated_flights,
    COUNT(*) FILTER (WHERE cancelled)                                    AS cancelled_flights,
    COUNT(*) FILTER (WHERE diverted)                                     AS diverted_flights,
    COUNT(DISTINCT carrier)                                              AS carriers,
    COUNT(DISTINCT origin)                                               AS origin_airports,
    ROUND(100.0 * COUNT(*) FILTER (WHERE NOT cancelled AND NOT diverted AND NOT arr_late15)
          / COUNT(*) FILTER (WHERE NOT cancelled AND NOT diverted), 2)   AS a14_pct,
    ROUND(100.0 * COUNT(*) FILTER (WHERE NOT cancelled AND NOT diverted AND NOT arr_late15) / COUNT(*), 2) AS schedule_reliability_pct,
    ROUND(100.0 * (1 - AVG(cancelled::INT)), 2)                          AS completion_factor_pct,
    ROUND(100.0 * AVG(dep_late15::INT) FILTER (WHERE NOT cancelled), 2)  AS d15_pct,
    ROUND(SUM(cause_total(carrier_delay, weather_delay, nas_delay, security_delay, late_aircraft_delay)) / COUNT(*) FILTER (WHERE NOT cancelled AND NOT diverted), 2) AS delay_min_per_operated_flight,
    ROUND(AVG(arr_delay) FILTER (WHERE arr_late15), 1)                   AS avg_arr_delay_when_late
FROM stg_flights;

CREATE OR REPLACE TABLE kpi_cause_mix AS
WITH t AS (
    SELECT 'Carrier (controllable)' AS cause, SUM(carrier_delay) AS minutes FROM stg_flights
    UNION ALL SELECT 'Late-arriving aircraft', SUM(late_aircraft_delay) FROM stg_flights
    UNION ALL SELECT 'National Aviation System', SUM(nas_delay) FROM stg_flights
    UNION ALL SELECT 'Extreme weather', SUM(weather_delay) FROM stg_flights
    UNION ALL SELECT 'Security', SUM(security_delay) FROM stg_flights
)
SELECT cause, CAST(minutes AS BIGINT) AS delay_minutes, ROUND(100.0 * minutes / SUM(minutes) OVER (), 2) AS share_pct
FROM t ORDER BY minutes DESC;

CREATE OR REPLACE TABLE kpi_by_month AS
SELECT
    month,
    COUNT(*) AS scheduled_flights,
    ROUND(100.0 * COUNT(*) FILTER (WHERE NOT cancelled AND NOT diverted AND NOT arr_late15)
          / COUNT(*) FILTER (WHERE NOT cancelled AND NOT diverted), 2) AS a14_pct,
    ROUND(100.0 * AVG(cancelled::INT), 2) AS cancel_pct,
    ROUND(SUM(carrier_delay) / COUNT(*), 2) AS carrier_min_per_flight,
    ROUND(SUM(late_aircraft_delay) / COUNT(*), 2) AS late_aircraft_min_per_flight,
    ROUND(SUM(nas_delay) / COUNT(*), 2) AS nas_min_per_flight,
    ROUND(SUM(weather_delay) / COUNT(*), 2) AS weather_min_per_flight,
    ROUND(SUM(security_delay) / COUNT(*), 2) AS security_min_per_flight
FROM stg_flights GROUP BY month ORDER BY month;

CREATE OR REPLACE TABLE kpi_by_carrier AS
SELECT
    carrier,
    COUNT(*) AS scheduled_flights,
    ROUND(100.0 * COUNT(*) FILTER (WHERE NOT cancelled AND NOT diverted AND NOT arr_late15)
          / COUNT(*) FILTER (WHERE NOT cancelled AND NOT diverted), 2) AS a14_pct,
    ROUND(100.0 * AVG(cancelled::INT), 2) AS cancel_pct,
    ROUND(100.0 * COUNT(*) FILTER (WHERE cancellation_code = 'A') / COUNT(*), 2) AS carrier_cancel_pct,
    ROUND(SUM(carrier_delay) / COUNT(*) FILTER (WHERE NOT cancelled AND NOT diverted), 2) AS carrier_min_per_flight,
    ROUND(SUM(late_aircraft_delay) / COUNT(*) FILTER (WHERE NOT cancelled AND NOT diverted), 2) AS late_aircraft_min_per_flight,
    ROUND(100.0 * SUM(carrier_delay + late_aircraft_delay) / SUM(cause_total(carrier_delay, weather_delay, nas_delay, security_delay, late_aircraft_delay)), 2) AS carrier_plus_late_aircraft_share_pct
FROM stg_flights GROUP BY carrier ORDER BY scheduled_flights DESC;

-- Departure punctuality by scheduled departure time block (local time at origin).
CREATE OR REPLACE TABLE kpi_by_dep_block AS
SELECT
    CASE WHEN crs_dep_min < 360 THEN '00:00-05:59' WHEN crs_dep_min < 540 THEN '06:00-08:59'
         WHEN crs_dep_min < 720 THEN '09:00-11:59' WHEN crs_dep_min < 900 THEN '12:00-14:59'
         WHEN crs_dep_min < 1080 THEN '15:00-17:59' WHEN crs_dep_min < 1260 THEN '18:00-20:59'
         ELSE '21:00-23:59' END AS dep_block,
    COUNT(*) AS scheduled_flights,
    ROUND(100.0 * AVG(dep_late15::INT) FILTER (WHERE NOT cancelled), 2) AS d15_pct,
    ROUND(100.0 * COUNT(*) FILTER (WHERE NOT cancelled AND NOT diverted AND NOT arr_late15)
          / COUNT(*) FILTER (WHERE NOT cancelled AND NOT diverted), 2) AS a14_pct,
    ROUND(SUM(carrier_delay) / COUNT(*) FILTER (WHERE NOT cancelled AND NOT diverted), 2) AS carrier_min_per_flight,
    ROUND(SUM(late_aircraft_delay) / COUNT(*) FILTER (WHERE NOT cancelled AND NOT diverted), 2) AS late_aircraft_min_per_flight
FROM stg_flights GROUP BY 1 ORDER BY 1;

-- Largest origin airports: departure punctuality and taxi-out.
CREATE OR REPLACE TABLE kpi_by_origin AS
SELECT
    origin,
    ANY_VALUE(origin_city) AS origin_city,
    COUNT(*) AS scheduled_departures,
    ROUND(100.0 * AVG(dep_late15::INT) FILTER (WHERE NOT cancelled), 2) AS d15_pct,
    ROUND(100.0 * AVG(cancelled::INT), 2) AS cancel_pct,
    ROUND(MEDIAN(taxi_out), 1) AS median_taxi_out_min
FROM stg_flights GROUP BY origin
QUALIFY ROW_NUMBER() OVER (ORDER BY COUNT(*) DESC) <= 20
ORDER BY scheduled_departures DESC;
