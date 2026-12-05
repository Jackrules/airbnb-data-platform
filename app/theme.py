"""
Shared look for the app's pages, matching the market dashboard (app/app.py): DM Sans / Manrope
fonts, light canvas, white metric cards, the dark-teal hero banner and numbered section headings.

app.py keeps its own CSS; this module gives the review chatbot and housing pages the same style.
"""
import html

import streamlit as st

TEAL = "#0d9488"
INK = "#172d40"
MUTED = "#63778b"

_CSS = """<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700;800&family=Manrope:wght@400;500;600;700;800&display=swap');
html, body, [class*="css"], [data-testid="stApp"] {font-family:'DM Sans',sans-serif;}
[data-testid="stAppViewContainer"] {background:#f7f9fc;}
.block-container {padding-top:1.6rem; padding-bottom:3rem; max-width:1320px;}
h1,h2,h3 {font-family:'Manrope',sans-serif; letter-spacing:-.04em; color:#172d40;}
[data-testid="stMetric"] {background:#fff; border:1px solid #e2eaf1; border-radius:17px; padding:18px 20px 14px; box-shadow:0 8px 22px rgba(20,45,68,.035);}
[data-testid="stMetricLabel"] {font-size:.83rem; color:#6b7d8e; font-weight:600;}
[data-testid="stMetricValue"] {color:#142f42; font-family:'Manrope',sans-serif; letter-spacing:-.045em; font-weight:750;}
.hero {background:linear-gradient(112deg,#102e42 0%,#173f52 58%,#126c6d 100%); color:white; border-radius:24px; padding:32px 40px 28px; margin:0 0 24px; box-shadow:0 15px 36px rgba(13,48,64,.13); position:relative; overflow:hidden;}
.hero:after {content:'';position:absolute;width:310px;height:310px;right:-115px;top:-150px;border:60px solid rgba(255,255,255,.045);border-radius:50%;}
.hero-kicker {letter-spacing:.19em; font-size:.71rem; font-weight:800; color:#a8e5df; margin-bottom:12px;}
.hero-title {font-family:'Manrope',sans-serif;font-size:clamp(1.6rem,3vw,2.4rem);font-weight:800; letter-spacing:-.045em; line-height:1.14; margin-bottom:10px;color:white;}
.hero-description {color:#d7e8ee; font-size:.98rem;max-width:760px;line-height:1.65;}
.hero-foot {font-size:.76rem;color:#b7d1db;margin-top:20px;}
.section-label {font-size:.7rem;letter-spacing:.15em;font-weight:800;color:#15867e;margin-top:30px;margin-bottom:5px;}
.section-heading {font-size:1.4rem;font-family:'Manrope',sans-serif;font-weight:800;color:#183246;letter-spacing:-.035em;margin-bottom:6px;}
.section-desc {font-size:.87rem;color:#6f8293;margin-bottom:16px;line-height:1.55;}
.stTabs [data-baseweb="tab-list"] {gap:6px;}
.stTabs [aria-selected="true"] {color:#0d6f69 !important;}
@media(max-width:900px) {.hero{padding:22px}.hero-title{font-size:1.7rem}}
</style>"""


def apply() -> None:
    st.markdown(_CSS, unsafe_allow_html=True)


def hero(kicker: str, title: str, description: str, foot: str = "") -> None:
    st.markdown(
        f'<div class="hero"><div class="hero-kicker">{html.escape(kicker)}</div>'
        f'<div class="hero-title">{html.escape(title)}</div>'
        f'<div class="hero-description">{html.escape(description)}</div>'
        + (f'<div class="hero-foot">{html.escape(foot)}</div>' if foot else "")
        + "</div>",
        unsafe_allow_html=True,
    )


def section(label: str, heading: str, description: str = "") -> None:
    st.markdown(f'<div class="section-label">{html.escape(label)}</div>', unsafe_allow_html=True)
    st.markdown(f'<div class="section-heading">{html.escape(heading)}</div>', unsafe_allow_html=True)
    if description:
        st.markdown(f'<div class="section-desc">{html.escape(description)}</div>', unsafe_allow_html=True)
