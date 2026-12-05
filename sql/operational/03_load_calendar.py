"""Check and load calendar.csv into MySQL (airbnb_operational.calendar).

Run 02_load_listings.py first. Then:
    python sql/operational/03_load_calendar.py --data-dir data/raw --check-only
    python sql/operational/03_load_calendar.py --data-dir data/raw
The full load (10.9M rows) takes a few minutes. Nothing is committed until all checks pass.
"""
import argparse
import csv
from datetime import date
from pathlib import Path
from getpass import getpass
import os
import time

def records(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        for r in csv.DictReader(f):
            availability = {'t': 1, 'f': 0}[r['available']]
            yield (int(r['listing_id']), date.fromisoformat(r['date']), availability,
                   int(r['minimum_nights']) if r['minimum_nights'] else None,
                   int(r['maximum_nights']) if r['maximum_nights'] else None)

def validate(path, ids):
    masks = {}
    origin = date(2026, 9, 14)
    count = available = 0
    low = high = None
    for lid, day, avail, minimum, maximum in records(path):
        if lid not in ids:
            raise ValueError(f'Unknown listing_id: {lid}')
        offset = (day-origin).days
        if not 0 <= offset <= 365:
            raise ValueError(f'Date outside this snapshot calendar: {day}')
        bit = 1 << offset
        if masks.get(lid, 0) & bit:
            raise ValueError(f'Duplicate calendar key: {lid}, {day}')
        masks[lid] = masks.get(lid, 0) | bit
        count += 1
        available += avail
        low = day if low is None else min(low, day)
        high = day if high is None else max(high, day)
        if count % 2000000 == 0:
            print(f'Validated {count:,} source records', flush=True)
    if not count:
        raise ValueError('Empty source file')
    print(f'SOURCE VERIFIED: rows={count:,}; available={available:,}; dates={low} to {high}', flush=True)
    print('No duplicate listing/date keys; all calendar listings match listings.csv.', flush=True)
    return count, available, low, high

def get_password():
    # read the password from MYSQL_PASSWORD if it is set (getpass can fail on Windows)
    pw = os.getenv('MYSQL_PASSWORD') or getpass('MySQL password (hidden): ')
    return pw.replace('\x00', '').strip()

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--data-dir', required=True, type=Path)
    p.add_argument('--check-only', action='store_true')
    p.add_argument('--user', default='root')
    p.add_argument('--host', default='127.0.0.1')
    p.add_argument('--port', default=3306, type=int)
    args = p.parse_args()
    with (args.data_dir/'listings.csv').open(encoding='utf-8-sig', newline='') as f:
        ids = {int(r['id']) for r in csv.DictReader(f)}
    path = args.data_dir/'calendar.csv'
    stamp = (path.stat().st_size, path.stat().st_mtime_ns)
    expected = validate(path, ids)
    if args.check_only:
        print('CHECK ONLY: no database writes.')
        return
    import mysql.connector
    cn = mysql.connector.connect(host=args.host, port=args.port, user=args.user,
        password=get_password(), database='airbnb_operational',
        autocommit=False, raise_on_warnings=True)
    cur = cn.cursor()
    try:
        cur.execute('SELECT COUNT(*) FROM calendar')
        if cur.fetchone()[0]:
            raise RuntimeError('Calendar is not empty. Stopped without overwriting data.')
        cur.execute('SELECT listing_id FROM listings')
        if {r[0] for r in cur.fetchall()} != ids:
            raise RuntimeError('Database listing IDs do not match the source file.')
        sql = 'INSERT INTO calendar (listing_id,calendar_date,available,minimum_nights,maximum_nights) VALUES (%s,%s,%s,%s,%s)'
        batch = []
        inserted = 0
        started = time.monotonic()
        for row in records(path):
            batch.append(row)
            if len(batch) == 2000:
                cur.executemany(sql, batch)
                inserted += len(batch)
                batch.clear()
                if inserted % 100000 == 0:
                    print(f'Inserted {inserted:,}/{expected[0]:,}; {time.monotonic()-started:.0f}s (not committed yet)', flush=True)
        if batch:
            cur.executemany(sql, batch)
        if stamp != (path.stat().st_size, path.stat().st_mtime_ns):
            raise RuntimeError('Source file changed during import.')
        cur.execute('SELECT COUNT(*), SUM(available), MIN(calendar_date), MAX(calendar_date) FROM calendar')
        actual = cur.fetchone()
        if actual != expected:
            raise RuntimeError(f'Validation mismatch: {actual} != {expected}')
        cn.commit()
        print(f'COMMITTED: calendar={actual[0]:,}; available={actual[1]:,}; dates={actual[2]} to {actual[3]}', flush=True)
    except BaseException:
        print('Import interrupted or failed. Rolling back; please wait.', flush=True)
        cn.rollback()
        print('ROLLED BACK: no calendar rows from this run were committed.', flush=True)
        raise
    finally:
        cur.close()
        cn.close()

if __name__ == '__main__':
    main()
