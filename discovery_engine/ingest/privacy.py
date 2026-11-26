"""Pseudonymise author names before anything is committed.

Raw display names stay in local, gitignored captures; the seed snapshot stores a
stable salted hash so rows can still be deduped/traced internally without
exposing public usernames in the repo.
"""

from __future__ import annotations

import hashlib
import os

_EMPTY = "h:"


def author_hash(author: str | None, source_name: str) -> str | None:
    if not author or not author.strip():
        return None
    salt = os.getenv("AUTHOR_HASH_SALT", "").strip()
    if not salt:
        raise RuntimeError(
            "AUTHOR_HASH_SALT is not set. Add a local-only value to .env "
            "(see .env.example) before collecting."
        )
    digest = hashlib.sha256(
        f"{salt}\x1f{source_name}\x1f{author.strip()}".encode("utf-8")
    ).hexdigest()
    return _EMPTY + digest[:24]
