-- =====================================================================
-- Independent validation of the loaded warehouse (MySQL 8, airbnb_dw).
-- Recomputes the aggregates from the fact table and checks keys, the price
-- rule and the queries the dashboard runs. Every check named "mismatch" or
-- "orphan" should return 0.
--     mysql -u <user> -p airbnb_dw < sql/warehouse/04_validation_checks.sql
-- or: python deploy/sql.py "<one statement>"  (on the AWS server)
-- V2 and V4 scan fact_listing_day (10.9M rows): about a minute on db.t3.small.
-- =====================================================================
USE airbnb_dw;

-- V1. Row counts per table (compare with the ETL log and the source file counts)
SELECT 'dim_date' AS table_name, COUNT(*) AS row_count FROM dim_date
UNION ALL SELECT 'dim_location', COUNT(*) FROM dim_location
UNION ALL SELECT 'dim_host', COUNT(*) FROM dim_host
UNION ALL SELECT 'dim_property', COUNT(*) FROM dim_property
UNION ALL SELECT 'fact_listing_day', COUNT(*) FROM fact_listing_day
UNION ALL SELECT 'fact_review', COUNT(*) FROM fact_review
UNION ALL SELECT 'agg_listing_summary', COUNT(*) FROM agg_listing_summary
UNION ALL SELECT 'agg_location_month', COUNT(*) FROM agg_location_month
UNION ALL SELECT 'agg_peer_benchmark', COUNT(*) FROM agg_peer_benchmark;

-- V2. agg_listing_summary recomputed from fact_listing_day: listings whose nights,
--     available nights or price differ (expect 0; prices compared to the cent, since
--     Spark and MySQL round averages slightly differently)
SELECT COUNT(*) AS listing_summary_mismatches
FROM agg_listing_summary a
JOIN (SELECT property_key, COUNT(*) AS nights, SUM(is_available) AS avail,
             AVG(CASE WHEN price_usd BETWEEN 10 AND 5000 THEN price_usd END) AS price
      FROM fact_listing_day GROUP BY property_key) f ON f.property_key = a.property_key
WHERE a.calendar_nights <> f.nights OR a.available_nights <> f.avail
   OR (a.avg_price_usd IS NULL) <> (f.price IS NULL)
   OR ABS(a.avg_price_usd - f.price) > 0.01;

-- V3. Price rule: the summary price is the listing's price when it is in $10-$5,000,
--     NULL otherwise. Expect 0 mismatches for the 2026-09-14 NYC scrape, whose calendar has
--     no prices. (A calendar WITH daily prices, like the fake sample, averages those instead,
--     so mismatches there are expected.)
SELECT
  SUM(NOT (a.avg_price_usd <=> CASE WHEN p.listed_price_usd BETWEEN 10 AND 5000
                                    THEN p.listed_price_usd END))     AS price_rule_mismatches,
  SUM(a.avg_price_usd IS NOT NULL)                                    AS priced_listings,
  SUM(p.listed_price_usd IS NULL)                                     AS listings_without_price,
  SUM(p.listed_price_usd IS NOT NULL
      AND p.listed_price_usd NOT BETWEEN 10 AND 5000)                 AS listings_price_out_of_range
FROM agg_listing_summary a JOIN dim_property p ON p.property_key = a.property_key;

-- V4. agg_location_month against the fact table, month by month (expect 0 months differing)
SELECT COUNT(*) AS location_month_mismatches
FROM (SELECT month_label, SUM(listing_nights) AS nights, SUM(available_nights) AS avail
      FROM agg_location_month GROUP BY month_label) m
JOIN (SELECT d.month_label, COUNT(*) AS nights, SUM(f.is_available) AS avail
      FROM fact_listing_day f JOIN dim_date d ON d.date_key = f.date_key GROUP BY d.month_label) f
  ON f.month_label = m.month_label
WHERE m.nights <> f.nights OR m.avail <> f.avail;

-- V5. agg_peer_benchmark against agg_listing_summary (expect 0 groups differing)
SELECT COUNT(*) AS peer_benchmark_mismatches
FROM agg_peer_benchmark b
JOIN (SELECT a.location_key, COALESCE(p.room_type, 'Unknown') AS room_type, COUNT(*) AS listings,
             COUNT(a.avg_price_usd) AS priced, SUM(a.calendar_nights) AS nights, SUM(a.available_nights) AS avail
      FROM agg_listing_summary a JOIN dim_property p ON p.property_key = a.property_key
      GROUP BY a.location_key, COALESCE(p.room_type, 'Unknown')) s
  ON s.location_key = b.location_key AND s.room_type = b.room_type
