"""NYC Airbnb Analytics — polished Streamlit dashboard.
Run from the repository root:
  python -m pip install -r app/requirements.txt
  python -m streamlit run app/app.py
Requires .env at repository root with MYSQL_HOST, MYSQL_PORT, MYSQL_USER,
MYSQL_PASSWORD and MYSQL_DW_DB. Never commit credentials.
Data: existing Jack warehouse aggregates; fact_listing_day NOT required.
Calendar availability is NOT occupancy; daily prices are unavailable.
"""
import html
import os
from pathlib import Path

import altair as alt
import pandas as pd
import pymysql
import streamlit as st
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
st.set_page_config(page_title="NYC Market Intelligence | Airbnb", page_icon="🏙️", layout="wide", initial_sidebar_state="expanded")

st.markdown("""<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700;800&family=Manrope:wght@400;500;600;700;800&display=swap');
:root {--ink:#162b3e; --muted:#63778b; --mint:#0d9488; --line:#e2eaf1; --canvas:#f6f9fc;}
html, body, [class*="css"], [data-testid="stApp"] {font-family:'DM Sans',sans-serif;}
[data-testid="stAppViewContainer"] {background: #f7f9fc;}
.block-container {padding-top:1.6rem; padding-bottom:3rem; max-width:1320px;}
[data-testid="stSidebar"] {background:#ffffff; border-right:1px solid #e5ebf2;}
[data-testid="stSidebar"] .block-container {padding-top:2.4rem;}
[data-testid="stSidebar"] h2 {font-size:1.15rem;}
[data-testid="stSidebar"] label {font-weight:600; color:#243d51;}
[data-testid="stSidebar"] [data-baseweb="tag"] {background-color:#dbeafe!important; color:#174970!important; border-radius:6px!important;}
[data-testid="stSidebar"] [data-baseweb="tag"] span {color:#174970!important;}
[data-testid="stSidebar"] button[kind="secondary"] {border-radius:11px; border-color:#d6e1eb; background:white;}
h1,h2,h3 {font-family:'Manrope',sans-serif; letter-spacing:-.04em; color:#172d40;}
h2 {font-size:1.5rem!important;}
[data-testid="stMetric"] {background:#fff; border:1px solid #e2eaf1; border-radius:17px; padding:22px 23px 18px; box-shadow:0 8px 22px rgba(20,45,68,.035);}
[data-testid="stMetricLabel"] {font-size:.83rem; color:#6b7d8e; font-weight:600;}
[data-testid="stMetricValue"] {color:#142f42; font-family:'Manrope',sans-serif; letter-spacing:-.045em; font-weight:750;}
[data-testid="stMetricDelta"] {color:#157c76;}
.hero {background:linear-gradient(112deg,#102e42 0%,#173f52 58%,#126c6d 100%); color:white; border-radius:24px; padding:37px 43px 33px; margin:0 0 28px; box-shadow:0 15px 36px rgba(13,48,64,.13); position:relative; overflow:hidden;}
.hero:after {content:'';position:absolute;width:310px;height:310px;right:-115px;top:-150px;border:60px solid rgba(255,255,255,.045);border-radius:50%;}
.hero-kicker {letter-spacing:.19em; font-size:.71rem; font-weight:800; color:#a8e5df; margin-bottom:13px;}
.hero-title {font-family:'Manrope',sans-serif;font-size:clamp(1.7rem,3.2vw,2.65rem);font-weight:800; letter-spacing:-.045em; line-height:1.14; margin-bottom:10px;color:white;}
.hero-description {color:#d7e8ee; font-size:.98rem;max-width:660px;line-height:1.65;}
.hero-foot {font-size:.76rem;color:#b7d1db;margin-top:23px;}
.section-label {font-size:.7rem;letter-spacing:.15em;font-weight:800;color:#15867e;margin-top:36px;margin-bottom:5px;}
.section-heading {font-size:1.48rem;font-family:'Manrope',sans-serif;font-weight:800;color:#183246;letter-spacing:-.035em;margin-bottom:6px;}
.section-desc {font-size:.87rem;color:#6f8293;margin-bottom:18px;line-height:1.55;}
.insight-card {background:#fff;border:1px solid #e2eaf1;border-radius:16px;padding:20px 22px;min-height:135px;box-shadow:0 6px 16px rgba(20,45,68,.03);}
.insight-label {color:#16867d;font-weight:800;letter-spacing:.08em;text-transform:uppercase;font-size:.7rem;margin-bottom:9px;}
.insight-value {font-size:1.5rem;font-family:'Manrope',sans-serif;font-weight:800;color:#193448;letter-spacing:-.04em;}
.insight-desc {font-size:.82rem;color:#667b8c;line-height:1.6;margin-top:7px;}
.micro-note {font-size:.78rem;color:#738595;line-height:1.6;}
.sidebar-brand {font-size:1.04rem;font-weight:800;letter-spacing:-.025em;color:#17384a;margin:4px 0 3px;}
.sidebar-caption {color:#7b8b97;font-size:.82rem;margin-bottom:22px;}
[data-testid="stHorizontalBlock"] {gap:1rem;}
@media(max-width:900px) {.hero{padding:24px}.hero-title{font-size:1.8rem}.block-container{padding-top:1rem}}
</style>""", unsafe_allow_html=True)

