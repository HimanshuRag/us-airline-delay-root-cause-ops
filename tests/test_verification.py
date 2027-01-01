"""Verify headline numbers, data quality, documents and README claims against pipeline outputs.

Run after scripts/run_pipeline.py. The independent checks recompute key figures from the Parquet
extracts with pandas (DuckDB is used only to read the files), without using the SQL logic.
"""
from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import duckdb
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
TABLES = ROOT / "outputs" / "tables"
README = (ROOT / "README.md").read_text(encoding="utf-8")
SUMMARY = json.loads((TABLES / "pipeline_summary.json").read_text(encoding="utf-8"))
RAW = sorted((ROOT / "data" / "raw").glob("otp_*.parquet"))
NUM = ["CRSDepTime", "CRSArrTime", "DepDelay", "ArrDelay", "ArrDel15", "DepDel15", "Cancelled", "Diverted",
       "CarrierDelay", "WeatherDelay", "NASDelay", "SecurityDelay", "LateAircraftDelay"]
KEEP = ["FlightDate", "Reporting_Airline", "Tail_Number", "Flight_Number_Reporting_Airline", "Origin", "Dest"] + NUM


def table(name: str) -> pd.DataFrame:
    return pd.read_csv(TABLES / f"{name}.csv")


@pytest.fixture(scope="module")
def raw() -> pd.DataFrame:
    if len(RAW) != 12:
        pytest.skip("raw data not downloaded; run scripts/download_data.py")
    frames = []
    for path in RAW:
        df = duckdb.sql(f"SELECT {', '.join(KEEP)} FROM read_parquet('{path.as_posix()}')").df()
        for col in NUM:
            df[col] = pd.to_numeric(df[col], errors="coerce").astype("float32")
        for col in ["Reporting_Airline", "Origin", "Dest", "FlightDate"]:
            df[col] = df[col].astype("category")
        frames.append(df)
    return pd.concat(frames, ignore_index=True)


# --- Independent recomputation ----------------------------------------------------------------

def test_headline_rates(raw: pd.DataFrame) -> None:
    operated = raw[(raw.Cancelled == 0) & (raw.Diverted == 0)]
    on_time = (operated.ArrDel15 == 0).sum()
    assert len(raw) == SUMMARY["scheduled_flights"]
    assert round(100 * on_time / len(operated), 2) == SUMMARY["a14_pct"]
    assert round(100 * on_time / len(raw), 2) == SUMMARY["schedule_reliability_pct"]
    assert round(100 * (1 - raw.Cancelled.mean()), 2) == SUMMARY["completion_factor_pct"]


def test_cause_mix(raw: pd.DataFrame) -> None:
    sums = raw[["CarrierDelay", "WeatherDelay", "NASDelay", "SecurityDelay", "LateAircraftDelay"]].astype("float64").sum()
    share = 100 * sums / sums.sum()
    assert round(share["LateAircraftDelay"], 2) == SUMMARY["late_aircraft_share_pct"]
    assert round(share["CarrierDelay"], 2) == SUMMARY["carrier_share_pct"]


