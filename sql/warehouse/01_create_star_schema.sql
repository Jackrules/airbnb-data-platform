-- =====================================================================
-- Airbnb pricing and guest review analytics: data warehouse (MySQL 8)
-- Star schema. Run this once before the Spark ETL loads the tables:
--     mysql -u root -p < sql/warehouse/01_create_star_schema.sql
-- or open it in MySQL Workbench and execute, or let the ETL do it:
--     python spark/etl_warehouse.py --init-schema
--
-- Facts
--   fact_listing_day   grain: one listing on one calendar date
--   fact_review        grain: one guest review
-- Dimensions (shared by both facts)
--   dim_date, dim_property, dim_location, dim_host
-- Aggregates (built by Spark from fact_listing_day so the dashboard stays fast)
--   agg_listing_summary   grain: one listing
--   agg_location_month    grain: neighbourhood x room type x month x weekend-night flag
--   agg_peer_benchmark    grain: neighbourhood x room type (price quartiles for peer comparison)
--
-- Re-running this file drops and recreates every table (the ETL reloads them).
-- =====================================================================

CREATE DATABASE IF NOT EXISTS airbnb_dw
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE airbnb_dw;

SET FOREIGN_KEY_CHECKS = 0;
DROP TABLE IF EXISTS agg_peer_benchmark;
DROP TABLE IF EXISTS agg_location_month;
DROP TABLE IF EXISTS agg_listing_summary;
DROP TABLE IF EXISTS fact_review;
DROP TABLE IF EXISTS fact_listing_day;
DROP TABLE IF EXISTS dim_property;
DROP TABLE IF EXISTS dim_host;
DROP TABLE IF EXISTS dim_location;
DROP TABLE IF EXISTS dim_date;
SET FOREIGN_KEY_CHECKS = 1;

-- ---------------------------------------------------------------------
-- dim_date: one row per calendar day covered by the calendar or reviews
-- ---------------------------------------------------------------------
CREATE TABLE dim_date (
  date_key          INT         NOT NULL COMMENT 'yyyymmdd, e.g. 20261225',
  full_date         DATE        NOT NULL,
  year_num          SMALLINT    NOT NULL,
  quarter_num       TINYINT     NOT NULL,
  month_num         TINYINT     NOT NULL,
  month_name        VARCHAR(10) NOT NULL,
  month_label       CHAR(7)     NOT NULL COMMENT 'yyyy-mm, for time-series charts',
  day_of_month      TINYINT     NOT NULL,
  day_of_week       TINYINT     NOT NULL COMMENT '1 = Monday ... 7 = Sunday',
  day_name          VARCHAR(10) NOT NULL,
  is_weekend        TINYINT     NOT NULL COMMENT '1 for Saturday and Sunday',
  is_weekend_night  TINYINT     NOT NULL COMMENT '1 for Friday and Saturday nights (stay pricing)',
  PRIMARY KEY (date_key),
  UNIQUE KEY uq_dim_date_full_date (full_date)
) ENGINE = InnoDB;

-- ---------------------------------------------------------------------
-- dim_location: one row per neighbourhood
-- ---------------------------------------------------------------------
CREATE TABLE dim_location (
  location_key   INT          NOT NULL,
  neighbourhood  VARCHAR(100) NOT NULL,
  borough        VARCHAR(50)  NOT NULL COMMENT 'neighbourhood group, e.g. Manhattan',
  city           VARCHAR(50)  NOT NULL,
  PRIMARY KEY (location_key),
  UNIQUE KEY uq_dim_location (borough, neighbourhood)
) ENGINE = InnoDB;

-- ---------------------------------------------------------------------
-- dim_host: one row per host
-- ---------------------------------------------------------------------
CREATE TABLE dim_host (
  host_key               INT          NOT NULL,
  host_id                BIGINT       NOT NULL COMMENT 'Airbnb host id (natural key)',
  host_name              VARCHAR(255) NULL,
  host_since             DATE         NULL,
  is_superhost           TINYINT      NULL,
  is_identity_verified   TINYINT      NULL,
  response_time          VARCHAR(50)  NULL,
  listings_in_city       INT          NOT NULL COMMENT 'listings this host has in this dataset',
  host_type              VARCHAR(20)  NOT NULL COMMENT 'Single-listing or Multi-listing',
  PRIMARY KEY (host_key),
  UNIQUE KEY uq_dim_host_host_id (host_id)
) ENGINE = InnoDB;

