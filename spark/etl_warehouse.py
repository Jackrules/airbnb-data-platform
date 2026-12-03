"""
Spark ETL: raw Inside Airbnb files -> cleaned staging -> star schema -> MySQL warehouse.

Setup
    1. Java 17 installed, then:  pip install -r requirements.txt
    2. python scripts/download_data.py            (puts the raw files in data/raw/)
    3. copy .env.example to .env and set the MySQL connection (never commit .env)

Run (from the repo root)
    python spark/etl_warehouse.py --init-schema       full run: Parquet + MySQL load
    python spark/etl_warehouse.py --skip-mysql        Parquet only, no database needed
    python spark/etl_warehouse.py --raw-dir data/sample --out-dir data/processed_sample --init-schema
    python spark/etl_warehouse.py --calendar-days 90  keep only the first 90 calendar days (small test load)

Pipeline
    EXTRACT    read listings / calendar / reviews CSVs as text
    TRANSFORM  type and clean each file            -> <out-dir>/staging/*   (Parquet)
               build dimensions, facts, aggregates -> <out-dir>/warehouse/* (Parquet)
    LOAD       insert the star schema into MySQL (parallel batches), then check row counts and keys

Outputs other parts of the project use
    <out-dir>/staging/reviews_clean    review text for MongoDB and for the RAG embeddings
    <out-dir>/staging/listings_clean   typed listings for the operational MySQL database
    MySQL schema airbnb_dw             what the Streamlit dashboard queries

--raw-dir and --out-dir also accept hdfs:// or s3:// paths, so the same job runs
on EMR against HDFS/S3 (set SPARK_MASTER=yarn there; the cluster nodes need pymysql installed).
"""
import argparse
import sys
import time

from pyspark.sql import DataFrame, SparkSession, Window
from pyspark.sql import functions as F

from common import REPO_ROOT, get_spark, mysql_settings, raw_path, read_raw_csv

CITY = "New York City"
DDL_FILE = REPO_ROOT / "sql" / "warehouse" / "01_create_star_schema.sql"
# Load order matters: dimensions first, then the facts that reference them.
TABLES = [
    "dim_date", "dim_location", "dim_host", "dim_property",
    "fact_listing_day", "fact_review",
    "agg_listing_summary", "agg_location_month", "agg_peer_benchmark",
]
# Prices outside this range are treated as data errors or placeholder listings.
PRICE_MIN, PRICE_MAX = 10, 5000


# ----------------------------------------------------------------------------
# small column helpers
# ----------------------------------------------------------------------------
def col_or_null(df: DataFrame, name: str):
    """Column if the file has it, otherwise NULL (scrapes add and drop columns over time)."""
    return F.col(name) if name in df.columns else F.lit(None).cast("string")


def money(c):
    """'$1,250.00' -> 1250.0 ; blank -> NULL"""
    return F.regexp_replace(F.trim(c), r"[$,]", "").cast("double")


def flag(c):
    """'t'/'f' -> 1/0 ; anything else -> NULL"""
    return F.when(c == "t", F.lit(1)).when(c == "f", F.lit(0)).otherwise(F.lit(None)).cast("int")


def text(c, max_len: int):
    """Trim, turn blanks into NULL, cap the length to fit the MySQL column."""
    t = F.trim(c)
    return F.when(t == "", F.lit(None)).otherwise(F.substring(t, 1, max_len))


def date_key(c):
    return (F.year(c) * 10000 + F.month(c) * 100 + F.dayofmonth(c)).cast("int")


