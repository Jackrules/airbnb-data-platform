# Query results: New York City, Inside Airbnb scrape of 2026-09-14

Output of `sql/warehouse/02_analytics_queries.sql` on the full warehouse
(29,918 listings, 10,920,077 listing-nights, 999,099 reviews).

Reading notes:

- 35% of listings have no price; price figures cover the other 65%.
- Prices are medians and quartiles, and exclude prices outside $10 to $5,000.
- A night that is not available is either booked or blocked by the host.
- Occupancy and revenue are Inside Airbnb's estimates for the last 365 days.

## Q1. Price and supply by borough and room type

| borough | room_type | listings | priced_listings | median_nightly_price | pct_nights_available |
|---|---|---|---|---|---|
| Bronx | Private room | 608 | 479 | 80.40 | 65.8 |
| Bronx | Entire home/apt | 377 | 281 | 135.73 | 64.3 |
| Bronx | Hotel room | 4 | 4 | 210.00 | 99.7 |
| Brooklyn | Entire home/apt | 5313 | 3006 | 195.38 | 42.7 |
| Brooklyn | Private room | 4853 | 3231 | 100.97 | 50.4 |
| Brooklyn | Shared room | 84 | 75 | 107.20 | 73.3 |
| Brooklyn | Hotel room | 40 | 40 | 315.00 | 77.4 |
| Manhattan | Entire home/apt | 8922 | 5496 | 254.54 | 53.5 |
| Manhattan | Private room | 4352 | 2890 | 255.17 | 49.5 |
| Manhattan | Hotel room | 345 | 305 | 735.00 | 77.9 |
| Manhattan | Shared room | 62 | 42 | 56.97 | 53.1 |
| Queens | Private room | 2864 | 1942 | 90.45 | 51.6 |
| Queens | Entire home/apt | 1656 | 1187 | 161.00 | 61.2 |
| Queens | Hotel room | 74 | 73 | 459.00 | 68.3 |
| Queens | Shared room | 43 | 35 | 109.78 | 62.1 |
| Staten Island | Private room | 176 | 155 | 91.76 | 74.5 |
| Staten Island | Entire home/apt | 142 | 128 | 118.27 | 68.6 |
| Staten Island | Shared room | 3 | 3 | 110.00 | 91.8 |

## Q2. Most expensive neighbourhoods for an entire home (30+ priced listings)

| borough | neighbourhood | priced_listings | price_p25_usd | price_median_usd | price_p75_usd | pct_nights_available |
|---|---|---|---|---|---|---|
| Manhattan | Theater District | 86 | 326.55 | 576.62 | 772.08 | 66.4 |
| Manhattan | Financial District | 197 | 336.31 | 560.15 | 811.17 | 57.6 |
| Manhattan | Tribeca | 40 | 398.03 | 539.46 | 940.45 | 53.8 |
| Manhattan | Greenwich Village | 65 | 275.54 | 473.87 | 653.40 | 42.8 |
| Manhattan | SoHo | 84 | 265.40 | 445.10 | 744.29 | 47.9 |
| Manhattan | Midtown | 797 | 280.25 | 398.19 | 613.62 | 57.2 |
| Manhattan | West Village | 152 | 212.59 | 311.09 | 495.09 | 42.3 |
| Brooklyn | Prospect Heights | 40 | 173.84 | 294.74 | 545.16 | 26.6 |
| Brooklyn | Greenpoint | 143 | 198.36 | 281.92 | 454.78 | 32.0 |
| Brooklyn | Boerum Hill | 45 | 202.41 | 271.48 | 414.83 | 43.3 |
| Manhattan | Lower East Side | 212 | 200.58 | 268.11 | 399.42 | 46.6 |
| Manhattan | Chelsea | 307 | 164.43 | 255.19 | 444.66 | 51.1 |
| Manhattan | Murray Hill | 247 | 167.70 | 252.59 | 442.80 | 64.4 |
| Brooklyn | Gowanus | 54 | 166.04 | 238.52 | 424.58 | 47.0 |
| Manhattan | East Village | 234 | 174.53 | 235.79 | 386.57 | 40.0 |

## Q3. Availability by month, weekend nights vs weeknights

