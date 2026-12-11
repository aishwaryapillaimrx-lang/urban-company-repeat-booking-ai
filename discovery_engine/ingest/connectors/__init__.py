"""Optional offline connectors (Phase 1+).

Each connector must return `SourceRecord` objects and respect the source rules
in docs/engine_build_plan.md section 4: public pages/official APIs only, robots/ToS
checks, 2-5s delays, India scope, no authenticated Urban Company calls.

Connectors are intentionally not imported here: the engine runs from the
committed snapshot and never crawls at request time.
"""

CONNECTOR_NAMES = (
    "play_store",
    "app_store",
    "reddit",
    "youtube",
    "web_forums",
    "serp_discovery",
)
