-- 01_create_schema.sql
-- Creates the operational database airbnb_operational (MySQL 8).
-- Run this first, then 02_load_listings.py and 03_load_calendar.py.
-- Run: MySQL Workbench > File > Open SQL Script > this file > Execute (lightning icon)
-- Note: the tables must not exist yet. To start over, run DROP DATABASE airbnb_operational; first.

CREATE DATABASE IF NOT EXISTS airbnb_operational CHARACTER SET utf8mb4;
USE airbnb_operational;

-- one row per NYC neighbourhood (230 rows, from neighbourhoods.csv)
CREATE TABLE locations (
  location_id   INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  borough       VARCHAR(100) NOT NULL,
  neighbourhood VARCHAR(150) NOT NULL,
  CONSTRAINT uq_location UNIQUE (borough, neighbourhood)
);

-- one row per listing (29,918 rows, from listings.csv)
-- listing_id and host_id are BIGINT UNSIGNED because NYC ids go up to about 1.8 x 10^18
-- latitude/longitude keep all decimals from the source (up to 15),
-- a smaller type like DECIMAL(9,6) makes the load stop with error 1265
CREATE TABLE listings (
  listing_id           BIGINT UNSIGNED NOT NULL PRIMARY KEY,
  host_id              BIGINT UNSIGNED,
  location_id          INT UNSIGNED,
  listing_name         TEXT,
  property_type        VARCHAR(150),
  room_type            VARCHAR(100),
  accommodates         INT,
  bedrooms             DECIMAL(8,2),
  beds                 DECIMAL(8,2),
  latitude             DECIMAL(18,15),
  longitude            DECIMAL(18,15),
  price                DECIMAL(12,2),     -- NULL when the source has no price
  minimum_nights       INT,
  maximum_nights       INT,
  number_of_reviews    INT,
  review_scores_rating DECIMAL(6,2),
  last_scraped         DATE,
  raw_record           JSON,              -- full source row, keeps every column
  CONSTRAINT fk_listings_location FOREIGN KEY (location_id) REFERENCES locations (location_id)
);

-- one row per listing per day (10,920,077 rows, from calendar.csv)
CREATE TABLE calendar (
  listing_id     BIGINT UNSIGNED NOT NULL,
  calendar_date  DATE NOT NULL,
  available      TINYINT NOT NULL,        -- 1 = available, 0 = booked or blocked
  minimum_nights INT,
  maximum_nights INT,
  PRIMARY KEY (listing_id, calendar_date),
  CONSTRAINT chk_calendar_available CHECK (available IN (0, 1)),
  CONSTRAINT fk_calendar_listing FOREIGN KEY (listing_id) REFERENCES listings (listing_id)
);
