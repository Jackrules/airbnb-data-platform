"""
Build scripts/reference/metro_coords.csv: one latitude/longitude point per Zillow metro.

Zillow metro files carry a name ("Boston, MA") but no coordinates. We place each
metro at its principal city: the median of that city's ZIP-code centroids, from
the offline `zipcodes` package. A handful of names that do not match a ZIP city
are set by hand below. The output is committed, so the dashboard does not need
`zipcodes`; rerun this only when Zillow adds metros.

    pip install zipcodes
    python scripts/build_metro_coords.py
"""
import argparse
import re
import unicodedata
from collections import defaultdict
from pathlib import Path
from statistics import median

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
OUT = REPO_ROOT / "scripts" / "reference" / "metro_coords.csv"

# Principal-city centres for names the ZIP lookup cannot resolve.
MANUAL = {
    "Cañon City, CO": (38.441, -105.242),
    "Coeur d'Alene, ID": (47.678, -116.780),
    "DuBois, PA": (41.119, -78.760),
    "Española, NM": (35.991, -106.080),
    "Fort Polk South, LA": (31.051, -93.216),
    "Gardnerville Ranchos, NV": (38.882, -119.741),
    "Heber, UT": (40.507, -111.413),
    "Hot Springs, AR": (34.504, -93.055),
    "Middlesborough, KY": (36.608, -83.716),
    "Sault Ste. Marie, MI": (46.495, -84.345),
    "Winston, NC": (36.100, -80.244),  # Winston-Salem
}


def fix_name(name: str) -> str:
    """Zillow's CSVs are UTF-8 read as Latin-1 for ñ ('Ca±on City'); repair it."""
    return name.replace("±", "ñ")


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return text.lower().replace(".", "").replace("saint ", "st ").strip()


def _zip_index() -> dict:
    import zipcodes  # only needed here

    points = defaultdict(list)
    for z in zipcodes.list_all():
        if z.get("zip_code_type") == "MILITARY":
            continue
        try:
            points[(_norm(z["city"]), z["state"])].append((float(z["lat"]), float(z["long"])))
        except (TypeError, ValueError):
            continue
    # Median, not mean: a few ZIP records carry bad coordinates.
    return {k: (median(p[0] for p in v), median(p[1] for p in v)) for k, v in points.items()}


def locate(name: str, index: dict):
    if name in MANUAL:
        return MANUAL[name]
    city, states = name.rsplit(", ", 1)
    states = states.split("-")
    city = re.sub(r"^Urban ", "", city)
    candidates = [city, re.sub(r" (City|Town)$", "", city)] + re.split(r"[/-]", city)
    for c in candidates:
        for st in states:
            if (_norm(c), st) in index:
                return index[(_norm(c), st)]
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--zillow-dir", default=str(REPO_ROOT / "data" / "raw" / "zillow"))
    args = ap.parse_args()

    names = set()
    for f in Path(args.zillow_dir).glob("Metro_*.csv*"):
        d = pd.read_csv(f, usecols=["RegionID", "RegionName", "RegionType"])
        d = d[d.RegionType == "msa"]
        names |= {(r, fix_name(n)) for r, n in zip(d.RegionID, d.RegionName)}

    index = _zip_index()
    rows, missing = [], []
    for region_id, name in sorted(names):
        point = locate(name, index)
        if point is None:
            missing.append(name)
            continue
        rows.append({"region_id": region_id, "metro": name, "lat": round(point[0], 4), "lon": round(point[1], 4)})

    OUT.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).sort_values("region_id").to_csv(OUT, index=False)
    print(f"wrote {len(rows)} metros to {OUT}")
    if missing:
        print(f"no coordinates for {len(missing)}: {missing}  (add them to MANUAL)")


if __name__ == "__main__":
    main()
