-- =====================================================================
-- Analytical queries on the Airbnb star schema (MySQL 8).
-- These feed the Streamlit dashboard and the insights section of the report.
-- Run after the ETL has loaded the warehouse:
--     mysql -u root -p airbnb_dw < sql/warehouse/02_analytics_queries.sql
--
-- Most queries read the aggregate tables, which the Spark ETL builds from
-- fact_listing_day, so they return in well under a second. Q8 and Q10 read
-- the fact tables directly.
--
-- Notes on the data (Inside Airbnb, New York City, scrape of 2026-09-14):
--   * About a third of listings have no price. Price figures cover the rest.
--   * Prices are heavily right-skewed, so medians are reported, not averages.
--   * Prices outside $10-$5,000 a night are treated as data errors.
--   * The calendar has availability by date but no nightly prices.
--   * "Available" means open for booking. A night that is not available is
--     either booked or blocked by the host; the calendar cannot tell which.
-- =====================================================================
USE airbnb_dw;

-- ---------------------------------------------------------------------
-- Q1. Price and supply by borough and room type
-- Business use: the citywide baseline a host compares their listing against.
-- The median is computed with window functions (MySQL has no MEDIAN()).
-- ---------------------------------------------------------------------
WITH priced AS (
  SELECT
    l.borough,
    p.room_type,
    a.avg_price_usd,
    ROW_NUMBER() OVER (PARTITION BY l.borough, p.room_type ORDER BY a.avg_price_usd) AS rn,
    COUNT(*)     OVER (PARTITION BY l.borough, p.room_type)                          AS n
  FROM agg_listing_summary a
  JOIN dim_property p ON p.property_key = a.property_key
  JOIN dim_location l ON l.location_key = a.location_key
  WHERE a.avg_price_usd IS NOT NULL
),
medians AS (
  SELECT borough, room_type, n AS priced_listings, ROUND(AVG(avg_price_usd), 2) AS median_nightly_price
  FROM priced
  WHERE rn IN (FLOOR((n + 1) / 2), FLOOR((n + 2) / 2))
  GROUP BY borough, room_type, n
),
supply AS (
  SELECT
    l.borough,
    p.room_type,
    COUNT(*)                                                         AS listings,
    ROUND(100 * SUM(a.available_nights) / SUM(a.calendar_nights), 1) AS pct_nights_available
  FROM agg_listing_summary a
  JOIN dim_property p ON p.property_key = a.property_key
  JOIN dim_location l ON l.location_key = a.location_key
  GROUP BY l.borough, p.room_type
)
SELECT
  s.borough,
  s.room_type,
  s.listings,
  m.priced_listings,
  m.median_nightly_price,
  s.pct_nights_available
FROM supply s
LEFT JOIN medians m ON m.borough = s.borough AND m.room_type = s.room_type
ORDER BY s.borough, s.listings DESC;

-- ---------------------------------------------------------------------
-- Q2. Most expensive neighbourhoods for an entire home (30+ priced listings)
-- Business use: where the price ceiling is. One room type, so like for like.
-- ---------------------------------------------------------------------
SELECT
  l.borough,
  l.neighbourhood,
  b.priced_listings,
  b.price_p25_usd,
  b.price_median_usd,
  b.price_p75_usd,
  ROUND(100 * b.available_nights / b.calendar_nights, 1) AS pct_nights_available
FROM agg_peer_benchmark b
JOIN dim_location l ON l.location_key = b.location_key
WHERE b.room_type = 'Entire home/apt'
  AND b.priced_listings >= 30
ORDER BY b.price_median_usd DESC
LIMIT 15;

