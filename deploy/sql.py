"""
Run SQL against the warehouse and print the results as plain-text tables.
Connection settings come from the environment (deploy/with_db_secret.sh sets them on AWS; locally
they come from .env via the shell or python-dotenv).

    python deploy/sql.py "SELECT COUNT(*) FROM dim_metro"          one statement
    python deploy/sql.py sql/warehouse/04_validation_checks.sql     every statement in a file, each
                                                                    under its preceding comment line
"""
import os
import re
import sys
import time
from pathlib import Path

import pymysql


def connect():
    args = dict(host=os.environ["MYSQL_HOST"], port=int(os.environ.get("MYSQL_PORT", "3306")),
                user=os.environ["MYSQL_USER"], password=os.environ["MYSQL_PASSWORD"])
    try:
        return pymysql.connect(database=os.environ.get("MYSQL_DW_DB", "airbnb_dw"), **args)
    except pymysql.err.OperationalError as exc:
        if exc.args[0] not in (1044, 1049):  # database not created yet (before the first load)
            raise
        return pymysql.connect(**args)


def table(cur) -> str:
    cols = [d[0] for d in cur.description or []]
    rows = cur.fetchall()
    if not cols:
        return ""
    widths = [max([len(c)] + [len(str(r[i])) for r in rows]) for i, c in enumerate(cols)]
    lines = ["  ".join(c.ljust(w) for c, w in zip(cols, widths))]
    lines += ["  ".join(str(v).ljust(w) for v, w in zip(r, widths)) for r in rows]
    return "\n".join(lines)


def statements(path: Path):
    """(title, sql) pairs: the title is the numbered comment ("V1. ...") above each statement."""
    title, buf = "", []
    for line in path.read_text().splitlines():
        s = line.strip()
        if s.startswith("--"):
            text = s.lstrip("- ").strip()
            if not buf and re.match(r"^[A-Z]\d+\.", text):  # "V1. ...", "Q3. ...", "Z2. ..."
                title = text
            continue
        if not s and not buf:
            continue
        buf.append(line)
        if s.endswith(";"):
            sql = "\n".join(buf).strip().rstrip(";")
            buf = []
            if sql and not sql.upper().startswith("USE "):
                yield title, sql


def main() -> int:
    arg = sys.argv[1]
    conn = connect()
    try:
        with conn.cursor() as cur:
            if arg.endswith(".sql") and Path(arg).exists():
                for title, sql in statements(Path(arg)):
                    t0 = time.time()
                    cur.execute(sql)
                    print(f"\n-- {title}  ({time.time() - t0:.1f}s)\n{table(cur)}")
            else:
                cur.execute(arg)
                print(table(cur))
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
