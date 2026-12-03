# Report section: Data Warehouse, ETL, and Insights

Draft for the group report. Body text is about 470 words (roughly 1.5 double-spaced pages).
Exhibit references are in square brackets; replace them with the final exhibit numbers.

---

## Data Warehouse, ETL, and Insights

**Warehouse design.** The warehouse is a MySQL star schema, `airbnb_dw`, with two fact tables that share four dimensions [Exhibit: star schema]. `fact_listing_day` holds one row for each listing on each calendar date: 10,920,077 rows, the project's large dataset. `fact_review` holds one row for each of 999,099 guest reviews. Both join to date, property, location and host dimensions through integer surrogate keys. Queries on an 11-million-row table are too slow for a dashboard, so the ETL also builds three aggregate tables: a summary per listing, availability by neighbourhood and month, and a peer benchmark that stores price quartiles for every neighbourhood and room type. Charts read the aggregates; drill-downs read the fact table.

**ETL.** A PySpark job runs four steps [Exhibit: pipeline]. It extracts the three Inside Airbnb files; cleans them into Parquet (removing currency symbols, converting flags, casting dates and numbers, dropping duplicate and mis-parsed rows); models the dimensions, facts and aggregates; and loads MySQL in parallel batches. The job then checks its own output: row counts in MySQL match Spark's, the aggregates add up to the fact table, and no fact row lacks a dimension row. A full run takes about six minutes on a laptop, and the same code accepts HDFS or S3 paths for a cluster. Two limits in the data shaped the design. The calendar file carries no price, so a listing's nightly price repeats across its dates. And 35% of listings show no price, while the rest are heavily skewed, so we report medians and quartiles instead of averages.

**Insights.** Ten analytical queries [Exhibit: query results] produce four findings for Airbnb.

First, New York is a long-stay market. In every borough, 77% to 85% of listings accept only stays of 30 nights or more, and weekend availability never differs from weeknight availability by more than about two percentage points. Pricing and search tools for this city should be built around monthly stays, not weekend trips.

Second, price varies sharply by location. The median nightly price of an entire home falls from $255 in Manhattan to $195 in Brooklyn, $161 in Queens and $118 in Staten Island.

Third, superhost status marks the listings that earn. 76% of superhost listings had bookings in the last year against 25% of the others, and their estimated revenue was about $40,900 per listing against $13,300. The data shows the association, not the cause.

Fourth, the peer benchmark finds hosts who could charge more. 575 listings are rated 4.8 or higher with at least 20 reviews, yet are priced below the 25th percentile of comparable listings in their neighbourhood, on average 39% under the peer median. This list is the basis for a host-facing price recommendation.

Occupancy and revenue figures are Inside Airbnb's estimates, and a night marked unavailable may be booked or blocked by the host.

---

## Where each figure comes from (not part of the report)

| Figure in the text | Source |
|---|---|
| 10,920,077 and 999,099 rows; six-minute run | ETL output, full run of 2026-12-02 (345 s) |
| 35% of listings without a price | `spark/profile_raw.py`; 19,372 of 29,918 listings are priced |
| 77% to 85% long-stay only | Q7 |
| Weekend vs weeknight gap | Q3; the largest gap is 2.2 points (October 2026) |
| Median entire-home price by borough | Q1 |
| Superhost 76% vs 25%; $40,934 vs $13,280 | Q5 |
| 575 listings, 39% below peer median | Q9's conditions without the `LIMIT 25`, run on the local warehouse |

Known limit of the fourth finding: some Manhattan "Private room" peer groups are mostly hotel
rooms (Midtown median $525), which overstates the gap for an ordinary private room there.