# ----------------------------------------------------------------------------
# TRANSFORM 1: clean each raw file
# ----------------------------------------------------------------------------
def clean_listings(raw: DataFrame) -> DataFrame:
    c = lambda name: col_or_null(raw, name)  # noqa: E731
    bathrooms_from_text = F.regexp_extract(c("bathrooms_text"), r"(\d+(\.\d+)?)", 1).cast("double")
    df = raw.select(
        c("id").cast("long").alias("listing_id"),
        text(c("name"), 500).alias("listing_name"),
        c("host_id").cast("long").alias("host_id"),
        text(c("host_name"), 255).alias("host_name"),
        F.to_date(c("host_since")).alias("host_since"),
        flag(c("host_is_superhost")).alias("is_superhost"),
        flag(c("host_identity_verified")).alias("is_identity_verified"),
        text(F.when(c("host_response_time") == "N/A", None).otherwise(c("host_response_time")), 50).alias("response_time"),
        text(c("neighbourhood_cleansed"), 100).alias("neighbourhood"),
        text(c("neighbourhood_group_cleansed"), 50).alias("borough"),
        c("latitude").cast("double").alias("latitude"),
        c("longitude").cast("double").alias("longitude"),
        text(c("property_type"), 100).alias("property_type"),
        text(c("room_type"), 50).alias("room_type"),
        c("accommodates").cast("int").alias("accommodates"),
        c("bedrooms").cast("double").cast("int").alias("bedrooms"),
        c("beds").cast("double").cast("int").alias("beds"),
        F.coalesce(c("bathrooms").cast("double"), bathrooms_from_text).alias("bathrooms"),
        money(c("price")).alias("listed_price_usd"),
        c("minimum_nights").cast("int").alias("minimum_nights"),
        flag(c("instant_bookable")).alias("is_instant_bookable"),
        c("number_of_reviews").cast("int").alias("number_of_reviews"),
        c("number_of_reviews_ltm").cast("int").alias("number_of_reviews_ltm"),
        c("estimated_occupancy_l365d").cast("double").cast("int").alias("est_occupied_nights_l365d"),
        c("estimated_revenue_l365d").cast("double").alias("est_revenue_l365d_usd"),
        c("review_scores_rating").cast("double").alias("review_score_rating"),
        c("review_scores_cleanliness").cast("double").alias("review_score_cleanliness"),
        c("review_scores_location").cast("double").alias("review_score_location"),
        c("review_scores_value").cast("double").alias("review_score_value"),
    )
    # A row whose id or host id is not a number is a mis-parsed line, not a listing.
    df = df.filter(F.col("listing_id").isNotNull() & F.col("host_id").isNotNull())
    df = df.dropDuplicates(["listing_id"])
    # Smaller cities have no neighbourhood groups; keep the row with a placeholder.
    return df.fillna({"neighbourhood": "Unknown", "borough": "Unknown"})


def clean_calendar(raw: DataFrame, calendar_days: int = 0) -> DataFrame:
    c = lambda name: col_or_null(raw, name)  # noqa: E731
    df = raw.select(
        c("listing_id").cast("long").alias("listing_id"),
        F.to_date(c("date")).alias("stay_date"),
        flag(c("available")).alias("is_available"),
        money(c("price")).alias("calendar_price_usd"),
        c("minimum_nights").cast("int").alias("minimum_nights"),
        c("maximum_nights").cast("int").alias("maximum_nights"),
    )
    df = df.filter(
        F.col("listing_id").isNotNull() & F.col("stay_date").isNotNull() & F.col("is_available").isNotNull()
    )
    if calendar_days > 0:
        first = df.agg(F.min("stay_date")).first()[0]
        df = df.filter(F.col("stay_date") < F.date_add(F.lit(first), calendar_days))
    # gzip is not splittable, so the file arrives as one partition: spread it out.
    return df.repartition(16, "listing_id").dropDuplicates(["listing_id", "stay_date"])


def clean_reviews(raw: DataFrame) -> DataFrame:
    c = lambda name: col_or_null(raw, name)  # noqa: E731
    comments = F.trim(F.regexp_replace(F.regexp_replace(c("comments"), r"<br\s*/?>", " "), r"\s+", " "))
    df = raw.select(
        c("id").cast("long").alias("review_id"),
        c("listing_id").cast("long").alias("listing_id"),
        F.to_date(c("date")).alias("review_date"),
        c("reviewer_id").cast("long").alias("reviewer_id"),
        text(c("reviewer_name"), 255).alias("reviewer_name"),
        F.coalesce(comments, F.lit("")).alias("comments"),
    )
    df = df.filter(
        F.col("review_id").isNotNull() & F.col("listing_id").isNotNull() & F.col("review_date").isNotNull()
    )
    return df.repartition(8, "listing_id").dropDuplicates(["review_id"])


