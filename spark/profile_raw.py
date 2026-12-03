"""
Profile the raw Inside Airbnb files before building the warehouse.

Usage (from the repo root):
    python spark/profile_raw.py
    python spark/profile_raw.py --raw-dir data/sample

Prints row counts, date ranges, and how complete the price columns are.
The key check: whether calendar.csv has its own nightly prices. If it does not,
the ETL falls back to the listing's price for every date (see etl_warehouse.py).
"""
import argparse

from pyspark.sql import functions as F

from common import get_spark, raw_path, read_raw_csv


def blank(col: str):
    return F.col(col).isNull() | (F.trim(F.col(col)) == "")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--raw-dir", default="data/raw")
    args = p.parse_args()

    spark = get_spark("airbnb-profile-raw")
    listings = read_raw_csv(spark, raw_path(args.raw_dir, "listings"), multiline=True)
    calendar = read_raw_csv(spark, raw_path(args.raw_dir, "calendar"), multiline=False)
    reviews = read_raw_csv(spark, raw_path(args.raw_dir, "reviews"), multiline=True)

    print("\n=== listings ===")
    n_listings = listings.count()
    print(f"rows: {n_listings:,}   columns: {len(listings.columns)}")
    row = listings.agg(
        F.countDistinct("id").alias("ids"),
        F.countDistinct("host_id").alias("hosts"),
        F.countDistinct("neighbourhood_cleansed").alias("neighbourhoods"),
        F.sum(blank("price").cast("int")).alias("blank_price"),
    ).first()
    print(f"distinct listing ids: {row['ids']:,}   hosts: {row['hosts']:,}   neighbourhoods: {row['neighbourhoods']:,}")
    print(f"listings with blank price: {row['blank_price']:,} ({row['blank_price'] / max(n_listings, 1):.1%})")
    listings.groupBy("neighbourhood_group_cleansed", "room_type").count().orderBy(
        "neighbourhood_group_cleansed", "room_type"
    ).show(40, truncate=False)

    print("=== calendar ===")
    print(f"columns: {calendar.columns}")
    has_price = "price" in calendar.columns
    aggs = [
        F.count("*").alias("rows"),
        F.countDistinct("listing_id").alias("listings"),
        F.min("date").alias("first_date"),
        F.max("date").alias("last_date"),
        F.sum((F.col("available") == "t").cast("int")).alias("available_rows"),
    ]
    if has_price:
        aggs.append(F.sum(blank("price").cast("int")).alias("blank_price"))
    row = calendar.agg(*aggs).first()
    n_cal = row["rows"]
    print(f"rows: {n_cal:,}   listings: {row['listings']:,}   dates: {row['first_date']} to {row['last_date']}")
    print(f"available rows: {row['available_rows']:,} ({row['available_rows'] / max(n_cal, 1):.1%})")
    if has_price:
        share = row["blank_price"] / max(n_cal, 1)
        print(f"calendar rows with blank price: {row['blank_price']:,} ({share:.1%})")
        if share > 0.9:
            print("  -> calendar has no usable nightly prices. The ETL will use each listing's price.")
            print("     Weekend-vs-weekday price analysis will not be possible from this scrape.")
        else:
            print("  -> calendar has nightly prices. The ETL will use them and fall back to the listing price when blank.")
    else:
        print("no price column in calendar. The ETL will use each listing's price.")
    print(f"meets the >1M-record requirement: {'YES' if n_cal > 1_000_000 else 'NO'}")

    print("\n=== reviews ===")
    row = reviews.agg(
        F.count("*").alias("rows"),
        F.countDistinct("listing_id").alias("listings"),
        F.min("date").alias("first_date"),
        F.max("date").alias("last_date"),
        F.sum(blank("comments").cast("int")).alias("blank_comments"),
    ).first()
    print(f"rows: {row['rows']:,}   listings reviewed: {row['listings']:,}   dates: {row['first_date']} to {row['last_date']}")
    print(f"reviews with blank text: {row['blank_comments']:,}")

    spark.stop()


if __name__ == "__main__":
    main()
