# Airbnb Pricing and Guest Review Analytics

ISOM 671 group project: an end-to-end data and analytics platform for Airbnb, built on
Inside Airbnb data for New York City.

Team: Aibar Imashev, Song Ying, Jack Bradish, Wei Bowen

## Architecture

- Live app (AWS, up while the lab session is running): <http://3.232.198.27:8501>
- Group report: [`docs/ISOM671_Airbnb_Project_Report.pdf`](docs/ISOM671_Airbnb_Project_Report.pdf)

![System architecture](docs/architecture.png)

The same flow as text:

```
Inside Airbnb files          Operational stores        Processing          Warehouse              Application
listings / calendar /  --->  MySQL (listings,     ---> Spark ETL    --->   MySQL star schema ---> Streamlit dashboard
reviews (.csv.gz)            calendar, location)       (PySpark)           (airbnb_dw)            (AWS)
                             MongoDB (reviews)              |
                                                            +----------->  ChromaDB embeddings -> RAG chatbot
```

In the current version the Spark ETL reads the raw files directly. The operational MySQL and
MongoDB stores are loaded from the same files and share `listing_id` with the warehouse.

## Repository layout

| Folder | Contents | Owner |
|---|---|---|
| `scripts/` | data download, small fake sample for smoke tests | Jack |
| `spark/` | PySpark jobs: raw profiling, ETL into the warehouse | Jack |
| `sql/warehouse/` | star-schema DDL and the analytical queries | Jack |
| `sql/operational/` | operational MySQL schema and load scripts | Ying |
| `nosql/` | MongoDB load scripts for reviews and application data | Ying |
| `rag/` | review embeddings, ChromaDB, retrieval, answers | Bowen |
| `deploy/` | AWS deployment scripts (S3, RDS, EC2) | Bowen |
| `app/` | Streamlit app: market dashboard (Aibar), review chatbot and housing pages (Bowen) | Aibar, Bowen |
| `docs/` | diagrams and exhibits for the report | all |
| `data/` | raw and processed data (git-ignored, see below) | |

## Data

