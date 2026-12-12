"""Condition validation and hit assembly.

A condition carries exactly four keys: ``room``, ``min_stage`` (one of the
four stage names), ``until`` (an integer cut-off inside the action window)
and ``limit`` (an integer in ``[1, LIMIT_MAX]``, never a bool or a string).
Anything outside that contract is refused by the entry point before any
counter, meter or cache state is touched.

Assembly follows the documented answer order: candidates of the requested
room whose stage rank reaches the floor and whose time is at most ``until``
are ordered newest first (id breaks ties) and the first ``limit`` are kept.
The room posting is already stored in that order, so the walk skips the
newer-than-cut-off prefix, drops floor failures and stops as soon as the
requested count is assembled.  One meter unit is charged per record examined.
"""

from __future__ import annotations

import json
import re

from . import ENTITY_KEY, FLOOR_KEY, LIMIT_MAX, STAGES, Meter
from .index import rank_of

AT_MIN = 1600000000
AT_MAX = 1900000000

_ROOM = re.compile(r"[a-z][a-z0-9._-]{2,31}\Z")
_STAGE_RANK = {name: position for position, name in enumerate(STAGES)}
_SPEC_KEYS = frozenset((ENTITY_KEY, FLOOR_KEY, "until", "limit"))


def validate(spec):
    """Return ``(ok, reason)`` for a condition.

    ``reason`` is a non-empty stable code whenever ``ok`` is false.
    """
    if not isinstance(spec, dict):
        return False, "bad_spec"
    if frozenset(spec.keys()) != _SPEC_KEYS:
        return False, "bad_fields"

    room = spec[ENTITY_KEY]
    if not isinstance(room, str) or _ROOM.fullmatch(room) is None:
        return False, "bad_room"

    floor = spec[FLOOR_KEY]
    if floor not in _STAGE_RANK:
        return False, "bad_stage"

    until = spec["until"]
    if isinstance(until, bool) or not isinstance(until, int):
        return False, "bad_until"
    if not AT_MIN <= until <= AT_MAX:
        return False, "bad_until_range"

    limit = spec["limit"]
    if (
        isinstance(limit, bool)
        or not isinstance(limit, int)
        or limit < 1
        or limit > LIMIT_MAX
    ):
        return False, "bad_limit"

    return True, ""


def _hit(record):
    return {name: record[name] for name in ("id", "at", "room", "hero", "stage")}


def _copy_hits(hits):
    """Hand out a private copy of every hit (values are immutable scalars)."""
    return [dict(hit) for hit in hits]


def cache_key(spec):
    """Collision-free deterministic key for a validated condition."""
    return json.dumps(
        [spec[ENTITY_KEY], spec[FLOOR_KEY], spec["until"], spec["limit"]],
        separators=(",", ":"),
        ensure_ascii=False,
    )


def run(index, cache, spec, meter=None):
    """Assemble the hits for an already validated condition."""
    meter = meter if meter is not None else Meter()
    room = spec[ENTITY_KEY]
    floor_rank = _STAGE_RANK[spec[FLOOR_KEY]]
    until = spec["until"]
    limit = spec["limit"]

    key = cache_key(spec)
    cached = cache.get(key)
    if cached is not None:
        return _copy_hits(cached)

    records = index["records"]
    chosen = []
    for identifier in index.get("postings", {}).get(room, ()):
        record = records[identifier]
        meter.charge(1)
        # The posting is sorted by (-at, id): everything newer than the
        # cut-off is a prefix and is still an examined item for the meter.
        if record["at"] > until:
            continue
        if rank_of(record["stage"]) < floor_rank:
            continue
        chosen.append(_hit(record))
        if len(chosen) >= limit:
            break

    cache.put(key, chosen)
    return _copy_hits(chosen)


def _rank(name):
    return rank_of(name)