# ----------------------------------------------------------------------------
# TRANSFORM 2: dimensions
# ----------------------------------------------------------------------------
def build_dim_date(spark: SparkSession, calendar: DataFrame, reviews: DataFrame) -> DataFrame:
    lo_c, hi_c = calendar.agg(F.min("stay_date"), F.max("stay_date")).first()
    lo_r, hi_r = reviews.agg(F.min("review_date"), F.max("review_date")).first()
    lo = min(d for d in (lo_c, lo_r) if d is not None)
    hi = max(d for d in (hi_c, hi_r) if d is not None)
    days = spark.range(1).select(
        F.explode(F.sequence(F.lit(lo).cast("date"), F.lit(hi).cast("date"))).alias("full_date")
    )
    dow = ((F.dayofweek("full_date") + 5) % 7 + 1).cast("int")  # 1 = Monday ... 7 = Sunday
    return days.select(
        date_key(F.col("full_date")).alias("date_key"),
        "full_date",
        F.year("full_date").cast("int").alias("year_num"),
        F.quarter("full_date").cast("int").alias("quarter_num"),
        F.month("full_date").cast("int").alias("month_num"),
        F.date_format("full_date", "MMMM").alias("month_name"),
        F.date_format("full_date", "yyyy-MM").alias("month_label"),
        F.dayofmonth("full_date").cast("int").alias("day_of_month"),
        dow.alias("day_of_week"),
        F.date_format("full_date", "EEEE").alias("day_name"),
        dow.isin(6, 7).cast("int").alias("is_weekend"),
        dow.isin(5, 6).cast("int").alias("is_weekend_night"),
    )


def build_dim_location(listings: DataFrame) -> DataFrame:
    w = Window.orderBy("borough", "neighbourhood")
    return (
        listings.select("neighbourhood", "borough").distinct()
        .withColumn("location_key", F.row_number().over(w))
        .withColumn("city", F.lit(CITY))
        .select("location_key", "neighbourhood", "borough", "city")
    )


def build_dim_host(listings: DataFrame) -> DataFrame:
    hosts = listings.groupBy("host_id").agg(
        F.first("host_name", ignorenulls=True).alias("host_name"),
        F.min("host_since").alias("host_since"),
        F.max("is_superhost").alias("is_superhost"),
        F.max("is_identity_verified").alias("is_identity_verified"),
        F.first("response_time", ignorenulls=True).alias("response_time"),
        F.count("*").cast("int").alias("listings_in_city"),
    )
    return (
        hosts.withColumn("host_key", F.row_number().over(Window.orderBy("host_id")))
        .withColumn(
            "host_type",
            F.when(F.col("listings_in_city") > 1, "Multi-listing").otherwise("Single-listing"),
        )
        .select(
            "host_key", "host_id", "host_name", "host_since", "is_superhost",
            "is_identity_verified", "response_time", "listings_in_city", "host_type",
        )
    )


def build_dim_property(listings: DataFrame) -> DataFrame:
    return (
        listings.withColumn("property_key", F.row_number().over(Window.orderBy("listing_id")))
        .select(
            "property_key", "listing_id", "listing_name", "property_type", "room_type",
            "accommodates", "bedrooms", "beds",
            F.round("bathrooms", 1).alias("bathrooms"),
            "is_instant_bookable",
            F.round("latitude", 6).alias("latitude"),
            F.round("longitude", 6).alias("longitude"),
            F.round("listed_price_usd", 2).alias("listed_price_usd"),
            "number_of_reviews", "number_of_reviews_ltm",
            "est_occupied_nights_l365d",
            F.round("est_revenue_l365d_usd", 2).alias("est_revenue_l365d_usd"),
            F.round("review_score_rating", 2).alias("review_score_rating"),
            F.round("review_score_cleanliness", 2).alias("review_score_cleanliness"),
            F.round("review_score_location", 2).alias("review_score_location"),
            F.round("review_score_value", 2).alias("review_score_value"),
        )
    )


