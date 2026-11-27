"""Embed extraction verbatims with a multilingual sentence-transformer.

Default model is `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`
because fastembed supports it (ONNX, no torch, ~220 MB quantized), which keeps
runtime and corpus vectors in the same space on Render. `intfloat/multilingual-e5-small`
is *not* in fastembed's supported list, so it would break the runtime/corpus match.

Backends, in order of preference:
  sentence-transformers (offline prep) -> fastembed (ONNX, runtime) -> hashed TF-IDF.
The hashed fallback exists so fixtures and cold environments can still exercise
the pipeline; its backend name is recorded in meta.json so results are honest.
"""

from __future__ import annotations

import hashlib
import math
import re
from pathlib import Path
from typing import Iterable, Literal

from discovery_engine.config import (
    EMBEDDINGS_DIR,
    EMBEDDINGS_IDS_PATH,
    EMBEDDINGS_JSONL_PATH,
    EMBEDDINGS_META_PATH,
    EMBEDDINGS_NPY_PATH,
    EXTRACTIONS_PATH,
    Settings,
    get_settings,
)
from discovery_engine.io_utils import read_jsonl, write_json, write_jsonl

HASH_DIM = 384
_TOKEN_RE = re.compile(r"[a-z0-9']+")


def _normalize(vector: list[float]) -> list[float]:
    norm = math.sqrt(sum(value * value for value in vector))
    if norm == 0:
        return vector
    return [value / norm for value in vector]


def _token_bucket(token: str) -> tuple[int, float]:
    digest = hashlib.sha256(token.encode("utf-8")).digest()
    index = int.from_bytes(digest[:4], "big") % HASH_DIM
    sign = 1.0 if digest[4] & 1 else -1.0
    return index, sign


def _hash_embed(texts: Iterable[str], kind: str) -> list[list[float]]:
    """Hashed TF-IDF fallback (deterministic, no downloads).

    IDF downweights corpus-wide tokens so fixture clusters are not one blob.
    """
    tokenized = [_TOKEN_RE.findall(text.lower()) for text in texts]
    document_frequency = [0] * HASH_DIM
    for tokens in tokenized:
        for index in {_token_bucket(token)[0] for token in tokens}:
            document_frequency[index] += 1
    total = max(1, len(tokenized))
    vectors: list[list[float]] = []
    for tokens in tokenized:
        vector = [0.0] * HASH_DIM
        for token in tokens:
            index, sign = _token_bucket(token)
            idf = math.log((1 + total) / (1 + document_frequency[index])) + 1.0
            vector[index] += sign * idf
        vectors.append(_normalize(vector))
    return vectors


def _with_prefix(texts: Iterable[str], kind: str, model_name: str) -> list[str]:
    lower = model_name.lower()
    if "e5" in lower:
        prefix = "query: " if kind == "query" else "passage: "
    elif "bge" in lower and kind == "query":
        prefix = "Represent this sentence for searching relevant passages: "
    else:
        prefix = ""
    return [prefix + text for text in texts]


def _sentence_transformers(texts: list[str], model_name: str, kind: str):
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(model_name)
    vectors = model.encode(
        _with_prefix(texts, kind, model_name),
        normalize_embeddings=True,
        show_progress_bar=False,
    )
    return [list(map(float, row)) for row in vectors]


def _fastembed(texts: list[str], model_name: str, kind: str):
    from fastembed import TextEmbedding

    model = TextEmbedding(model_name=model_name)
    # Small batches: the default (256) OOMs ONNX on large models like e5-large with long verbatims.
    import sys
    import time

    prefixed = _with_prefix(texts, kind, model_name)
    total = len(prefixed)
    out: list[list[float]] = []
    start = time.time()
    chunk = 64
    for i in range(0, total, chunk):
        out.extend(list(map(float, row)) for row in model.embed(prefixed[i : i + chunk], batch_size=16))
        done = len(out)
        elapsed = time.time() - start
        eta = elapsed / done * (total - done)
        print(
            f"[embed] {done}/{total} elapsed={elapsed/60:.1f}m eta={eta/60:.1f}m",
            file=sys.stderr,
            flush=True,
        )
    return out


def _embed(texts: list[str], model_name: str, kind: Literal["passage", "query"], backend: str):
    if not texts:
        return [], "none"
    order = [backend] if backend != "auto" else ["sentence-transformers", "fastembed", "hash"]
    last_error: Exception | None = None
    for candidate in order:
        try:
            if candidate == "hash":
                return _hash_embed(texts, kind), "hash-tfidf"
            if candidate == "sentence-transformers":
                return _sentence_transformers(texts, model_name, kind), "sentence-transformers"
            if candidate == "fastembed":
                return _fastembed(texts, model_name, kind), "fastembed"
            raise ValueError(f"unknown embedding backend {candidate!r}")
        except ImportError as exc:
            last_error = exc
            print(f"[embed] backend {candidate} unavailable ({exc.__class__.__name__})")
        except Exception as exc:  # model download / provider errors
            last_error = exc
            print(f"[embed] backend {candidate} failed: {exc}")
    raise RuntimeError(f"all embedding backends failed: {last_error}")


def _load_verbatims(path: Path = EXTRACTIONS_PATH) -> tuple[list[str], list[str]]:
    if not path.exists():
        raise FileNotFoundError(f"{path} not found; run the extract stage first")
    ids: list[str] = []
    texts: list[str] = []
    for row in read_jsonl(path):
        ids.append(row["record_id"])
        texts.append(row.get("verbatim") or "")
    return ids, texts


def embed_corpus(
    *,
    backend: str = "auto",
    settings: Settings | None = None,
) -> dict:
    settings = settings or get_settings()
    ids, texts = _load_verbatims()
    vectors, used = _embed(texts, settings.embedding_model, "passage", backend)
    EMBEDDINGS_DIR.mkdir(parents=True, exist_ok=True)
    write_jsonl(
        EMBEDDINGS_JSONL_PATH,
        ({"record_id": rid, "vector": vec} for rid, vec in zip(ids, vectors)),
    )
    write_json(EMBEDDINGS_IDS_PATH, ids)
    meta = {
        "backend": used,
        "requested_backend": backend,
        "model": settings.embedding_model if used != "hash-tfidf" else "hash-tfidf",
        "dim": len(vectors[0]) if vectors else 0,
        "count": len(vectors),
    }
    write_json(EMBEDDINGS_META_PATH, meta)

    try:
        import numpy as np

        np.save(EMBEDDINGS_NPY_PATH, np.asarray(vectors, dtype="float32"))
        meta["npy"] = True
        write_json(EMBEDDINGS_META_PATH, meta)
    except ImportError:
        meta["npy"] = False
        write_json(EMBEDDINGS_META_PATH, meta)

    print(f"[embed] backend={used} model={meta['model']} count={meta['count']} dim={meta['dim']}")
    return meta


def embed_queries(texts: list[str], *, backend: str = "auto", settings: Settings | None = None) -> list[list[float]]:
    settings = settings or get_settings()
    vectors, _ = _embed(texts, settings.embedding_model, "query", backend)
    return vectors
