"""
Data access for the housing-market page: Zillow metro data prepared by scripts/prepare_zillow.py.

Reads the processed CSVs by default. Set HOUSING_SOURCE=mysql (and the MYSQL_* settings in
.env) to read the warehouse tables dim_metro and fact_metro_month instead, e.g. on AWS RDS.
"""
import os
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
PROCESSED = REPO_ROOT / "data" / "processed" / "zillow"
US = "United States"
NYC = "New York, NY"

# key -> (label, unit, description shown under the chart)
MEASURES = {
    "home_value_usd": ("Typical home value", "usd", "Zillow Home Value Index (ZHVI): typical value of homes in "
                       "the middle third of the market, single-family and condo, seasonally adjusted."),
    "home_value_yoy_pct": ("1-year change in home value", "pct", "Change in typical home value against the "
                           "same month a year earlier."),
    "months_of_supply": ("Months of supply", "months", "Homes for sale divided by homes sold per month "
                         "(3-month average). Below about 4 favours sellers; above about 6 favours buyers. "
                         "Largest 300 metros only."),
    "for_sale_inventory": ("Homes for sale", "count", "Number of single-family and condo listings on the "
                           "market (smoothed). From March 2018."),
    "sales_count": ("Homes sold per month", "count", "Monthly sales count (nowcast). Largest 300 metros only."),
}


def _load_env() -> None:
    env = REPO_ROOT / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def load() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (dim_metro, fact_metro_month)."""
    _load_env()
    if os.environ.get("HOUSING_SOURCE", "csv").lower() == "mysql":
        import pymysql

        conn = pymysql.connect(
            host=os.environ.get("MYSQL_HOST", "localhost"), port=int(os.environ.get("MYSQL_PORT", "3306")),
            user=os.environ.get("MYSQL_USER", "root"), password=os.environ.get("MYSQL_PASSWORD", ""),
            database=os.environ.get("MYSQL_DW_DB", "airbnb_dw"),
        )
        try:
            dim = pd.read_sql("SELECT * FROM dim_metro", conn)
            fact = pd.read_sql("SELECT * FROM fact_metro_month", conn)
        finally:
            conn.close()
    else:
        dim_path, fact_path = PROCESSED / "dim_metro.csv", PROCESSED / "metro_month.csv"
        if not fact_path.exists():
            raise FileNotFoundError(f"{fact_path} not found. Run: python scripts/prepare_zillow.py")
        dim = pd.read_csv(dim_path)
        fact = pd.read_csv(fact_path)
    fact["month"] = pd.to_datetime(fact["month"])
    for c in ("home_value_usd", "home_value_yoy_pct", "months_of_supply", "lat", "lon"):
        for df in (dim, fact):
            if c in df:
                df[c] = pd.to_numeric(df[c], errors="coerce")
    return dim, fact


def snapshot(dim: pd.DataFrame, fact: pd.DataFrame, month: pd.Timestamp) -> pd.DataFrame:
    """One row per region for one month, with names, rank and coordinates."""
    return fact[fact.month == month].merge(dim, on="region_id", how="inner")


def comparison_table(dim: pd.DataFrame, fact: pd.DataFrame, metros: list[str]) -> tuple[pd.DataFrame, pd.Timestamp]:
    """Latest-month scorecard for the chosen metros (and the US), with 5-year change."""
    latest = fact.loc[fact.home_value_usd.notna(), "month"].max()
    five_ago = latest - pd.offsets.MonthEnd(60)
    names = dim.set_index("region_id")["metro"]
    rows = []
    for metro in [US] + [m for m in metros if m != US]:
        rid = dim.loc[dim.metro == metro, "region_id"]
        if rid.empty:
            continue
        series = fact[fact.region_id == rid.iloc[0]].set_index("month")
        now = series.loc[latest] if latest in series.index else None
        if now is None:
            continue
        v5 = series["home_value_usd"].get(five_ago)
        rows.append({
            "Metro": names[rid.iloc[0]],
            "Typical home value": int(now.home_value_usd),
            "1-year change %": now.home_value_yoy_pct,
            "5-year change %": round(100 * (now.home_value_usd / v5 - 1), 1) if v5 else None,
            "Homes for sale": now.for_sale_inventory,
            "Sold per month": now.sales_count,
            "Months of supply": now.months_of_supply,
        })
    out = pd.DataFrame(rows)
    us_value = out.loc[out.Metro == US, "Typical home value"]
    if not us_value.empty:
        out["Value vs US"] = (out["Typical home value"] / us_value.iloc[0]).round(2)
    return out, latest
