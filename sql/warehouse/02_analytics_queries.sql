-- =====================================================================
-- Analytical queries on the Airbnb star schema (MySQL 8).
-- These feed the Streamlit dashboard and the insights section of the report.
-- Run after the ETL has loaded the warehouse:
--     mysql -u root -p airbnb_dw < sql/warehouse/02_analytics_queries.sql
--
-- Q1-Q7 and Q9 read the two aggregate tables, which the Spark ETL builds from
-- fact_listing_day, so they return in well under a second. Q8 and Q10 read
-- the fact tables directly.
--
-- Price note: nights priced outside $10-$5,000 are treated as data errors or
-- placeholder listings and are left out of every price average (the ETL
-- applies this when it builds the aggregates).
-- =====================================================================
USE airbnb_dw;

-- ---------------------------------------------------------------------
-- Q1. Price, supply and availability by borough and room type
-- Business use: the baseline a host compares their listing against.
-- ---------------------------------------------------------------------
SELECT
  l.borough,
  p.room_type,
  COUNT(*)                                                      AS listings,
  ROUND(AVG(a.avg_price_usd), 2)                                AS avg_nightly_price,
  ROUND(100 * SUM(a.available_nights) / SUM(a.calendar_nights), 1) AS pct_nights_available
FROM agg_listing_summary a
JOIN dim_property p ON p.property_key = a.property_key
JOIN dim_location l ON l.location_key = a.location_key
GROUP BY l.borough, p.room_type
ORDER BY l.borough, listings DESC;

-- ---------------------------------------------------------------------
-- Q2. Most expensive neighbourhoods (at least 30 priced listings)
-- Business use: where the price ceiling is, and how open those areas are.
-- ---------------------------------------------------------------------
SELECT
  l.borough,
  l.neighbourhood,
  COUNT(a.avg_price_usd)                                        AS priced_listings,
  ROUND(AVG(a.avg_price_usd), 2)                                AS avg_nightly_price,
  ROUND(100 * SUM(a.available_nights) / SUM(a.calendar_nights), 1) AS pct_nights_available
FROM agg_listing_summary a
JOIN dim_location l ON l.location_key = a.location_key
GROUP BY l.borough, l.neighbourhood
HAVING COUNT(a.avg_price_usd) >= 30
ORDER BY avg_nightly_price DESC
LIMIT 15;

-- ---------------------------------------------------------------------
-- Q3. Availability and price by month (seasonality over the next 12 months)
-- Business use: when to raise or cut prices. Low availability = high demand.
-- ---------------------------------------------------------------------
SELECT
  m.month_label,
  SUM(m.listing_nights)                                         AS listing_nights,
  ROUND(100 * SUM(m.available_nights) / SUM(m.listing_nights), 1) AS pct_nights_available,
  ROUND(SUM(m.price_sum_usd) / NULLIF(SUM(m.priced_nights), 0), 2) AS avg_nightly_price
FROM agg_location_month m
GROUP BY m.month_label
ORDER BY m.month_label;

-- ---------------------------------------------------------------------
-- Q4. Weekend-night premium by borough (Friday and Saturday nights vs the rest)
-- Uses only prices that came from the calendar itself. If the scrape has no
-- calendar prices, this returns no rows (every price is the listing price,
-- so weekend and weeknight prices would be identical by construction).
-- ---------------------------------------------------------------------
SELECT
  l.borough,
  ROUND(SUM(CASE WHEN m.is_weekend_night = 1 THEN m.calendar_price_sum_usd END)
      / NULLIF(SUM(CASE WHEN m.is_weekend_night = 1 THEN m.calendar_priced_nights END), 0), 2) AS avg_weekend_night_price,
  ROUND(SUM(CASE WHEN m.is_weekend_night = 0 THEN m.calendar_price_sum_usd END)
      / NULLIF(SUM(CASE WHEN m.is_weekend_night = 0 THEN m.calendar_priced_nights END), 0), 2) AS avg_weeknight_price,
  ROUND(100 * (
        (SUM(CASE WHEN m.is_weekend_night = 1 THEN m.calendar_price_sum_usd END)
       / NULLIF(SUM(CASE WHEN m.is_weekend_night = 1 THEN m.calendar_priced_nights END), 0))
      / (SUM(CASE WHEN m.is_weekend_night = 0 THEN m.calendar_price_sum_usd END)
       / NULLIF(SUM(CASE WHEN m.is_weekend_night = 0 THEN m.calendar_priced_nights END), 0)) - 1), 1) AS weekend_premium_pct
FROM agg_location_month m
JOIN dim_location l ON l.location_key = m.location_key
GROUP BY l.borough
HAVING SUM(m.calendar_priced_nights) > 0
ORDER BY weekend_premium_pct DESC;

-- ---------------------------------------------------------------------
-- Q5. Superhosts vs other hosts
-- Business use: does superhost status go with higher prices, ratings, bookings?
-- ---------------------------------------------------------------------
SELECT
  CASE WHEN h.is_superhost = 1 THEN 'Superhost' ELSE 'Not superhost' END AS host_status,
  COUNT(*)                                                      AS listings,
  ROUND(AVG(a.avg_price_usd), 2)                                AS avg_nightly_price,
  ROUND(100 * SUM(a.available_nights) / SUM(a.calendar_nights), 1) AS pct_nights_available,
  ROUND(AVG(p.review_score_rating), 2)                          AS avg_rating