| month_label | listing_nights | pct_nights_available | pct_weekend_nights_available | pct_weeknights_available |
|---|---|---|---|---|
| 2026-09 | 490623 | 27.4 | 26.2 | 27.8 |
| 2026-10 | 927458 | 39.3 | 37.8 | 40.0 |
| 2026-11 | 897540 | 51.3 | 51.1 | 51.4 |
| 2026-12 | 927458 | 53.3 | 52.8 | 53.5 |
| 2027-01 | 927458 | 60.0 | 59.5 | 60.2 |
| 2027-02 | 837704 | 61.1 | 61.0 | 61.1 |
| 2027-03 | 927458 | 58.2 | 58.1 | 58.2 |
| 2027-04 | 897540 | 56.4 | 56.4 | 56.5 |
| 2027-05 | 927458 | 56.1 | 56.0 | 56.1 |
| 2027-06 | 897540 | 51.6 | 51.0 | 51.8 |
| 2027-07 | 927458 | 49.2 | 49.2 | 49.2 |
| 2027-08 | 927458 | 48.9 | 49.0 | 48.9 |
| 2027-09 | 406924 | 47.0 | 47.8 | 46.6 |

## Q4. Estimated occupancy and revenue over the last 365 days

| borough | room_type | listings | active_listings | pct_active | avg_occupied_nights_active | avg_est_revenue_active |
|---|---|---|---|---|---|---|
| Manhattan | Shared room | 62 | 14 | 22.6 | 153 | 86164 |
| Manhattan | Private room | 4352 | 1662 | 38.2 | 142 | 56234 |
| Manhattan | Entire home/apt | 8922 | 3088 | 34.6 | 147 | 55868 |
| Manhattan | Hotel room | 345 | 85 | 24.6 | 64 | 51080 |
| Brooklyn | Entire home/apt | 5313 | 1792 | 33.7 | 150 | 41233 |
| Brooklyn | Shared room | 84 | 37 | 44.0 | 154 | 40273 |
| Brooklyn | Private room | 4853 | 1779 | 36.7 | 169 | 36168 |
| Queens | Entire home/apt | 1656 | 586 | 35.4 | 143 | 30666 |
| Queens | Private room | 2864 | 1093 | 38.2 | 162 | 27040 |
| Queens | Hotel room | 74 | 21 | 28.4 | 71 | 25891 |
| Staten Island | Private room | 176 | 71 | 40.3 | 157 | 24875 |
| Bronx | Entire home/apt | 377 | 118 | 31.3 | 132 | 22915 |
| Bronx | Private room | 608 | 224 | 36.8 | 161 | 21168 |
| Staten Island | Entire home/apt | 142 | 61 | 43.0 | 124 | 16112 |

## Q5. Superhosts vs other hosts

| host_status | listings | avg_rating | pct_nights_available | pct_active | avg_occupied_nights | avg_est_revenue |
|---|---|---|---|---|---|---|
| Not superhost | 23596 | 4.69 | 49.6 | 24.8 | 31 | 13280 |
| Superhost | 6322 | 4.86 | 59.9 | 76.4 | 138 | 40934 |

## Q6. Single-listing vs multi-listing hosts by borough

| borough | host_type | hosts | listings | pct_nights_available | avg_occupied_nights | avg_est_revenue |
|---|---|---|---|---|---|---|
| Bronx | Multi-listing | 198 | 531 | 64.8 | 64 | 8537 |
| Bronx | Single-listing | 458 | 458 | 66.0 | 39 | 8556 |
| Brooklyn | Multi-listing | 1303 | 4403 | 59.2 | 63 | 15744 |
| Brooklyn | Single-listing | 5887 | 5887 | 37.4 | 50 | 22154 |
| Manhattan | Multi-listing | 1200 | 9222 | 63.1 | 57 | 26546 |
| Manhattan | Single-listing | 4459 | 4459 | 31.7 | 38 | 28494 |
| Queens | Multi-listing | 660 | 2656 | 54.9 | 55 | 10685 |
| Queens | Single-listing | 1981 | 1981 | 56.0 | 61 | 16679 |
| Staten Island | Multi-listing | 55 | 156 | 74.0 | 54 | 6187 |
| Staten Island | Single-listing | 165 | 165 | 70.2 | 64 | 12303 |

## Q7. Short-stay vs long-stay supply by borough

