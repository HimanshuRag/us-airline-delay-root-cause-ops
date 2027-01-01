-- 04_chronic_delays.sql
-- Chronically delayed flights, following the US DOT definition used in 14 CFR 399.81:
-- a regularly scheduled flight operated at least 10 times in a month that arrives more than
-- 30 minutes late (cancellations count as late) more than 50% of the time.
-- Flight key here = carrier + flight number + origin + destination (BTS does not publish the
-- marketing schedule, so this is an approximation of "flight" as DOT applies it).

CREATE OR REPLACE TABLE fct_flight_month AS
SELECT
    month, carrier, flight_number, origin, dest,
    COUNT(*) AS scheduled,
    COUNT(*) FILTER (WHERE cancelled OR arr_delay > 30) AS late30_or_cancelled,
    ROUND(100.0 * COUNT(*) FILTER (WHERE cancelled OR arr_delay > 30) / COUNT(*), 1) AS late30_pct,
    COUNT(*) >= 10 AND COUNT(*) FILTER (WHERE cancelled OR arr_delay > 30) > 0.5 * COUNT(*) AS chronic
FROM stg_flights
GROUP BY ALL;

CREATE OR REPLACE TABLE kpi_chronic_by_month AS
SELECT
    month,
    COUNT(*) FILTER (WHERE scheduled >= 10) AS eligible_flight_keys,
    COUNT(*) FILTER (WHERE chronic) AS chronic_flight_keys,
    ROUND(100.0 * COUNT(*) FILTER (WHERE chronic) / COUNT(*) FILTER (WHERE scheduled >= 10), 2) AS chronic_pct
FROM fct_flight_month GROUP BY month ORDER BY month;

CREATE OR REPLACE TABLE kpi_chronic_by_carrier AS
SELECT
    carrier,
    COUNT(*) FILTER (WHERE scheduled >= 10) AS eligible_flight_months,
    COUNT(*) FILTER (WHERE chronic) AS chronic_flight_months,
    ROUND(100.0 * COUNT(*) FILTER (WHERE chronic) / COUNT(*) FILTER (WHERE scheduled >= 10), 2) AS chronic_pct
FROM fct_flight_month GROUP BY carrier ORDER BY chronic_pct DESC;

-- Persistence: is a flight that is chronic this month chronic again next month?
-- This is what makes a monthly watchlist worth acting on.
CREATE OR REPLACE TABLE kpi_chronic_persistence AS
WITH pairs AS (
    SELECT a.month, a.chronic AS chronic_now, b.chronic AS chronic_next
    FROM fct_flight_month a
    JOIN fct_flight_month b
      ON a.carrier = b.carrier AND a.flight_number = b.flight_number AND a.origin = b.origin AND a.dest = b.dest
     AND STRFTIME(CAST(a.month || '-01' AS DATE) + INTERVAL 1 MONTH, '%Y-%m') = b.month
    WHERE a.scheduled >= 10 AND b.scheduled >= 10
)
SELECT
    CASE WHEN chronic_now THEN 'chronic this month' ELSE 'not chronic this month' END AS group_now,
    COUNT(*) AS flight_month_pairs,
    COUNT(*) FILTER (WHERE chronic_next) AS chronic_next_month,
    ROUND(100.0 * AVG(chronic_next::INT), 2) AS chronic_next_month_pct
FROM pairs GROUP BY 1 ORDER BY 1;

-- Watchlist for the latest month (October 2026): chronic flights, worst first.
CREATE OR REPLACE TABLE proposed_chronic_watchlist AS
SELECT
    m.carrier, m.flight_number, m.origin, m.dest, m.scheduled, m.late30_or_cancelled, m.late30_pct,
    p.chronic AS chronic_previous_month
FROM fct_flight_month m
LEFT JOIN fct_flight_month p
  ON p.carrier = m.carrier AND p.flight_number = m.flight_number AND p.origin = m.origin AND p.dest = m.dest
 AND p.month = '2026-09'
WHERE m.month = '2026-10' AND m.chronic
ORDER BY m.late30_pct DESC, m.scheduled DESC, m.carrier, m.flight_number;