@st.cache_data(ttl=300, show_spinner="Loading Airbnb data…")
def query(sql: str) -> pd.DataFrame:
    conn = pymysql.connect(
        host=os.getenv("MYSQL_HOST", "localhost"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
        user=os.getenv("MYSQL_USER", "root"),
        password=os.getenv("MYSQL_PASSWORD", ""),
        database=os.getenv("MYSQL_DW_DB", "airbnb_dw"),
        connect_timeout=8, cursorclass=pymysql.cursors.DictCursor,
    )
    try:
        with conn.cursor() as cur:
            cur.execute(sql)
            return pd.DataFrame(cur.fetchall())
    finally:
        conn.close()

try:
    listings = query("""SELECT l.borough, l.neighbourhood, p.room_type,
        p.review_score_rating, p.number_of_reviews, a.calendar_nights,
        a.available_nights, a.avg_price_usd
        FROM agg_listing_summary a
        JOIN dim_location l ON a.location_key=l.location_key
        JOIN dim_property p ON a.property_key=p.property_key""")
    monthly = query("""SELECT m.month_label, l.borough, l.neighbourhood, m.room_type,
        m.listing_nights, m.available_nights
        FROM agg_location_month m JOIN dim_location l ON m.location_key=l.location_key""")
    peers = query("""SELECT l.borough, l.neighbourhood, b.room_type, b.listings,
        b.priced_listings, b.price_p25_usd, b.price_median_usd, b.price_p75_usd,
        b.avg_review_score, b.calendar_nights, b.available_nights
        FROM agg_peer_benchmark b JOIN dim_location l ON b.location_key=l.location_key""")
except Exception as exc:
    st.error("Unable to connect to the Airbnb MySQL warehouse.")
    st.info("Check the local `.env` file and verify that `airbnb_dw` was imported. See `app/README.md`.")
    with st.expander("Technical details"):
        # Database connection errors can contain hostnames/usernames; never show credentials.
        st.write(type(exc).__name__)
    st.stop()

if any(x.empty for x in (listings, monthly, peers)):
    st.error("Warehouse aggregate tables are empty. Verify the SQL import.")
    st.stop()

for df in (listings, peers):
    for col in ("avg_price_usd", "review_score_rating", "price_p25_usd", "price_median_usd", "price_p75_usd", "avg_review_score"):
        if col in df:
            df[col] = pd.to_numeric(df[col], errors="coerce")
for df in (listings, monthly, peers):
    for col in ("calendar_nights", "available_nights", "listing_nights", "listings", "priced_listings"):
        if col in df:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)

boroughs = sorted(listings.borough.dropna().unique().tolist())
rooms = sorted(listings.room_type.dropna().unique().tolist())

def reset_filters():
    st.session_state["selected_boroughs"] = boroughs
    st.session_state["selected_rooms"] = rooms

with st.sidebar:
    st.markdown('<div class="sidebar-brand">◈ &nbsp; NYC Market Intelligence</div>', unsafe_allow_html=True)
    st.markdown('<div class="sidebar-caption">Explore Airbnb listings and pricing</div>', unsafe_allow_html=True)
    st.markdown("#### Market filters")
    selected_boroughs = st.multiselect("Borough", boroughs, default=boroughs, key="selected_boroughs")
    selected_rooms = st.multiselect("Room type", rooms, default=rooms, key="selected_rooms")
    st.button("↺  Reset filters", use_container_width=True, on_click=reset_filters)
    st.divider()
    st.caption("**DATA SOURCE**")
    st.caption("Inside Airbnb · New York City")
    st.caption("Snapshot: September 14, 2026")
    st.caption("Warehouse: `airbnb_dw`")

st.markdown("""<div class="hero">
<div class="hero-kicker">NEW YORK CITY &nbsp; / &nbsp; MARKET ANALYTICS</div>
<div class="hero-title">Better decisions start<br>with better market data.</div>
<div class="hero-description">Explore nightly listing price benchmarks, discover neighbourhood patterns, and understand where Airbnb inventory is available.</div>
<div class="hero-foot">◉ &nbsp; NYC MARKET SNAPSHOT &nbsp;&nbsp; • &nbsp;&nbsp; SEPTEMBER 2026 &nbsp;&nbsp; • &nbsp;&nbsp; LIVE MYSQL ANALYTICS</div>
</div>""", unsafe_allow_html=True)

