"""Ingestion: shared record model, fixture/public snapshot loader, theme pre-tagging."""

from .records import SourceRecord
from .snapshot_loader import load_records, dedupe_records
from .theme_pretag import pretag_themes

__all__ = ["SourceRecord", "load_records", "dedupe_records", "pretag_themes"]
