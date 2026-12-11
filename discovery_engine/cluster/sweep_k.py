"""Sweep k for k-means theme clustering and report silhouette, stability and size per k.
Usage: python -m discovery_engine.cluster.sweep_k [--kmin 8] [--kmax 32] [--step 2]"""
# Metrics use the same substantive rows as build_clusters (short rows excluded):
# - silhouette (cosine) on a fixed sample, higher means tighter and better separated
# - stability: mean pairwise adjusted Rand index across seeds, higher means reproducible
# - size balance: largest cluster share and smallest cluster size
from __future__ import annotations

import argparse
import itertools
import json
from pathlib import Path

import numpy as np
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score, silhouette_score

from discovery_engine.cluster.cluster import _load

OUT_PATH = Path(__file__).resolve().parents[1] / "data" / "clusters" / "k_sweep.json"
SEEDS = (42, 7, 123, 2024, 99)


def sweep(kmin: int, kmax: int, step: int, min_chars: int) -> dict:
    vectors, records = _load()
    ids = [
        rid for rid in vectors if len(str(records.get(rid, {}).get("verbatim", ""))) >= min_chars
    ]
    matrix = np.asarray([vectors[rid] for rid in ids], dtype="float32")
    matrix /= np.linalg.norm(matrix, axis=1, keepdims=True).clip(min=1e-9)  # cosine ~ euclid
    rng = np.random.default_rng(0)
    sample = rng.choice(len(ids), size=min(2000, len(ids)), replace=False)

    rows = []
    for k in range(kmin, kmax + 1, step):
        runs = [KMeans(n_clusters=k, random_state=s, n_init=5).fit_predict(matrix) for s in SEEDS]
        sil = float(np.mean([
            silhouette_score(matrix[sample], r[sample], metric="cosine") for r in runs
        ]))
        ari = float(np.mean([adjusted_rand_score(a, b) for a, b in itertools.combinations(runs, 2)]))
        sizes = np.bincount(runs[0], minlength=k)
        rows.append({
            "k": k,
            "silhouette": round(sil, 4),
            "stability_ari": round(ari, 4),
            "largest_share": round(float(sizes.max() / len(ids)), 3),
            "smallest": int(sizes.min()),
        })
        print(f"k={k:>2} sil={sil:.4f} ari={ari:.3f} largest={sizes.max()/len(ids):.1%} min={sizes.min()}", flush=True)
    return {"n_rows": len(ids), "min_chars": min_chars, "seeds": list(SEEDS), "results": rows}


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--kmin", type=int, default=8)
    p.add_argument("--kmax", type=int, default=32)
    p.add_argument("--step", type=int, default=2)
    p.add_argument("--min-chars", type=int, default=60)
    a = p.parse_args()
    out = sweep(a.kmin, a.kmax, a.step, a.min_chars)
    OUT_PATH.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"wrote {OUT_PATH}")


if __name__ == "__main__":
    main()
