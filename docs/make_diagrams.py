"""
Draws the two report exhibits as SVG files (no extra packages needed):

    docs/star_schema.svg   the airbnb_dw star schema
    docs/pipeline.svg      the warehouse pipeline, raw files to MySQL

Run:  python docs/make_diagrams.py
PNG copies for the report are made from the SVGs with a headless browser, e.g.
    chrome --headless --screenshot=docs/star_schema.png --window-size=1200,1300 docs/star_schema.svg

Table and column names follow sql/warehouse/01_create_star_schema.sql. Row counts are
from the full run on the 2026-09-14 New York City scrape.
"""
from html import escape
from pathlib import Path

DOCS = Path(__file__).resolve().parent
FONT = "Arial, Helvetica, sans-serif"

INK = "#1a1a1a"
MUTED = "#555555"
LINE = "#444444"
FACT = "#1f4e79"   # header colours: facts, dimensions, aggregates
DIM = "#2e6f5e"
AGG = "#7a5200"


def text(x, y, s, size=13, weight="normal", fill=INK, anchor="start"):
    return (f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" '
            f'font-weight="{weight}" fill="{fill}" text-anchor="{anchor}">{escape(s)}</text>')


def svg_page(width, height, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}">\n'
            '<defs><marker id="arrow" markerWidth="10" markerHeight="8" refX="9" refY="4" orient="auto">'
            f'<path d="M0,0 L10,4 L0,8 z" fill="{LINE}"/></marker></defs>\n'
            f'<rect width="{width}" height="{height}" fill="white"/>\n' + "\n".join(body) + "\n</svg>\n")


# --------------------------------------------------------------------------
# Exhibit 1: star schema
# --------------------------------------------------------------------------
ROW_H, HEAD_H, PAD, TAG_W = 22, 46, 8, 50


def table_height(rows):
    return HEAD_H + ROW_H * len(rows) + PAD


def table(x, y, w, name, subtitle, rows, colour):
    """One table box. rows = [(tag, columns)], tag is '', 'PK', 'FK' or 'PK FK'."""
    h = table_height(rows)
    out = [
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="white" stroke="{colour}" stroke-width="1.5"/>',
        f'<rect x="{x}" y="{y}" width="{w}" height="{HEAD_H}" fill="{colour}"/>',
        text(x + 10, y + 20, name, 15, "bold", "white"),
        text(x + 10, y + 38, subtitle, 12, "normal", "white"),
    ]
    for i, (tag, cols) in enumerate(rows):
        base = y + HEAD_H + ROW_H * i + 17
        if tag:
            out.append(text(x + 10, base, tag, 10, "bold", colour))
        out.append(text(x + TAG_W, base, cols, 13, "bold" if "PK" in tag else "normal"))
    return out


def row_y(y, i):
    """Vertical centre of row i of a table whose top is y."""
    return y + HEAD_H + ROW_H * i + ROW_H // 2 + 2


