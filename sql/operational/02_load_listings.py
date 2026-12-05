"""Load neighbourhoods.csv and listings.csv into MySQL (airbnb_operational).

Run 01_create_schema.sql first. Then:
    python sql/operational/02_load_listings.py --data-dir data/raw --check-only
    python sql/operational/02_load_listings.py --data-dir data/raw
Password: set MYSQL_PASSWORD first, or type it when asked.
Needs: pip install mysql-connector-python
"""
import argparse
import csv
import json
from decimal import Decimal
from getpass import getpass
import os
from pathlib import Path

def number(value, integer=False):
    value = value.strip().replace('$', '').replace(',', '')
    if not value:
        return None
    parsed = Decimal(value)
    if not parsed.is_finite():
        raise ValueError('Non-finite number')
    if integer:
        if parsed != parsed.to_integral_value():
            raise ValueError('Non-integer value: ' + value)
        return int(parsed)
    return parsed

def read_inputs(folder):
    with (folder / 'neighbourhoods.csv').open(encoding='utf-8-sig', newline='') as f:
        locations = [(r['neighbourhood_group'], r['neighbourhood']) for r in csv.DictReader(f)]
    if len(set(locations)) != len(locations):
        raise ValueError('Duplicate locations in source')
    known = set(locations)
    rows, ids = [], set()
    with (folder / 'listings.csv').open(encoding='utf-8-sig', newline='') as f:
        for r in csv.DictReader(f):
            lid = number(r['id'], True)
            if lid is None or lid < 0 or lid in ids:
                raise ValueError(f'Missing/invalid/duplicate listing ID: {lid}')
            ids.add(lid)
            loc = (r['neighbourhood_group_cleansed'], r['neighbourhood_cleansed'])
            if loc not in known:
                raise ValueError(f'Listing {lid} has unmatched location: {loc}')
            values = [lid, number(r['host_id'], True), loc, r['name'],
                      r['property_type'], r['room_type'], number(r['accommodates'], True),
                      number(r['bedrooms']), number(r['beds']), number(r['latitude']),
                      number(r['longitude']), number(r['price']),
                      number(r['minimum_nights'], True), number(r['maximum_nights'], True),
                      number(r['number_of_reviews'], True), number(r['review_scores_rating']),
                      r['last_scraped'] or None, json.dumps(r, ensure_ascii=False)]
            rows.append(values)
    return locations, rows

def get_password():
    # read the password from MYSQL_PASSWORD if it is set (getpass can fail on Windows)
    pw = os.getenv('MYSQL_PASSWORD') or getpass('MySQL password (hidden): ')
    return pw.replace('\x00', '').strip()

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--data-dir', type=Path, required=True)
    p.add_argument('--check-only', action='store_true')
    p.add_argument('--host', default='127.0.0.1')
    p.add_argument('--port', type=int, default=3306)
    p.add_argument('--user', default='root')
    args = p.parse_args()
    locations, rows = read_inputs(args.data_dir)
    print(f'Source checked: {len(locations):,} locations; {len(rows):,} listings.', flush=True)
    print('Listing IDs are unique; all listing locations match the source location file.', flush=True)
    if args.check_only:
        print('CHECK ONLY: no database connection or writes.')
        return
    import mysql.connector
    cn = mysql.connector.connect(host=args.host, port=args.port, user=args.user,
        password=get_password(), database='airbnb_operational',
        charset='utf8mb4', autocommit=False, raise_on_warnings=True)
    cur = cn.cursor()
    try:
        for table in ['locations', 'listings', 'calendar']:
            cur.execute(f'SELECT COUNT(*) FROM `{table}`')
            if cur.fetchone()[0]:
                raise RuntimeError(f'{table} is not empty. Stopped without overwriting existing data.')
        cur.executemany('INSERT INTO locations (borough,neighbourhood) VALUES (%s,%s)', locations)
        cur.execute('SELECT borough,neighbourhood,location_id FROM locations')
        lookup = {(b,n):i for b,n,i in cur.fetchall()}
        for row in rows:
            row[2] = lookup[row[2]]
        columns = 'listing_id,host_id,location_id,listing_name,property_type,room_type,accommodates,bedrooms,beds,latitude,longitude,price,minimum_nights,maximum_nights,number_of_reviews,review_scores_rating,last_scraped,raw_record'
        sql = f'INSERT INTO listings ({columns}) VALUES ({",".join(["%s"] * 18)})'
        for start in range(0, len(rows), 100):
            cur.executemany(sql, rows[start:start+100])
            if start % 2000 == 0:
                print(f'Inserted {min(start+100,len(rows)):,}/{len(rows):,} listings (not committed yet)', flush=True)
        for table, expected in [('locations',len(locations)), ('listings',len(rows))]:
            cur.execute(f'SELECT COUNT(*) FROM `{table}`')
            actual = cur.fetchone()[0]
            if actual != expected:
                raise RuntimeError(f'Count mismatch: {table}: {actual} != {expected}')
        cn.commit()
        print(f'COMMITTED: locations={len(locations)}, listings={len(rows)}. Calendar not loaded yet.')
    except Exception:
        cn.rollback()
        print('FAILED: this transaction was rolled back. No DELETE or TRUNCATE was issued.')
        raise
    finally:
        cur.close()
        cn.close()

if __name__ == '__main__':
    main()
