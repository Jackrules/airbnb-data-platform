"""
Review chatbot page: ask what guests say about listings, answered from retrieved reviews.

Needs the vector store built by rag/build_index.py. Written answers need an LLM (see rag/answer.py:
ANTHROPIC_API_KEY, or LLM_PROVIDER=bedrock on AWS); without one the page shows the most relevant
reviews and their common phrases, and says so.

    python -m streamlit run app/streamlit_app.py     (as one page of the app)
    python -m streamlit run app/review_chatbot.py    (this page alone)
"""
import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "rag"))
sys.path.insert(0, str(ROOT / "app"))
import theme  # noqa: E402
from answer import answer, mode  # noqa: E402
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
    theme.apply()
    load_env()
    facets = load_facets()
    years = (f"{facets['date_range'][0][:4]}–{facets['date_range'][1][:4]}" if facets.get("date_range") else "")
    theme.hero("NEW YORK CITY  /  GUEST REVIEW ASSISTANT",
               "What are guests saying?",
               "Ask a question about Airbnb stays in New York City. The assistant finds the most relevant "
               "guest reviews and answers from them, citing each review it uses.",
               "INSIDE AIRBNB REVIEWS" + (f"  •  {years}" if years else "") + "  •  CHROMADB SEMANTIC SEARCH")
    try:
        retriever = get_retriever()
    except Exception as exc:
        st.error(f"The review index is not available ({type(exc).__name__}). Build it with "
                 "`python rag/build_index.py` (see the README, 'Review chatbot').")
        return

    cfg = mode()
    c_info, c_mode = st.columns([3, 2])
    c_info.caption(f"Searching **{retriever.count():,}** guest reviews from "
                   f"{sum(len(v) for v in facets.get('boroughs', {}).values()):,} neighbourhoods.")
    if cfg["provider"] == "none":
        c_mode.caption(":material/info: **Answer mode:** retrieval only. No LLM is configured, so the page "
                       "lists the matching reviews instead of writing an answer.")
    else:
        c_mode.caption(f":material/check_circle: **Answer mode:** {cfg['label']}")

    theme.section("01 / ASK", "Filter, then ask",
                  "Filters narrow the search to one area or room type before the reviews are ranked.")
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
        if col.button(q, key=f"ex_{q}", width="stretch", help=q):
            clicked = q
    if st.session_state.rag_history and st.button("Clear conversation", icon=":material/delete_sweep:"):
        st.session_state.rag_history = []
        st.rerun()

    for turn in st.session_state.rag_history:
        _show_turn(turn)

    question = st.chat_input("Ask about cleanliness, noise, the host, transport...") or clicked
    if question:
        filters = {"borough": None if borough == "All" else borough,
                   "neighbourhood": None if neighbourhood == "All" else neighbourhood,
                   "room_type": None if room_type == "All" else room_type}
        with st.spinner("Searching reviews and writing the answer"):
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
        if res["mode"] in ("anthropic", "bedrock"):
            st.caption(f"Written by {res['model']} from the {len(turn['hits'])} reviews below"
                       + (f"; cites {', '.join(f'[{c}]' for c in res['cited'])}" if res["cited"] else "")
                       + ".")
        if res.get("bad_citations"):
            st.warning("The answer cites " + ", ".join(f"[{c}]" for c in res["bad_citations"])
                       + ", which match no retrieved review. Treat those statements as unsupported.")
        if res.get("note"):
            st.caption(res["note"])
        if turn["hits"]:
            with st.expander(f"Sources: {len(turn['hits'])} reviews", expanded=res["mode"] == "retrieval-only"):
                for i, h in enumerate(turn["hits"], 1):
                    price = f" · ${h.price_usd:,.0f}/night" if h.price_usd and h.price_usd > 0 else ""
                    tag = " · **cited**" if i in res.get("cited", []) else ""
                    st.markdown(f"**[{i}]** [{h.listing_name or 'Listing ' + str(h.listing_id)}]({h.url}) · "
                                f"{h.room_type}, {h.neighbourhood}, {h.borough}{price} · {h.review_date} · "
                                f"similarity {h.similarity:.2f}{tag}")
                    st.markdown(f"> {h.text}")


if __name__ == "__main__":
    st.set_page_config(page_title="Review chatbot", layout="wide")
    render()