def test_leg_position(raw: pd.DataFrame) -> None:
    df = raw[raw.Tail_Number.notna() & (raw.Tail_Number != "")].copy()
    df["dep_min"] = (df.CRSDepTime // 100) * 60 + df.CRSDepTime % 100
    df["arr_min"] = (df.CRSArrTime // 100) * 60 + df.CRSArrTime % 100
    df = df.sort_values(["Reporting_Airline", "Tail_Number", "FlightDate", "dep_min", "arr_min",
                         "Flight_Number_Reporting_Airline", "Origin", "Dest"])
    df["leg"] = df.groupby(["Reporting_Airline", "Tail_Number", "FlightDate"], observed=True).cumcount() + 1
    op = df[(df.Cancelled == 0) & (df.Diverted == 0) & df.DepDelay.notna()]
    assert round(100 * (op[op.leg == 1].DepDel15 == 1).mean(), 2) == SUMMARY["d15_pct_leg1"]
    assert round(100 * (op[op.leg >= 5].DepDel15 == 1).mean(), 2) == SUMMARY["d15_pct_leg5plus"]


def test_chronic_october(raw: pd.DataFrame) -> None:
    oct_ = raw[raw.FlightDate.astype(str).str.startswith("2026-10")].copy()
    oct_["late30"] = (oct_.Cancelled == 1) | (oct_.ArrDelay > 30)
    g = oct_.groupby(["Reporting_Airline", "Flight_Number_Reporting_Airline", "Origin", "Dest"], observed=True)["late30"].agg(["size", "sum"])
    chronic = ((g["size"] >= 10) & (g["sum"] > 0.5 * g["size"])).sum()
    assert chronic == SUMMARY["chronic_keys_oct_2026"] == SUMMARY["watchlist_rows"]


# --- Pipeline outputs -------------------------------------------------------------------------

def test_dq_fail_checks_pass() -> None:
    dq = table("dq_checks")
    assert (dq.loc[dq.severity == "fail", "failing_rows"] == 0).all()


def test_cause_mix_sums_to_100() -> None:
    assert abs(table("kpi_cause_mix").share_pct.sum() - 100) < 0.05


def test_monthly_totals_reconcile() -> None:
    assert table("kpi_by_month").scheduled_flights.sum() == SUMMARY["scheduled_flights"]
    assert table("kpi_by_carrier").scheduled_flights.sum() == SUMMARY["scheduled_flights"]
    bi = pd.read_csv(ROOT / "outputs" / "bi" / "bi_fact_carrier_origin_month.csv")
    assert bi.scheduled_flights.sum() == SUMMARY["scheduled_flights"]
    assert round(100 * bi.on_time_arrivals.sum() / bi.operated_flights.sum(), 2) == SUMMARY["a14_pct"]


def test_persistence_lift() -> None:
    assert SUMMARY["chronic_next_month_pct_if_chronic"] > 10 * SUMMARY["chronic_next_month_pct_if_not"]


# --- Documentation ----------------------------------------------------------------------------

def fmt(v: float) -> str:
    return f"{v:,.2f}"


@pytest.mark.parametrize("key", [
    "a14_pct", "schedule_reliability_pct", "completion_factor_pct", "late_aircraft_share_pct", "carrier_share_pct",
    "d15_pct_06_09", "d15_pct_18_21", "d15_pct_leg1", "d15_pct_leg5plus", "d15_pct_after_late_inbound",
    "d15_pct_after_on_time_inbound", "d15_after_late_inbound_turn_le35", "d15_after_late_inbound_turn_61_90",
    "chronic_next_month_pct_if_chronic", "chronic_next_month_pct_if_not", "best_a14_pct", "worst_a14_pct",
    "pilot_baseline_d15_pct",
])
def test_readme_quotes_summary(key: str) -> None:
    assert f"**{fmt(SUMMARY[key])}%**" in README or f"{fmt(SUMMARY[key])}%" in README, key


@pytest.mark.parametrize("key", ["scheduled_flights", "operated_flights", "cancelled_flights", "turns_analysed",
                                 "watchlist_rows", "pilot_turns_per_arm", "chronic_keys_peak"])
def test_readme_quotes_counts(key: str) -> None:
    assert f"{SUMMARY[key]:,}" in README, key


def test_readme_links_exist() -> None:
    docs = [ROOT / "README.md"] + sorted((ROOT / "docs").glob("*.md")) + [ROOT / "data" / "reference" / "ATTRIBUTION.md"]
    for doc in docs:
        text = doc.read_text(encoding="utf-8")
        for target in re.findall(r"\]\(([^)#]+)(?:#[^)]*)?\)", text):
            if target.startswith("http"):
                continue
            assert (doc.parent / target).exists(), f"{doc.name}: broken link {target}"


def test_charts_and_bpmn_parse() -> None:
    charts = sorted((ROOT / "outputs" / "charts").glob("*.svg"))
    assert len(charts) == 6
    for svg in charts:
        assert ET.parse(svg).getroot().tag.endswith("svg")
        assert svg.name in README
    root = ET.parse(ROOT / "docs" / "to_be_delay_review.bpmn").getroot()
    ns = {"bpmn": "http://www.omg.org/spec/BPMN/20100524/MODEL"}
    assert root.findall(".//bpmn:task", ns) or root.findall(".//bpmn:userTask", ns)


def test_no_secrets_or_personal_data() -> None:
    pattern = re.compile(r"(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY|password\s*=|api[_-]?key\s*=)", re.I)
    for path in ROOT.rglob("*"):
        if path.is_file() and ".git" not in path.parts and "raw" not in path.parts and path.name != "test_verification.py" and path.suffix in {".md", ".py", ".sql", ".csv", ".json", ".txt", ".bpmn"}:
            assert not pattern.search(path.read_text(encoding="utf-8", errors="ignore")), path
