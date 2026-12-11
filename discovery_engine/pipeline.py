"""CLI for the build-time pipeline (Phases 1-4).
Example: python -m discovery_engine.pipeline all --offline"""
# More examples:
#     python -m discovery_engine.pipeline extract --limit 20
#     python -m discovery_engine.pipeline all --embed-backend sentence-transformers --llm-labels

from __future__ import annotations

import argparse

from discovery_engine.bias.sampling import compute_bias_report
from discovery_engine.cluster.cluster import build_clusters
from discovery_engine.cluster.embed import embed_corpus
from discovery_engine.config import EXTRACTIONS_PATH, ensure_dirs, get_settings
from discovery_engine.extract.category import categorize
from discovery_engine.extract.extractor import extract_records
from discovery_engine.ingest.snapshot_loader import load_records
from discovery_engine.io_utils import write_jsonl
from discovery_engine.quantify.counts import compute_insights


def run_seed(*, include_fixtures: bool = False) -> None:
    load_records(write_snapshot=True, include_fixtures=include_fixtures)


def run_extract(*, offline: bool, limit: int | None, include_fixtures: bool = False) -> None:
    records = load_records(include_fixtures=include_fixtures)
    if limit:
        records = records[:limit]
    extractions = extract_records(records, use_llm=not offline)
    count = write_jsonl(EXTRACTIONS_PATH, (row.model_dump(mode="json") for row in extractions))
    print(f"[extract] wrote {count} rows -> {EXTRACTIONS_PATH}")


def run_categorize() -> None:
    categorize()


def run_embed(backend: str) -> None:
    embed_corpus(backend=backend)


def run_cluster(*, llm_labels: bool, k: int | None = None, min_chars: int = 60) -> None:
    build_clusters(use_llm_labels=llm_labels, k=k, min_chars=min_chars)


def run_quantify() -> None:
    compute_insights()


def run_bias() -> None:
    compute_bias_report()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Urban Company discovery-engine pipeline")
    parser.add_argument(
        "stage",
        choices=["seed", "extract", "categorize", "embed", "cluster", "quantify", "bias", "all"],
    )
    parser.add_argument("--offline", action="store_true", help="use heuristic extraction, no Groq calls")
    parser.add_argument("--limit", type=int, default=None, help="cap records for the extract stage")
    parser.add_argument(
        "--fixtures",
        action="store_true",
        help="use data/seed/fixtures instead of real collected data (overwrites the snapshot)",
    )
    parser.add_argument(
        "--embed-backend",
        default="auto",
        choices=["auto", "sentence-transformers", "fastembed", "hash"],
    )
    parser.add_argument(
        "--llm-labels",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    parser.add_argument(
        "--no-llm-labels",
        action="store_true",
        help="skip Groq cluster naming and use heuristic labels",
    )
    parser.add_argument("--k", type=int, default=None, help="number of clusters (default ~sqrt(n)/2.5, 8-24)")
    parser.add_argument("--min-chars", type=int, default=60, help="rows shorter than this go to bucket T00")
    args = parser.parse_args(argv)

    ensure_dirs()
    settings = get_settings()
    print(
        f"[config] llm={'on' if settings.has_llm and not args.offline else 'off'} "
        f"extraction_model={settings.extraction_model} embedding_model={settings.embedding_model}"
    )

    if args.stage in ("seed", "all"):
        run_seed(include_fixtures=args.fixtures)
    if args.stage in ("extract", "all"):
        run_extract(
            offline=args.offline,
            limit=args.limit,
            include_fixtures=args.fixtures,
        )
    if args.stage in ("categorize", "all"):
        run_categorize()
    if args.stage in ("embed", "all"):
        run_embed(args.embed_backend)
    if args.stage in ("cluster", "all"):
        llm_labels = settings.has_llm and not args.offline and not args.no_llm_labels
        run_cluster(llm_labels=llm_labels, k=args.k, min_chars=args.min_chars)
    if args.stage in ("quantify", "all"):
        run_quantify()
    if args.stage in ("bias", "all"):
        run_bias()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