WHERE b.listings <> s.listings OR b.priced_listings <> s.priced
   OR b.calendar_nights <> s.nights OR b.available_nights <> s.avail;

-- V6. Key integrity beyond the ETL's own check: fact_review's location and host keys and
--     the aggregates' keys (expect 0)
SELECT
  (SELECT COUNT(*) FROM fact_review r LEFT JOIN dim_location l ON l.location_key = r.location_key
    WHERE l.location_key IS NULL)                                       AS orphan_review_location,
  (SELECT COUNT(*) FROM fact_review r LEFT JOIN dim_host h ON h.host_key = r.host_key
    WHERE h.host_key IS NULL)                                           AS orphan_review_host,
  (SELECT COUNT(*) FROM agg_listing_summary a LEFT JOIN dim_property p ON p.property_key = a.property_key
    WHERE p.property_key IS NULL)                                       AS orphan_summary_property,
  (SELECT COUNT(*) FROM agg_location_month m LEFT JOIN dim_location l ON l.location_key = m.location_key
    WHERE l.location_key IS NULL)                                       AS orphan_month_location,
  (SELECT COUNT(*) FROM agg_peer_benchmark b LEFT JOIN dim_location l ON l.location_key = b.location_key
    WHERE l.location_key IS NULL)                                       AS orphan_benchmark_location;

-- V7. Value ranges: availability flags, ratings, review word counts (expect 0 bad rows)
SELECT
  (SELECT COUNT(*) FROM fact_listing_day WHERE is_available NOT IN (0, 1))               AS bad_availability_flags,
  (SELECT COUNT(*) FROM dim_property WHERE review_score_rating NOT BETWEEN 0 AND 5)       AS bad_ratings,
  (SELECT COUNT(*) FROM fact_review WHERE comment_word_count < 0)                        AS bad_word_counts,
  (SELECT COUNT(*) FROM agg_listing_summary WHERE available_nights > calendar_nights)    AS available_gt_nights;

-- V8. The three queries the market dashboard (app/app.py) runs: row counts
SELECT
  (SELECT COUNT(*) FROM agg_listing_summary a JOIN dim_location l ON a.location_key = l.location_key
     JOIN dim_property p ON a.property_key = p.property_key)        AS dashboard_listings_rows,
  (SELECT COUNT(*) FROM agg_location_month m JOIN dim_location l ON m.location_key = l.location_key)
                                                                     AS dashboard_monthly_rows,
  (SELECT COUNT(*) FROM agg_peer_benchmark b JOIN dim_location l ON b.location_key = l.location_key)
                                                                     AS dashboard_peer_rows;

-- V9. Dashboard headline KPIs for all boroughs and room types, computed in SQL the way
--     app.py computes them in pandas (listings, priced listings, availability, mean rating)
SELECT
  COUNT(*)                                                                   AS total_listings,
  SUM(a.avg_price_usd BETWEEN 10 AND 5000)                                   AS listings_with_usable_price,
  ROUND(100 * SUM(a.available_nights) / SUM(a.calendar_nights), 1)          AS calendar_availability_pct,
  ROUND(AVG(CASE WHEN p.number_of_reviews > 0 THEN p.review_score_rating END), 2) AS avg_review_score
FROM agg_listing_summary a JOIN dim_property p ON p.property_key = a.property_key;

-- V10. Claim in docs/report_warehouse_section.md: Q9's conditions without LIMIT
--      ("575 listings ... on average 39% under the peer median")
SELECT COUNT(*) AS underpriced_listings,
       ROUND(AVG(100 * (1 - a.avg_price_usd / b.price_median_usd)), 1) AS avg_pct_below_peer_median
FROM agg_listing_summary a
JOIN dim_property p       ON p.property_key = a.property_key
JOIN agg_peer_benchmark b ON b.location_key = a.location_key AND b.room_type = p.room_type
WHERE b.priced_listings >= 10 AND a.avg_price_usd < b.price_p25_usd
  AND p.review_score_rating >= 4.8 AND p.number_of_reviews >= 20;
