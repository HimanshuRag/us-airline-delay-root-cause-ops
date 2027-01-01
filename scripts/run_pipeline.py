#!/usr/bin/env python3
"""Run the SQL analysis and build tables, charts, Power BI extracts and the headline summary."""
from __future__ import annotations

import json
import math
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from download_data import RAW, ROOT, verify_all

DB = ROOT / "outputs" / "airline_delay_root_cause.duckdb"
TABLES = ROOT / "outputs" / "tables"
CHARTS = ROOT / "outputs" / "charts"
BI = ROOT / "outputs" / "bi"
SQL = ROOT / "sql"

NAVY = "#1f4e79"
TEAL = "#2a9d8f"
RED = "#c0392b"
GOLD = "#d4a017"
GREY = "#8c8c8c"

plt.rcParams.update({"svg.hashsalt": "us-airline-delay-root-cause-ops", "font.size": 10})

# Reporting-carrier codes in the BTS files (marketing partners are not shown).
CARRIERS = {
    "AA": "American Airlines", "AS": "Alaska Airlines", "B6": "JetBlue Airways", "DL": "Delta Air Lines",
    "F9": "Frontier Airlines", "G4": "Allegiant Air", "HA": "Hawaiian Airlines", "MQ": "Envoy Air",
    "NK": "Spirit Air Lines", "OH": "PSA Airlines", "OO": "SkyWest Airlines", "UA": "United Air Lines",
    "WN": "Southwest Airlines", "YX": "Republic Airways",
}

EXPORT_TABLES = [
    "dq_checks", "kpi_overall", "kpi_cause_mix", "kpi_by_month", "kpi_by_carrier", "kpi_by_dep_block",
    "kpi_by_origin", "kpi_leg_position", "kpi_turn_buffer", "kpi_propagation_overall",
    "kpi_chronic_by_month", "kpi_chronic_by_carrier", "kpi_chronic_persistence", "proposed_chronic_watchlist",
]

# Turn-buffer pilot design assumptions (proposed, not observed).
PILOT_MAX_TURN = 45          # pilot population: scheduled turns of 45 minutes or less
PILOT_REDUCTION = 0.10       # relative reduction in next-leg D15 worth detecting
ALPHA_Z = 1.959964           # two-sided 5% significance
POWER_Z = 0.841621           # 80% power


def build_database() -> duckdb.DuckDBPyConnection:
    DB.parent.mkdir(parents=True, exist_ok=True)
    for path in (DB, DB.with_suffix(".duckdb.wal")):
        if path.exists():
            path.unlink()
    con = duckdb.connect(str(DB))
    raw_glob = (RAW / "otp_*.parquet").as_posix()
    for sql_file in sorted(SQL.glob("*.sql")):
        con.execute(sql_file.read_text(encoding="utf-8").replace("{RAW_GLOB}", raw_glob))
    return con


def export_tables(con: duckdb.DuckDBPyConnection) -> dict[str, pd.DataFrame]:
    TABLES.mkdir(parents=True, exist_ok=True)
    frames = {}
    for name in EXPORT_TABLES:
        df = con.sql(f"SELECT * FROM {name}").df()
        if "carrier" in df.columns:
            df.insert(df.columns.get_loc("carrier") + 1, "carrier_name", df["carrier"].map(CARRIERS))
        df.to_csv(TABLES / f"{name}.csv", index=False)
        frames[name] = df
    return frames


