-- 01_staging_dq.sql
-- Typed staging table and data-quality checks. Source: BTS Reporting Carrier On-Time Performance,
-- November 2025 - October 2026 (slim Parquet extracts built by scripts/download_data.py).
-- The pipeline replaces {RAW_GLOB} with the path to data/raw/otp_*.parquet.

CREATE OR REPLACE TABLE raw_flights AS
SELECT * FROM read_parquet('{RAW_GLOB}');

CREATE OR REPLACE TABLE stg_flights AS
SELECT
    CAST(FlightDate AS DATE)                                   AS flight_date,
    STRFTIME(CAST(FlightDate AS DATE), '%Y-%m')                AS month,
    Reporting_Airline                                          AS carrier,
    NULLIF(TRIM(Tail_Number), '')                              AS tail_number,
    Flight_Number_Reporting_Airline                            AS flight_number,
    Origin                                                     AS origin,
    OriginCityName                                             AS origin_city,
    Dest                                                       AS dest,
    -- 'hhmm' local clock times converted to minutes after midnight (2400 = 1440)
    (CAST(CRSDepTime AS INT) // 100) * 60 + CAST(CRSDepTime AS INT) % 100 AS crs_dep_min,
    (CAST(CRSArrTime AS INT) // 100) * 60 + CAST(CRSArrTime AS INT) % 100 AS crs_arr_min,
    CAST(DepDelay AS DOUBLE)                                   AS dep_delay,
    CAST(ArrDelay AS DOUBLE)                                   AS arr_delay,
    CAST(DepDel15 AS DOUBLE) = 1                               AS dep_late15,
    CAST(ArrDel15 AS DOUBLE) = 1                               AS arr_late15,
    CAST(Cancelled AS DOUBLE) = 1                              AS cancelled,
    NULLIF(CancellationCode, '')                               AS cancellation_code,
    CAST(Diverted AS DOUBLE) = 1                               AS diverted,
    CAST(TaxiOut AS DOUBLE)                                    AS taxi_out,
    CAST(Distance AS DOUBLE)                                   AS distance,
    CAST(CarrierDelay AS DOUBLE)                               AS carrier_delay,
    CAST(WeatherDelay AS DOUBLE)                               AS weather_delay,
    CAST(NASDelay AS DOUBLE)                                   AS nas_delay,
    CAST(SecurityDelay AS DOUBLE)                              AS security_delay,
    CAST(LateAircraftDelay AS DOUBLE)                          AS late_aircraft_delay
FROM raw_flights;

-- Operated = flew and arrived at the scheduled destination (not cancelled, not diverted).
CREATE OR REPLACE VIEW v_operated AS
SELECT * FROM stg_flights WHERE NOT cancelled AND NOT diverted;

CREATE OR REPLACE TABLE dq_checks AS
WITH s AS (SELECT * FROM stg_flights)
SELECT 'rows loaded' AS check_name, COUNT(*)::BIGINT AS failing_rows, COUNT(*)::BIGINT AS base_rows, 'info' AS severity FROM s
UNION ALL SELECT 'duplicate flight keys (date, carrier, flight no, origin, dest, sched dep)',
    (SELECT COUNT(*) - COUNT(DISTINCT (flight_date, carrier, flight_number, origin, dest, crs_dep_min)) FROM s), COUNT(*), 'fail' FROM s
UNION ALL SELECT 'flight date outside Nov 2025 - Oct 2026',
    COUNT(*) FILTER (WHERE flight_date NOT BETWEEN DATE '2025-11-01' AND DATE '2026-10-31'), COUNT(*), 'fail' FROM s
UNION ALL SELECT 'cancelled flight without cancellation code',
    COUNT(*) FILTER (WHERE cancelled AND cancellation_code IS NULL), COUNT(*) FILTER (WHERE cancelled), 'fail' FROM s
UNION ALL SELECT 'operated flight without arrival delay',
    COUNT(*) FILTER (WHERE NOT cancelled AND NOT diverted AND arr_delay IS NULL), COUNT(*) FILTER (WHERE NOT cancelled AND NOT diverted), 'fail' FROM s
UNION ALL SELECT 'late arrival (15+) without cause minutes',
    COUNT(*) FILTER (WHERE arr_late15 AND carrier_delay IS NULL), COUNT(*) FILTER (WHERE arr_late15), 'warn' FROM s
UNION ALL SELECT 'late arrival where cause minutes differ from arrival delay by > 1 min',
    COUNT(*) FILTER (WHERE arr_late15 AND carrier_delay IS NOT NULL AND ABS(carrier_delay + weather_delay + nas_delay + security_delay + late_aircraft_delay - arr_delay) > 1),
    COUNT(*) FILTER (WHERE arr_late15), 'warn' FROM s
UNION ALL SELECT 'missing tail number',
    COUNT(*) FILTER (WHERE tail_number IS NULL), COUNT(*), 'warn' FROM s
UNION ALL SELECT 'missing tail number on operated flights',
    COUNT(*) FILTER (WHERE tail_number IS NULL AND NOT cancelled AND NOT diverted), COUNT(*) FILTER (WHERE NOT cancelled AND NOT diverted), 'warn' FROM s;