if not selected_boroughs or not selected_rooms:
    st.info("Select at least one borough and room type from the sidebar.")
    st.stop()

f = listings[listings.borough.isin(selected_boroughs) & listings.room_type.isin(selected_rooms)].copy()
m = monthly[monthly.borough.isin(selected_boroughs) & monthly.room_type.isin(selected_rooms)].copy()
p = peers[peers.borough.isin(selected_boroughs) & peers.room_type.isin(selected_rooms)].copy()
if f.empty:
    st.warning("No listings match the current filters.")
    st.stop()

priced = f.loc[f.avg_price_usd.between(10, 5000), "avg_price_usd"]
total_nights = f.calendar_nights.sum()
availability_pct = 100 * f.available_nights.sum() / total_nights if total_nights else float("nan")
reviewed = f.loc[f.number_of_reviews.fillna(0).gt(0), "review_score_rating"].dropna()

st.markdown('<div class="section-label">01 / MARKET OVERVIEW</div>',unsafe_allow_html=True)
st.markdown('<div class="section-heading">Your market at a glance</div>',unsafe_allow_html=True)
st.markdown(f'<div class="section-desc">{len(selected_boroughs)} borough(s) selected &nbsp;·&nbsp; {len(selected_rooms)} room type(s) &nbsp;·&nbsp; {len(priced):,} listings with usable price</div>',unsafe_allow_html=True)
cols = st.columns(4)
cols[0].metric("TOTAL LISTINGS", f"{len(f):,}")
cols[1].metric("MEDIAN LISTING PRICE", f"${priced.median():,.0f}" if not priced.empty else "N/A")
cols[2].metric("CALENDAR AVAILABILITY", f"{availability_pct:.1f}%" if total_nights else "N/A")
cols[3].metric("AVG. REVIEW SCORE", f"{reviewed.mean():.2f} / 5" if not reviewed.empty else "N/A")

st.markdown('<div class="section-label">02 / PRICING INTELLIGENCE</div>',unsafe_allow_html=True)
st.markdown('<div class="section-heading">What do similar listings cost?</div>',unsafe_allow_html=True)
st.markdown('<div class="section-desc">Most common neighbourhood–room-type peer groups, ranked by listing count. Bars represent each group’s median listing price.</div>',unsafe_allow_html=True)

valid_p = p[p.price_median_usd.between(10,5000)].copy()
if not valid_p.empty:
    top_count = st.segmented_control("Show", options=["Top 8", "Top 12"], default="Top 8", key="benchmark_display")
    top_n = 12 if top_count == "Top 12" else 8
    price_groups = valid_p.nlargest(top_n, "listings").copy()
    price_groups["group"] = price_groups.apply(lambda r: f"{r['neighbourhood']} · {r['room_type']}", axis=1)
    price_groups = price_groups.sort_values("price_median_usd",ascending=False)
    price_chart = alt.Chart(price_groups).mark_bar(cornerRadiusEnd=6,size=23,color="#168d87").encode(
        x=alt.X("price_median_usd:Q",title="Median listing price (USD)",axis=alt.Axis(format="$,.0f",grid=True,gridColor="#e8eef4",labelColor="#708296",titleColor="#708296")),
        y=alt.Y("group:N",title=None,sort=price_groups["group"].tolist(),axis=alt.Axis(labelLimit=360,labelFontSize=12,labelColor="#284155",ticks=False,domain=False)),
        tooltip=[alt.Tooltip("borough:N",title="Borough"),alt.Tooltip("neighbourhood:N",title="Neighbourhood"),alt.Tooltip("room_type:N",title="Room type"),alt.Tooltip("listings:Q",title="Listings",format=","),alt.Tooltip("price_median_usd:Q",title="Median price",format="$.0f")],
    ).properties(height=max(330,top_n*42),background="transparent").configure_view(stroke=None)
    st.altair_chart(price_chart,use_container_width=True)
else:
    st.info("No valid price benchmarks in this selection.")

st.markdown('<div class="section-label">03 / AVAILABILITY TRENDS</div>',unsafe_allow_html=True)
st.markdown('<div class="section-heading">When is inventory available?</div>',unsafe_allow_html=True)
st.markdown('<div class="section-desc">Percentage of calendar nights open for booking. Availability does not equal occupancy or confirmed reservations.</div>',unsafe_allow_html=True)

