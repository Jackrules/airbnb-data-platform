# Audit: Spark processing, ETL pipeline and data warehouse (Jack)

Audited on 2026-12-04: code on `main` (`spark/`, `sql/warehouse/`, `scripts/`), plus a full run of
the pipeline on AWS (EC2 t3.large → RDS MySQL 8.4, 2026-12-04) and an independent validation script
(`sql/warehouse/04_validation_checks.sql`) run against the loaded RDS warehouse. Raw outputs:
`docs/evidence/etl_run_aws_2026-12-04.log`, `docs/evidence/validation_rds_2026-12-04.log`,
`docs/evidence/analytics_queries_rds_2026-12-04.log`.

## Data flow

```
Inside Airbnb NYC, scrape 2026-09-14 (scripts/download_data.py → data/raw/)
  listings.csv.gz (29,918 rows)  calendar.csv.gz (10,920,077)  reviews.csv.gz (999,099)
      │  spark/profile_raw.py: row counts, blank prices, whether the calendar has prices
      ▼
spark/etl_warehouse.py
  [1/4] EXTRACT    read the three CSVs as text (multi-line quoted text for listings and reviews)
  [2/4] TRANSFORM  clean → data/processed/staging/{listings,calendar,reviews}_clean (Parquet)
  [3/4] TRANSFORM  surrogate-key dimensions, facts, aggregates → data/processed/warehouse/* (Parquet)
                   self-checks: aggregates add up to the fact; (property, date) grain unique
  [4/4] LOAD       sql/warehouse/01_create_star_schema.sql (--init-schema), parallel batched INSERTs,
                   MySQL counts = Parquet counts, no orphan fact rows
      ▼
MySQL airbnb_dw  →  sql/warehouse/02_analytics_queries.sql (Q1–Q10), Streamlit dashboard (app/app.py)
staging/reviews_clean  →  RAG index (rag/build_index.py), MongoDB (planned)
```

Required services: Java 17, Python 3.10–3.12 with `requirements.txt` (PySpark ≥ 3.4, PyMySQL), and
MySQL 8 (local, or RDS). Verified versions on AWS: Python 3.11.18, OpenJDK 17.0.21, PySpark 4.3.0,
PyMySQL 1.2.4, MySQL 8.4.11 (RDS).

## Checklist

### COMPLETE

