"""
Review chatbot page: ask what guests say about listings, answered from retrieved reviews.

Needs the vector store built by rag/build_index.py. Written answers need ANTHROPIC_API_KEY in
.env; without it the page shows the most relevant reviews and common phrases.

    streamlit run app/streamlit_app.py      (as one page of the app)
"""
import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "rag"))
from answer import answer  # noqa: E402
from common import load_env  # noqa: E402
from retriever import ReviewRetriever, load_facets  # noqa: E402

EXAMPLES = [
    "What do guests commonly mention about cleanliness?",
    "What are frequent complaints about noise?",
    "Is it easy to get to Manhattan by subway?",
    "What do guests say about check-in and communication with the host?",
]


@st.cache_resource(show_spinner="Loading the review index")
def get_retriever():
    load_env()
    return ReviewRetriever()


def render() -> None:
    st.title("Ask the guest reviews")
    try:
        retriever = get_retriever()
    except Exception as exc:
        st.error(f"The review index is not available ({type(exc).__name__}). Build it with "
                 "`python rag/build_index.py`.")
        return
    facets = load_facets()
    st.caption(f"Answers come from {retriever.count():,} New York City guest reviews"
               + (f" written {facets['date_range'][0][:4]} to {facets['date_range'][1][:4]}"
                  if facets.get("date_range") else "")
               + " (Inside Airbnb). Each answer cites the reviews it used.")

    c1, c2, c3 = st.columns(3)
    boroughs = sorted(facets.get("boroughs", {}))
    borough = c1.selectbox("Borough", ["All"] + boroughs, key="rag_borough")
    hoods = facets["boroughs"].get(borough, []) if borough != "All" else []
    neighbourhood = c2.selectbox("Neighbourhood", ["All"] + hoods, key="rag_hood", disabled=not hoods)
    room_type = c3.selectbox("Room type", ["All"] + facets.get("room_types", []), key="rag_room")

    st.session_state.setdefault("rag_history", [])
    cols = st.columns(len(EXAMPLES))
    clicked = None
    for col, q in zip(cols, EXAMPLES):
        if col.button(q, key=f"ex_{q}", width="stretch"):
            clicked = q

    for turn in st.session_state.rag_history:
        _show_turn(turn)

    question = st.chat_input("Ask about cleanliness, noise, the host, transport...") or clicked
    if question:
        filters = {"borough": None if borough == "All" else borough,
                   "neighbourhood": None if neighbourhood == "All" else neighbourhood,
                   "room_type": None if room_type == "All" else room_type}
        with st.spinner("Searching reviews"):
            hits = retriever.search(question, k=8, **filters)
            result = answer(question, hits)
        scope = ", ".join(v for v in filters.values() if v) or "all of New York City"
        turn = {"question": question, "scope": scope, "result": result, "hits": hits}
        st.session_state.rag_history.append(turn)
        _show_turn(turn)


def _show_turn(turn: dict) -> None:
    with st.chat_message("user"):
        st.markdown(f"{turn['question']}  \n:gray[*{turn['scope']}*]")
    with st.chat_message("assistant"):
        res = turn["result"]
        st.markdown(res["text"])
        if res.get("note"):
            st.caption(res["note"])
        if turn["hits"]:
            with st.expander(f"Sources: {len(turn['hits'])} reviews", expanded=res["mode"] != "claude"):
                for i, h in enumerate(turn["hits"], 1):
                    price = f" · ${h.price_usd:,.0f}/night" if h.price_usd and h.price_usd > 0 else ""
                    st.markdown(f"**[{i}]** [{h.listing_name or 'Listing ' + str(h.listing_id)}]({h.url}) · "
                                f"{h.room_type}, {h.neighbourhood}{price} · {h.review_date} · "
                                f"match {h.similarity:.2f}")
                    st.markdown(f"> {h.text}")


if __name__ == "__main__":
    st.set_page_config(page_title="Review chatbot", layout="wide")
    render()
