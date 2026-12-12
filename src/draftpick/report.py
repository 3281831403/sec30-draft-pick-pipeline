"""Run summary.

The summary is the only thing most operators look at, so it keeps the fixed
eleven-column contract: intake totals and separated rejection reasons, the
accepted record count, the room vocabulary and newest action time, request
and hit tallies, cache accounting and the pipeline version.

Rendering is fully deterministic: sorted keys and sorted room names, no wall
clock and no randomness, so two runs over the same batch produce one
bit-identical summary text.
"""

from __future__ import annotations

import json

from . import VERSION

SUMMARY_FIELDS = (
    "accepted",
    "rejected",
    "reject_reasons",
    "records",
    "rooms",
    "requests",
    "hits",
    "cache_hits",
    "cache_misses",
    "latest_at",
    "version",
)


def build(state):
    """Collect the counters for a run."""
    stats = state["stats"]
    cache_stats = state["cache"].stats()
    records = state["records"]
    rooms = sorted({record["room"] for record in records})
    latest_at = max((record["at"] for record in records), default=0)
    return {
        "accepted": int(stats.get("accepted", 0)),
        "rejected": int(stats.get("rejected", 0)),
        "reject_reasons": dict(stats.get("reject_reasons", {})),
        "records": len(records),
        "rooms": rooms,
        "requests": int(stats.get("requests", 0)),
        "hits": int(stats.get("hits", 0)),
        "cache_hits": int(cache_stats["hits"]),
        "cache_misses": int(cache_stats["misses"]),
        "latest_at": int(latest_at),
        "version": VERSION,
    }


def render(report):
    """Render a summary as deterministic text."""
    return json.dumps(report, indent=1, sort_keys=True, ensure_ascii=False)
