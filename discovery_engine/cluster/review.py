"""Apply the owner's theme review (merges, label overrides, use-types) to the theme map.

Decisions live in `data/clusters/theme_review.json` so a re-run of the clustering step does not
undo them. Each decision carries the cluster size it was made against; if the clustering has
changed (different sizes), the decision is skipped with a warning instead of being applied to
the wrong cluster.

    python -m discovery_engine.cluster.review      # re-apply to the committed theme_map.json
"""

from __future__ import annotations

from collections import Counter

from discovery_engine.config import CLUSTERS_DIR, EXTRACTIONS_PATH, THEME_MAP_PATH
from discovery_engine.io_utils import read_json, read_jsonl, write_json

REVIEW_PATH = CLUSTERS_DIR / "theme_review.json"


def _top_tags(record_ids: list[str], records: dict[str, dict], limit: int = 3) -> list[str]:
    tags: Counter[str] = Counter()
    for rid in record_ids:
        tags.update(t for t in (records.get(rid, {}).get("theme_tags") or []) if t != "other")
    return [t for t, _ in tags.most_common(limit)]


def apply_review(payload: dict) -> dict:
    if payload.get("review_applied") or not REVIEW_PATH.exists():
        return payload
    review = read_json(REVIEW_PATH)
    records = {r["record_id"]: r for r in read_jsonl(EXTRACTIONS_PATH)}
    by_id = {c["theme_id"]: c for c in payload["clusters"]}

    for merge in review.get("merges", []):
        into, sources = merge["into"], merge["from"]
        expected = merge.get("expected_sizes", {})
        ids = [into, *sources]
        if any(i not in by_id or by_id[i]["size"] != expected.get(i, by_id[i]["size"]) for i in ids):
            print(f"[review] merge {sources} -> {into} skipped: cluster sizes changed since review")
            continue
        target = by_id[into]
        for source_id in sources:
            source = by_id.pop(source_id)
            target["record_ids"] = target["record_ids"] + source["record_ids"]
            for rid in source["record_ids"]:
                payload["record_to_theme"][rid] = into
        target["size"] = len(target["record_ids"])
        target["top_theme_tags"] = _top_tags(target["record_ids"], records)
        target["label"] = merge["label"]
        target["label_source"] = "human_review"
        target["merged_from"] = sources

    for theme_id, override in review.get("overrides", {}).items():
        cluster = by_id.get(theme_id)
        if cluster is None or cluster["size"] != override.get("expected_size", cluster["size"]):
            print(f"[review] override for {theme_id} skipped: cluster missing or size changed")
            continue
        cluster["label"] = override["label"]
        cluster["label_source"] = "human_review"

    for theme_id, use in review.get("use", {}).items():
        if theme_id in by_id:
            by_id[theme_id]["use"] = use

    payload["clusters"] = [c for c in payload["clusters"] if c["theme_id"] in by_id]
    payload["review_applied"] = True
    payload["review_file"] = "theme_review.json"
    payload["n_themes_after_review"] = sum(1 for c in payload["clusters"] if c["theme_id"] != "T00")
    return payload


def main() -> None:
    payload = read_json(THEME_MAP_PATH)
    payload = apply_review(payload)
    write_json(THEME_MAP_PATH, payload)
    write_json(CLUSTERS_DIR / "assignments.json", payload["record_to_theme"])
    for c in payload["clusters"]:
        print(f"{c['theme_id']} {c['size']:>5} [{c.get('use', '-')}] {c['label']}")


if __name__ == "__main__":
    main()