def pilot_sample_size(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    p0 = con.execute(
        f"SELECT AVG(dep_late15::INT) FROM fct_turns WHERE sched_turn_min <= {PILOT_MAX_TURN}"
    ).fetchone()[0]
    p1 = p0 * (1 - PILOT_REDUCTION)
    pbar = (p0 + p1) / 2
    n = (ALPHA_Z * math.sqrt(2 * pbar * (1 - pbar)) + POWER_Z * math.sqrt(p0 * (1 - p0) + p1 * (1 - p1))) ** 2 / (p0 - p1) ** 2
    daily = con.execute(
        f"SELECT COUNT(*) / COUNT(DISTINCT flight_date) FROM fct_turns WHERE sched_turn_min <= {PILOT_MAX_TURN}"
    ).fetchone()[0]
    df = pd.DataFrame([{
        "population": f"operated turns scheduled at <= {PILOT_MAX_TURN} min",
        "baseline_d15_pct": round(100 * p0, 2),
        "target_d15_pct": round(100 * p1, 2),
        "relative_reduction_pct": round(100 * PILOT_REDUCTION, 1),
        "alpha_two_sided": 0.05,
        "power": 0.80,
        "turns_per_arm": math.ceil(n),
        "network_turns_per_day_in_population": round(daily, 1),
    }])
    df.to_csv(TABLES / "pilot_sample_size.csv", index=False)
    return df


def export_bi(con: duckdb.DuckDBPyConnection) -> None:
    BI.mkdir(parents=True, exist_ok=True)
    con.execute(f"""
        COPY (
            SELECT month, carrier, origin,
                   COUNT(*) AS scheduled_flights,
                   COUNT(*) FILTER (WHERE NOT cancelled AND NOT diverted) AS operated_flights,
                   COUNT(*) FILTER (WHERE NOT cancelled AND NOT diverted AND NOT arr_late15) AS on_time_arrivals,
                   COUNT(*) FILTER (WHERE NOT cancelled AND dep_late15) AS late_departures,
                   COUNT(*) FILTER (WHERE NOT cancelled) AS departed_flights,
                   COUNT(*) FILTER (WHERE cancelled) AS cancelled_flights,
                   COUNT(*) FILTER (WHERE diverted) AS diverted_flights,
                   CAST(COALESCE(SUM(carrier_delay), 0) AS BIGINT) AS carrier_delay_min,
                   CAST(COALESCE(SUM(late_aircraft_delay), 0) AS BIGINT) AS late_aircraft_delay_min,
                   CAST(COALESCE(SUM(nas_delay), 0) AS BIGINT) AS nas_delay_min,
                   CAST(COALESCE(SUM(weather_delay), 0) AS BIGINT) AS weather_delay_min,
                   CAST(COALESCE(SUM(security_delay), 0) AS BIGINT) AS security_delay_min
            FROM stg_flights GROUP BY ALL ORDER BY month, carrier, origin
        ) TO '{(BI / "bi_fact_carrier_origin_month.csv").as_posix()}' (HEADER)""")
    con.execute(f"""
        COPY (
            SELECT origin AS airport, ANY_VALUE(origin_city) AS city, COUNT(*) AS scheduled_departures
            FROM stg_flights GROUP BY origin ORDER BY origin
        ) TO '{(BI / "bi_dim_airport.csv").as_posix()}' (HEADER)""")
    pd.DataFrame(sorted(CARRIERS.items()), columns=["carrier", "carrier_name"]).to_csv(BI / "bi_dim_carrier.csv", index=False)
    months = con.sql("SELECT DISTINCT month FROM stg_flights ORDER BY month").df()
    months["month_start"] = pd.to_datetime(months["month"] + "-01").dt.date
    months["season"] = pd.to_datetime(months["month_start"]).dt.month.map(
        lambda m: "winter" if m in (12, 1, 2) else "spring" if m in (3, 4, 5) else "summer" if m in (6, 7, 8) else "autumn")
    months.to_csv(BI / "bi_dim_month.csv", index=False)


def _save(fig, name: str) -> None:
    CHARTS.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(CHARTS / name, format="svg", metadata={"Date": None})
    plt.close(fig)


def make_charts(f: dict[str, pd.DataFrame]) -> None:
    m = f["kpi_by_month"]
    fig, ax = plt.subplots(figsize=(9, 4.2))
    ax.plot(m["month"], m["a14_pct"], marker="o", color=NAVY, label="A14 on-time arrival %")
    ax.set_ylim(60, 90)
    ax.set_ylabel("On-time arrivals, operated flights (%)")
    ax2 = ax.twinx()
    ax2.bar(m["month"], m["cancel_pct"], color=RED, alpha=0.35, label="Cancelled %")
    ax2.set_ylim(0, 10)
    ax2.set_ylabel("Cancelled (%)")
    ax.tick_params(axis="x", rotation=45)
    handles = ax.get_legend_handles_labels()[0] + ax2.get_legend_handles_labels()[0]
    ax.legend(handles, [h.get_label() for h in handles], loc="upper center", ncol=2, fontsize=8)
    ax.set_title("US network on-time arrivals (A14) and cancellations, Nov 2025 - Oct 2026")
    _save(fig, "01_monthly_a14_cancellations.svg")

    fig, ax = plt.subplots(figsize=(9, 4.4))
    parts = [("late_aircraft_min_per_flight", "Late-arriving aircraft", GOLD),
             ("carrier_min_per_flight", "Carrier", RED),
             ("nas_min_per_flight", "National Aviation System", NAVY),
             ("weather_min_per_flight", "Extreme weather", TEAL),
             ("security_min_per_flight", "Security", GREY)]
    bottom = [0.0] * len(m)
    for col, label, colour in parts:
        ax.bar(m["month"], m[col], bottom=bottom, color=colour, label=label)
        bottom = [b + v for b, v in zip(bottom, m[col])]
    ax.set_ylabel("Delay minutes per scheduled flight")
    ax.set_ylim(0, 28)
    ax.tick_params(axis="x", rotation=45)
    ax.legend(fontsize=8, loc="upper left", ncol=3)
    ax.set_title("Reported delay minutes by cause: late aircraft and carrier dominate")
    _save(fig, "02_delay_cause_by_month.svg")

    b = f["kpi_by_dep_block"]
    fig, ax = plt.subplots(figsize=(9, 4))
    ax.bar(b["dep_block"], b["d15_pct"], color=NAVY, label="Departures 15+ min late (%)")
    ax.set_ylabel("D15 late departures (%)")
    ax2 = ax.twinx()
    ax2.plot(b["dep_block"], b["late_aircraft_min_per_flight"], color=GOLD, marker="o", label="Late-aircraft minutes per flight")
    ax2.set_ylabel("Late-aircraft minutes per operated flight")
    handles = ax.get_legend_handles_labels()[0] + ax2.get_legend_handles_labels()[0]
    ax.legend(handles, [h.get_label() for h in handles], loc="upper left", fontsize=8)
    ax.set_title("Delay builds through the day as late aircraft carry it forward")
    _save(fig, "03_time_of_day_d15.svg")

    lp = f["kpi_leg_position"]
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.bar(lp["leg_of_day"].astype(str), lp["d15_pct"], color=[TEAL] + [NAVY] * (len(lp) - 1))
    for x, v in zip(lp["leg_of_day"].astype(str), lp["d15_pct"]):
        ax.text(x, v + 0.6, f"{v:.1f}%", ha="center", fontsize=9)
    ax.set_xlabel("Leg of the aircraft's day")
    ax.set_ylabel("D15 late departures (%)")
    ax.set_ylim(0, 45)
    ax.set_title("First departures are protected; every later leg inherits more delay")
    _save(fig, "04_leg_position_d15.svg")

    t = f["kpi_turn_buffer"]
    labels = [s.split(": ")[1] for s in t["turn_bucket"]]
    fig, ax = plt.subplots(figsize=(8, 4))
    x = range(len(t))
    ax.bar([i - 0.2 for i in x], t["d15_pct_after_late_inbound"], 0.4, color=RED, label="Inbound arrived 15+ min late")
    ax.bar([i + 0.2 for i in x], t["d15_pct_after_on_time_inbound"], 0.4, color=TEAL, label="Inbound on time")
    ax.set_xticks(list(x))
    ax.set_xticklabels(labels)
    ax.set_xlabel("Scheduled turn time at the connecting airport")
    ax.set_ylabel("Next leg departs 15+ min late (%)")
    ax.set_ylim(0, 105)
    ax.legend(fontsize=8)
    ax.set_title("Short turns pass late inbound delay straight through")
    _save(fig, "05_turn_buffer_knock_on.svg")

    c = f["kpi_by_carrier"].merge(f["kpi_chronic_by_carrier"][["carrier", "chronic_pct"]], on="carrier")
    c = c.sort_values("a14_pct")
    fig, ax = plt.subplots(figsize=(9, 4.6))
    ax.barh(c["carrier"] + "  " + c["carrier_name"], c["a14_pct"], color=NAVY)
    ax.set_xlim(60, 85)
    ax.set_xlabel("A14 on-time arrivals (%)")
    for y, (v, ch) in enumerate(zip(c["a14_pct"], c["chronic_pct"])):
        ax.text(v + 0.2, y, f"{v:.1f}%  | chronic {ch:.2f}%", va="center", fontsize=8)
    ax.set_title("Carrier A14 and share of flight-months that were chronically delayed")
    _save(fig, "06_carrier_a14_chronic.svg")


def write_summary(f: dict[str, pd.DataFrame], pilot: pd.DataFrame) -> dict:
    o = f["kpi_overall"].iloc[0]
    cause = f["kpi_cause_mix"].set_index("cause")["share_pct"]
    blk = f["kpi_by_dep_block"].set_index("dep_block")
    lp = f["kpi_leg_position"].set_index("leg_of_day")
    tb = f["kpi_turn_buffer"].set_index("turn_bucket")
    po = f["kpi_propagation_overall"].iloc[0]
    pers = f["kpi_chronic_persistence"].set_index("group_now")
    cm = f["kpi_chronic_by_month"].set_index("month")
    carrier = f["kpi_by_carrier"].set_index("carrier")
    w = f["proposed_chronic_watchlist"]
    summary = {
        "scheduled_flights": int(o.scheduled_flights),
        "operated_flights": int(o.operated_flights),
        "cancelled_flights": int(o.cancelled_flights),
        "diverted_flights": int(o.diverted_flights),
        "carriers": int(o.carriers),
        "a14_pct": float(o.a14_pct),
        "schedule_reliability_pct": float(o.schedule_reliability_pct),
        "completion_factor_pct": float(o.completion_factor_pct),
        "d15_pct": float(o.d15_pct),
        "late_aircraft_share_pct": float(cause["Late-arriving aircraft"]),
        "carrier_share_pct": float(cause["Carrier (controllable)"]),
        "nas_share_pct": float(cause["National Aviation System"]),
        "weather_share_pct": float(cause["Extreme weather"]),
        "d15_pct_06_09": float(blk.loc["06:00-08:59", "d15_pct"]),
        "d15_pct_18_21": float(blk.loc["18:00-20:59", "d15_pct"]),
        "a14_pct_06_09": float(blk.loc["06:00-08:59", "a14_pct"]),
        "a14_pct_18_21": float(blk.loc["18:00-20:59", "a14_pct"]),
        "d15_pct_leg1": float(lp.loc["1", "d15_pct"]),
        "d15_pct_leg5plus": float(lp.loc["5+", "d15_pct"]),
        "turns_analysed": int(po.turns),
        "d15_pct_after_late_inbound": float(po.d15_pct_after_late_inbound),
        "d15_pct_after_on_time_inbound": float(po.d15_pct_after_on_time_inbound),
        "late_departures_with_late_inbound_pct": float(po.late_departures_with_late_inbound_pct),
        "d15_after_late_inbound_turn_le35": float(tb.loc["1: <=35 min", "d15_pct_after_late_inbound"]),
        "d15_after_late_inbound_turn_61_90": float(tb.loc["4: 61-90 min", "d15_pct_after_late_inbound"]),
        "pass_through_turn_le35": float(tb.loc["1: <=35 min", "pass_through_pct"]),
        "pass_through_turn_61_90": float(tb.loc["4: 61-90 min", "pass_through_pct"]),
        "chronic_next_month_pct_if_chronic": float(pers.loc["chronic this month", "chronic_next_month_pct"]),
        "chronic_next_month_pct_if_not": float(pers.loc["not chronic this month", "chronic_next_month_pct"]),
        "chronic_keys_peak_month": str(cm["chronic_flight_keys"].idxmax()),
        "chronic_keys_peak": int(cm["chronic_flight_keys"].max()),
        "chronic_keys_oct_2026": int(cm.loc["2026-10", "chronic_flight_keys"]),
        "watchlist_rows": int(len(w)),
        "watchlist_chronic_previous_month": int(w["chronic_previous_month"].fillna(False).astype(bool).sum()),
        "best_a14_carrier": str(carrier["a14_pct"].idxmax()),
        "best_a14_pct": float(carrier["a14_pct"].max()),
        "worst_a14_carrier": str(carrier["a14_pct"].idxmin()),
        "worst_a14_pct": float(carrier["a14_pct"].min()),
        "pilot_turns_per_arm": int(pilot.iloc[0].turns_per_arm),
        "pilot_baseline_d15_pct": float(pilot.iloc[0].baseline_d15_pct),
    }
    (TABLES / "pipeline_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def main() -> None:
    verify_all()
    con = build_database()
    frames = export_tables(con)
    pilot = pilot_sample_size(con)
    export_bi(con)
    make_charts(frames)
    summary = write_summary(frames, pilot)
    con.close()
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