if not m.empty:
    trends=m.groupby("month_label",as_index=False)[["listing_nights","available_nights"]].sum()
    trends["availability_pct"]=100*trends.available_nights/trends.listing_nights.replace(0,float("nan"))
    trend_base=alt.Chart(trends).encode(
        x=alt.X("month_label:O",title=None,axis=alt.Axis(labelAngle=-35,labelColor="#6a7f90",domain=False,ticks=False)),
        y=alt.Y("availability_pct:Q",title="Available calendar nights (%)",scale=alt.Scale(domain=[0,100]),axis=alt.Axis(grid=True,gridColor="#e8eef4",domain=False,labelColor="#6a7f90",titleColor="#6a7f90")),
        tooltip=[alt.Tooltip("month_label:O",title="Month"),alt.Tooltip("availability_pct:Q",title="Availability",format=".1f")],
    )
    area=trend_base.mark_area(opacity=.10,color="#0d9488")
    line=trend_base.mark_line(strokeWidth=3.5,color="#0d9488",point=alt.OverlayMarkDef(filled=True,color="#0d9488",size=75))
    st.altair_chart((area+line).properties(height=290,background="transparent").configure_view(stroke=None),use_container_width=True)

if len(selected_boroughs)==1:
    comparison=f.groupby("room_type",as_index=False)[["calendar_nights","available_nights"]].sum()
    group_col="room_type"
    heading=f"Room-type availability in {selected_boroughs[0]}"
    desc="Compare different room types within the selected borough."
else:
    comparison=f.groupby("borough",as_index=False)[["calendar_nights","available_nights"]].sum()
    group_col="borough"
    heading="Where is inventory most available?"
    desc="Compare availability across the selected New York City boroughs."
comparison["availability_pct"] = 100*comparison.available_nights/comparison.calendar_nights.replace(0,float("nan"))
st.markdown('<div class="section-label">04 / LOCATION COMPARISON</div>',unsafe_allow_html=True)
st.markdown(f'<div class="section-heading">{html.escape(heading)}</div>',unsafe_allow_html=True)
st.markdown(f'<div class="section-desc">{html.escape(desc)}</div>',unsafe_allow_html=True)
compare_chart=alt.Chart(comparison).mark_bar(cornerRadiusEnd=6,size=26,color="#55778d").encode(
    x=alt.X("availability_pct:Q",title="Available calendar nights (%)",scale=alt.Scale(domain=[0,100]),axis=alt.Axis(grid=True,gridColor="#e8eef4",labelColor="#6a7f90",titleColor="#6a7f90")),
    y=alt.Y(f"{group_col}:N",title=None,sort="-x",axis=alt.Axis(labelFontSize=12,labelColor="#284155",domain=False,ticks=False,labelLimit=260)),
    tooltip=[alt.Tooltip(f"{group_col}:N",title="Group"),alt.Tooltip("availability_pct:Q",title="Availability",format=".1f")],
).properties(height=max(185,53*len(comparison)),background="transparent").configure_view(stroke=None)
st.altair_chart(compare_chart,use_container_width=True)

st.markdown('<div class="section-label">05 / TAKEAWAYS</div>',unsafe_allow_html=True)
st.markdown('<div class="section-heading">What stands out?</div>',unsafe_allow_html=True)
st.markdown('<div class="section-desc">A quick reading of the selected market segment, calculated from the warehouse aggregates.</div>',unsafe_allow_html=True)
if not comparison.empty:
    hi=comparison.loc[comparison.availability_pct.idxmax()]
    lo=comparison.loc[comparison.availability_pct.idxmin()]
    c1,c2,c3=st.columns(3)
    with c1:
        st.markdown(f'<div class="insight-card"><div class="insight-label">Highest availability</div><div class="insight-value">{hi.availability_pct:.1f}%</div><div class="insight-desc">{html.escape(str(hi[group_col]))} has the highest share of open nights in this selection.</div></div>',unsafe_allow_html=True)
    with c2:
        st.markdown(f'<div class="insight-card"><div class="insight-label">Lowest availability</div><div class="insight-value">{lo.availability_pct:.1f}%</div><div class="insight-desc">{html.escape(str(lo[group_col]))} has the lowest share of open nights in this selection.</div></div>',unsafe_allow_html=True)
    with c3:
        st.markdown(f'<div class="insight-card"><div class="insight-label">Usable price coverage</div><div class="insight-value">{len(priced)/len(f)*100:.1f}%</div><div class="insight-desc">Share of selected listings with a usable snapshot price of $10–$5,000.</div></div>',unsafe_allow_html=True)

st.write("")
st.caption("**Methodology:** Prices are listing-level snapshot values, not date-specific rates. Missing or out-of-range prices are excluded. Unavailable calendar nights can be booked **or blocked** by hosts; these charts do not measure occupancy. The September 2026 scrape includes future calendar dates through September 2027.")
