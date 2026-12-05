"""
Ask the review chatbot from the command line (for testing the RAG without Streamlit).

    python rag/ask.py "What do guests say about cleanliness?" --borough Manhattan
    python rag/ask.py "Is it noisy at night?" --neighbourhood Williamsburg --room-type "Private room"
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from answer import answer  # noqa: E402
from common import load_env  # noqa: E402
from retriever import ReviewRetriever  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("question")
    ap.add_argument("--borough")
    ap.add_argument("--neighbourhood")
    ap.add_argument("--room-type")
    ap.add_argument("--k", type=int, default=8)
    args = ap.parse_args()
    load_env()

    hits = ReviewRetriever().search(args.question, k=args.k, borough=args.borough,
                                    neighbourhood=args.neighbourhood, room_type=args.room_type)
    out = answer(args.question, hits)
    print(out["text"])
    if out["note"]:
        print(f"\n({out['note']})")
    print()
    for i, h in enumerate(hits, 1):
        print(f"[{i}] {h.similarity:.2f}  {h.review_date}  {h.room_type}, {h.neighbourhood}  {h.url}")
        print(f"    {h.text[:220]}{'...' if len(h.text) > 220 else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