Source: [Inside Airbnb](https://insideairbnb.com/get-the-data/), New York City, scrape of 14 September 2026.

| File | Grain | Format | Used for |
|---|---|---|---|
| `listings.csv.gz` | one row per listing | structured | operational MySQL, warehouse dimensions |
| `calendar.csv.gz` | one row per listing per date (the >1M-row dataset) | structured | `fact_listing_day` |
| `reviews.csv.gz` | one row per guest review | unstructured text | MongoDB, RAG embeddings, `fact_review` |

The data files are too large for git (about 155 MB), so `data/raw/` and `data/processed/` are
git-ignored. Download the files from Inside Airbnb into `data/raw/`, either with
`python scripts/download_data.py` or directly:

| File | Size | Link |
|---|---|---|
| `listings.csv.gz` | 15 MB | <https://data.insideairbnb.com/united-states/ny/new-york-city/2026-09-14/data/listings.csv.gz> |
| `calendar.csv.gz` | 24 MB | <https://data.insideairbnb.com/united-states/ny/new-york-city/2026-09-14/data/calendar.csv.gz> |
| `reviews.csv.gz` | 115 MB | <https://data.insideairbnb.com/united-states/ny/new-york-city/2026-09-14/data/reviews.csv.gz> |
| `neighbourhoods.csv` | 5 KB | <https://data.insideairbnb.com/united-states/ny/new-york-city/2026-09-14/visualisations/neighbourhoods.csv> |

These are the exact files the results in this repository were produced from. Inside Airbnb
keeps only recent scrapes online, so the links for this scrape date may stop working later.

The processed data is in a shared Google Drive folder (view-only link):
<https://drive.google.com/drive/folders/1bhPSqseX0wkjPEG91naL7qo_nHxBnNg3>

| File | Size | Contents |
|---|---|---|
| `airbnb_staging_2026-09-14.zip` | 151 MB | cleaned Parquet from the ETL: `listings_clean` (29,918 rows) and `reviews_clean` (999,099 rows) |
| `airbnb_dw_2026-09-14.sql` | 59 MB | `mysqldump` of the warehouse `airbnb_dw`: all nine tables, with data for every table except `fact_listing_day` (10.9M rows), which is left empty to keep the file small |

To load the warehouse without running Spark, import the `.sql` file (it creates `airbnb_dw`):
`mysql -u root -p < airbnb_dw_2026-09-14.sql`, or in MySQL Workbench Server > Data Import >
Import from Self-Contained File. To fill `fact_listing_day`, run the ETL below.

What this scrape contains (from `python spark/profile_raw.py`):

| File | Rows | Notes |
|---|---|---|
| listings | 29,918 | 16,148 hosts, 223 neighbourhoods; 35% of listings have no price |
| calendar | 10,920,077 | 2026-09-14 to 2027-09-14; availability only, no price column |
| reviews | 999,099 | 2009-05-25 to 2026-09-14 |

## Operational databases: MySQL and MongoDB

The operational layer stores the Inside Airbnb data the way a running business would use it:
MySQL for structured listing and availability data, MongoDB for guest review text.

| Store | Database | Tables / collections | Rows / documents |
|---|---|---|---|
| MySQL 8 | `airbnb_operational` | `locations`, `listings`, `calendar` | 230 / 29,918 / 10,920,077 |
| MongoDB | `airbnb` | `reviews` | 999,099 |

### Files

| File | What it does |
|---|---|
| `sql/operational/01_create_schema.sql` | creates `airbnb_operational` with primary keys, foreign keys and indexes |
| `sql/operational/02_load_listings.py` | checks and loads `neighbourhoods.csv` into `locations` and `listings.csv` into `listings` |
| `sql/operational/03_load_calendar.py` | checks and loads `calendar.csv` into `calendar` (10.9M rows, batches of 2,000) |
| `sql/operational/05_verify_mysql.sql` | row counts, keys, data types, integrity checks and example queries |
| `nosql/04_load_reviews_mongo.py` | checks and loads `reviews.csv` into MongoDB and creates the indexes |
| `nosql/06_verify_mongo.js` | document count, sample document, indexes and example queries |

### Setup

Tested on Windows 11 with Python 3.14, MySQL 8 and MongoDB 9.0. Requirements: Python 3.9+, MySQL 8, MongoDB 7+ (local, or Atlas), `mongosh`.

```
pip install mysql-connector-python pymongo
```

Set the MySQL password for the current terminal (it is read by the loaders and never saved):

```
set MYSQL_PASSWORD=<your password>        # Windows cmd
export MYSQL_PASSWORD=<your password>     # Mac / Linux
```

The loaders read the unzipped CSV files. After `python scripts/download_data.py`, unzip them
into `data/raw/` (works on Windows and Mac):

```
python -c "import gzip,shutil;[shutil.copyfileobj(gzip.open(f'data/raw/{n}.csv.gz','rb'),open(f'data/raw/{n}.csv','wb')) for n in ['listings','calendar','reviews']]"
```

`data/raw/` should then have `listings.csv`, `calendar.csv`, `reviews.csv` and `neighbourhoods.csv`.

### Run, in this order

```
# 1. create the MySQL schema
mysql -u root -p < sql/operational/01_create_schema.sql

# 2. check the source files first (no database needed), then load
python sql/operational/02_load_listings.py --data-dir data/raw --check-only
python sql/operational/02_load_listings.py --data-dir data/raw
python sql/operational/03_load_calendar.py --data-dir data/raw --check-only
python sql/operational/03_load_calendar.py --data-dir data/raw

# 3. load reviews into MongoDB
python nosql/04_load_reviews_mongo.py --data-dir data/raw --check-only
python nosql/04_load_reviews_mongo.py --data-dir data/raw

# 4. verify
mysql -u root -p -t airbnb_operational < sql/operational/05_verify_mysql.sql
mongosh --quiet nosql/06_verify_mongo.js
```

The verify SQL can also be opened and run in MySQL Workbench.

On Windows, run the `<` commands in `cmd`, not PowerShell.

If `MYSQL_PASSWORD` is not set, the MySQL scripts ask for the password when they run.
`--host`, `--port` and `--user` can be changed on the command line.
The MongoDB script uses `MONGO_URI` from the environment, or `mongodb://localhost:27017`.

### Data rules

- Every loader checks the source file before writing: IDs must be unique, every listing must
  match a neighbourhood, and every calendar row and review must match a listing.
- A loader stops if its target table or collection already has data, so nothing is overwritten.
- MySQL loads run in one transaction. Row counts (and, for the calendar, available nights and
  the date range) are compared with the source before `COMMIT`; any error rolls back.
- Prices: `$` and `,` are removed; empty prices are stored as NULL (35% of listings).
- Latitude and longitude are `DECIMAL(18,15)` to keep all source decimals (up to 15). With
  `DECIMAL(9,6)` the load stopped with MySQL error 1265 (data truncated).
- `listing_id` and `host_id` are `BIGINT UNSIGNED` (the largest IDs are about 1.8 x 10^18).
- Reviews: `<br/>` tags are turned into line breaks. Each review document keeps a copy of the
  listing's name, borough, neighbourhood and room type, so reviews can be filtered without a join.

### AWS

The scripts are tested on local MySQL and MongoDB. To load cloud databases instead, no code
change is needed. For MySQL on RDS, pass the endpoint: `--host <rds-endpoint> --user <rds-user>`.
For MongoDB Atlas, set the `MONGO_URI` environment variable to the Atlas connection string
before running `04_load_reviews_mongo.py`. No passwords or connection strings are stored in
the repository.

## Warehouse pipeline: setup and run

Requirements: Python 3.9+, Java 17, MySQL 8 (local, or RDS on AWS). On Windows, see
"Running on Windows" below first.

```bash
pip install -r requirements.txt

# 1. connection settings (never commit .env)
cp .env.example .env            # then edit MYSQL_USER / MYSQL_PASSWORD

# 2. download the three Inside Airbnb files into data/raw/
python scripts/download_data.py

# 3. check row counts and whether the calendar has nightly prices
python spark/profile_raw.py

# 4. run the ETL: cleans the data, builds the star schema, loads MySQL, checks the result
python spark/etl_warehouse.py --init-schema

# 5. run the analytical queries
mysql -u airbnb_etl -p airbnb_dw < sql/warehouse/02_analytics_queries.sql
```

Useful options for `etl_warehouse.py`:

| Option | Effect |
|---|---|
| `--init-schema` | drop and recreate the warehouse tables from `sql/warehouse/01_create_star_schema.sql` first |
| `--skip-mysql` | write Parquet only; no database needed |
| `--calendar-days 90` | keep only the first 90 calendar days, for a quick or small load |
| `--raw-dir`, `--out-dir` | input and output folders; `hdfs://` and `s3://` paths work for EMR |

Smoke test without the full download (fake data, for checking the code runs):

```bash
python scripts/make_sample_data.py
python spark/etl_warehouse.py --raw-dir data/sample --out-dir data/processed_sample --init-schema
```

### MySQL user for the load

The ETL does not need the MySQL root account. Create a user that can only touch the warehouse
(run once as root, for example in MySQL Workbench), then put its name and password in `.env`:

```sql
CREATE USER 'airbnb_etl'@'localhost' IDENTIFIED BY '<choose a password>';
GRANT ALL PRIVILEGES ON airbnb_dw.* TO 'airbnb_etl'@'localhost';
```

That grant is enough for `--init-schema`, which creates the `airbnb_dw` database itself.

### Running on Windows

Tested on Windows 11 with PySpark 4.3, Java 17 and MySQL 8.4: the full load takes about six
minutes. Spark needs three things that a default Windows setup does not have.

1. **A supported Python.** Use Python 3.12 or older in its own environment, not the newest
   release:

   ```powershell
   conda create -n airbnb -c conda-forge python=3.12 pyspark pymysql
   ```

2. **A signed Java 17.** Install the Microsoft Build of OpenJDK. On Windows 11 with Smart App
   Control turned on, unsigned builds of `java.exe` (including the conda-forge `openjdk`
   package) are blocked and Spark hangs at startup.

   ```powershell
   winget install --id Microsoft.OpenJDK.17 -e
   ```

3. **`winutils.exe` and `hadoop.dll`.** Spark needs them to write Parquet to a local Windows
   disk. Download both for Hadoop 3.3.x from <https://github.com/cdarlint/winutils> into
   `C:\hadoop\bin`.

Then set the environment for the session and run the ETL (adjust the two paths to your
installed JDK version and conda location):

```powershell
$jdk = "C:\Program Files\Microsoft\jdk-17.0.21.103-hotspot"
$py  = "$env:USERPROFILE\anaconda3\envs\airbnb\python.exe"
$env:JAVA_HOME = $jdk
$env:HADOOP_HOME = "C:\hadoop"
$env:PATH = "$jdk\bin;C:\hadoop\bin;$env:PATH"
$env:PYSPARK_PYTHON = $py
$env:PYSPARK_DRIVER_PYTHON = $py
& $py spark/etl_warehouse.py --init-schema
```

In PowerShell, step 1 of the setup above is `Copy-Item .env.example .env`.

## What the ETL does

1. **Extract**: reads the three raw CSVs as text (listings and reviews contain multi-line quoted text).
2. **Clean** into `data/processed/staging/` (Parquet): strips `$` and `,` from prices, converts
   `t`/`f` flags, casts dates and numbers, removes duplicate rows and mis-parsed lines.
3. **Model** into `data/processed/warehouse/` (Parquet): builds the dimensions with surrogate keys,
   then the facts and aggregates. Calendar rows and reviews whose listing is not in the listings
   file are dropped and counted.
4. **Load** into MySQL in parallel batches (the 10.9M-row fact table takes about six minutes
   locally), then verifies that row counts match, that the aggregates add up to the fact table,
   and that every fact row has matching dimension rows.

Price rule: this scrape's calendar file has no price column, so `price_usd` is the listing's
nightly price repeated on each date (if a scrape's calendar does carry prices, the ETL uses those).
Prices outside $10 to $5,000 are excluded from price statistics. Prices are heavily right-skewed,
so the peer benchmark stores quartiles and the queries report medians.

## Star schema (`airbnb_dw`)

| Table | Grain | Key columns |
|---|---|---|
| `fact_listing_day` | one listing on one calendar date | `is_available`, `price_usd`, `minimum_nights`, `maximum_nights` |
| `fact_review` | one guest review | `comment_word_count` |
| `dim_date` | one calendar day | year, quarter, month, day of week, weekend flags |
| `dim_property` | one listing | room type, property type, capacity, listed price, review scores, estimated occupancy and revenue |
| `dim_location` | one neighbourhood | neighbourhood, borough, city |
| `dim_host` | one host | superhost flag, host since, single vs multi-listing |
| `agg_listing_summary` | one listing | nights, available nights, nightly price (built from `fact_listing_day`) |
| `agg_location_month` | neighbourhood x room type x month x weekend-night flag | listing nights, available nights (built from `fact_listing_day`) |
| `agg_peer_benchmark` | neighbourhood x room type | price quartiles, listing counts, availability (built from `agg_listing_summary`) |

The dashboard should read the three `agg_` tables for charts and use `fact_listing_day` only for
drill-downs filtered to a neighbourhood or listing. Queries Q1 to Q10 in
`sql/warehouse/02_analytics_queries.sql` show both patterns.

## Outputs other parts of the project use

| Output | For |
|---|---|
| `data/processed/staging/reviews_clean` (Parquet: `review_id`, `listing_id`, `review_date`, `comments`) | RAG embeddings |
| MySQL schema `airbnb_dw` | Streamlit dashboard |

## Review chatbot (RAG)

`rag/build_index.py` embeds guest reviews from `reviews_clean` into ChromaDB (all-MiniLM-L6-v2 via
ONNX, one review per document, with neighbourhood, borough, room type, price and rating as
metadata). By default it keeps reviews since 2022 with at least 8 words, in Latin script, up to the
15 most recent per listing. `rag/retriever.py` searches with optional borough, neighbourhood and
room-type filters and at most 2 reviews per listing; `rag/answer.py` has Claude write a cited
answer from those reviews when `ANTHROPIC_API_KEY` is set, and otherwise returns the reviews with
their most common phrases.

```
pip install -r rag/requirements.txt
python rag/build_index.py                 # after the ETL; --limit 5000 for a quick test
python rag/ask.py "What do guests say about noise?" --borough Brooklyn
```

## Streamlit app

One app with three pages (top navigation): Aibar's **market dashboard** (`app/app.py`, home page,
reads the warehouse aggregates), the **review chatbot** (`app/review_chatbot.py` + `rag/`) and the
**housing market** page (`app/housing_market.py`, Zillow). Entry point: `app/streamlit_app.py`.
Full local setup, data preparation and troubleshooting: `app/README.md`.

```
pip install -r app/requirements.txt -r rag/requirements.txt
python scripts/prepare_zillow.py                   # Zillow CSVs in data/raw/zillow/
python rag/build_index.py --since 2024-01-01 --per-listing 5 --min-words 10
python -m streamlit run app/streamlit_app.py       # needs MySQL airbnb_dw for the dashboard page
```

## Validation and evidence

`sql/warehouse/04_validation_checks.sql` recomputes the aggregates from the fact table and checks
keys, the price rule and the dashboard's queries (every mismatch/orphan count should be 0). Results
of the 2026-12-04 AWS run are in `docs/evidence/`, screenshots in `docs/screenshots/`, and the audits
in `docs/audit_warehouse_etl.md` and `docs/audit_rag_deployment.md`.

## AWS deployment

The app runs on EC2 with the warehouse on RDS MySQL; see `deploy/README.md`. In short, from AWS
CloudShell: `bash deploy/create_stack.sh` creates a private S3 bucket, an RDS MySQL instance
(password generated and held by Secrets Manager), and an EC2 server that downloads the data, runs
the ETL into RDS, loads Zillow, builds the review index and serves Streamlit on port 8501.
`bash deploy/status.sh` shows progress and the URL; `bash deploy/teardown.sh` removes everything.

## Credentials

No passwords, API keys or endpoints with credentials are stored in this repository. All settings
come from `.env` (git-ignored) or environment variables; `.env.example` lists the names. On AWS the
database password and the Claude API key come from Secrets Manager at start-up (`deploy/with_db_secret.sh`).