-- ---------------------------------------------------------------------
-- Q3. Availability by month, weekend nights vs weeknights
-- Business use: how far ahead the city books up, and whether Friday and
-- Saturday nights go first. Availability in the nearest months is low
-- because those dates have had the longest time to be booked.
-- ---------------------------------------------------------------------
SELECT
  m.month_label,
  SUM(m.listing_nights)                                           AS listing_nights,
  ROUND(100 * SUM(m.available_nights) / SUM(m.listing_nights), 1) AS pct_nights_available,
  ROUND(100 * SUM(CASE WHEN m.is_weekend_night = 1 THEN m.available_nights END)
            / SUM(CASE WHEN m.is_weekend_night = 1 THEN m.listing_nights END), 1) AS pct_weekend_nights_available,
  ROUND(100 * SUM(CASE WHEN m.is_weekend_night = 0 THEN m.available_nights END)
            / SUM(CASE WHEN m.is_weekend_night = 0 THEN m.listing_nights END), 1) AS pct_weeknights_available
FROM agg_location_month m
GROUP BY m.month_label
ORDER BY m.month_label;

-- ---------------------------------------------------------------------
-- Q4. Estimated occupancy and revenue over the last 365 days
-- Business use: what a listing of each type actually earns. Inside Airbnb
-- estimates occupied nights from review activity. "Active" = at least one
-- estimated occupied night; many listings had none.
-- ---------------------------------------------------------------------
SELECT
  l.borough,
  p.room_type,
  COUNT(*)                                                         AS listings,
  SUM(CASE WHEN p.est_occupied_nights_l365d > 0 THEN 1 ELSE 0 END) AS active_listings,
  ROUND(100 * AVG(CASE WHEN p.est_occupied_nights_l365d > 0 THEN 1 ELSE 0 END), 1) AS pct_active,
  ROUND(AVG(CASE WHEN p.est_occupied_nights_l365d > 0 THEN p.est_occupied_nights_l365d END), 0) AS avg_occupied_nights_active,
  ROUND(AVG(CASE WHEN p.est_occupied_nights_l365d > 0 THEN p.est_revenue_l365d_usd END), 0)     AS avg_est_revenue_active
FROM agg_listing_summary a
JOIN dim_property p ON p.property_key = a.property_key
JOIN dim_location l ON l.location_key = a.location_key
GROUP BY l.borough, p.room_type
HAVING COUNT(*) >= 50
ORDER BY avg_est_revenue_active DESC;

-- ---------------------------------------------------------------------
-- Q5. Superhosts vs other hosts
-- Business use: does superhost status go with more bookings and revenue?
-- ---------------------------------------------------------------------
SELECT
  CASE WHEN h.is_superhost = 1 THEN 'Superhost' ELSE 'Not superhost' END AS host_status,
  COUNT(*)                                                         AS listings,
  ROUND(AVG(p.review_score_rating), 2)                             AS avg_rating,
  ROUND(100 * SUM(a.available_nights) / SUM(a.calendar_nights), 1) AS pct_nights_available,
  ROUND(100 * AVG(CASE WHEN p.est_occupied_nights_l365d > 0 THEN 1 ELSE 0 END), 1) AS pct_active,
  ROUND(AVG(p.est_occupied_nights_l365d), 0)                       AS avg_occupied_nights,
  ROUND(AVG(p.est_revenue_l365d_usd), 0)                           AS avg_est_revenue
FROM agg_listing_summary a
JOIN dim_host h     ON h.host_key = a.host_key
JOIN dim_property p ON p.property_key = a.property_key
GROUP BY host_status
ORDER BY host_status;

-- ---------------------------------------------------------------------
-- Q6. Single-listing vs multi-listing hosts by borough
-- Business use: how much of the supply is run by professional operators,
-- and how their availability and earnings differ.
-- ---------------------------------------------------------------------
SELECT
  l.borough,
  h.host_type,
  COUNT(DISTINCT a.host_key)                                       AS hosts,
  COUNT(*)                                                         AS listings,
  ROUND(100 * SUM(a.available_nights) / SUM(a.calendar_nights), 1) AS pct_nights_available,
  ROUND(AVG(p.est_occupied_nights_l365d), 0)                       AS avg_occupied_nights,
  ROUND(AVG(p.est_revenue_l365d_usd), 0)                           AS avg_est_revenue
