"""
Shared settings for the review RAG: where the vector store lives, which embedding model to use.

Settings come from environment variables or the repo's .env (same file the ETL uses):
    CHROMA_DIR         vector store folder (default data/chroma_db, git-ignored like all of data/)
    RAG_COLLECTION     collection name (default airbnb_reviews)
    ANTHROPIC_API_KEY  enables written answers; without it the chatbot shows the retrieved reviews
    ANTHROPIC_MODEL    default claude-haiku-5-5
"""
import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def load_env(path: Path = REPO_ROOT / ".env") -> None:
    """Read KEY=VALUE lines from .env into os.environ (real environment variables win)."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def settings() -> dict:
    load_env()
    return {
        "chroma_dir": os.environ.get("CHROMA_DIR", str(REPO_ROOT / "data" / "chroma_db")),
        "collection": os.environ.get("RAG_COLLECTION", "airbnb_reviews"),
        "anthropic_model": os.environ.get("ANTHROPIC_MODEL", "claude-haiku-5-5"),
    }


def embedding_function():
    """
    all-MiniLM-L6-v2 (384 dimensions) run through ONNX Runtime, bundled with chromadb: no PyTorch
    needed, and the same function is used to index and to query. The model (~80 MB) downloads on
    first use into ~/.cache/chroma.
    """
    from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2

    return ONNXMiniLM_L6_V2(preferred_providers=["CPUExecutionProvider"])


def get_collection(create: bool = False, embedding_fn=None):
    import chromadb

    cfg = settings()
    client = chromadb.PersistentClient(path=cfg["chroma_dir"])
    ef = embedding_fn or embedding_function()
    if create:
        return client.get_or_create_collection(cfg["collection"], embedding_function=ef,
                                               metadata={"hnsw:space": "cosine"})
    return client.get_collection(cfg["collection"], embedding_function=ef)


def facets_path() -> Path:
    return Path(settings()["chroma_dir"]) / "facets.json"