def build_listing_keys(listings, dim_property, dim_location, dim_host) -> DataFrame:
    """listing_id -> the three surrogate keys (plus the listing price, for the price fallback)."""
    return (
        listings.select("listing_id", "host_id", "neighbourhood", "borough", "listed_price_usd")
        .join(dim_property.select("listing_id", "property_key"), "listing_id")
        .join(dim_location.select("neighbourhood", "borough", "location_key"), ["neighbourhood", "borough"])
        .join(dim_host.select("host_id", "host_key"), "host_id")
        .select("listing_id", "property_key", "location_key", "host_key", "listed_price_usd")
    )


# ----------------------------------------------------------------------------
# TRANSFORM 3: facts
# ----------------------------------------------------------------------------
def build_fact_listing_day(calendar: DataFrame, keys: DataFrame) -> DataFrame:
    """
    Grain: one listing on one calendar date.
    price_usd: the 2026-09 NYC calendar file has no price column, so this is the listing's
    nightly price repeated on each date. If a scrape's calendar does carry a nightly price,
    that price is used instead.
    """
    joined = calendar.join(F.broadcast(keys), "listing_id", "inner")  # drops calendar rows with no listing
    return joined.select(
        date_key(F.col("stay_date")).alias("date_key"),
        "property_key", "location_key", "host_key",
        "is_available",
        F.round(F.coalesce("calendar_price_usd", "listed_price_usd"), 2).alias("price_usd"),
        "minimum_nights", "maximum_nights",
    )


def build_fact_review(reviews: DataFrame, keys: DataFrame) -> DataFrame:
    """Grain: one guest review. Text stays in staging/MongoDB/vector DB; the fact keeps counts."""
    words = F.when(F.col("comments") == "", 0).otherwise(F.size(F.split(F.col("comments"), r"\s+")))
    return reviews.join(F.broadcast(keys), "listing_id", "inner").select(
        "review_id",
        date_key(F.col("review_date")).alias("date_key"),
        "property_key", "location_key", "host_key",
        "reviewer_id",
        words.cast("int").alias("comment_word_count"),
    )


# ----------------------------------------------------------------------------
# TRANSFORM 4: aggregates (so dashboard queries do not scan the full fact table)
# ----------------------------------------------------------------------------
def _valid_price():
    return F.col("price_usd").between(PRICE_MIN, PRICE_MAX)


def build_agg_listing_summary(fact: DataFrame) -> DataFrame:
    """Grain: one listing. Rolls the calendar up to nights, available nights and nightly price."""
    return fact.groupBy("property_key", "location_key", "host_key").agg(
        F.count("*").cast("int").alias("calendar_nights"),
        F.sum("is_available").cast("int").alias("available_nights"),
        F.round(F.avg(F.when(_valid_price(), F.col("price_usd"))), 2).alias("avg_price_usd"),
        F.min("minimum_nights").alias("min_minimum_nights"),
    )


def build_agg_location_month(fact: DataFrame, dim_date: DataFrame, dim_property: DataFrame) -> DataFrame:
    """Grain: neighbourhood x room type x month x weekend-night flag. Availability over time."""
    joined = (
        fact.join(F.broadcast(dim_date.select("date_key", "month_label", "is_weekend_night")), "date_key")
        .join(F.broadcast(dim_property.select("property_key", F.coalesce("room_type", F.lit("Unknown")).alias("room_type"))),
              "property_key")
    )
    return joined.groupBy("month_label", "location_key", "room_type", "is_weekend_night").agg(
        F.count("*").cast("int").alias("listing_nights"),
        F.sum("is_available").cast("int").alias("available_nights"),
    )


