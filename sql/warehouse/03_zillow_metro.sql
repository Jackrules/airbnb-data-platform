-- Zillow metro housing market: external context for the Airbnb warehouse (airbnb_dw).
-- Loaded by: python scripts/prepare_zillow.py --load-mysql
-- Grain of fact_metro_month: one metro (or the United States) in one month.
-- Standalone tables: Zillow reports metros, while the Airbnb tables are NYC neighbourhoods,
-- so they are compared side by side, not joined.

DROP TABLE IF EXISTS fact_metro_month;
DROP TABLE IF EXISTS dim_metro;

CREATE TABLE dim_metro (
    region_id      INT          NOT NULL PRIMARY KEY,   -- Zillow RegionID
    size_rank      INT          NOT NULL,               -- 0 = United States, 1 = largest metro
    metro          VARCHAR(80)  NOT NULL,               -- e.g. 'New York, NY'
    region_type    VARCHAR(10)  NOT NULL,               -- 'country' or 'msa'
    state          CHAR(2)      NULL,                   -- Zillow StateName (first state of the metro)
    states         VARCHAR(20)  NULL,                   -- all states in the name, e.g. 'NY' or 'MO-KS'
    lat            DECIMAL(8,4) NULL,                   -- principal city, for the map
    lon            DECIMAL(9,4) NULL,
    KEY ix_dim_metro_rank (size_rank)
);

CREATE TABLE fact_metro_month (
    region_id           INT           NOT NULL,
    month               DATE          NOT NULL,         -- month-end date
    home_value_usd      DECIMAL(12,0) NULL,             -- ZHVI, mid tier, smoothed, seasonally adjusted
    for_sale_inventory  INT           NULL,             -- smoothed, from 2018-03
    sales_count         INT           NULL,             -- nowcast, largest 300 metros, from 2008-02
    home_value_yoy_pct  DECIMAL(7,2)  NULL,             -- change vs the same month a year earlier
    months_of_supply    DECIMAL(8,2)  NULL,             -- inventory / trailing 3-month avg sales
    PRIMARY KEY (region_id, month),
    KEY ix_fact_metro_month (month),
    CONSTRAINT fk_fact_metro FOREIGN KEY (region_id) REFERENCES dim_metro (region_id)
);

-- ANALYTICAL QUERIES (not run by the loader)

-- Z1. Latest month: New York against the ten largest metros and the US
SELECT d.size_rank, d.metro, f.month, f.home_value_usd, f.home_value_yoy_pct,
       f.for_sale_inventory, f.sales_count, f.months_of_supply
FROM fact_metro_month f
JOIN dim_metro d ON d.region_id = f.region_id
WHERE f.month = (SELECT MAX(month) FROM fact_metro_month)
  AND d.size_rank <= 10
ORDER BY d.size_rank;

-- Z2. Most expensive large metros (largest 100) in the latest month
SELECT d.metro, f.home_value_usd, f.home_value_yoy_pct
FROM fact_metro_month f
JOIN dim_metro d ON d.region_id = f.region_id
WHERE f.month = (SELECT MAX(month) FROM fact_metro_month)
  AND d.region_type = 'msa' AND d.size_rank <= 100
ORDER BY f.home_value_usd DESC
LIMIT 15;

-- Z3. Five-year change in home value, New York vs peers
SELECT d.metro,
       MAX(CASE WHEN f.month = m.latest THEN f.home_value_usd END) AS value_now,
       MAX(CASE WHEN f.month = m.five_years_ago THEN f.home_value_usd END) AS value_5y_ago,
       ROUND(100 * (MAX(CASE WHEN f.month = m.latest THEN f.home_value_usd END)
                  / MAX(CASE WHEN f.month = m.five_years_ago THEN f.home_value_usd END) - 1), 1) AS pct_change_5y
FROM fact_metro_month f
JOIN dim_metro d ON d.region_id = f.region_id
CROSS JOIN (SELECT MAX(month) AS latest, LAST_DAY(MAX(month) - INTERVAL 5 YEAR) AS five_years_ago
            FROM fact_metro_month) m
WHERE d.metro IN ('United States', 'New York, NY', 'Los Angeles, CA', 'Chicago, IL', 'Miami, FL',
                  'Boston, MA', 'San Francisco, CA', 'Washington, DC')
GROUP BY d.metro
ORDER BY pct_change_5y DESC;

-- Z4. New York monthly trend since 2018: value, inventory, sales, months of supply
SELECT f.month, f.home_value_usd, f.for_sale_inventory, f.sales_count, f.months_of_supply
FROM fact_metro_month f
JOIN dim_metro d ON d.region_id = f.region_id
WHERE d.metro = 'New York, NY' AND f.month >= '2018-03-31'
ORDER BY f.month;
