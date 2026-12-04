"""
Clean the Zillow metro housing files for the housing-market page of the dashboard.

Inputs (Zillow Research, https://www.zillow.com/research/data/), saved in data/raw/zillow/:
    Metro_zhvi_uc_sfrcondo_tier_0.33_0.67_sm_sa_month.csv   typical home value (ZHVI, mid tier,
                                                            smoothed, seasonally adjusted), from 2000
    Metro_invt_fs_uc_sfrcondo_sm_month.csv                  for-sale inventory (smoothed), from 2018
    Metro_sales_count_now_uc_sfrcondo_month.csv             monthly sales count (nowcast), from 2008,
                                                            largest 300 metros only
All three: single-family homes and condos, one row per metro, one column per month.

Outputs in data/processed/zillow/:
    dim_metro.csv      one row per metro (and one for the United States): size rank, state, lat/lon
    metro_month.csv    one row per metro per month: home value, inventory, sales, and derived
                       measures (1-year change in home value, months of supply)

Optionally loads both into the MySQL warehouse (airbnb_dw) as dim_metro and fact_metro_month;
the DDL is sql/warehouse/03_zillow_metro.sql.

    python scripts/prepare_zillow.py                 # CSV only
    python scripts/prepare_zillow.py --load-mysql    # CSV, then MySQL (settings from .env)
"""
import argparse
import os
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
COORDS = REPO_ROOT / "scripts" / "reference" / "metro_coords.csv"
DDL = REPO_ROOT / "sql" / "warehouse" / "03_zillow_metro.sql"

FILES = {
    "home_value_usd": "Metro_zhvi_uc_sfrcondo_tier_0.33_0.67_sm_sa_month.csv",
    "for_sale_inventory": "Metro_invt_fs_uc_sfrcondo_sm_month.csv",
    "sales_count": "Metro_sales_count_now_uc_sfrcondo_month.csv",
}
ID_COLS = ["RegionID", "SizeRank", "RegionName", "RegionType", "StateName"]


def fix_name(name: str) -> str:
    """Zillow's CSVs show ñ as '±' ('Ca±on City, CO'); repair it."""
    return name.replace("±", "ñ")


