# Housing market context: price map and city comparison

Adds Zillow metro housing data to the platform as external context for the
Airbnb pricing analysis: how expensive and how tight the New York housing market is compared
with other large US metros.

## Data

Zillow Research (https://www.zillow.com/research/data/), metro level, single-family homes and
condos, monthly through October 2026. Save the three files in `data/raw/zillow/`
(git-ignored, like the Airbnb files):

| File | Measure | Coverage |
|---|---|---|
| `Metro_zhvi_uc_sfrcondo_tier_0.33_0.67_sm_sa_month.csv` | Typical home value (ZHVI, middle third of the market, smoothed, seasonally adjusted) | 894 metros + US, from Mar 2000 |
| `Metro_invt_fs_uc_sfrcondo_sm_month.csv` | Homes for sale (smoothed) | 927 metros + US, from Mar 2018 |
| `Metro_sales_count_now_uc_sfrcondo_month.csv` | Homes sold per month (nowcast) | Largest 300 metros + US, from Feb 2008 |

Derived in `scripts/prepare_zillow.py`:

- 1-year change in home value: against the same month a year earlier.
- Months of supply: homes for sale / homes sold per month (trailing 3-month average of sales).
  Below about 4 is a seller's market; above about 6 a buyer's market.

Zillow publishes metro names but no coordinates. `scripts/build_metro_coords.py` places each
metro at its principal city (median of that city's ZIP-code centroids, from the offline
`zipcodes` package, plus 11 names set by hand). Its output,
`scripts/reference/metro_coords.csv`, is committed, so nobody needs to rerun it.

Scale note: Zillow's "New York, NY" is the whole metro area (NYC, Long Island, northern New
Jersey, the Hudson Valley), while the Airbnb data is New York City only. The two are shown
side by side, not joined.

## Run it

```
python scripts/prepare_zillow.py                  # writes data/processed/zillow/*.csv
python scripts/prepare_zillow.py --load-mysql     # also loads airbnb_dw.dim_metro + fact_metro_month
pip install -r app/requirements.txt
streamlit run app/housing_market.py
```

The page reads the CSVs by default. With `HOUSING_SOURCE=mysql` in `.env` it reads the
warehouse tables instead (same `MYSQL_*` settings as the ETL, so it works against RDS).
To put it in the main dashboard, import `render()` from `app/housing_market.py` and call it
in a page or tab.

Warehouse tables (DDL and queries Z1 to Z4 in `sql/warehouse/03_zillow_metro.sql`):

| Table | Grain | Rows |
|---|---|---|
| `dim_metro` | one metro (or the US) | 928 |
| `fact_metro_month` | one metro in one month | 240,636 |

## What the page shows

Housing price map tab: a bubble map of US metros coloured by the chosen measure (typical
home value, 1-year change, months of supply, homes for sale or sales), for any month, with
New York ringed. Bubble size is homes for sale. Below it, the 15 highest metros with New
York always included and the US value marked. A table view lists every metro shown.

City comparison tab: up to 8 metros against the US average (default: New York, Los Angeles,
Chicago, Miami, Boston, San Francisco, Washington). A scorecard for the latest month, then
four charts: typical home value (in dollars or indexed to a chosen start year), 1-year
change, months of supply, and homes for sale indexed to March 2018.

![Housing price map](housing_price_map.png)

![City comparison](city_comparison.png)

## Findings, October 2026

| Metro | Typical home value | vs US | 1-year | 5-year | Homes for sale | Months of supply |
|---|---|---|---|---|---|---|
| United States | $364,288 | 1.00x | +1.1% | +18.9% | 1,404,950 | 4.4 |
| New York | $730,098 | 2.00x | +4.7% | +27.4% | 49,089 | 3.6 |
| Los Angeles | $948,751 | 2.60x | +1.1% | +18.3% | 26,217 | 4.3 |
| Chicago | $355,724 | 0.98x | +5.1% | +28.4% | 24,358 | 2.8 |
| Miami | $478,673 | 1.31x | +0.8% | +27.9% | 46,978 | 6.8 |
| Boston | $724,414 | 1.99x | +1.8% | +24.0% | 12,988 | 3.1 |
| San Francisco | $1,125,840 | 3.09x | +3.6% | +3.1% | 8,132 | 2.7 |
| Washington | $568,080 | 1.56x | +0.0% | +12.9% | 20,179 | 3.7 |

- A typical New York-area home costs twice the US typical value. New York ranks 7th of the
  largest 100 metros and 14th of the largest 300; every metro above it is in California or
  Hawaii, apart from Barnstable Town (Cape Cod), MA.
- New York prices are still rising faster than the country: +4.7% in the last year against
  +1.1% nationally, and +27.4% over five years against +18.9%.
- The New York market is tight. Homes for sale are a third below March 2018 (49,089 against
  73,707), and 3.6 months of supply is a seller's market, unlike Miami (6.8) or Dallas (6.3).
- For the Airbnb analysis: high, still-rising ownership costs and scarce housing are the
  backdrop for New York's Airbnb prices. They sit alongside the warehouse finding that most
  New York listings are long-stay only (Q7 in `query_results_2026-09-14.md`: 77% in Manhattan,
  85% in Brooklyn).
