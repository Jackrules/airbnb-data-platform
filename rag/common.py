"""
Shared settings for the review RAG: where the vector store lives, which embedding model to use.

Settings come from environment variables or the repo's .env (same file the ETL uses):
    CHROMA_DIR         vector store folder (default data/chroma_db, git-ignored like all of data/)
    RAG_COLLECTION     collection name (default airbnb_reviews)
    ANTHROPIC_API_KEY  enables written answers; without it the chatbot shows the retrieved reviews
    ANTHROPIC_MODEL    default claude-haiku-5-5
    RAG_MAX_TOKENS     cut reviews to this many tokens when embedding (default 256)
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

    chromadb's version pads every text to 256 tokens and runs on one thread. Reviews average well
    under 100 tokens, so this subclass pads each batch only to its longest text and uses every
    CPU thread. Vectors are the same (padding is masked out of attention and of the mean pooling);
    only the speed differs.
    """
    import os
    from functools import cached_property

    import numpy as np
    from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2

    # RAG_MAX_TOKENS: longer texts are cut to this many tokens. 256 matches chromadb; 128 (the
    # length the model was trained on) is about twice as fast on long reviews.
    max_tokens = int(os.environ.get("RAG_MAX_TOKENS", "256"))

    class FastMiniLM(ONNXMiniLM_L6_V2):
        @cached_property
        def tokenizer(self):
            tok = ONNXMiniLM_L6_V2.tokenizer.func(self)
            tok.enable_truncation(max_length=max_tokens)
            tok.enable_padding(pad_id=0, pad_token="[PAD]")  # pad to the longest text in the batch
            return tok

        @cached_property
        def model(self):
            so = self.ort.SessionOptions()
            so.log_severity_level = 3
            so.graph_optimization_level = self.ort.GraphOptimizationLevel.ORT_ENABLE_ALL
            so.intra_op_num_threads = os.cpu_count() or 1
            return self.ort.InferenceSession(
                os.path.join(self.DOWNLOAD_PATH, self.EXTRACTED_FOLDER_NAME, "model.onnx"),
                providers=["CPUExecutionProvider"], sess_options=so)

        def _forward(self, documents, batch_size: int = 64):
            out = []
            for i in range(0, len(documents), batch_size):
                enc = self.tokenizer.encode_batch(list(documents[i:i + batch_size]))
                ids = np.array([e.ids for e in enc], dtype=np.int64)
                mask = np.array([e.attention_mask for e in enc], dtype=np.int64)
                hidden = self.model.run(None, {"input_ids": ids, "attention_mask": mask,
                                               "token_type_ids": np.zeros_like(ids)})[0]
                m = mask[..., None].astype(np.float32)
                pooled = (hidden * m).sum(1) / np.clip(m.sum(1), 1e-9, None)
                out.append(self._normalize(pooled).astype(np.float32))
            return np.concatenate(out)

    return FastMiniLM(preferred_providers=["CPUExecutionProvider"])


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