| Item | Evidence |
|---|---|
| Spark loads all three sources | `read_raw_csv()` with `multiLine` and `"` escaping for the free-text files; counts in the AWS log equal `profile_raw.py`'s (29,918 / 10,920,077 / 999,099). |
| Cleaning and type conversion | `money()` strips `$` and `,`; `flag()` maps `t`/`f` to 1/0; dates via `to_date`; numeric casts; `text()` trims, turns blanks into NULL and caps lengths to the MySQL column sizes. |
| Deduplication and malformed rows | `dropDuplicates` on `listing_id`, (`listing_id`, `stay_date`) and `review_id`; rows whose id does not parse as a number are dropped as mis-parsed lines. |
| Missing values | Missing neighbourhood/borough → `Unknown`; missing price stays NULL (10,512 listings, 35.1%); prices outside $10–$5,000 (34 listings) are excluded from price statistics. |
| Transformations and aggregations | 4 dimensions with surrogate keys, 2 facts, 3 aggregates. Independent re-computation on RDS: `agg_listing_summary`, `agg_location_month` and `agg_peer_benchmark` all match the fact table (V2, V4, V5: 0 mismatches). |
| Star schema | Demonstrated by the DDL: `fact_listing_day` (grain: listing × date, PK `property_key, date_key`) and `fact_review` (grain: review) reference `dim_date`, `dim_property`, `dim_location`, `dim_host` through declared foreign keys; aggregates reference their dimensions too. |
| Primary and foreign keys | PKs and FKs declared in `01_create_star_schema.sql`. The ETL loads with checks off for speed and then verifies; on RDS: 0 orphan rows in the ETL check and in V6 (which also covers `fact_review`'s location/host keys and the aggregates). |
| Load verification | Every table's MySQL count equals Spark's ("rows ok" for all 9 tables); 0 calendar rows and 0 reviews dropped for a missing listing; full run 633 s on AWS (317 s of it loading the 10.9M-row fact into RDS). |
| Pricing metric | V3: the summary price equals the listing's price when it is within $10–$5,000 and NULL otherwise, for all 29,918 listings (the calendar has no prices in this scrape, as `profile_raw.py` reports). |
| Availability metric | Stored as counts (nights, available nights) so any level can be recomputed; V7: no flag outside 0/1 and no listing with more available than total nights. |
| Review metrics | `fact_review` holds 999,099 reviews with word counts (V7: none negative); ratings all within 0–5. |
| Analytical SQL (Q1–Q10) | Re-run on RDS (`docs/evidence/analytics_queries_rds_2026-12-04.log`) and compared row by row with `docs/query_results_2026-09-14.md` (Jack's local run): every value in all 10 queries matches (Q10's doc shows the first 14 of its 60 rows). The only textual differences are a listing name whose `\|` the markdown file shows as `/`. |
| Report claims | Checked on RDS: 575 well-reviewed listings priced under the peer 25th percentile, on average 38.9% below the peer median (report: "575", "39%"). |
| Dashboard data | The dashboard's three queries return 29,918 / 13,364 / 514 rows on RDS (V8); its headline KPIs recomputed in SQL (V9): 29,918 listings, 19,372 with usable price, 51.8% availability, mean rating 4.73. The live dashboard shows the same values. |
| Reproducibility docs | README: download links, `.env`, MySQL user, run order, options, Windows guide, sample-data smoke test (`scripts/make_sample_data.py`, verified to run end to end). |

### NEEDS FIXING

| # | Issue | Fix | Status |
|---|---|---|---|
| 1 | Spark workers start whatever `python3` is on the PATH. On Amazon Linux 2023 that is Python 3.9, which PySpark 4 cannot run: the first AWS run failed with `TypeError: unsupported operand type(s) for \|` in a worker. | `spark/common.py` `get_spark()`: default `PYSPARK_PYTHON`/`PYSPARK_DRIVER_PYTHON` to `sys.executable`. | Fixed in this PR (4 lines); ETL re-run on the sample data. |
| 2 | The ETL's orphan check covers `fact_review`'s date and property keys only, not location/host, and not the aggregates. | Add those pairs to `orphan_fact_rows()`, or run `04_validation_checks.sql` V6 after each load. | V6 added and passing (0); ETL code unchanged. |
| 3 | Q5 groups listings whose superhost flag is NULL with "Not superhost". | Either label the group "Not superhost or unknown" or add `WHERE h.is_superhost IS NOT NULL`. | Open (interpretation only; does not change the headline). |
| 4 | Partial months: the calendar starts 2026-09-14 and ends 2027-09-14, so September 2026 and September 2027 cover half a month, and 2026-09-14 itself has rows for only 340 of ~1,480 Williamsburg listings (Q10). | Note it in chart captions, or exclude the first scrape day. | Open (documented here). |
| 5 | `requirements.txt` sets minimum versions only (`pyspark>=3.4`). | Record the versions verified above in the README (or pin them) so a later install matches. | Open. |

### MISSING

| Item | Note |
|---|---|
| Execution evidence in the repo | Added: `docs/evidence/` (ETL log, validation log, analytics query output from RDS) and `docs/screenshots/`. |
| `fact_listing_day` in the shared SQL dump | By design (keeps the dump at 59 MB). Recreate it with the ETL; the dashboard does not need it. |
| Operational MySQL / MongoDB loads | Ying's part (`sql/operational/`, `nosql/` are still empty); not part of the warehouse audit. |

## How to recreate the warehouse (execution order)

1. Java 17 and Python 3.10–3.12; `pip install -r requirements.txt`.
2. MySQL 8 running; create the ETL user (README "MySQL user for the load"); copy `.env.example` to `.env` and set `MYSQL_*`.
3. `python scripts/download_data.py` (Inside Airbnb, scrape 2026-09-14; links can expire).
4. `python spark/profile_raw.py` (optional: expect 29,918 / 10,920,077 / 999,099 rows).
5. `python spark/etl_warehouse.py --init-schema` (about 6 min on a laptop with local MySQL, 11 min on AWS into RDS). It ends with "Done in …s." and exits non-zero on any failed check.
6. `mysql -u <user> -p airbnb_dw < sql/warehouse/04_validation_checks.sql`: every mismatch/orphan count should be 0.
7. `mysql -u <user> -p airbnb_dw < sql/warehouse/02_analytics_queries.sql`.

Without Spark: import `airbnb_dw_2026-09-14.sql` from the shared Google Drive folder (everything except `fact_listing_day`); the dashboard and Q1–Q9 work from it.