def star_schema():
    width, height = 1200, 1300
    body = [
        text(30, 40, "Star schema of the airbnb_dw warehouse (MySQL)", 22, "bold"),
        text(30, 64, "Two fact tables share four dimensions. New York City, Inside Airbnb scrape of 14 September 2026.",
             13, "normal", MUTED),
    ]

    dims = [
        ("dim_date", "6,687 rows · one calendar day", [
            ("PK", "date_key"),
            ("", "full_date"),
            ("", "year_num, quarter_num, month_num"),
            ("", "month_name, month_label"),
            ("", "day_of_month, day_of_week, day_name"),
            ("", "is_weekend, is_weekend_night"),
        ]),
        ("dim_property", "29,918 rows · one listing", [
            ("PK", "property_key"),
            ("", "listing_id (Airbnb id)"),
            ("", "listing_name"),
            ("", "property_type, room_type"),
            ("", "accommodates, bedrooms, beds, bathrooms"),
            ("", "is_instant_bookable, latitude, longitude"),
            ("", "listed_price_usd"),
            ("", "number_of_reviews, number_of_reviews_ltm"),
            ("", "est_occupied_nights_l365d"),
            ("", "est_revenue_l365d_usd"),
            ("", "review_score_rating, review_score_value"),
            ("", "review_score_cleanliness, review_score_location"),
        ]),
        ("dim_location", "223 rows · one neighbourhood", [
            ("PK", "location_key"),
            ("", "neighbourhood, borough, city"),
        ]),
        ("dim_host", "16,148 rows · one host", [
            ("PK", "host_key"),
            ("", "host_id (Airbnb id)"),
            ("", "host_name, host_since"),
            ("", "is_superhost, is_identity_verified"),
            ("", "response_time"),
            ("", "listings_in_city, host_type"),
        ]),
    ]
    dim_x, dim_w, gap = 410, 380, 24
    dim_top, y = [], 90
    for name, sub, rows in dims:
        dim_top.append(y)
        body += table(dim_x, y, dim_w, name, sub, rows, DIM)
        y += table_height(rows) + gap
    dims_bottom = y - gap
    middle = (90 + dims_bottom) // 2

    fld_rows = [
        ("PK FK", "date_key"), ("PK FK", "property_key"), ("FK", "location_key"), ("FK", "host_key"),
        ("", "is_available"), ("", "price_usd"), ("", "minimum_nights"), ("", "maximum_nights"),
    ]
    fr_rows = [
        ("PK", "review_id"), ("FK", "date_key"), ("FK", "property_key"), ("FK", "location_key"),
        ("FK", "host_key"), ("", "reviewer_id"), ("", "comment_word_count"),
    ]
    fact_w = 290
    fld_x, fld_y = 30, middle - table_height(fld_rows) // 2
    fr_x, fr_y = 880, middle - table_height(fr_rows) // 2
    body += table(fld_x, fld_y, fact_w, "fact_listing_day", "10,920,077 rows · one listing on one date", fld_rows, FACT)
    body += table(fr_x, fr_y, fact_w, "fact_review", "999,099 rows · one guest review", fr_rows, FACT)

    # Foreign keys: each line joins a fact's key column to its dimension (many fact rows to one dimension row).
    for i in range(4):
        dy = dim_top[i] + HEAD_H // 2
        ly = row_y(fld_y, i)
        body.append(f'<line x1="{fld_x + fact_w}" y1="{ly}" x2="{dim_x}" y2="{dy}" stroke="{LINE}" stroke-width="1.3"/>')
        ry = row_y(fr_y, i + 1)
        body.append(f'<line x1="{fr_x}" y1="{ry}" x2="{dim_x + dim_w}" y2="{dy}" stroke="{LINE}" stroke-width="1.3"/>')

    # Aggregate tables
    band_y = dims_bottom + 50
    aggs = [
        ("agg_location_month", "13,364 rows · from fact_listing_day", [
            ("PK", "month_label"), ("PK FK", "location_key"), ("PK", "room_type"), ("PK", "is_weekend_night"),
            ("", "listing_nights"), ("", "available_nights"),
        ]),
        ("agg_listing_summary", "29,918 rows · from fact_listing_day", [
            ("PK FK", "property_key"), ("FK", "location_key"), ("FK", "host_key"),
            ("", "calendar_nights, available_nights"), ("", "avg_price_usd"), ("", "min_minimum_nights"),
        ]),
        ("agg_peer_benchmark", "514 rows · from agg_listing_summary", [
            ("PK FK", "location_key"), ("PK", "room_type"),
            ("", "listings, priced_listings"),
            ("", "price_p25_usd, price_median_usd, price_p75_usd"),
            ("", "price_avg_usd, avg_review_score"),
            ("", "calendar_nights, available_nights"),
        ]),
    ]
    agg_h = max(table_height(r) for _, _, r in aggs)
    band_h = agg_h + 62
    body.append(f'<rect x="15" y="{band_y}" width="{width - 30}" height="{band_h}" fill="#f6f3ec" stroke="{AGG}" '
                'stroke-width="1" stroke-dasharray="6 4"/>')
    body.append(text(30, band_y + 26, "Aggregate tables: pre-computed by the Spark ETL, read by the dashboard charts",
                     14, "bold", AGG))
    for i, (name, sub, rows) in enumerate(aggs):
        body += table(30 + 390 * i, band_y + 44, 360, name, sub, rows, AGG)
    ax = fld_x + fact_w // 2
    body.append(f'<line x1="{ax}" y1="{fld_y + table_height(fld_rows)}" x2="{ax}" y2="{band_y - 2}" stroke="{LINE}" '
                'stroke-width="1.3" stroke-dasharray="6 4" marker-end="url(#arrow)"/>')
    body.append(text(ax + 10, (fld_y + table_height(fld_rows) + band_y) // 2, "aggregated into", 12, "normal", MUTED))
    sx = 30 + 390 + 360
    sy = band_y + 44 + HEAD_H // 2
    body.append(f'<line x1="{sx}" y1="{sy}" x2="{sx + 30}" y2="{sy}" stroke="{LINE}" stroke-width="1.3" '
                'marker-end="url(#arrow)"/>')

    ly = band_y + band_h + 30
    body.append(text(30, ly, "PK = primary key  ·  FK = foreign key  ·  Each line is a foreign key: many fact rows point to one "
                             "dimension row  ·  Related columns share a line; every column is listed.", 12, "normal", MUTED))
    body.append(text(30, ly + 20, "price_usd repeats the listing's nightly price on each date (the calendar file has no price column); "
                                  "it is blank for 35% of listings.", 12, "normal", MUTED))
    return svg_page(width, ly + 40, body)


# --------------------------------------------------------------------------
# Exhibit 2: pipeline
# --------------------------------------------------------------------------
def box(x, y, w, h, title, lines, colour=FACT, dashed=False, fill="white"):
    dash = ' stroke-dasharray="6 4"' if dashed else ""
    out = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{fill}" stroke="{colour}" stroke-width="1.5"{dash}/>',
           text(x + 12, y + 24, title, 14, "bold", colour)]
    for i, s in enumerate(lines):
        out.append(text(x + 12, y + 46 + 18 * i, s, 12))
    return out


def arrow(x1, y1, x2, y2, dashed=False):
    dash = ' stroke-dasharray="6 4"' if dashed else ""
    return (f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{LINE}" stroke-width="1.5"{dash} '
            'marker-end="url(#arrow)"/>')


def pipeline():
    width, height = 1500, 760
    body = [
        text(30, 40, "Warehouse pipeline: Inside Airbnb files to the MySQL star schema", 22, "bold"),
        text(30, 64, "Full run on the New York City scrape of 14 September 2026: about 6 minutes on a laptop "
                     "(PySpark 4.3, MySQL 8.4).", 13, "normal", MUTED),
    ]

    # Raw files
    body.append(text(30, 104, "Raw files (.csv.gz)", 14, "bold", MUTED))
    sources = [("listings", "29,918 listings", "structured"),
               ("calendar", "10,920,077 listing-nights", "structured, the >1M-row file"),
               ("reviews", "999,099 guest reviews", "free text")]
    for i, (name, count, kind) in enumerate(sources):
        y = 120 + 110 * i
        body += box(30, y, 250, 90, name, [count, kind], MUTED)
        body.append(arrow(280, y + 45, 338, y + 45))

    # Spark ETL
    body.append('<rect x="340" y="90" width="760" height="380" rx="8" fill="#eef3f8" stroke="#1f4e79" stroke-width="1.5"/>')
    body.append(text(356, 116, "Spark ETL (PySpark): spark/etl_warehouse.py", 15, "bold", FACT))
    steps = [
        ("1. Extract", ["Read the three CSVs", "as text, including", "multi-line quoted", "fields"]),
        ("2. Clean", ["Strip $ and commas", "from prices; t/f to 1/0;", "cast dates and numbers;", "drop duplicate and", "mis-parsed rows"]),
        ("3. Model", ["Surrogate keys for", "4 dimensions; build", "2 fact tables and", "3 aggregate tables"]),
        ("4. Load and verify", ["Parallel batch inserts;", "row counts match;", "aggregates add up to", "the fact table; 0 fact", "rows without a", "dimension row"]),
    ]
    sx = [356, 541, 726, 911]
    for i, (title, lines) in enumerate(steps):
        body += box(sx[i], 136, 173, 170, title, lines)
        if i:
            body.append(arrow(sx[i - 1] + 173, 221, sx[i] - 1, 221))
    body += box(541, 350, 173, 100, "staging/ (Parquet)", ["listings_clean", "calendar_clean", "reviews_clean"], DIM)
    body += box(726, 350, 173, 100, "warehouse/ (Parquet)", ["4 dimensions, 2 facts,", "3 aggregates"], DIM)
    body.append(arrow(627, 306, 627, 349))
    body.append(arrow(812, 306, 812, 349))

    # Warehouse
    body += box(1160, 90, 310, 380, "MySQL warehouse: airbnb_dw", [], FACT)
    groups = [("Dimensions", [("dim_date", "6,687"), ("dim_property", "29,918"), ("dim_location", "223"), ("dim_host", "16,148")]),
              ("Facts", [("fact_listing_day", "10,920,077"), ("fact_review", "999,099")]),
              ("Aggregates", [("agg_listing_summary", "29,918"), ("agg_location_month", "13,364"), ("agg_peer_benchmark", "514")])]
    y = 142
    for label, tables in groups:
        body.append(text(1172, y, label, 12, "bold", MUTED))
        y += 20
        for name, rows in tables:
            body.append(text(1172, y, name, 13))
            body.append(text(1458, y, rows, 13, "normal", INK, "end"))
            y += 20
        y += 14
    body.append(text(1458, 142, "rows", 12, "bold", MUTED, "end"))
    body.append(arrow(1084, 221, 1159, 221))

    # What uses the outputs
    body.append(text(30, 520, "What uses the outputs", 14, "bold", MUTED))
    body += box(340, 540, 290, 110, "Reviews store and RAG chatbot",
                ["reviews_clean feeds MongoDB and the", "ChromaDB embeddings"], MUTED, dashed=True)
    body += box(650, 540, 250, 110, "Operational MySQL",
                ["listings_clean feeds the", "operational listing tables"], MUTED, dashed=True)
    body.append(arrow(600, 450, 500, 539, dashed=True))
    body.append(arrow(655, 450, 760, 539, dashed=True))
    body += box(950, 540, 250, 110, "Analytics queries Q1 to Q10",
                ["Prices, availability, hosts,", "review trend, pricing", "opportunities"], FACT)
    body += box(1220, 540, 250, 110, "Streamlit dashboard",
                ["Charts read the agg_ tables;", "drill-downs read", "fact_listing_day"], MUTED, dashed=True)
    body.append(arrow(1230, 470, 1090, 539))
    body.append(arrow(1345, 470, 1345, 539, dashed=True))

    body.append(text(30, 700, "Solid boxes: built and run in this pipeline  ·  Dashed boxes: components owned by teammates "
                              "that consume these outputs.", 12, "normal", MUTED))
    return svg_page(width, height - 30, body)


if __name__ == "__main__":
    (DOCS / "star_schema.svg").write_text(star_schema(), encoding="utf-8")
    (DOCS / "pipeline.svg").write_text(pipeline(), encoding="utf-8")
    print("wrote docs/star_schema.svg and docs/pipeline.svg")
