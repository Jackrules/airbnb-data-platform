# Project context for Claude Code

Handoff written 2026-12-02 (evening, US Eastern) from a Claude chat session that could not
type into a terminal or reach the local MySQL. Read this before doing anything.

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

Built (Jack's part) and in this repo:

- `scripts/download_data.py`: downloads the three Inside Airbnb NYC files (scrape 2026-09-14)
- `spark/profile_raw.py`: row counts and data checks on the raw files
- `spark/etl_warehouse.py`: raw CSVs -> cleaned Parquet staging -> star schema -> MySQL load,
  with row-count, aggregate-reconciliation and referential-integrity checks at the end
- `sql/warehouse/01_create_star_schema.sql`: 4 dimensions, 2 facts, 3 aggregate tables
- `sql/warehouse/02_analytics_queries.sql`: 10 queries (Q1 to Q10)
- `docs/query_results_2026-09-14.md`: real output of all 10 queries
- `README.md`: setup, run steps, schema, team ownership

Verified in the chat session's own Linux workspace (PySpark 4.3, Java 21, MySQL 8.0):

- Full run on the real data: 29,918 listings, 10,920,077 calendar rows, 999,099 reviews.
  Nothing dropped, all MySQL row counts matched, no orphan fact rows. About 8 minutes total,
  6 of them loading `fact_listing_day`.
- All 10 queries run. Totals reconcile with the raw files.

NOT verified:

- Nothing has been run on Jack's Windows laptop yet. His local MySQL warehouse is empty.
- The repo's other folders (`sql/operational/`, `nosql/`, `rag/`, `app/`) are empty
  placeholders owned by teammates. The README's AWS section is a TODO for Bowen.

Git: remote is `https://github.com/Jackrules/airbnb-data-platform` (private). As of this
handoff, `README.md`, `spark/etl_warehouse.py`, both `sql/warehouse/*.sql` files,
`docs/query_results_2026-09-14.md` and this file were written into the working tree and may
be uncommitted. Check `git status` first.

## Next steps, in order

1. `git status` and `git diff`: show Jack what is uncommitted, then let him commit and push.
2. Get the warehouse loaded into Jack's local MySQL (he has MySQL and MySQL Workbench from class):
   - confirm the MySQL service is running
   - `copy .env.example .env`, then have Jack type his MySQL password into `.env` himself
   - `pip install -r requirements.txt`
   - `python spark/etl_warehouse.py --init-schema`
   - confirm `SELECT COUNT(*) FROM airbnb_dw.fact_listing_day;` returns 10,920,077
3. If the Spark run fails on Windows, the usual causes are: Java missing or the wrong version,
   `winutils.exe` / `HADOOP_HOME` not set (Spark needs it to write Parquet locally), or
   `PYSPARK_PYTHON` pointing at a different Python than the one with the packages. Jack has
   Anaconda installed and has run PySpark in VS Code for a class lab.
4. Decide with Jack whether the ETL should read listings from Ying's operational MySQL once it
   exists. The proposal's diagram shows MySQL/MongoDB feeding Spark; the ETL currently reads
   the raw files directly. Defensible as a raw landing zone feeding both, but the professor may
   expect the warehouse to be fed from the operational databases.
5. Report exhibits for Jack's sections: star-schema diagram and pipeline diagram into `docs/`.
6. Report text for "Data Warehouse, ETL/ELT, and Insights" (about 1.5 pages), using
   `docs/query_results_2026-09-14.md`.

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
- Friday and Saturday availability is within 2 points of weeknights in every month.

## Rules for working in this repo

- Never commit `.env`, passwords, keys or AWS credentials. `.env` is git-ignored; keep it so.
- Do not type or store Jack's MySQL password for him; have him enter it.
- `data/` contents are git-ignored on purpose (files are too large). The submission links to
  the data separately; that link still needs adding to the README.
- `scripts/make_sample_data.py` makes FAKE data for smoke tests only. Never present its output
  as project results.
- Jack wants commits to carry his name. Do not rewrite history or force-push now that
  teammates may have cloned.
- Jack prefers terse, direct, dense answers. Skip long explanations unless he asks.