-- ---------------------------------------------------------------------
-- dim_property: one row per listing
-- ---------------------------------------------------------------------
CREATE TABLE dim_property (
  property_key              INT           NOT NULL,
  listing_id                BIGINT        NOT NULL COMMENT 'Airbnb listing id (natural key)',
  listing_name              VARCHAR(500)  NULL,
  property_type             VARCHAR(100)  NULL,
  room_type                 VARCHAR(50)   NULL,
  accommodates              INT           NULL,
  bedrooms                  INT           NULL,
  beds                      INT           NULL,
  bathrooms                 DECIMAL(4,1)  NULL,
  is_instant_bookable       TINYINT       NULL,
  latitude                  DECIMAL(9,6)  NULL,
  longitude                 DECIMAL(9,6)  NULL,
  listed_price_usd          DECIMAL(10,2) NULL COMMENT 'nightly price at scrape time; blank for about a third of listings',
  number_of_reviews         INT           NULL,
  number_of_reviews_ltm     INT           NULL COMMENT 'reviews in the last twelve months',
  est_occupied_nights_l365d INT           NULL COMMENT 'Inside Airbnb estimate of nights occupied in the last 365 days',
  est_revenue_l365d_usd     DECIMAL(12,2) NULL COMMENT 'Inside Airbnb estimate of revenue in the last 365 days',
  review_score_rating       DECIMAL(3,2)  NULL,
  review_score_cleanliness  DECIMAL(3,2)  NULL,
  review_score_location     DECIMAL(3,2)  NULL,
  review_score_value        DECIMAL(3,2)  NULL,
  PRIMARY KEY (property_key),
  UNIQUE KEY uq_dim_property_listing_id (listing_id),
  KEY ix_dim_property_room_type (room_type)
) ENGINE = InnoDB;

-- ---------------------------------------------------------------------
-- fact_listing_day: one listing on one calendar date
--   measures: is_available, price_usd, minimum_nights, maximum_nights
--   The 2026-09 NYC calendar file has no price column, so price_usd is the
--   listing's nightly price repeated on each date.
-- ---------------------------------------------------------------------
CREATE TABLE fact_listing_day (
  date_key        INT           NOT NULL,
  property_key    INT           NOT NULL,
  location_key    INT           NOT NULL,
  host_key        INT           NOT NULL,
  is_available    TINYINT       NOT NULL COMMENT '1 = open for booking, 0 = booked or blocked',
  price_usd       DECIMAL(10,2) NULL,
  minimum_nights  INT           NULL,
  maximum_nights  INT           NULL,
  PRIMARY KEY (property_key, date_key),
  KEY ix_fld_date (date_key),
  KEY ix_fld_location (location_key),
  KEY ix_fld_host (host_key),
  CONSTRAINT fk_fld_date     FOREIGN KEY (date_key)     REFERENCES dim_date (date_key),
  CONSTRAINT fk_fld_property FOREIGN KEY (property_key) REFERENCES dim_property (property_key),
  CONSTRAINT fk_fld_location FOREIGN KEY (location_key) REFERENCES dim_location (location_key),
  CONSTRAINT fk_fld_host     FOREIGN KEY (host_key)     REFERENCES dim_host (host_key)
) ENGINE = InnoDB;

