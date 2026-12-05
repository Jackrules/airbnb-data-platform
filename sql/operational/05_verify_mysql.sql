-- 05_verify_mysql.sql
-- Checks that the operational database airbnb_operational is loaded correctly
-- and shows a few example queries.
-- Run: mysql -u root -p -t airbnb_operational < 05_verify_mysql.sql > verify_mysql.txt
-- Expected numbers come from the source files (scrape of 2026-09-14).

USE airbnb_operational;

-- 1. row counts (expected: locations 230, listings 29,918, calendar 10,920,077)
SELECT 'locations' AS table_name, COUNT(*) AS row_count FROM locations
UNION ALL SELECT 'listings', COUNT(*) FROM listings
UNION ALL SELECT 'calendar', COUNT(*) FROM calendar;

-- 2. primary keys and foreign keys
SELECT table_name, constraint_name, constraint_type
FROM information_schema.table_constraints
WHERE table_schema = 'airbnb_operational'
ORDER BY table_name, constraint_type;

SELECT table_name, column_name, referenced_table_name, referenced_column_name
FROM information_schema.key_column_usage
WHERE table_schema = 'airbnb_operational' AND referenced_table_name IS NOT NULL;

-- 3. data types of the main columns
SELECT table_name, column_name, column_type, is_nullable
FROM information_schema.columns
WHERE table_schema = 'airbnb_operational' AND column_name <> 'raw_record'
ORDER BY table_name, ordinal_position;

-- 4. calendar date range and availability
--    (expected: 2026-09-14 to 2027-09-14, 5,651,942 available nights)
SELECT MIN(calendar_date) AS first_date, MAX(calendar_date) AS last_date,
       SUM(available) AS available_nights, COUNT(DISTINCT listing_id) AS listings_in_calendar
FROM calendar;

-- 5. integrity: these should all return 0
SELECT 'listings without location' AS check_name, COUNT(*) AS problems
FROM listings l LEFT JOIN locations o ON l.location_id = o.location_id
WHERE o.location_id IS NULL
UNION ALL
SELECT 'calendar rows without listing', COUNT(*)
FROM calendar c LEFT JOIN listings l ON c.listing_id = l.listing_id
WHERE l.listing_id IS NULL
UNION ALL
SELECT 'duplicate listing/date keys', COUNT(*)
FROM (SELECT listing_id, calendar_date FROM calendar
      GROUP BY listing_id, calendar_date HAVING COUNT(*) > 1) d;

-- 6. listings with no price (the source has many empty prices)
SELECT COUNT(*) AS listings_total,
       SUM(price IS NULL) AS no_price,
       ROUND(100 * SUM(price IS NULL) / COUNT(*), 1) AS pct_no_price
FROM listings;

-- 7. example: number of listings and average price by borough and room type
--    (prices outside $10-$5,000 are left out, same rule as the Spark ETL)
SELECT o.borough, l.room_type, COUNT(*) AS listings,
       ROUND(AVG(l.price), 2) AS avg_price
FROM listings l JOIN locations o ON l.location_id = o.location_id
WHERE l.price BETWEEN 10 AND 5000
GROUP BY o.borough, l.room_type
ORDER BY o.borough, listings DESC;

-- 8. example: share of nights available in the next 30 days, by borough
SELECT o.borough,
       ROUND(100 * AVG(c.available), 1) AS pct_available_next_30_days
FROM calendar c
JOIN listings l ON c.listing_id = l.listing_id
JOIN locations o ON l.location_id = o.location_id
WHERE c.calendar_date < '2026-10-14'
GROUP BY o.borough
ORDER BY pct_available_next_30_days DESC;

-- 9. example: availability calendar of one listing for one week (uses the primary key)
SELECT c.calendar_date, c.available, c.minimum_nights
FROM calendar c
WHERE c.listing_id = 2539 AND c.calendar_date BETWEEN '2026-10-01' AND '2026-10-07'
ORDER BY c.calendar_date;