def build_agg_peer_benchmark(listing_summary: DataFrame, dim_property: DataFrame) -> DataFrame:
    """
    Grain: neighbourhood x room type, the peer group a host compares against.
    Medians and quartiles are used because nightly prices are heavily right-skewed
    (a few very expensive listings pull the average far above the typical price).
    """
    joined = listing_summary.join(
        dim_property.select("property_key", F.coalesce("room_type", F.lit("Unknown")).alias("room_type"),
                            "review_score_rating"),
        "property_key",
    )
    return joined.groupBy("location_key", "room_type").agg(
        F.count("*").cast("int").alias("listings"),
        F.count("avg_price_usd").cast("int").alias("priced_listings"),
        F.round(F.expr("percentile(avg_price_usd, 0.25)"), 2).alias("price_p25_usd"),
        F.round(F.expr("percentile(avg_price_usd, 0.50)"), 2).alias("price_median_usd"),
        F.round(F.expr("percentile(avg_price_usd, 0.75)"), 2).alias("price_p75_usd"),
        F.round(F.avg("avg_price_usd"), 2).alias("price_avg_usd"),
        F.round(F.avg("review_score_rating"), 2).alias("avg_review_score"),
        F.sum("calendar_nights").cast("int").alias("calendar_nights"),
        F.sum("available_nights").cast("int").alias("available_nights"),
    )


# ----------------------------------------------------------------------------
# LOAD
# ----------------------------------------------------------------------------
def connect(cfg: dict, database: bool = True):
    import pymysql
    from pymysql.constants import CLIENT

    return pymysql.connect(
        host=cfg["host"], port=cfg["port"], user=cfg["user"], password=cfg["password"],
        database=cfg["database"] if database else None,
        charset="utf8mb4", client_flag=CLIENT.MULTI_STATEMENTS, autocommit=True,
    )


def run_ddl(cfg: dict) -> None:
    """Create the warehouse schema by running sql/warehouse/01_create_star_schema.sql."""
    sql = DDL_FILE.read_text().replace("airbnb_dw", cfg["database"])
    conn = connect(cfg, database=False)
    try:
        with conn.cursor() as cur:
            cur.execute(sql)
            while cur.nextset():
                pass
    finally:
        conn.close()
    print(f"      created schema {cfg['database']} from {DDL_FILE.relative_to(REPO_ROOT)}")


def truncate_tables(cfg: dict) -> None:
    """Empty every warehouse table so the load can be re-run. Keeps the DDL's keys and types."""
    conn = connect(cfg)
    try:
        with conn.cursor() as cur:
            cur.execute("SET FOREIGN_KEY_CHECKS = 0")
            for table in reversed(TABLES):
                cur.execute(f"TRUNCATE TABLE {table}")
            cur.execute("SET FOREIGN_KEY_CHECKS = 1")
    finally:
        conn.close()


def load_table(df: DataFrame, table: str, cfg: dict, batch_rows: int = 5000) -> None:
    """
    Insert a DataFrame into an existing MySQL table. Each Spark partition opens its own
    connection and sends multi-row INSERTs, so the partitions load in parallel.
    """
    columns = df.columns
    insert = (
        f"INSERT INTO {table} ({', '.join('`' + c + '`' for c in columns)}) "
        f"VALUES ({', '.join(['%s'] * len(columns))})"
    )

    def write_partition(rows):
        conn = connect(cfg)
        try:
            with conn.cursor() as cur:
                # Keys are generated by this job and checked afterwards, so skip per-row checks for speed.
                cur.execute("SET FOREIGN_KEY_CHECKS = 0")
                cur.execute("SET UNIQUE_CHECKS = 0")
                cur.execute("SET autocommit = 0")
                batch = []
                for row in rows:
                    batch.append(tuple(row))
                    if len(batch) >= batch_rows:
                        cur.executemany(insert, batch)
                        conn.commit()
                        batch = []
                if batch:
                    cur.executemany(insert, batch)
                    conn.commit()
        finally:
            conn.close()

    df.foreachPartition(write_partition)