-- ---------------------------------------------------------------------
-- fact_review: one guest review (the review text itself lives in MongoDB
-- and in the vector database; the warehouse keeps the countable facts)
-- ---------------------------------------------------------------------
CREATE TABLE fact_review (
  review_id           BIGINT NOT NULL COMMENT 'Airbnb review id (degenerate dimension)',
  date_key            INT    NOT NULL,
  property_key        INT    NOT NULL,
  location_key        INT    NOT NULL,
  host_key            INT    NOT NULL,
  reviewer_id         BIGINT NULL,
  comment_word_count  INT    NOT NULL,
  PRIMARY KEY (review_id),
  KEY ix_fr_date (date_key),
  KEY ix_fr_property (property_key),
  KEY ix_fr_location (location_key),
  CONSTRAINT fk_fr_date     FOREIGN KEY (date_key)     REFERENCES dim_date (date_key),
  CONSTRAINT fk_fr_property FOREIGN KEY (property_key) REFERENCES dim_property (property_key),
  CONSTRAINT fk_fr_location FOREIGN KEY (location_key) REFERENCES dim_location (location_key),
  CONSTRAINT fk_fr_host     FOREIGN KEY (host_key)     REFERENCES dim_host (host_key)
) ENGINE = InnoDB;

-- ---------------------------------------------------------------------
-- agg_listing_summary: fact_listing_day rolled up to one row per listing.
-- avg_price_usd ignores prices outside $10-$5,000, which are treated as
-- data errors or placeholder listings.
-- ---------------------------------------------------------------------
CREATE TABLE agg_listing_summary (
  property_key        INT           NOT NULL,
  location_key        INT           NOT NULL,
  host_key            INT           NOT NULL,
  calendar_nights     INT           NOT NULL,
  available_nights    INT           NOT NULL,
  avg_price_usd       DECIMAL(10,2) NULL COMMENT 'nightly price; NULL when the listing has no usable price',
  min_minimum_nights  INT           NULL COMMENT 'shortest stay the listing accepts on any date',
  PRIMARY KEY (property_key),
  KEY ix_als_location (location_key),
  KEY ix_als_host (host_key),
  CONSTRAINT fk_als_property FOREIGN KEY (property_key) REFERENCES dim_property (property_key),
  CONSTRAINT fk_als_location FOREIGN KEY (location_key) REFERENCES dim_location (location_key),
  CONSTRAINT fk_als_host     FOREIGN KEY (host_key)     REFERENCES dim_host (host_key)
) ENGINE = InnoDB;

-- ---------------------------------------------------------------------
-- agg_location_month: fact_listing_day rolled up for time-series charts.
-- Counts are stored (not percentages) so any coarser level can be recomputed:
--   availability = available_nights / listing_nights
-- ---------------------------------------------------------------------
CREATE TABLE agg_location_month (
  month_label       CHAR(7)     NOT NULL COMMENT 'yyyy-mm',
  location_key      INT         NOT NULL,
  room_type         VARCHAR(50) NOT NULL,
  is_weekend_night  TINYINT     NOT NULL COMMENT '1 for Friday and Saturday nights',
  listing_nights    INT         NOT NULL,
  available_nights  INT         NOT NULL,
  PRIMARY KEY (month_label, location_key, room_type, is_weekend_night),
  KEY ix_alm_location (location_key),
  CONSTRAINT fk_alm_location FOREIGN KEY (location_key) REFERENCES dim_location (location_key)
) ENGINE = InnoDB;

-- ---------------------------------------------------------------------
-- agg_peer_benchmark: the peer group a host compares against, one row per
-- neighbourhood and room type. Quartiles are used because nightly prices are
-- heavily right-skewed: a few very expensive listings pull the average far
-- above the typical price.
-- ---------------------------------------------------------------------
CREATE TABLE agg_peer_benchmark (
  location_key      INT           NOT NULL,
  room_type         VARCHAR(50)   NOT NULL,
  listings          INT           NOT NULL,
  priced_listings   INT           NOT NULL COMMENT 'listings with a usable nightly price',
  price_p25_usd     DECIMAL(10,2) NULL,
  price_median_usd  DECIMAL(10,2) NULL,
  price_p75_usd     DECIMAL(10,2) NULL,
  price_avg_usd     DECIMAL(10,2) NULL,
  avg_review_score  DECIMAL(3,2)  NULL,
  calendar_nights   INT           NOT NULL,
  available_nights  INT           NOT NULL,
  PRIMARY KEY (location_key, room_type),
  CONSTRAINT fk_apb_location FOREIGN KEY (location_key) REFERENCES dim_location (location_key)
) ENGINE = InnoDB;