FROM agg_listing_summary a
JOIN dim_host h     ON h.host_key = a.host_key
JOIN dim_property p ON p.property_key = a.property_key
JOIN dim_location l ON l.location_key = a.location_key
GROUP BY l.borough, h.host_type
ORDER BY l.borough, h.host_type;

-- ---------------------------------------------------------------------
-- Q7. Short-stay vs long-stay supply by borough
-- Business use: share of listings that only take stays of 30+ nights.
-- ---------------------------------------------------------------------
SELECT
  l.borough,
  COUNT(*)                                                         AS listings,
  SUM(CASE WHEN a.min_minimum_nights >= 30 THEN 1 ELSE 0 END)      AS long_stay_only_listings,
  ROUND(100 * AVG(CASE WHEN a.min_minimum_nights >= 30 THEN 1 ELSE 0 END), 1) AS pct_long_stay_only
FROM agg_listing_summary a
JOIN dim_location l ON l.location_key = a.location_key
GROUP BY l.borough
ORDER BY pct_long_stay_only DESC;

-- ---------------------------------------------------------------------
-- Q8. Review volume by year and borough (historical demand trend)
-- The calendar looks forward and the reviews look back. This one scans
-- fact_review (about a million rows), so cache the result in the dashboard.
-- ---------------------------------------------------------------------
SELECT
  d.year_num,
  l.borough,
  COUNT(*)                                                         AS reviews,
  COUNT(DISTINCT r.property_key)                                   AS listings_reviewed,
  ROUND(AVG(r.comment_word_count), 1)                              AS avg_words_per_review
FROM fact_review r
JOIN dim_date d     ON d.date_key = r.date_key
JOIN dim_location l ON l.location_key = r.location_key
GROUP BY d.year_num, l.borough
ORDER BY d.year_num, l.borough;

-- ---------------------------------------------------------------------
-- Q9. Pricing opportunities: well-reviewed listings priced below their peers
-- Peer group = same neighbourhood and room type, at least 10 priced listings.
-- A listing qualifies when it is priced below the peer group's 25th
-- percentile, is rated 4.8 or higher and has 20 or more reviews.
-- Business use: the host-facing recommendation ("you could charge more").
-- ---------------------------------------------------------------------
SELECT
  l.borough,
  l.neighbourhood,
  b.room_type,
  p.listing_id,
  p.listing_name,
  a.avg_price_usd                                                  AS nightly_price,
  b.price_p25_usd                                                  AS peer_p25_price,
  b.price_median_usd                                               AS peer_median_price,
  ROUND(100 * (a.avg_price_usd / b.price_median_usd - 1), 1)       AS pct_vs_peer_median,
  p.review_score_rating,
  p.number_of_reviews
FROM agg_listing_summary a
JOIN dim_property p       ON p.property_key = a.property_key
JOIN agg_peer_benchmark b ON b.location_key = a.location_key AND b.room_type = p.room_type
JOIN dim_location l       ON l.location_key = a.location_key
WHERE b.priced_listings >= 10
  AND a.avg_price_usd < b.price_p25_usd
  AND p.review_score_rating >= 4.8
  AND p.number_of_reviews >= 20
ORDER BY pct_vs_peer_median, p.listing_id
LIMIT 25;

-- ---------------------------------------------------------------------
-- Q10. Drill-down at the fact grain: daily availability for one
-- neighbourhood. Change the neighbourhood name in the WHERE clause.
-- Business use: the day-by-day view behind a point on the monthly chart.
-- ---------------------------------------------------------------------
SELECT
  d.full_date,
  d.day_name,
  COUNT(*)                                                         AS listings,
  SUM(f.is_available)                                              AS available_listings,
  ROUND(100 * AVG(f.is_available), 1)                              AS pct_available
FROM fact_listing_day f
JOIN dim_location l ON l.location_key = f.location_key
JOIN dim_date d     ON d.date_key = f.date_key
WHERE l.neighbourhood = 'Williamsburg'
GROUP BY d.full_date, d.day_name
ORDER BY d.full_date
LIMIT 60;