| borough | listings | long_stay_only_listings | pct_long_stay_only |
|---|---|---|---|
| Brooklyn | 10290 | 8750 | 85.0 |
| Bronx | 989 | 839 | 84.8 |
| Staten Island | 321 | 267 | 83.2 |
| Queens | 4637 | 3806 | 82.1 |
| Manhattan | 13681 | 10481 | 76.6 |

## Q8. Review volume by year and borough (historical demand trend)

| year_num | borough | reviews | listings_reviewed | avg_words_per_review |
|---|---|---|---|---|
| 2009 | Brooklyn | 20 | 5 | 102.3 |
| 2009 | Manhattan | 21 | 3 | 70.2 |
| 2010 | Brooklyn | 212 | 25 | 70.3 |
| 2010 | Manhattan | 170 | 20 | 62.4 |
| 2010 | Queens | 15 | 3 | 65.1 |
| 2011 | Brooklyn | 891 | 89 | 76.1 |
| 2011 | Manhattan | 608 | 66 | 78.8 |
| 2011 | Queens | 27 | 11 | 71.7 |
| 2011 | Staten Island | 5 | 1 | 133.2 |
| 2012 | Bronx | 3 | 2 | 66.3 |
| 2012 | Brooklyn | 1474 | 180 | 78.1 |
| 2012 | Manhattan | 1371 | 156 | 83.0 |
| 2012 | Queens | 179 | 24 | 89.9 |
| 2012 | Staten Island | 16 | 3 | 92.3 |
| 2013 | Bronx | 28 | 6 | 99.3 |
| 2013 | Brooklyn | 2562 | 281 | 76.9 |
| 2013 | Manhattan | 2593 | 281 | 81.1 |
| 2013 | Queens | 533 | 46 | 82.6 |
| 2013 | Staten Island | 31 | 6 | 69.5 |
| 2014 | Bronx | 121 | 14 | 85.6 |
| 2014 | Brooklyn | 4934 | 528 | 80.3 |
| 2014 | Manhattan | 4732 | 525 | 79.5 |
| 2014 | Queens | 1170 | 93 | 76.9 |
| 2014 | Staten Island | 45 | 7 | 89.3 |
| 2015 | Bronx | 304 | 31 | 80.2 |
| 2015 | Brooklyn | 9429 | 1049 | 72.3 |
| 2015 | Manhattan | 9134 | 1083 | 72.8 |
| 2015 | Queens | 2454 | 202 | 69.6 |
| 2015 | Staten Island | 137 | 17 | 68.0 |
| 2016 | Bronx | 750 | 52 | 64.1 |
| 2016 | Brooklyn | 16413 | 1427 | 65.4 |
| 2016 | Manhattan | 13795 | 1385 | 64.7 |
| 2016 | Queens | 4185 | 282 | 59.7 |
| 2016 | Staten Island | 345 | 22 | 72.4 |
| 2017 | Bronx | 1279 | 80 | 44.8 |
| 2017 | Brooklyn | 23118 | 1641 | 51.7 |
| 2017 | Manhattan | 17070 | 1464 | 52.1 |
| 2017 | Queens | 5900 | 348 | 46.5 |
| 2017 | Staten Island | 530 | 32 | 56.6 |
| 2018 | Bronx | 2183 | 124 | 41.5 |
| 2018 | Brooklyn | 31542 | 1973 | 48.1 |
| 2018 | Manhattan | 22412 | 1660 | 48.5 |
| 2018 | Queens | 9936 | 536 | 42.7 |
| 2018 | Staten Island | 865 | 38 | 48.9 |
| 2019 | Bronx | 2891 | 168 | 40.4 |
| 2019 | Brooklyn | 40856 | 2378 | 44.8 |
| 2019 | Manhattan | 28070 | 1930 | 45.3 |
| 2019 | Queens | 14954 | 763 | 39.6 |
| 2019 | Staten Island | 1187 | 55 | 39.6 |
| 2020 | Bronx | 1333 | 159 | 32.5 |
| 2020 | Brooklyn | 15328 | 1999 | 37.5 |
| 2020 | Manhattan | 11659 | 1807 | 36.0 |
| 2020 | Queens | 6536 | 688 | 33.7 |
| 2020 | Staten Island | 698 | 66 | 32.5 |
| 2021 | Bronx | 2524 | 204 | 38.5 |
| 2021 | Brooklyn | 31167 | 2284 | 41.2 |
| 2021 | Manhattan | 26739 | 2266 | 38.4 |
| 2021 | Queens | 12624 | 913 | 36.7 |
| 2021 | Staten Island | 1567 | 94 | 38.8 |
| 2022 | Bronx | 5062 | 362 | 37.9 |
| 2022 | Brooklyn | 53507 | 3419 | 42.9 |
| 2022 | Manhattan | 39818 | 3028 | 42.6 |
| 2022 | Queens | 24372 | 1520 | 38.4 |
| 2022 | Staten Island | 2360 | 135 | 41.2 |
| 2023 | Bronx | 5775 | 461 | 38.1 |
| 2023 | Brooklyn | 56778 | 3926 | 44.2 |
| 2023 | Manhattan | 48312 | 3628 | 42.4 |
| 2023 | Queens | 29335 | 1907 | 38.7 |
| 2023 | Staten Island | 2581 | 164 | 38.5 |
| 2024 | Bronx | 2937 | 331 | 41.0 |
| 2024 | Brooklyn | 39780 | 3103 | 43.0 |
| 2024 | Manhattan | 45774 | 3613 | 40.0 |
| 2024 | Queens | 19103 | 1439 | 37.4 |
| 2024 | Staten Island | 1160 | 129 | 41.2 |
| 2025 | Bronx | 3383 | 330 | 41.3 |
| 2025 | Brooklyn | 45733 | 3319 | 42.2 |
| 2025 | Manhattan | 56096 | 4221 | 39.9 |
| 2025 | Queens | 22175 | 1588 | 38.1 |
| 2025 | Staten Island | 1261 | 124 | 41.2 |
| 2026 | Bronx | 2597 | 310 | 40.4 |
| 2026 | Brooklyn | 31210 | 3206 | 41.1 |
| 2026 | Manhattan | 51569 | 4364 | 37.5 |
| 2026 | Queens | 15975 | 1539 | 36.9 |
| 2026 | Staten Island | 771 | 121 | 43.1 |

