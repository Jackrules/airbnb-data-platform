"""
Run one SQL statement against the warehouse and print the result as a table.
Connection settings come from the environment (deploy/with_db_secret.sh sets them on AWS).

    deploy/with_db_secret.sh .venv/bin/python deploy/sql.py "SELECT COUNT(*) FROM dim_metro"
"""
import os
import sys

import pymysql

args = dict(host=os.environ["MYSQL_HOST"], port=int(os.environ.get("MYSQL_PORT", "3306")),
            user=os.environ["MYSQL_USER"], password=os.environ["MYSQL_PASSWORD"])
try:
    conn = pymysql.connect(database=os.environ.get("MYSQL_DW_DB", "airbnb_dw"), **args)
except pymysql.err.OperationalError as exc:
    if exc.args[0] not in (1044, 1049):  # database not created yet (before the first load)
        raise
    conn = pymysql.connect(**args)
with conn.cursor() as cur:
    cur.execute(sys.argv[1])
    cols = [d[0] for d in cur.description or []]
    rows = cur.fetchall()
conn.close()
widths = [max([len(c)] + [len(str(r[i])) for r in rows]) for i, c in enumerate(cols)]
print("  ".join(c.ljust(w) for c, w in zip(cols, widths)))
for r in rows:
    print("  ".join(str(v).ljust(w) for v, w in zip(r, widths)))
