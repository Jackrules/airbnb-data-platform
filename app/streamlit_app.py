"""
Entry point for the Streamlit app. Each page is a module with a render() function; add the
dashboard pages here as they are built.

    streamlit run app/streamlit_app.py
"""
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
import housing_market  # noqa: E402
import review_chatbot  # noqa: E402

st.set_page_config(page_title="Airbnb NYC analytics", layout="wide")

pages = [
    st.Page(review_chatbot.render, title="Review chatbot", url_path="reviews", default=True),
    st.Page(housing_market.render, title="Housing market", url_path="housing"),
]
st.navigation(pages).run()
