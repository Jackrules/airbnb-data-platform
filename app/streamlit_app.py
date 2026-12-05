"""
Airbnb NYC analytics: one Streamlit app with three pages.

    Market dashboard   app/app.py              Aibar: pricing, availability, peer benchmarks (MySQL airbnb_dw)
    Review chatbot     app/review_chatbot.py   Bowen: RAG over guest reviews (ChromaDB + Claude)
    Housing market     app/housing_market.py   Zillow metro housing context

Run from the repository root:
    python -m pip install -r app/requirements.txt -r rag/requirements.txt
    python -m streamlit run app/streamlit_app.py

app.py still runs on its own (python -m streamlit run app/app.py). Each page loads its own data,
so a missing source (no MySQL, no review index) only affects that page.
"""
import sys
from pathlib import Path

import streamlit as st

APP_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(APP_DIR))
import housing_market  # noqa: E402
import review_chatbot  # noqa: E402

st.set_page_config(page_title="NYC Market Intelligence | Airbnb", page_icon="🏙️", layout="wide",
                   initial_sidebar_state="expanded")

pages = {
    "dashboard": st.Page(str(APP_DIR / "app.py"), title="Market dashboard", icon=":material/monitoring:",
                         url_path="dashboard", default=True),
    "reviews": st.Page(review_chatbot.render, title="Review chatbot", icon=":material/forum:",
                       url_path="reviews"),
    "housing": st.Page(housing_market.render, title="Housing market", icon=":material/home_work:",
                       url_path="housing"),
}
# Room for the top navigation bar above each page's hero banner (more specific than the pages' own
# .block-container rule, so it applies on every page without editing them).
st.markdown("<style>[data-testid='stMain'] .block-container{padding-top:4.6rem;}</style>",
            unsafe_allow_html=True)

st.navigation(list(pages.values()), position="top").run()
