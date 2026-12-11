"""Every relative link and backticked file path in the Markdown files points at a file
that exists."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".venv", "venv", ".git", "__pycache__", "node_modules", ".pytest_cache"}
# Files that are written by a run or kept out of the repo on purpose, so they may not exist on a
# fresh clone.
NOT_IN_REPO = {
    ".env", ".env.example", "mvp/eval/results.csv", "results.csv", "extractions.jsonl.bak", "robots.txt", "/.json",
}
# The historical build plan lists files that were planned, some of which were never built. Its links
# are still checked.
PLANNED_PATHS_OK = {"docs/engine_build_plan.md"}
# Short paths in the docs are written from these folders.
BASES = ("discovery_engine", "discovery_engine/ingest", "mvp")
PATH_WORDS = re.compile(r"^[\w.\-/]+\.(py|md|json|jsonl|csv|txt|yaml|yml|xlsx|docx|npy)$")
LINK = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)\)")
TICKS = re.compile(r"`([^`\n]+)`")


def markdown_files():
    return [p for p in ROOT.rglob("*.md") if not SKIP_DIRS & set(p.relative_to(ROOT).parts)]


def exists(target: str, doc: Path) -> bool:
    target = target.split("#")[0].rstrip("/")
    if not target:
        return True
    return any((base / target).exists() for base in [doc.parent, ROOT, *(ROOT / b for b in BASES)])


def problems():
    found = []
    for doc in markdown_files():
        text = doc.read_text(encoding="utf-8", errors="replace")
        rel = doc.relative_to(ROOT).as_posix()
        for target in LINK.findall(text):
            if re.match(r"^(https?:|mailto:|#)", target):
                continue
            if not exists(target, doc):
                found.append(f"{rel}: link {target}")
        if rel in PLANNED_PATHS_OK:
            continue
        for token in TICKS.findall(text):
            if not PATH_WORDS.match(token) or "*" in token or token in NOT_IN_REPO:
                continue
            if "/" not in token and not exists(token, doc) and not any(ROOT.rglob(token)):
                found.append(f"{rel}: path {token}")
            elif "/" in token and not exists(token, doc):
                found.append(f"{rel}: path {token}")
    return found


def test_every_relative_link_and_file_path_in_the_docs_resolves():
    assert problems() == []
