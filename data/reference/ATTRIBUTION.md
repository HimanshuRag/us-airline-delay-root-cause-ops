# Data attribution

**Reporting Carrier On-Time Performance (1987-present)**, US Department of Transportation, Bureau of Transportation Statistics (BTS), TranStats. Monthly files for November 2025 to October 2026.

- Download folder pattern: https://transtats.bts.gov/PREZIP/On_Time_Reporting_Carrier_On_Time_Performance_1987_present_{YYYY}_{M}.zip
- Field descriptions: https://www.transtats.bts.gov/Fields.asp?gnoyr_VQ=FGJ and the `readme.html` inside each ZIP
- Licence: works of the US federal government are in the public domain in the United States (17 U.S.C. 105). Please cite BTS as the source.
- Checksums, file sizes and row counts: [source_manifest.json](source_manifest.json), recorded on 1 January 2027.

The raw files (about 30 MB zipped and 280 MB unzipped per month) are not stored in this repository; `scripts/download_data.py` fetches them and builds slim Parquet extracts in `data/raw/`. Derived tables and charts are included.

The files contain flight-level operational data only (carrier, flight number, aircraft tail number, airports, times and delays). There is no passenger data. This project is an independent portfolio analysis and is not affiliated with or endorsed by BTS or any airline.

No synthetic data is included in the analysis.
