#!/usr/bin/env python3
"""Download the BTS Reporting Carrier On-Time Performance files and build slim Parquet extracts.

Each monthly ZIP (about 30 MB, about 280 MB unzipped) is downloaded from the BTS TranStats
PREZIP folder, checked against the SHA-256 in data/reference/source_manifest.json, and reduced
to the columns this analysis uses. The ZIPs and Parquet files stay in data/raw/ (git-ignored).

Usage:
    python scripts/download_data.py            # download missing months, verify, extract
    python scripts/download_data.py --verify   # verify existing ZIPs only
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.request
import zipfile
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
MANIFEST = ROOT / "data" / "reference" / "source_manifest.json"
BASE_URL = "https://transtats.bts.gov/PREZIP/On_Time_Reporting_Carrier_On_Time_Performance_1987_present_{ym}.zip"

COLUMNS = [
    "FlightDate", "Reporting_Airline", "Tail_Number", "Flight_Number_Reporting_Airline",
    "Origin", "OriginCityName", "OriginState", "Dest", "DestCityName", "DestState",
    "CRSDepTime", "DepTime", "DepDelay", "DepDel15", "DepTimeBlk", "TaxiOut", "TaxiIn",
    "CRSArrTime", "ArrTime", "ArrDelay", "ArrDel15", "Cancelled", "CancellationCode", "Diverted",
    "CRSElapsedTime", "ActualElapsedTime", "Distance",
    "CarrierDelay", "WeatherDelay", "NASDelay", "SecurityDelay", "LateAircraftDelay",
]


def load_manifest() -> dict:
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def zip_path(ym: str) -> Path:
    return RAW / f"otp_{ym}.zip"


def parquet_path(ym: str) -> Path:
    return RAW / f"otp_{ym}.parquet"


def parquet_paths() -> list[Path]:
    return [parquet_path(m["period"]) for m in load_manifest()["files"]]


def download(ym: str) -> None:
    target = zip_path(ym)
    if target.exists():
        return
    url = BASE_URL.format(ym=ym)
    print(f"downloading {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (portfolio analysis)"})
    with urllib.request.urlopen(req, timeout=300) as resp, target.open("wb") as out:
        while chunk := resp.read(1 << 20):
            out.write(chunk)


def extract(ym: str, expected_rows: int) -> None:
    out = parquet_path(ym)
    if out.exists():
        return
    with zipfile.ZipFile(zip_path(ym)) as zf:
        name = next(n for n in zf.namelist() if n.endswith(".csv"))
        tmp_csv = RAW / f"_tmp_{ym}.csv"
        with zf.open(name) as src, tmp_csv.open("wb") as dst:
            while chunk := src.read(1 << 20):
                dst.write(chunk)
    cols = ", ".join(f'"{c}"' for c in COLUMNS)
    con = duckdb.connect()
    con.execute(
        f"COPY (SELECT {cols} FROM read_csv('{tmp_csv.as_posix()}', header=true, all_varchar=true)) "
        f"TO '{out.as_posix()}' (FORMAT parquet, COMPRESSION zstd)"
    )
    rows = con.execute(f"SELECT COUNT(*) FROM '{out.as_posix()}'").fetchone()[0]
    con.close()
    tmp_csv.unlink()
    if rows != expected_rows:
        out.unlink()
        raise SystemExit(f"{ym}: expected {expected_rows} rows, found {rows}")


def verify_all(require_parquet: bool = True) -> None:
    for m in load_manifest()["files"]:
        z = zip_path(m["period"])
        if not z.exists():
            raise SystemExit(f"missing {z.name}; run scripts/download_data.py")
        if sha256(z) != m["sha256"]:
            raise SystemExit(f"checksum mismatch for {z.name}")
        if require_parquet and not parquet_path(m["period"]).exists():
            raise SystemExit(f"missing {parquet_path(m['period']).name}; run scripts/download_data.py")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    RAW.mkdir(parents=True, exist_ok=True)
    manifest = load_manifest()
    if not args.verify:
        for m in manifest["files"]:
            download(m["period"])
    verify_all(require_parquet=False)
    if not args.verify:
        for m in manifest["files"]:
            extract(m["period"], m["rows"])
    print(f"verified {len(manifest['files'])} files")


if __name__ == "__main__":
    sys.exit(main())
