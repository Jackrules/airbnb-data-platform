"""
Make a small FAKE dataset in the Inside Airbnb file format, for smoke-testing the
pipeline without the full download. NOT project data: the real project runs on
the Inside Airbnb files in data/raw/ (python scripts/download_data.py).

Usage (from the repo root):
    python scripts/make_sample_data.py
    python scripts/make_sample_data.py --listings 400 --days 120 --blank-calendar-price

Writes listings.csv.gz, calendar.csv.gz, reviews.csv.gz to data/sample/.
The files include the awkward cases the ETL has to handle: "$1,250.00" prices,
blank values, multi-line quoted text, duplicate rows, and calendar rows and
reviews that point at listings missing from the listings file.
"""
import argparse
import csv
import gzip
import random
from datetime import date, timedelta
from pathlib import Path

BOROUGHS = {
    "Manhattan": ["Harlem", "Midtown", "East Village", "Upper West Side", "Chelsea"],
    "Brooklyn": ["Williamsburg", "Bedford-Stuyvesant", "Bushwick", "Park Slope"],
    "Queens": ["Astoria", "Long Island City", "Flushing"],
    "Bronx": ["Mott Haven", "Fordham"],
    "Staten Island": ["St. George"],
}
BASE_PRICE = {"Manhattan": 240, "Brooklyn": 170, "Queens": 120, "Bronx": 95, "Staten Island": 105}
ROOM_TYPES = [("Entire home/apt", 1.0), ("Private room", 0.5), ("Shared room", 0.3), ("Hotel room", 1.3)]
PHRASES = [
    "Very clean apartment and close to the subway.",
    "The host was responsive and check-in was easy.",
    "Noisy at night, the street is busy.",
    "Great location, would stay again!",
    "The bathroom was not as clean as expected.",
    "Comfortable bed,\nand the kitchen had everything we needed.",
    'The listing said "quiet" but there was construction next door.',
    "Good value for the price.<br/>Heating worked well.",
]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", default="data/sample")
    p.add_argument("--listings", type=int, default=400)
    p.add_argument("--days", type=int, default=120)
    p.add_argument("--blank-calendar-price", action="store_true",
                   help="leave calendar price empty, to test the fallback to the listing price")
    p.add_argument("--seed", type=int, default=671)
    args = p.parse_args()

    rng = random.Random(args.seed)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    start = date(2026, 9, 14)
    host_ids = [10_000 + i for i in range(max(args.listings * 2 // 3, 1))]

    listings = []
    for i in range(args.listings):
        borough = rng.choices(list(BOROUGHS), weights=[40, 35, 15, 6, 4])[0]
        room, mult = rng.choices(ROOM_TYPES, weights=[55, 38, 3, 4])[0]
        price = round(BASE_PRICE[borough] * mult * rng.uniform(0.5, 1.9))
        n_reviews = rng.choice([0, 0, 3, 12, 25, 60, 140])
        listings.append({
            "id": 500_000_000_000 + i * 7919,
            "name": f"{room.split('/')[0]} in {borough} #{i}",
            "description": "Sunny place.\nTwo blocks from the train, \"great\" light.",
            "host_id": rng.choice(host_ids),
            "host_name": rng.choice(["Maria", "Chen", "Aisha", "Tom", "Priya", "Luis", ""]),
            "host_since": (date(2012, 1, 1) + timedelta(days=rng.randrange(4800))).isoformat(),
            "host_response_time": rng.choice(["within an hour", "within a day", "N/A", ""]),
            "host_is_superhost": rng.choice(["t", "f", "f", ""]),
            "host_identity_verified": rng.choice(["t", "t", "f"]),
            "neighbourhood_cleansed": rng.choice(BOROUGHS[borough]),
            "neighbourhood_group_cleansed": borough,
            "latitude": round(40.70 + rng.uniform(-0.1, 0.15), 6),
            "longitude": round(-73.95 + rng.uniform(-0.1, 0.1), 6),
            "property_type": "Entire rental unit" if room.startswith("Entire") else f"{room} in rental unit",
            "room_type": room,
            "accommodates": rng.randint(1, 6),
            "bathrooms": rng.choice(["1.0", "1.5", "2.0", ""]),
            "bathrooms_text": rng.choice(["1 bath", "1.5 baths", "1 shared bath"]),
            "bedrooms": rng.choice(["1", "2", "3", ""]),
            "beds": rng.choice(["1", "2", "3", ""]),
            "price": "" if rng.random() < 0.12 else f"${price:,.2f}",
            "minimum_nights": rng.choice([1, 2, 3, 30, 30, 30, 31]),
            "maximum_nights": rng.choice([30, 365, 1125]),
            "number_of_reviews": n_reviews,
            "review_scores_rating": "" if n_reviews == 0 else round(rng.uniform(3.8, 5.0), 2),
            "review_scores_cleanliness": "" if n_reviews == 0 else round(rng.uniform(3.8, 5.0), 2),
            "review_scores_location": "" if n_reviews == 0 else round(rng.uniform(4.0, 5.0), 2),
            "review_scores_value": "" if n_reviews == 0 else round(rng.uniform(3.8, 5.0), 2),
            "instant_bookable": rng.choice(["t", "f"]),
        })
    # one very expensive listing, to exercise the "$1,250.00" comma format
    listings[0]["price"] = "$1,250.00"

    with gzip.open(out / "listings.csv.gz", "wt", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(listings[0]))
        w.writeheader()
        w.writerows(listings)
        w.writerow(listings[1])  # duplicate listing row

    n_cal = 0
    with gzip.open(out / "calendar.csv.gz", "wt", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["listing_id", "date", "available", "price", "adjusted_price", "minimum_nights", "maximum_nights"])
        orphan = {"id": 999, "price": "$80.00", "minimum_nights": 2, "maximum_nights": 30}
        for row in listings + [orphan]:  # the orphan listing is not in listings.csv
            base = float(row["price"].replace("$", "").replace(",", "")) if row["price"] else None
            for d in range(args.days):
                day = start + timedelta(days=d)
                weekend_night = day.weekday() in (4, 5)
                if args.blank_calendar_price or base is None:
                    price = ""
                else:
                    price = f"${base * (1.15 if weekend_night else 1.0):,.2f}"
                available = "t" if rng.random() < (0.45 if weekend_night else 0.6) else "f"
                w.writerow([row["id"], day.isoformat(), available, price, "", row["minimum_nights"], row["maximum_nights"]])
                n_cal += 1
        w.writerow([listings[2]["id"], start.isoformat(), "t", "", "", 2, 30])  # duplicate listing-date
        n_cal += 1

    n_rev = 0
    with gzip.open(out / "reviews.csv.gz", "wt", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["listing_id", "id", "date", "reviewer_id", "reviewer_name", "comments"])
        rid = 900_000_000_000_000_000
        for row in listings:
            for _ in range(min(int(row["number_of_reviews"]), 20)):
                rid += rng.randint(1, 999)
                day = date(2019, 1, 1) + timedelta(days=rng.randrange(2800))
                comment = " ".join(rng.sample(PHRASES, rng.randint(1, 3))) if rng.random() > 0.03 else ""
                w.writerow([row["id"], rid, day.isoformat(), rng.randint(1, 10**8), "Guest", comment])
                n_rev += 1
        w.writerow([999, rid + 1, "2024-05-01", 5, "Guest", "Review for a listing that no longer exists."])
        n_rev += 1

    print(f"Wrote FAKE sample data to {out}/: {len(listings) + 1:,} listing rows, "
          f"{n_cal:,} calendar rows, {n_rev:,} review rows")


if __name__ == "__main__":
    main()
