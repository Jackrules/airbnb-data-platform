"""
Retrieve the guest reviews most relevant to a question, optionally filtered by area and room type.
"""
import json
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import facets_path, get_collection  # noqa: E402


@dataclass
class Hit:
    text: str
    listing_id: int
    listing_name: str
    neighbourhood: str
    borough: str
    room_type: str
    review_date: str
    price_usd: float
    rating: float
    similarity: float  # cosine similarity, 1 = identical meaning

    @property
    def url(self) -> str:
        return f"https://www.airbnb.com/rooms/{self.listing_id}"


def load_facets() -> dict:
    path = facets_path()
    return json.loads(path.read_text()) if path.exists() else {"boroughs": {}, "room_types": []}


def _where(borough=None, neighbourhood=None, room_type=None, min_year=None):
    clauses = []
    if neighbourhood:
        clauses.append({"neighbourhood": neighbourhood})
    elif borough:
        clauses.append({"borough": borough})
    if room_type:
        clauses.append({"room_type": room_type})
    if min_year:
        clauses.append({"year": {"$gte": int(min_year)}})
    if not clauses:
        return None
    return clauses[0] if len(clauses) == 1 else {"$and": clauses}


class ReviewRetriever:
    def __init__(self, embedding_fn=None):
        self.collection = get_collection(create=False, embedding_fn=embedding_fn)

    def count(self) -> int:
        return self.collection.count()

    def search(self, question: str, k: int = 8, per_listing: int = 2, borough=None, neighbourhood=None,
               room_type=None, min_year=None) -> list[Hit]:
        """Top k reviews, at most per_listing from any one listing so answers reflect many places."""
        res = self.collection.query(query_texts=[question], n_results=k * 4,
                                    where=_where(borough, neighbourhood, room_type, min_year),
                                    include=["documents", "metadatas", "distances"])
        hits, per = [], {}
        for doc, meta, dist in zip(res["documents"][0], res["metadatas"][0], res["distances"][0]):
            lid = meta["listing_id"]
            if per.get(lid, 0) >= per_listing:
                continue
            per[lid] = per.get(lid, 0) + 1
            hits.append(Hit(text=doc, listing_id=lid, listing_name=meta.get("listing_name", ""),
                            neighbourhood=meta.get("neighbourhood", ""), borough=meta.get("borough", ""),
                            room_type=meta.get("room_type", ""), review_date=meta.get("review_date", ""),
                            price_usd=meta.get("price_usd", -1.0), rating=meta.get("rating", -1.0),
                            similarity=round(1 - dist, 3)))
            if len(hits) == k:
                break
        return hits