def mysql_count(table: str, cfg: dict) -> int:
    conn = connect(cfg)
    try:
        with conn.cursor() as cur:
            cur.execute(f"SELECT COUNT(*) FROM {table}")
            return cur.fetchone()[0]
    finally:
        conn.close()


def orphan_fact_rows(cfg: dict) -> int:
    """Fact rows whose keys do not exist in a dimension (should be 0)."""
    checks = [
        ("fact_listing_day", "dim_date", "date_key"), ("fact_listing_day", "dim_property", "property_key"),
        ("fact_listing_day", "dim_location", "location_key"), ("fact_listing_day", "dim_host", "host_key"),
        ("fact_review", "dim_date", "date_key"), ("fact_review", "dim_property", "property_key"),
    ]
    conn = connect(cfg)
    total = 0
    try:
        with conn.cursor() as cur:
            for fact, dim, key in checks:
                cur.execute(
                    f"SELECT COUNT(*) FROM {fact} f LEFT JOIN {dim} d ON d.{key} = f.{key} WHERE d.{key} IS NULL"
                )
                total += cur.fetchone()[0]
    finally:
        conn.close()
    return total


# ----------------------------------------------------------------------------
def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--raw-dir", default="data/raw", help="folder with listings/calendar/reviews .csv.gz")
    p.add_argument("--out-dir", default="data/processed", help="where the Parquet outputs go")
    p.add_argument("--skip-mysql", action="store_true", help="write Parquet only")
    p.add_argument("--init-schema", action="store_true", help="(re)create the MySQL tables before loading")
    p.add_argument("--calendar-days", type=int, default=0,
                   help="keep only the first N calendar days (0 = all); for quick test loads")
    args = p.parse_args()

    started = time.time()
    out = args.out_dir.rstrip("/")
    staging, warehouse = f"{out}/staging", f"{out}/warehouse"
    spark = get_spark("airbnb-etl-warehouse")

    # ---------------- EXTRACT ----------------
    print("\n[1/4] EXTRACT: reading raw files")
    raw_listings = read_raw_csv(spark, raw_path(args.raw_dir, "listings"), multiline=True)
    raw_calendar = read_raw_csv(spark, raw_path(args.raw_dir, "calendar"), multiline=False)
    raw_reviews = read_raw_csv(spark, raw_path(args.raw_dir, "reviews"), multiline=True)

    # ---------------- TRANSFORM: staging ----------------
    print("[2/4] TRANSFORM: cleaning into staging")
    clean_listings(raw_listings).write.mode("overwrite").parquet(f"{staging}/listings_clean")
    clean_calendar(raw_calendar, args.calendar_days).write.mode("overwrite").parquet(f"{staging}/calendar_clean")
    clean_reviews(raw_reviews).write.mode("overwrite").parquet(f"{staging}/reviews_clean")
    listings = spark.read.parquet(f"{staging}/listings_clean")
    calendar = spark.read.parquet(f"{staging}/calendar_clean")
    reviews = spark.read.parquet(f"{staging}/reviews_clean")
    n_listings, n_calendar, n_reviews = listings.count(), calendar.count(), reviews.count()
    print(f"      listings_clean {n_listings:>12,}")
    print(f"      calendar_clean {n_calendar:>12,}")
    print(f"      reviews_clean  {n_reviews:>12,}")
    if min(n_listings, n_calendar) == 0:
        print("ERROR: no usable rows in listings or calendar. Check the raw files.")
        return 1

    # ---------------- TRANSFORM: star schema ----------------
    print("[3/4] TRANSFORM: building dimensions and facts")
    dims = {
        "dim_date": build_dim_date(spark, calendar, reviews),
        "dim_location": build_dim_location(listings),
        "dim_host": build_dim_host(listings),
        "dim_property": build_dim_property(listings),
    }
    for name, df in dims.items():
        df.coalesce(1).write.mode("overwrite").parquet(f"{warehouse}/{name}")
    dims = {name: spark.read.parquet(f"{warehouse}/{name}") for name in dims}

    keys = build_listing_keys(listings, dims["dim_property"], dims["dim_location"], dims["dim_host"]).cache()
    build_fact_listing_day(calendar, keys).write.mode("overwrite").parquet(f"{warehouse}/fact_listing_day")
    build_fact_review(reviews, keys).write.mode("overwrite").parquet(f"{warehouse}/fact_review")

    fact_written = spark.read.parquet(f"{warehouse}/fact_listing_day")
    build_agg_listing_summary(fact_written).coalesce(1).write.mode("overwrite").parquet(
        f"{warehouse}/agg_listing_summary")
    build_agg_location_month(fact_written, dims["dim_date"], dims["dim_property"]).coalesce(1).write.mode(
        "overwrite").parquet(f"{warehouse}/agg_location_month")
    build_agg_peer_benchmark(
        spark.read.parquet(f"{warehouse}/agg_listing_summary"), dims["dim_property"]
    ).coalesce(1).write.mode("overwrite").parquet(f"{warehouse}/agg_peer_benchmark")

    tables = {name: spark.read.parquet(f"{warehouse}/{name}") for name in TABLES}
    counts = {name: df.count() for name, df in tables.items()}
    for name in TABLES:
        print(f"      {name:<20}{counts[name]:>12,}")

    # data-quality summary
    fact = tables["fact_listing_day"]
    print("      calendar rows dropped (listing not in listings file): "
          f"{n_calendar - counts['fact_listing_day']:,}")
    print("      reviews dropped (listing not in listings file):       "
          f"{n_reviews - counts['fact_review']:,}")
    priced = fact.filter(F.col("price_usd").isNotNull()).count()
    print(f"      fact rows with a nightly price: {priced:,} ({priced / counts['fact_listing_day']:.1%})")
    agg_nights = tables["agg_location_month"].agg(F.sum("listing_nights")).first()[0] or 0
    lst_nights = tables["agg_listing_summary"].agg(F.sum("calendar_nights")).first()[0] or 0
    if not (agg_nights == lst_nights == counts["fact_listing_day"]):
        print(f"ERROR: aggregates do not add up to the fact table "
              f"({agg_nights:,} / {lst_nights:,} vs {counts['fact_listing_day']:,}).")
        return 1
    dupes = fact.groupBy("property_key", "date_key").count().filter("count > 1").count()
    if dupes:
        print(f"ERROR: {dupes:,} duplicate (property_key, date_key) pairs: the grain is broken.")
        return 1

    # ---------------- LOAD ----------------
    if args.skip_mysql:
        print("[4/4] LOAD: skipped (--skip-mysql). Parquet is in " + warehouse)
    else:
        cfg = mysql_settings()
        print(f"[4/4] LOAD: MySQL {cfg['user']}@{cfg['host']}:{cfg['port']}/{cfg['database']}")
        if args.init_schema:
            run_ddl(cfg)
        truncate_tables(cfg)
        ok = True
        for name in TABLES:
            t0 = time.time()
            load_table(tables[name], name, cfg)
            loaded = mysql_count(name, cfg)
            status = "ok" if loaded == counts[name] else "MISMATCH"
            ok = ok and loaded == counts[name]
            print(f"      {name:<20}{loaded:>12,} rows  {status}  ({time.time() - t0:.0f}s)")
        if not ok:
            print("ERROR: MySQL row counts do not match the Parquet outputs.")
            return 1
        orphans = orphan_fact_rows(cfg)
        print(f"      fact rows without a matching dimension row: {orphans:,}")
        if orphans:
            print("ERROR: referential integrity check failed.")
            return 1

    print(f"\nDone in {time.time() - started:.0f}s.")
    spark.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