FROM agg_listing_summary a
JOIN dim_host h     ON h.host_key = a.host_key
JOIN dim_property p ON p.property_key = a.property_key
GROUP BY host_status
ORDER BY host_status;

-- ---------------------------------------------------------------------
-- Q6. Single-listing vs multi-listing hosts by borough
-- Business use: how much of the supply is run by professional operators.
-- ---------------------------------------------------------------------
SELECT
  l.borough,
  h.host_type,
  COUNT(DISTINCT a.host_key)                                    AS hosts,
  COUNT(*)                                                      AS listings,
  ROUND(AVG(a.avg_price_usd), 2)                                AS avg_nightly_price,
  ROUND(100 * SUM(a.available_nights) / SUM(a.calendar_nights), 1) AS pct_nights_available
FROM agg_listing_summary a
JOIN dim_host h     ON h.host_key = a.host_key
JOIN dim_location l ON l.location_key = a.location_key
GROUP BY l.borough, h.host_type
ORDER BY l.borough, h.host_type;

-- ---------------------------------------------------------------------
-- Q7. Short-stay vs long-stay supply by borough
-- Business use: share of listings that only take stays of 30+ nights.
-- ---------------------------------------------------------------------
SELECT
  l.borough,
  COUNT(*)                                                      AS listings,
  SUM(CASE WHEN a.min_minimum_nights >= 30 THEN 1 ELSE 0 END)   AS long_stay_only_listings,
  ROUND(100 * AVG(CASE WHEN a.min_minimum_nights >= 30 THEN 1 ELSE 0 END), 1) AS pct_long_stay_only
FROM agg_listing_summary a
JOIN dim_location l ON l.location_key = a.location_key
GROUP BY l.borough
ORDER BY pct_long_stay_only DESC;

-- ---------------------------------------------------------------------
-- Q8. Review volume by year and borough (historical demand trend)
-- The calendar looks forward and the reviews look back.
-- ---------------------------------------------------------------------
SELECT
  d.year_num,
  l.borough,
  COUNT(*)                                                      AS reviews,
  COUNT(DISTINCT r.property_key)                                AS listings_reviewed,
  ROUND(AVG(r.comment_word_count), 1)                           AS avg_words_per_review
FROM fact_review r
JOIN dim_date d     ON d.date_key = r.date_key
JOIN dim_location l ON l.location_key = r.location_key
GROUP BY d.year_num, l.borough
ORDER BY d.year_num, l.borough;

-- ---------------------------------------------------------------------
-- Q9. Pricing opportunities: highly rated listings priced well below peers
-- Peer group = same neighbourhood and room type (at least 10 priced listings).
-- Business use: the host-facing recommendation in the app ("you could charge more").
-- ---------------------------------------------------------------------
WITH peers AS (
  SELECT
    a.property_key,
    a.location_key,
    a.avg_price_usd,
    p.listing_id, p.listing_name, p.room_type, p.review_score_rating, p.number_of_reviews,
    AVG(a.avg_price_usd) OVER (PARTITION BY a.location_key, p.room_type) AS peer_avg_price,
    COUNT(*)             OVER (PARTITION BY a.location_key, p.room_type) AS peer_count
  FROM agg_listing_summary a
  JOIN dim_property p ON p.property_key = a.property_key
  WHERE a.avg_price_usd IS NOT NULL
)
SELECT
  l.borough,
  l.neighbourhood,
  pe.room_type,
  pe.listing_id,
  pe.listing_name,
  pe.avg_price_usd                                              AS avg_nightly_price,
  ROUND(pe.peer_avg_price, 2)                                   AS peer_avg_price,
  ROUND(100 * (pe.avg_price_usd / pe.peer_avg_price - 1), 1)    AS pct_vs_peers,
  pe.review_score_rating,
  pe.number_of_reviews
FROM peers pe
JOIN dim_location l ON l.location_key = pe.location_key
WHERE pe.peer_count >= 10
  AND pe.review_score_rating >= 4.8
  AND pe.number_of_reviews >= 20
  AND pe.avg_price_usd <= 0.75 * pe.peer_avg_price
ORDER BY pct_vs_peers
LIMIT 25;

-- ---------------------------------------------------------------------
-- Q10. Drill-down at the fact grain: daily availability and price for one
-- neighbourhood. Change the neighbourhood name in the WHERE clause.
-- Business use: the day-by-day view behind a point on the monthly chart.
-- ---------------------------------------------------------------------
SELECT
  d.full_date,
  d.day_name,
  COUNT(*)                                                      AS listings,
  ROUND(100 * AVG(f.is_available), 1)                           AS pct_available,
  ROUND(AVG(CASE WHEN f.price_usd BETWEEN 10 AND 5000 THEN f.price_usd END), 2) AS avg_nightly_price
FROM fact_listing_day f
JOIN dim_location l ON l.location_key = f.location_key
JOIN dim_date d     ON d.date_key = f.date_key
WHERE l.neighbourhood = 'Williamsburg'
GROUP BY d.full_date, d.day_name
ORDER BY d.full_date
LIMIT 60;