## Q9. Pricing opportunities: well-reviewed listings priced below their peers

| borough | neighbourhood | room_type | listing_id | listing_name | nightly_price | peer_p25_price | peer_median_price | pct_vs_peer_median | review_score_rating | number_of_reviews |
|---|---|---|---|---|---|---|---|---|---|---|
| Manhattan | West Village | Private room | 9752005 | A Quiet Room in the West Village | 77.53 | 278.10 | 458.00 | -83.1 | 4.92 | 452 |
| Manhattan | Theater District | Private room | 13894813 | Lg Times Square, cathedral windows | 86.41 | 378.33 | 499.00 | -82.7 | 4.82 | 28 |
| Manhattan | Theater District | Private room | 51753768 | WFH away from home in the heart of Manhattan. | 89.86 | 378.33 | 499.00 | -82.0 | 4.91 | 75 |
| Manhattan | Little Italy | Private room | 40406049 | Big Room Little Italy/Chinatown/Soho/Tribeca, NYC | 106.82 | 431.00 | 565.00 | -81.1 | 4.90 | 248 |
| Manhattan | Midtown | Private room | 52324528 | Private Luxury Room In Manhattan, New York City! | 100.00 | 382.91 | 525.00 | -81.0 | 4.84 | 38 |
| Manhattan | Hell's Kitchen | Private room | 50675195 | Master bedroom in Midtown! | 59.51 | 159.13 | 290.00 | -79.5 | 4.95 | 59 |
| Manhattan | Midtown | Private room | 13298602 | Home away from home with Native New Yorker | 113.15 | 382.91 | 525.00 | -78.4 | 4.86 | 83 |
| Manhattan | Theater District | Private room | 8555250 | Nice cozy room, near Times Square! (30 day min.) | 111.14 | 378.33 | 499.00 | -77.7 | 4.89 | 175 |
| Manhattan | Chinatown | Private room | 39199781 | "LES" Manhattan! Large Cozy Private Bedroom in NYC | 78.68 | 170.85 | 349.45 | -77.5 | 4.92 | 84 |
| Brooklyn | Canarsie | Private room | 14485877 | I call my place Susan's Villa | 35.90 | 90.88 | 154.02 | -76.7 | 4.87 | 107 |
| Manhattan | Financial District | Entire home/apt | 13494095 | Private apartment in Manhattan w/long term deals | 136.37 | 336.31 | 560.15 | -75.7 | 5.00 | 29 |
| Manhattan | Chelsea | Private room | 12658099 | Cozy Chelsea Apt Great Location | 83.10 | 215.00 | 309.00 | -73.1 | 4.82 | 177 |
| Queens | Springfield Gardens | Entire home/apt | 6730582 | 3 bdrms, equip bth/rm kit, 2nd fl, 3 guest min | 55.33 | 135.17 | 186.67 | -70.4 | 4.86 | 36 |
| Manhattan | Chinatown | Private room | 13075158 | Private Room in Artsy Lower Manhattan Apartment | 106.86 | 170.85 | 349.45 | -69.4 | 4.93 | 44 |
| Manhattan | Hell's Kitchen | Private room | 17556480 | Safe Sunny Midtown West Central Park Columbus Circ | 89.99 | 159.13 | 290.00 | -69.0 | 4.85 | 20 |
| Manhattan | Chelsea | Private room | 41395190 | spacious chelsea room | 95.93 | 215.00 | 309.00 | -69.0 | 4.84 | 158 |
| Manhattan | Financial District | Private room | 4249342 | BIGGER & BETTER than a Hotel Room: BBQ Rooftop/Gym | 193.30 | 454.60 | 601.00 | -67.8 | 4.94 | 103 |
| Manhattan | Hell's Kitchen | Private room | 570797 | Room for Two in Midtown West | 95.26 | 159.13 | 290.00 | -67.2 | 4.95 | 24 |
| Manhattan | Midtown | Private room | 1705306801492026241 | BigApple Journey / Broadway. Fitness Center | 175.00 | 382.91 | 525.00 | -66.7 | 4.91 | 22 |
| Bronx | Longwood | Private room | 25475944 | Tourist spot | 31.00 | 67.76 | 92.54 | -66.5 | 4.80 | 61 |
| Manhattan | Hell's Kitchen | Private room | 653714732160288528 | HK 2 - BEAUTIFUL PRIVATE BEDROOM IN HELL'S KITCHEN | 98.00 | 159.13 | 290.00 | -66.2 | 4.88 | 123 |
| Queens | Jamaica | Private room | 860219417695095744 | Cozy stylish apartment | 38.57 | 68.35 | 112.70 | -65.8 | 5.00 | 21 |
| Manhattan | Chelsea | Private room | 21794 | COZY QUIET monthly room 4 DOOGLERS! | 105.90 | 215.00 | 309.00 | -65.7 | 4.97 | 36 |
| Queens | Jamaica | Private room | 9563873 | A  nice Room just for you in Queens | 39.64 | 68.35 | 112.70 | -64.8 | 4.85 | 53 |
| Manhattan | Lower East Side | Private room | 10013750 | Beautiful Garden Rooms In Lower East Side | 97.78 | 109.41 | 275.58 | -64.5 | 4.80 | 44 |

## Q10. Drill-down at the fact grain: daily availability for one

| full_date | day_name | listings | available_listings | pct_available |
|---|---|---|---|---|
| 2026-09-14 | Monday | 340 | 33 | 9.7 |
| 2026-09-15 | Tuesday | 1480 | 152 | 10.3 |
| 2026-09-16 | Wednesday | 1480 | 177 | 12.0 |
| 2026-09-17 | Thursday | 1480 | 198 | 13.4 |
| 2026-09-18 | Friday | 1480 | 186 | 12.6 |
| 2026-09-19 | Saturday | 1480 | 175 | 11.8 |
| 2026-09-20 | Sunday | 1480 | 194 | 13.1 |
| 2026-09-21 | Monday | 1480 | 221 | 14.9 |
| 2026-09-22 | Tuesday | 1480 | 216 | 14.6 |
| 2026-09-23 | Wednesday | 1480 | 210 | 14.2 |
| 2026-09-24 | Thursday | 1480 | 213 | 14.4 |
| 2026-09-25 | Friday | 1480 | 207 | 14.0 |
| 2026-09-26 | Saturday | 1480 | 214 | 14.5 |
| 2026-09-27 | Sunday | 1480 | 238 | 16.1 |

First 14 of 60 days shown.
