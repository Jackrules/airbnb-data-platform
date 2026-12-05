"""
Embed guest reviews into ChromaDB for the review chatbot.

Input: the cleaned Parquet written by the Spark ETL (python spark/etl_warehouse.py):
    data/processed/staging/reviews_clean    review_id, listing_id, review_date, comments
    data/processed/staging/listings_clean   neighbourhood, borough, room type, price, rating
If the Parquet is missing, the raw data/raw/reviews.csv.gz and listings.csv.gz are read instead.

Which reviews are embedded (all configurable):
    - written since --since (default 2022-01-01), so answers describe listings as they are now
    - at least --min-words words (default 8): "Great stay!" says nothing to retrieve
    - mostly Latin script: the embedding model is English-trained; other languages embed poorly
    - not Airbnb's automated "The host canceled this reservation" notes
    - at most --per-listing reviews per listing (default 15, the most recent), so a few
      very popular listings do not dominate every answer
Each review is one document (reviews are short, so no chunking); metadata carries the listing's
neighbourhood, borough, room type, price and rating so the chatbot can filter.

    python rag/build_index.py                     # full build, ~30 to 60 min on 2 CPUs
    python rag/build_index.py --limit 5000        # quick test
    python rag/build_index.py --reset             # drop the collection first

Re-running is safe and resumes: reviews already in the collection are skipped.
On a 2-vCPU server embedding runs at roughly 15 to 30 reviews a second; see deploy/setup_server.sh
for the lighter settings used there.
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import REPO_ROOT, facets_path, get_collection, settings  # noqa: E402

AUTOMATED = re.compile(r"^The host canceled this reservation|This is an automated posting", re.I)
BATCH = 512


def load_reviews(staging: Path, raw: Path) -> pd.DataFrame:
    pq = staging / "reviews_clean"
    if pq.exists():
        df = pd.read_parquet(pq, columns=["review_id", "listing_id", "review_date", "comments"])
    else:
        print(f"{pq} not found, reading {raw / 'reviews.csv.gz'}")
        df = pd.read_csv(raw / "reviews.csv.gz", usecols=["id", "listing_id", "date", "comments"])
        df = df.rename(columns={"id": "review_id", "date": "review_date"})
        df["comments"] = (df["comments"].fillna("").str.replace(r"<br\s*/?>", " ", regex=True)
                          .str.replace(r"\s+", " ", regex=True).str.strip())
    df["review_date"] = pd.to_datetime(df["review_date"], errors="coerce")
    for c in ("review_id", "listing_id"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.dropna(subset=["review_id", "listing_id", "review_date"])
    df["comments"] = df["comments"].fillna("").astype(str)
    return df.drop_duplicates("review_id")


def load_listings(staging: Path, raw: Path) -> pd.DataFrame:
    pq = staging / "listings_clean"
    cols = ["listing_id", "listing_name", "neighbourhood", "borough", "room_type",
            "listed_price_usd", "review_score_rating"]
    if pq.exists():
        return pd.read_parquet(pq, columns=cols).drop_duplicates("listing_id")
    df = pd.read_csv(raw / "listings.csv.gz", usecols=["id", "name", "neighbourhood_cleansed",
                                                       "neighbourhood_group_cleansed", "room_type",
                                                       "price", "review_scores_rating"])
    df = df.rename(columns={"id": "listing_id", "name": "listing_name",
                            "neighbourhood_cleansed": "neighbourhood",
                            "neighbourhood_group_cleansed": "borough",
                            "price": "listed_price_usd", "review_scores_rating": "review_score_rating"})
    df["listed_price_usd"] = pd.to_numeric(df["listed_price_usd"].astype(str).str.replace(r"[$,]", "", regex=True),
                                           errors="coerce")
    df["listing_id"] = pd.to_numeric(df["listing_id"], errors="coerce")
    df["review_score_rating"] = pd.to_numeric(df["review_score_rating"], errors="coerce")
    return df.dropna(subset=["listing_id"]).drop_duplicates("listing_id")


def latin_share(text: str) -> float:
    letters = [ch for ch in text if ch.isalpha()]
    if not letters:
        return 0.0
    return sum(ch.isascii() for ch in letters) / len(letters)


def select(reviews: pd.DataFrame, listings: pd.DataFrame, since: str, min_words: int,
           per_listing: int) -> pd.DataFrame:
    n0 = len(reviews)
    df = reviews[reviews.review_date >= pd.Timestamp(since)].copy()
    n1 = len(df)
    df = df[~df.comments.str.contains(AUTOMATED, na=False)]
    df = df[df.comments.str.split().str.len() >= min_words]
    n2 = len(df)
    df = df[df.comments.map(latin_share) >= 0.9]
    n3 = len(df)
    df = df.sort_values("review_date", ascending=False).groupby("listing_id").head(per_listing)
    df = df.merge(listings, on="listing_id", how="inner")  # reviews of listings no longer listed drop out
    print(f"reviews {n0:,} -> since {since}: {n1:,} -> >= {min_words} words, not automated: {n2:,} "
          f"-> Latin script: {n3:,} -> <= {per_listing} per listing, listing known: {len(df):,}")
    return df.sort_values(["listing_id", "review_date"]).reset_index(drop=True)


def metadata(row) -> dict:
    """Chroma metadata must be str/int/float/bool, never None."""
    price = row.listed_price_usd
    rating = row.review_score_rating
    return {
        "listing_id": int(row.listing_id),
        "review_id": int(row.review_id),
        "review_date": row.review_date.strftime("%Y-%m-%d"),
        "year": int(row.review_date.year),
        "listing_name": str(row.listing_name or "")[:150],
        "neighbourhood": str(row.neighbourhood or "Unknown"),
        "borough": str(row.borough or "Unknown"),
        "room_type": str(row.room_type or "Unknown"),
        "price_usd": float(price) if pd.notna(price) else -1.0,
        "rating": float(rating) if pd.notna(rating) else -1.0,
    }


def write_facets(df: pd.DataFrame) -> None:
    """Filter options for the chatbot (borough -> neighbourhoods, room types)."""
    facets = {
        "boroughs": {b: sorted(g.neighbourhood.dropna().unique().tolist())
                     for b, g in df.groupby("borough")},
        "room_types": sorted(df.room_type.dropna().unique().tolist()),
        "n_documents": int(len(df)),
        "date_range": [df.review_date.min().strftime("%Y-%m-%d"), df.review_date.max().strftime("%Y-%m-%d")],
    }
    path = facets_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(facets, indent=1))


def main(argv=None, embedding_fn=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--staging-dir", default=str(REPO_ROOT / "data" / "processed" / "staging"))
    ap.add_argument("--raw-dir", default=str(REPO_ROOT / "data" / "raw"))
    ap.add_argument("--since", default="2022-01-01")
    ap.add_argument("--min-words", type=int, default=8)
    ap.add_argument("--per-listing", type=int, default=15)
    ap.add_argument("--limit", type=int, default=0, help="embed only the first N selected reviews (testing)")
    ap.add_argument("--reset", action="store_true", help="delete the collection before building")
    args = ap.parse_args(argv)

    staging, raw = Path(args.staging_dir), Path(args.raw_dir)
    df = select(load_reviews(staging, raw), load_listings(staging, raw), args.since, args.min_words,
                args.per_listing)
    if args.limit:
        df = df.head(args.limit)
    if df.empty:
        print("nothing to embed")
        return 1

    if args.reset:
        import chromadb
        cfg = settings()
        try:
            chromadb.PersistentClient(path=cfg["chroma_dir"]).delete_collection(cfg["collection"])
            print(f"dropped collection {cfg['collection']}")
        except Exception:
            pass
    col = get_collection(create=True, embedding_fn=embedding_fn)

    # Embed in order of length so each batch pads to similar-length texts (several times faster).
    df = df.iloc[df.comments.str.len().argsort(kind="stable")].reset_index(drop=True)
    start, n = time.time(), len(df)
    skipped = 0
    for i in range(0, n, BATCH):
        part = df.iloc[i:i + BATCH]
        ids = [f"r{int(r)}" for r in part.review_id]
        # Resume: skip reviews already in the collection (from an interrupted run).
        have = set(col.get(ids=ids, include=[])["ids"])
        if have:
            keep = [x not in have for x in ids]
            part, ids = part[keep], [x for x in ids if x not in have]
            skipped += len(have)
        if ids:
            col.upsert(ids=ids, documents=part.comments.tolist(),
                       metadatas=[metadata(r) for r in part.itertuples(index=False)])
        done = min(i + BATCH, n)
        rate = done / max(time.time() - start, 1e-9)
        if done == n or (i // BATCH) % 5 == 0:
            print(f"  {done:>9,} / {n:,} done ({skipped:,} already indexed)  ({rate:,.0f}/s, "
                  f"~{(n - done) / rate / 60:,.0f} min left)", flush=True)
    write_facets(df)
    print(f"collection {settings()['collection']} in {settings()['chroma_dir']}: {col.count():,} documents")
    return 0


if __name__ == "__main__":
    sys.exit(main())
