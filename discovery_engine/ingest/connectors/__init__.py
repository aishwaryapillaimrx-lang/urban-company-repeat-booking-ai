"""Optional offline connectors; each returns `SourceRecord` objects and none is imported here.
Source rules are in `docs/engine_build_plan.md` section 4."""
# Rules: public pages and official APIs only, robots/ToS checks, 2-5 s delays, India scope, no
# authenticated Urban Company calls. Connectors are not imported here: the engine runs from the
# committed snapshot and never crawls at request time.

CONNECTOR_NAMES = (
    "play_store",
    "app_store",
    "reddit",
    "youtube",
    "web_forums",
    "serp_discovery",
)
