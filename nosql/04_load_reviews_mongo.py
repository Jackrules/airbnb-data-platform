"""Load reviews.csv into MongoDB (database airbnb, collection reviews).

One document = one guest review. Each document also keeps a small copy of
the listing info (name, borough, neighbourhood, room type), so the RAG
chatbot can filter reviews without joining back to MySQL.

Run:
    python 04_load_reviews_mongo.py --data-dir data/raw --check-only
    python 04_load_reviews_mongo.py --data-dir data/raw
Connection: uses MONGO_URI if it is set, otherwise mongodb://localhost:27017
Needs: pip install pymongo
The script stops if the collection already has documents (no overwrite).
"""
import argparse
import csv
import os
import re
from datetime import datetime
from pathlib import Path

csv.field_size_limit(10**8)  # some review texts are long


def clean_text(text):
    # reviews use <br/> for line breaks; turn them into real line breaks
    text = re.sub(r'<br\s*/?>', '\n', text, flags=re.IGNORECASE)
    return text.strip()


def read_listings(folder):
    # listing_id -> small listing info that we copy into each review
    info = {}
    with (folder / 'listings.csv').open(encoding='utf-8-sig', newline='') as f:
        for r in csv.DictReader(f):
            info[int(r['id'])] = {
                'name': r['name'],
                'borough': r['neighbourhood_group_cleansed'],
                'neighbourhood': r['neighbourhood_cleansed'],
                'room_type': r['room_type'],
            }
    return info


def reviews(folder, listings):
    # yields one MongoDB document per review (streaming, not all in memory)
    with (folder / 'reviews.csv').open(encoding='utf-8-sig', newline='') as f:
        for r in csv.DictReader(f):
            lid = int(r['listing_id'])
            text = clean_text(r['comments'] or '')
            yield {
                '_id': int(r['id']),  # review id is unique, so we use it as the key
                'listing_id': lid,
                'review_date': datetime.strptime(r['date'], '%Y-%m-%d'),
                'reviewer_id': int(r['reviewer_id']),
                'reviewer_name': r['reviewer_name'],
                'comments': text,
                'word_count': len(text.split()),
                'listing': listings.get(lid),
            }


def validate(folder, listings):
    seen, listing_ids, first = set(), set(), None
    for d in reviews(folder, listings):
        if d['_id'] in seen:
            raise ValueError(f'Duplicate review id: {d["_id"]}')
        if d['listing'] is None:
            raise ValueError(f'Review {d["_id"]} has unknown listing_id: {d["listing_id"]}')
        seen.add(d['_id'])
        listing_ids.add(d['listing_id'])
        first = first or d
    print(f'Source checked: {len(seen):,} reviews for {len(listing_ids):,} listings.', flush=True)
    print('Review IDs are unique; every review matches a listing in listings.csv.', flush=True)
    return len(seen), first


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--data-dir', type=Path, required=True)
    p.add_argument('--check-only', action='store_true')
    p.add_argument('--uri', default=os.getenv('MONGO_URI', 'mongodb://localhost:27017'))
    p.add_argument('--db', default='airbnb')
    args = p.parse_args()

    listings = read_listings(args.data_dir)
    expected, sample = validate(args.data_dir, listings)
    if args.check_only:
        print('Sample document:', {**sample, 'comments': sample['comments'][:80]})
        print('CHECK ONLY: no database connection or writes.')
        return

    from pymongo import MongoClient, ASCENDING, DESCENDING, TEXT
    client = MongoClient(args.uri)
    coll = client[args.db]['reviews']
    if coll.estimated_document_count() > 0:
        raise RuntimeError('reviews is not empty. Stopped without overwriting existing data.')

    # MongoDB on a single local server has no multi-document rollback,
    # so if this fails halfway, run db.reviews.drop() in mongosh and load again.
    batch, inserted = [], 0
    for d in reviews(args.data_dir, listings):
        batch.append(d)
        if len(batch) == 5000:
            coll.insert_many(batch, ordered=True)
            inserted += len(batch)
            batch.clear()
            if inserted % 100000 == 0:
                print(f'Inserted {inserted:,}/{expected:,} reviews', flush=True)
    if batch:
        coll.insert_many(batch, ordered=True)

    # indexes for the queries the app and chatbot need
    coll.create_index([('listing_id', ASCENDING), ('review_date', DESCENDING)])
    coll.create_index([('review_date', ASCENDING)])
    coll.create_index([('listing.borough', ASCENDING), ('listing.neighbourhood', ASCENDING)])
    coll.create_index([('comments', TEXT)])

    actual = coll.count_documents({})
    if actual != expected:
        raise RuntimeError(f'Count mismatch: {actual} != {expected}')
    print(f'DONE: reviews={actual:,}; indexes={sorted(coll.index_information())}')
    client.close()


if __name__ == '__main__':
    main()