def read_measure(path: Path, measure: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    wide = pd.read_csv(path)
    ids = wide[ID_COLS].copy()
    long = wide.melt(id_vars=ID_COLS, var_name="month", value_name=measure)
    long = long.dropna(subset=[measure])[["RegionID", "month", measure]]
    long["month"] = pd.to_datetime(long["month"])
    return ids, long


def build(zillow_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    ids_all, facts = [], None
    for measure, name in FILES.items():
        path = zillow_dir / name
        if not path.exists() and (zillow_dir / f"{name}.gz").exists():
            path = zillow_dir / f"{name}.gz"  # gzipped copies work too
        if not path.exists():
            raise FileNotFoundError(f"{path} not found. Download it from https://www.zillow.com/research/data/")
        ids, long = read_measure(path, measure)
        ids_all.append(ids)
        facts = long if facts is None else facts.merge(long, on=["RegionID", "month"], how="outer")
        print(f"{name}: {len(ids)} regions, {long['month'].min():%Y-%m} to {long['month'].max():%Y-%m}")

    # dimension: union of regions across the three files
    dim = pd.concat(ids_all).drop_duplicates("RegionID").copy()
    dim["RegionName"] = dim["RegionName"].map(fix_name)
    coords = pd.read_csv(COORDS)[["region_id", "lat", "lon"]]
    dim = dim.rename(columns={"RegionID": "region_id", "SizeRank": "size_rank", "RegionName": "metro",
                              "RegionType": "region_type", "StateName": "state"})
    dim = dim.merge(coords, on="region_id", how="left")
    dim.loc[dim.region_type == "country", "state"] = None
    # Zillow's StateName is the first state of a multi-state metro; keep the full code list too
    dim["states"] = dim["metro"].where(dim.region_type == "msa").str.rsplit(", ", n=1).str[1]
    dim = dim.sort_values("size_rank")[["region_id", "size_rank", "metro", "region_type", "state",
                                        "states", "lat", "lon"]]
    no_xy = dim[(dim.region_type == "msa") & dim.lat.isna()]
    if len(no_xy):
        print(f"warning: {len(no_xy)} metros have no coordinates (run scripts/build_metro_coords.py)")

    # facts and derived measures
    facts = facts.rename(columns={"RegionID": "region_id"}).sort_values(["region_id", "month"])
    facts["home_value_usd"] = facts["home_value_usd"].round(0)
    year_ago = facts[["region_id", "month", "home_value_usd"]].copy()
    year_ago["month"] = year_ago["month"] + pd.offsets.MonthEnd(12)
    year_ago = year_ago.rename(columns={"home_value_usd": "home_value_year_ago"})
    facts = facts.merge(year_ago, on=["region_id", "month"], how="left")
    facts["home_value_yoy_pct"] = (100 * (facts.home_value_usd / facts.home_value_year_ago - 1)).round(2)
    # Months of supply: homes for sale / homes sold per month. Above ~6 favours buyers, below ~4
    # favours sellers. Inventory is already smoothed; sales are not, so use a trailing 3-month
    # average of sales (the same smoothing Zillow applies to inventory).
    sales_3m = facts.groupby("region_id")["sales_count"].transform(lambda s: s.rolling(3, min_periods=3).mean())
    facts["months_of_supply"] = (facts.for_sale_inventory / sales_3m).where(sales_3m > 0).round(2)
    facts = facts.drop(columns="home_value_year_ago")
    for c in ("for_sale_inventory", "sales_count"):
        facts[c] = facts[c].round(0).astype("Int64")
    return dim, facts


def load_mysql(dim: pd.DataFrame, facts: pd.DataFrame) -> None:
    import pymysql

    # same settings as spark/common.py (.env in the repo root; real env vars win)
    env = REPO_ROOT / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    conn = pymysql.connect(
        host=os.environ.get("MYSQL_HOST", "localhost"), port=int(os.environ.get("MYSQL_PORT", "3306")),
        user=os.environ.get("MYSQL_USER", "root"), password=os.environ.get("MYSQL_PASSWORD", ""),
        autocommit=False, local_infile=False,
    )
    db = os.environ.get("MYSQL_DW_DB", "airbnb_dw")
    with conn.cursor() as cur:
        cur.execute(f"CREATE DATABASE IF NOT EXISTS `{db}`")
        cur.execute(f"USE `{db}`")
        # run the DDL part of the .sql file (everything above the queries section)
        ddl = DDL.read_text().split("-- ANALYTICAL QUERIES")[0]
        ddl = "\n".join(line.split("--", 1)[0] for line in ddl.splitlines())  # drop comments first
        for chunk in ddl.split(";"):
            stmt = chunk.strip()
            if stmt:
                cur.execute(stmt)

        def rows(df):
            return [tuple(None if pd.isna(v) else (v.date() if isinstance(v, pd.Timestamp) else v) for v in r)
                    for r in df.itertuples(index=False)]

        cur.executemany("INSERT INTO dim_metro (region_id, size_rank, metro, region_type, state, states, lat, lon) "
                        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)", rows(dim))
        cols = ["region_id", "month", "home_value_usd", "for_sale_inventory", "sales_count",
                "home_value_yoy_pct", "months_of_supply"]
        sql = f"INSERT INTO fact_metro_month ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))})"
        data = rows(facts[cols])
        for i in range(0, len(data), 20000):
            cur.executemany(sql, data[i:i + 20000])
        conn.commit()
        cur.execute("SELECT COUNT(*) FROM dim_metro")
        n_dim = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM fact_metro_month")
        n_fact = cur.fetchone()[0]
    conn.close()
    assert n_dim == len(dim) and n_fact == len(facts), "row counts in MySQL do not match the CSVs"
    print(f"loaded {db}.dim_metro ({n_dim} rows) and {db}.fact_metro_month ({n_fact} rows)")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--zillow-dir", default=str(REPO_ROOT / "data" / "raw" / "zillow"))
    ap.add_argument("--out-dir", default=str(REPO_ROOT / "data" / "processed" / "zillow"))
    ap.add_argument("--load-mysql", action="store_true", help="also (re)load dim_metro and fact_metro_month")
    args = ap.parse_args()

    dim, facts = build(Path(args.zillow_dir))
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    dim.to_csv(out / "dim_metro.csv", index=False)
    facts.to_csv(out / "metro_month.csv", index=False, date_format="%Y-%m-%d")
    print(f"wrote {out / 'dim_metro.csv'} ({len(dim)} rows) and {out / 'metro_month.csv'} ({len(facts)} rows)")
    if args.load_mysql:
        load_mysql(dim, facts)


if __name__ == "__main__":
    main()
