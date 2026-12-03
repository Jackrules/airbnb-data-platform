"""
Download the Inside Airbnb files for one city into data/raw/.

Usage (from the repo root):
    python scripts/download_data.py
    python scripts/download_data.py --scrape-date 2026-09-14
    python scripts/download_data.py --city united-states/ny/new-york-city --out data/raw

Source: https://insideairbnb.com/get-the-data/  (pick the city, copy the date
from the file links if a newer scrape has been published).

Files downloaded:
    listings.csv.gz   detailed listings, one row per listing
    calendar.csv.gz   one row per listing per future date (the >1M-row dataset)
    reviews.csv.gz    one row per guest review, with the review text
    neighbourhoods.csv  neighbourhood -> borough lookup
"""
import argparse
import sys
import urllib.request
from pathlib import Path

BASE = "https://data.insideairbnb.com"
FILES = {
    "listings.csv.gz": "data/listings.csv.gz",
    "calendar.csv.gz": "data/calendar.csv.gz",
    "reviews.csv.gz": "data/reviews.csv.gz",
    "neighbourhoods.csv": "visualisations/neighbourhoods.csv",
}


def download(url: str, dest: Path) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (course project)"})
    with urllib.request.urlopen(req) as resp, open(dest, "wb") as out:
        total = int(resp.headers.get("Content-Length") or 0)
        done = 0
        while True:
            chunk = resp.read(1 << 20)
            if not chunk:
                break
            out.write(chunk)
            done += len(chunk)
            if total:
                print(f"\r  {dest.name}: {done / 1e6:6.1f} / {total / 1e6:.1f} MB", end="")
            else:
                print(f"\r  {dest.name}: {done / 1e6:6.1f} MB", end="")
    print()


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--city", default="united-states/ny/new-york-city",
                   help="country/state/city path used in the Inside Airbnb URLs")
    p.add_argument("--scrape-date", default="2026-09-14", help="scrape date in the URL (YYYY-MM-DD)")
    p.add_argument("--out", default="data/raw", help="output folder")
    p.add_argument("--force", action="store_true", help="re-download files that already exist")
    args = p.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    failed = []
    for name, rel in FILES.items():
        dest = out / name
        url = f"{BASE}/{args.city}/{args.scrape_date}/{rel}"
        if dest.exists() and dest.stat().st_size > 0 and not args.force:
            print(f"  {name}: already present, skipping (use --force to re-download)")
            continue
        print(f"Downloading {url}")
        try:
            download(url, dest)
        except Exception as exc:  # report and keep going so one bad file does not hide the others
            print(f"  FAILED: {exc}")
            dest.unlink(missing_ok=True)
            failed.append(name)

    if failed:
        print("\nCould not download: " + ", ".join(failed))
        print("Check the scrape date on https://insideairbnb.com/get-the-data/ and pass --scrape-date.")
        return 1
    print(f"\nDone. Files are in {out}/. Next: python spark/profile_raw.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
