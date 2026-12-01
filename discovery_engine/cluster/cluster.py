"""Cluster cached embeddings into themes and produce a committed theme map."""

from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone

from discovery_engine.cluster.embed import _normalize
from discovery_engine.config import (
    CLUSTERS_DIR,
    EMBEDDINGS_META_PATH,
    EMBEDDINGS_JSONL_PATH,
    EXTRACTIONS_PATH,
    THEME_MAP_PATH,
    Settings,
    get_settings,
)
from discovery_engine.io_utils import read_json, read_jsonl, write_json
from discovery_engine.llm.cache import FileCache, cache_key
from discovery_engine.llm.client import build_llm_client
from discovery_engine.llm.errors import LLMError

LABELS_SCHEMA = {
    "type": "object",
    "properties": {
        "labels": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "cluster": {"type": "integer"},
                    "label": {"type": "string"},
                    "distinguishing_feature": {"type": "string"},
                },
                "required": ["cluster", "label", "distinguishing_feature"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["labels"],
    "additionalProperties": False,
}

LABEL_PROMPT = """You name clusters of Urban Company customer comments (reviews, Reddit, YouTube).
You see ALL clusters at once so you can make the names contrast with each other.
For each cluster you get its size, its most common extracted tags and service categories,
and the comments closest to its centre.

Rules:
- Label = 3-6 words naming the specific problem, need or sentiment shared by the comments.
- Every label must be different from every other label and say what sets that cluster apart.
  Do not reuse the same head words ("Service quality", "Pricing") across clusters; if two
  clusters are both about price, name the different angle (e.g. surprise extra charges vs.
  price too high vs. refund disputes).
- Name what the comments actually say, not the tags. Mention the service type if one
  dominates (AC, salon, cleaning, pest control, water purifier).
- Do not use vague labels such as "Mixed feedback", "General comments", "Bad experience".
  If a cluster is genuinely mixed, name its largest sub-topic and say so in the feature.
- distinguishing_feature: one sentence on what separates it from the nearest other cluster.
Return JSON {"labels": [{"cluster": <number>, "label": "...", "distinguishing_feature": "..."}]}
with exactly one entry per cluster.
"""

_STOPWORDS = {
    "the", "and", "for", "was", "were", "this", "that", "with", "they", "have", "has",
    "but", "not", "you", "our", "their", "from", "very", "just", "also", "been", "into",
    "when", "what", "which", "would", "could", "should", "about", "there", "then",
    "than", "them", "these", "those", "after", "before", "again", "booking", "booked",
    "urban", "company", "service", "services", "app",
}


def _load() -> tuple[dict[str, list[float]], dict[str, dict]]:
    if not EMBEDDINGS_JSONL_PATH.exists():
        raise FileNotFoundError(f"{EMBEDDINGS_JSONL_PATH} not found; run the embed stage first")
    if not EXTRACTIONS_PATH.exists():
        raise FileNotFoundError(f"{EXTRACTIONS_PATH} not found; run the extract stage first")
    vectors = {
        row["record_id"]: list(map(float, row["vector"]))
        for row in read_jsonl(EMBEDDINGS_JSONL_PATH)
    }
    records = {row["record_id"]: row for row in read_jsonl(EXTRACTIONS_PATH)}
    return vectors, records


def _cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def _greedy_clusters(vectors: dict[str, list[float]], threshold: float = 0.35) -> list[list[str]]:
    clusters: list[list[str]] = []
    centroids: list[list[float]] = []
    for record_id, vector in vectors.items():
        best_index = None
        best_score = -1.0
        for index, centroid in enumerate(centroids):
            score = _cosine(vector, centroid)
            if score > best_score:
                best_index, best_score = index, score
        if best_index is None or best_score < threshold:
            clusters.append([record_id])
            centroids.append(vector)
        else:
            clusters[best_index].append(record_id)
            centroid = centroids[best_index]
            centroids[best_index] = _normalize(
                [(c * (len(clusters[best_index]) - 1) + v) / len(clusters[best_index])
                 for c, v in zip(centroid, vector)]
            )
    return clusters


def _kmeans_py(vectors: dict[str, list[float]], target: int) -> list[list[str]]:
    """Deterministic cosine k-means used when numpy/sklearn are unavailable."""
    ids = list(vectors)
    k = min(target, len(ids))
    centers = [vectors[ids[0]]]
    while len(centers) < k:
        farthest = max(
            ids,
            key=lambda rid: min(1.0 - _cosine(vectors[rid], center) for center in centers),
        )
        centers.append(vectors[farthest])

    assignments: dict[str, int] = {}
    for _ in range(40):
        changed = False
        for rid in ids:
            scores = [_cosine(vectors[rid], center) for center in centers]
            best = max(range(k), key=lambda index: scores[index])
            if assignments.get(rid) != best:
                assignments[rid] = best
                changed = True
        for index in range(k):
            members = [vectors[rid] for rid in ids if assignments[rid] == index]
            if members:
                centers[index] = _normalize(
                    [sum(column) for column in zip(*members)]
                )
        if not changed:
            break

    clusters: list[list[str]] = [[] for _ in range(k)]
    for rid in ids:
        clusters[assignments[rid]].append(rid)
    return [cluster for cluster in clusters if cluster]


def _auto_clusters(vectors: dict[str, list[float]]) -> list[list[str]]:
    n = len(vectors)
    if n <= 2:
        return [[record_id] for record_id in vectors]
    target = min(n, max(3, min(8, int(round(math.sqrt(n))))))
    if n <= 2000:
        return _kmeans_py(vectors, target)
    return _greedy_clusters_auto(vectors)


def _greedy_clusters_auto(vectors: dict[str, list[float]]) -> list[list[str]]:
    """Pick a threshold that lands near sqrt(n) clusters, so the fallback is not
    one giant blob or all singletons. Similarity scales differ by embedding
    backend, so the threshold is searched rather than hard-coded."""
    n = len(vectors)
    target = max(3, min(8, int(round(math.sqrt(n)))))
    target = min(target, n)
    best: list[list[str]] | None = None
    low, high = 0.05, 0.95
    for _ in range(24):
        middle = (low + high) / 2
        clusters = [cluster for cluster in _greedy_clusters(vectors, middle) if cluster]
        if best is None or abs(len(clusters) - target) < abs(len(best) - target):
            best = clusters
        if len(clusters) == target:
            break
        if len(clusters) < target:
            low = middle
        else:
            high = middle
    return best or _greedy_clusters(vectors)


def _default_k(n: int) -> int:
    """~sqrt(n)/2.5 clusters, between 8 and 24 (23 for ~3,400 rows)."""
    return max(8, min(24, int(round(math.sqrt(n) / 2.5))))


def _kmeans_clusters(
    vectors: dict[str, list[float]], k: int | None = None
) -> tuple[list[list[str]], int] | None:
    try:
        import numpy as np
        from sklearn.cluster import KMeans
    except ImportError:
        return None
    ids = list(vectors)
    if len(ids) < 3:
        return [[record_id] for record_id in ids], len(ids)
    matrix = np.asarray([vectors[record_id] for record_id in ids], dtype="float32")
    k = min(len(ids), k or _default_k(len(ids)))
    model = KMeans(n_clusters=k, random_state=42, n_init=10)
    labels = model.fit_predict(matrix)
    grouped: dict[int, list[str]] = defaultdict(list)
    for record_id, label in zip(ids, labels):
        grouped[int(label)].append(record_id)
    return [grouped[key] for key in sorted(grouped)], k


def _top_tokens(texts: list[str], limit: int = 3) -> list[str]:
    counter: Counter[str] = Counter()
    for text in texts:
        for token in re.findall(r"[a-z][a-z']+", text.lower()):
            if token not in _STOPWORDS and len(token) > 2:
                counter[token] += 1
    return [token for token, _ in counter.most_common(limit)]


def _heuristic_label(cluster_ids: list[str], records: dict[str, dict]) -> tuple[str, list[str]]:
    tags: Counter[str] = Counter()
    texts: list[str] = []
    for record_id in cluster_ids:
        row = records.get(record_id, {})
        tags.update(row.get("theme_tags") or [])
        texts.append(row.get("verbatim") or "")
    top_tags = [tag for tag, _ in tags.most_common(3)]
    if top_tags:
        label = " / ".join(tag.replace("_", " ") for tag in top_tags[:2])
    else:
        tokens = _top_tokens(texts)
        label = " / ".join(tokens) if tokens else "uncategorized"
    return label, top_tags


def _centroid_exemplars(cluster_ids: list[str], vectors: dict[str, list[float]], records: dict, n: int = 8):
    """The n comments closest to the cluster centroid (most representative, not just first)."""
    members = [rid for rid in cluster_ids if rid in vectors]
    if not members:
        return []
    dim = len(vectors[members[0]])
    centroid = _normalize([sum(vectors[rid][i] for rid in members) / len(members) for i in range(dim)])
    ranked = sorted(members, key=lambda rid: _cosine(vectors[rid], centroid), reverse=True)
    return [str(records.get(rid, {}).get("verbatim", ""))[:300] for rid in ranked[:n]]


def _cluster_digest(index, cluster_ids, vectors, records) -> dict:
    tags: Counter[str] = Counter()
    cats: Counter[str] = Counter()
    for rid in cluster_ids:
        row = records.get(rid, {})
        tags.update(t for t in (row.get("theme_tags") or []) if t != "other")
        cat = row.get("category")
        if cat and cat != "unspecified":
            cats[cat] += 1
    return {
        "cluster": index,
        "size": len(cluster_ids),
        "top_tags": [t for t, _ in tags.most_common(4)],
        "top_categories": [c for c, _ in cats.most_common(3)],
        "closest_comments": _centroid_exemplars(cluster_ids, vectors, records),
    }


def _llm_labels(
    clusters: list[list[str]],
    records: dict[str, dict],
    settings: Settings,
    cache: FileCache,
    vectors: dict[str, list[float]],
) -> dict[int, tuple[str, str]]:
    try:
        client = build_llm_client(settings)
    except LLMError as exc:
        print(f"[cluster] LLM labels unavailable ({exc}); using heuristic labels")
        return {}
    digests = [_cluster_digest(i + 1, ids, vectors, records) for i, ids in enumerate(clusters)]
    user = json.dumps({"clusters": digests}, ensure_ascii=False)
    key = cache_key(settings.cluster_prompt_version, settings.reasoning_model, user)

    def _valid(labels: list[dict]) -> str | None:
        got = {int(x["cluster"]): str(x["label"]).strip() for x in labels}
        if set(got) != set(range(1, len(clusters) + 1)) or not all(got.values()):
            return "wrong or missing cluster numbers"
        lowered = [v.lower() for v in got.values()]
        if len(set(lowered)) != len(lowered):
            return "duplicate labels"
        return None

    cached = cache.get(key)
    parsed = cached
    if not cached or _valid(cached.get("labels", [])):
        parsed, problem = None, None
        feedback = ""
        for attempt in range(2):
            try:
                parsed = client.json_completion(
                    system=LABEL_PROMPT + feedback,
                    user=user,
                    schema=LABELS_SCHEMA,
                    schema_name="cluster_labels",
                    model=settings.reasoning_model,
                    temperature=0.2,
                    max_tokens=2000,
                )
            except LLMError as exc:
                print(f"[cluster] label call failed: {exc}")
                return {}
            problem = _valid(parsed.get("labels", []))
            if not problem:
                break
            print(f"[cluster] label attempt {attempt + 1} rejected: {problem}")
            feedback = (
                f"\nYour previous answer was rejected ({problem}). "
                f"Fix it: one distinct label per cluster 1..{len(clusters)}."
            )
        if problem:
            return {}
        cache.set(key, parsed)
    out = {}
    for item in parsed["labels"]:
        out[int(item["cluster"]) - 1] = (str(item["label"]).strip(), "llm")
        print(f"[cluster] T{int(item['cluster']):02d} {item['label']}  |  {item['distinguishing_feature']}")
    return out


def build_clusters(
    *,
    use_llm_labels: bool = False,
    settings: Settings | None = None,
    k: int | None = None,
    min_chars: int = 60,
) -> dict:
    settings = settings or get_settings()
    all_vectors, records = _load()
    # Very short rows ("Good service") are near-identical in embedding space and form huge
    # sentiment blobs that hide topics. Cluster the substantive rows; keep the rest in T00.
    short_ids = [rid for rid in all_vectors if len(str(records.get(rid, {}).get("verbatim", ""))) < min_chars]
    short_set = set(short_ids)
    vectors = {rid: vec for rid, vec in all_vectors.items() if rid not in short_set}
    kmeans = _kmeans_clusters(vectors, k)
    if kmeans is not None:
        clusters, k = kmeans
        method = "kmeans"
    else:
        clusters = _auto_clusters(vectors)
        k = len(clusters)
        method = "kmeans-python" if len(vectors) <= 2000 else "greedy-leader"
    clusters = [cluster for cluster in clusters if cluster]

    llm_labels = _llm_labels(clusters, records, settings or get_settings(), FileCache(), vectors) if use_llm_labels else {}

    payload_clusters = []
    record_to_theme: dict[str, str] = {}
    if short_ids:
        payload_clusters.append(
            {
                "theme_id": "T00",
                "label": f"Short or generic comments (under {min_chars} characters)",
                "size": len(short_ids),
                "record_ids": short_ids,
                "top_theme_tags": [],
                "exemplar": str(records.get(short_ids[0], {}).get("verbatim", ""))[:280],
                "label_source": "rule",
            }
        )
        for record_id in short_ids:
            record_to_theme[record_id] = "T00"
    for index, cluster_ids in enumerate(clusters, start=1):
        theme_id = f"T{index:02d}"
        heuristic_label, top_tags = _heuristic_label(cluster_ids, records)
        if index - 1 in llm_labels:
            label, source = llm_labels[index - 1]
        else:
            label, source = heuristic_label, "heuristic"
        exemplar = next((records[rid].get("verbatim", "") for rid in cluster_ids if rid in records), "")
        payload_clusters.append(
            {
                "theme_id": theme_id,
                "label": label,
                "size": len(cluster_ids),
                "record_ids": cluster_ids,
                "top_theme_tags": top_tags,
                "exemplar": exemplar[:280],
                "label_source": source,
            }
        )
        for record_id in cluster_ids:
            record_to_theme[record_id] = theme_id

    meta = read_json(EMBEDDINGS_META_PATH) if EMBEDDINGS_META_PATH.exists() else {}
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "method": method,
        "embedding_backend": meta.get("backend"),
        "embedding_model": meta.get("model"),
        "k": k,
        "n_records": len(all_vectors),
        "n_clustered": len(vectors),
        "min_chars": min_chars,
        "clusters": payload_clusters,
        "record_to_theme": record_to_theme,
    }
    from discovery_engine.cluster.review import apply_review  # owner's merges/labels survive re-runs

    payload = apply_review(payload)
    record_to_theme = payload["record_to_theme"]
    write_json(THEME_MAP_PATH, payload)
    write_json(CLUSTERS_DIR / "assignments.json", record_to_theme)
    print(f"[cluster] method={method} k={k} clustered={len(vectors)} short_bucket={len(short_ids)} total={len(all_vectors)}")
    return payload
