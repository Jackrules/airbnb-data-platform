# Project context for Claude Code

Last updated 2026-12-02 (late evening, US Eastern), after the first Claude Code session on
Jack's Windows laptop. Read this before doing anything.

## What this is

ISOM 671 (Managing Big Data, Emory MSBA) group project: an end-to-end data and analytics
platform for Airbnb, on Inside Airbnb data for New York City.

Team and ownership (from the group's proposal):

| Person | Part |
|---|---|
| Jack Bradish (the user) | Spark, ETL, data warehouse |
| Song Ying | datasets, operational MySQL, MongoDB |
| Wei Bowen | RAG, AWS deployment |
| Aibar Imashev | business opportunity, Streamlit visualizations |

Jack is working with Claude on his part. Every team member can be asked individually to
explain, demonstrate or modify any component, and grades can differ by person, so Jack needs
to understand what gets built. Explain changes briefly as you make them.

## Deadlines

| Item | Due | Late penalty |
|---|---|---|
| Report (4 double-spaced pages + up to 4 pages of exhibits), code, data | Fri 2026-12-04, 11:59pm | 50% per 12 hours |
| Slides (PPTX/PDF) + link to a 2-minute YouTube demo | Mon 2026-12-07, 11:59pm | 100%, nothing accepted late |
| In-class presentation, 10 minutes max | Tue 2026-12-08 | absent = zero |

## What the assignment requires

- Operational data in MySQL and at least one NoSQL database, each with a stated purpose
- Scalable processing with Hadoop/HDFS and/or Spark
- ETL/ELT into a star or snowflake warehouse, plus analytical queries
- Streamlit app with analytics and visualizations
- RAG over unstructured data with a vector database (ChromaDB or Qdrant)
- Working AWS production deployment
- README with setup, run and AWS instructions; no credentials in the repo
- At least one dataset over 1M records; heavy use of synthetic data loses points

Code rubric: backend databases 25%, data processing and ETL 20%, warehouse and analytics 25%,
app and RAG 20%, documentation 10%.
Report rubric: systems and application design 40%, insights and impact 25%, technical
integration 15%, writing 10%, exhibits 10%.

## Current state

Built (Jack's part), all merged to `main`:

- `scripts/download_data.py`: downloads the three Inside Airbnb NYC files (scrape 2026-09-14)
- `spark/profile_raw.py`: row counts and data checks on the raw files
- `spark/etl_warehouse.py`: raw CSVs -> cleaned Parquet staging -> star schema -> MySQL load,
  with row-count, aggregate-reconciliation and referential-integrity checks at the end
- `sql/warehouse/01_create_star_schema.sql`: 4 dimensions, 2 facts, 3 aggregate tables
- `sql/warehouse/02_analytics_queries.sql`: 10 queries (Q1 to Q10). Q9 sorts by
  `pct_vs_peer_median, p.listing_id` so tied rows come back in a fixed order.
- `docs/query_results_2026-09-14.md`: real output of all 10 queries
- `docs/star_schema.svg/.png` and `docs/pipeline.svg/.png`: the two report exhibits, generated
  by `docs/make_diagrams.py` (plain Python, no packages; PNGs rendered with headless Chrome,
  command in the script's header)
- `docs/report_warehouse_section.md`: draft report text for "Data Warehouse, ETL, and
  Insights" (about 465 words), with a table mapping each figure to its source query
- `README.md`: setup, run steps, schema, team ownership, plus "Running on Windows" and
  "MySQL user for the load" sections

Verified on Jack's Windows 11 laptop on 2026-12-02 (PySpark 4.3.0, Java 17, MySQL 8.4):

- Full ETL run on the real data in 345 seconds: 29,918 listings, 10,920,077 calendar rows,
  999,099 reviews. Nothing dropped, all MySQL row counts matched, no orphan fact rows.
  Loading `fact_listing_day` took 146 seconds.
- The local warehouse `airbnb_dw` is loaded. All 10 queries run in about 22 seconds in total
  and match `docs/query_results_2026-09-14.md` (Q10's doc shows 14 of its 60 rows).
- The same run and results were verified earlier on Linux (PySpark 4.3, Java 21, MySQL 8.0).

NOT done:

- The repo's other folders (`sql/operational/`, `nosql/`, `rag/`, `app/`) are empty
  placeholders owned by teammates. The README's AWS section is a TODO for Bowen.
- The README still needs the link to the data files (see Rules below).
- Nothing has been run on AWS or against RDS.

## Running things on this laptop

Smart App Control is on in enforce mode and blocks unsigned executables. Never suggest turning
it off: Windows cannot turn it back on without a reinstall.

- Python: conda env `airbnb` (`%USERPROFILE%\anaconda3\envs\airbnb`, Python 3.12, PySpark,
  pymysql). The default `python` on PATH is the Microsoft Store Python 3.14: do not use it.
- Java: Microsoft OpenJDK 17 at `C:\Program Files\Microsoft\jdk-17.0.21.103-hotspot`
  (installed with winget; signed, so Smart App Control allows it). The conda-forge `openjdk`
  package is blocked.
- Hadoop helpers: `winutils.exe` and `hadoop.dll` (3.3.6) in `C:\hadoop\bin`.
- Nothing is set permanently. Each run sets `JAVA_HOME`, `HADOOP_HOME`, `PATH`,
  `PYSPARK_PYTHON` and `PYSPARK_DRIVER_PYTHON` first; the exact PowerShell block is in the
  README under "Running on Windows".
- MySQL: local service `MySQL84`, port 3306. `.env` uses the user `airbnb_etl@localhost`, which
  has rights on `airbnb_dw.*` only. Its password was generated at random and exists only in
  `.env`.
- Jack does not know the local MySQL root password. MySQL Workbench's "Local instance MySQL84"
  connection has it saved, so anything that needs root goes through Workbench.
- The GitHub CLI (`gh`) is not installed. Pull requests have been opened and merged through
  Jack's Chrome (Claude in Chrome), where he is signed in to GitHub.

## Next steps, in order

1. Decide with Jack and the team whether the ETL should read listings from Ying's operational
   MySQL once it exists. The proposal's diagram shows MySQL/MongoDB feeding Spark; the ETL
   reads the raw files directly, and `docs/pipeline.png` draws it that way. Defensible as a raw
   landing zone feeding both, but the professor may expect the warehouse to be fed from the
   operational databases. If this changes, the pipeline diagram and report text change too.
2. Put the report text and the two exhibits into the group report (due Fri 2026-12-04,
   11:59pm). Replace the bracketed exhibit placeholders in `docs/report_warehouse_section.md`
   with the final exhibit numbers.
3. Have teammates check the dashed boxes in `docs/pipeline.png`. Their wording came from the
   README, not from what Ying, Bowen and Aibar have built.
4. Add the data-files link to the README.
5. When Bowen has RDS ready: point `MYSQL_HOST` in `.env` at the endpoint and load the
   warehouse there. Aibar's dashboard reads the three `agg_` tables.
6. Slides and the 2-minute demo video (due Mon 2026-12-07, nothing accepted late).

## Facts about the data that shape the design

- The calendar file has only `listing_id, date, available, minimum_nights, maximum_nights`.
  There is no price column, so `fact_listing_day.price_usd` is the listing's nightly price
  repeated on each date. Do not build analyses that need prices varying by date.
- 35% of listings have no price. Prices are heavily right-skewed (median $182, mean $310),
  so queries use medians and `agg_peer_benchmark` stores quartiles. Prices outside $10 to
  $5,000 are excluded from price statistics.
- "Not available" on a date means booked or blocked by the host; the data cannot tell which.
- Occupancy and revenue (`est_occupied_nights_l365d`, `est_revenue_l365d_usd`) are Inside
  Airbnb's own estimates for the last 365 days, not actual bookings.
- Some Manhattan "Private room" peer groups are mostly hotel rooms (Midtown median $525), so
  Q9's top results overstate how underpriced an ordinary private room is.
- Queries on the fact table directly are slow (about 30 seconds each at 2M rows with
  COUNT DISTINCT). Dashboard charts should read the three `agg_` tables.

## Headline results so far (real data)

- Median nightly price, entire home: Manhattan $255, Brooklyn $195, Queens $161, Bronx $136,
  Staten Island $118.
- 77% to 85% of listings in every borough only accept stays of 30+ nights.
- Superhosts: about $40,900 estimated revenue per listing vs $13,300 for other hosts;
  76% had bookings in the last year vs 25%.
- Share of nights open for booking rises from 27% (rest of Sept 2026) to about 60% (Jan 2027).
- Friday and Saturday availability is within about 2 points of weeknights in every month
  (largest gap 2.2 points, October 2026).
- 575 listings are rated 4.8+ with 20+ reviews yet priced below their peer group's 25th
  percentile, on average 39% under the peer median (Q9's conditions without its `LIMIT 25`;
  not in the saved query results).

## Rules for working in this repo

- Never commit `.env`, passwords, keys or AWS credentials. `.env` is git-ignored; keep it so.
- Do not type or store Jack's MySQL passwords for him; have him enter them. Never print or
  read back the password in `.env`.
- `data/` contents are git-ignored on purpose (files are too large). The submission links to
  the data separately; that link still needs adding to the README.
- `scripts/make_sample_data.py` makes FAKE data for smoke tests only. Never present its output
  as project results.
- Jack wants commits to carry his name. Do not rewrite history or force-push now that
  teammates may have cloned.
- Workflow so far: one short-lived branch per change, a pull request into `main`, merge, then
  delete the branch locally and on GitHub. Ask before each push, merge and delete.
- Jack prefers terse, direct, dense answers. Skip long explanations unless he asks.
