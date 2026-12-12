"""Lookup structures over accepted draft actions.

Postings are filed under the room and each posting is kept in the exact answer
order used by the reference assembly: newest action time first, id as the
tie-break.  A floor question therefore walks one room's posting from the front
and can stop as soon as the requested number of floor-eligible rows has been
collected; it never scans the whole ledger.

Unknown stage names rank at the bottom (they are refused by condition
validation before a query reaches the index, so this is only a defensive
default).

The package export is a compact, deterministic columnar JSON envelope: string
vocabularies are shared and rows carry integer indices.  It contains every
field a replay needs (the note is intake metadata and never participates in a
hit), has no timestamp or random component, and a serialize/deserialize cycle
is bit-identical.
"""

from __future__ import annotations

import json

from . import STAGES, Meter

_MAGIC = "DRF1"
_FORMAT = 2

_RANK = {name: position for position, name in enumerate(STAGES)}


def rank_of(name):
    """Numeric rank for a stage name; unknown names sort with the lowest one."""
    return _RANK.get(name, 0)


def _answer_order(records, identifiers):
    """Sort ids by the assembly key ``(-at, id)`` in place and return them."""
    identifiers.sort(key=lambda identifier: (-records[identifier]["at"], identifier))
    return identifiers


def _structure(records, postings):
    """Build the index view shared by :func:`build` and :func:`deserialize`."""
    ordered = {}
    for room, identifiers in postings.items():
        ordered[room] = _answer_order(records, list(identifiers))
    return {
        "records": records,
        "postings": ordered,
        "ranks": [rank_of(record["stage"]) for record in records],
        "by_floor": {
            rank: [
                record["id"]
                for record in records
                if rank_of(record["stage"]) == rank
            ]
            for rank in range(len(STAGES))
        },
        "vocab": sorted(ordered),
    }


def build(records, meter=None):
    """Build the lookup structures; one unit is charged per action filed."""
    meter = meter if meter is not None else Meter()
    postings = {}
    for record in records:
        meter.charge(1)
        postings.setdefault(record["room"], []).append(record["id"])
    return _structure(records, postings)


def serialize(index):
    """Write the lookup structures out as deterministic compact bytes."""
    records = index["records"]
    rooms = sorted({record["room"] for record in records})
    heroes = sorted({record["hero"] for record in records})
    stages = list(STAGES)
    room_index = {name: position for position, name in enumerate(rooms)}
    hero_index = {name: position for position, name in enumerate(heroes)}
    stage_index = {name: position for position, name in enumerate(stages)}
    rows = [
        [
            record["id"],
            record["at"],
            room_index[record["room"]],
            hero_index[record["hero"]],
            stage_index[record["stage"]],
        ]
        for record in records
    ]
    payload = {
        "m": _MAGIC,
        "v": _FORMAT,
        "r": rooms,
        "h": heroes,
        "s": stages,
        "d": rows,
    }
    return json.dumps(
        payload, separators=(",", ":"), sort_keys=True, ensure_ascii=False
    ).encode("utf-8")


def deserialize(data):
    """Rebuild lookup structures from :func:`serialize` output."""
    payload = json.loads(data.decode("utf-8"))
    if not isinstance(payload, dict) or payload.get("m") != _MAGIC:
        raise ValueError("unknown payload")
    if payload.get("v") != _FORMAT:
        raise ValueError("unsupported payload format")
    rooms = payload["r"]
    heroes = payload["h"]
    stages = payload["s"]
    records = []
    for row in payload["d"]:
        identifier, at, room_pos, hero_pos, stage_pos = row
        records.append(
            {
                "id": identifier,
                "at": at,
                "room": rooms[room_pos],
                "hero": heroes[hero_pos],
                "stage": stages[stage_pos],
                # Notes are not part of the replay contract and are not
                # exported; the record shape still carries the key.
                "note": "",
            }
        )
    postings = {}
    for record in records:
        postings.setdefault(record["room"], []).append(record["id"])
    return _structure(records, postings)
