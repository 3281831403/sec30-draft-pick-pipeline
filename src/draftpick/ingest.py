"""Intake for one semicolon separated line per draft action.

Every raw line is checked against the same field rules the independent
reference uses: exactly five segments, a ten digit epoch second inside the
action window, a canonical room/hero name, one of the four stage names and a
non-empty note of at most ``NOTE_MAX`` characters after whitespace
normalisation.  Accepted records get ids in acceptance order starting at 0;
rejected lines are counted under a single reason code each and never reach the
action list.
"""

from __future__ import annotations

import re

from . import STAGES, Meter

DELIM = ";"
FIELDS = 5
AT_MIN = 1600000000
AT_MAX = 1900000000
NOTE_MAX = 140
HERO_MIN = 3
HERO_MAX = 24

# Reason codes are the ledger's rejection categories; every rejected line is
# charged to exactly one of them, so their counts always sum to the rejected
# total.
REASON_BAD_FIELDS = "bad_fields"
REASON_BAD_AT_FORMAT = "bad_at_format"
REASON_BAD_AT_RANGE = "bad_at_range"
REASON_BAD_ROOM = "bad_room"
REASON_BAD_HERO = "bad_hero"
REASON_BAD_STAGE = "bad_stage"
REASON_BAD_NOTE_EMPTY = "bad_note_empty"
REASON_BAD_NOTE_TOO_LONG = "bad_note_too_long"

_AT = re.compile(r"[0-9]{10}\Z")
_ROOM = re.compile(r"[a-z][a-z0-9._-]{2,31}\Z")
_HERO = re.compile(r"[a-z][a-z-]{2,23}\Z")

_STAGE_NAMES = frozenset(STAGES)


def _record(parts):
    """Turn one already validated split line into a record."""
    at_text, room, hero, stage, note = parts
    return {
        "at": int(at_text),
        "room": room,
        "hero": hero,
        "stage": stage,
        "note": note,
    }


def parse_lines(lines, meter=None):
    """Split and validate raw lines into records.

    Returns ``(records, reasons)``; ids are assigned in acceptance order
    starting at 0.  One work unit is charged per line examined.
    """
    meter = meter if meter is not None else Meter()
    records = []
    reasons = {}

    def reject(code):
        reasons[code] = reasons.get(code, 0) + 1

    for line in lines:
        meter.charge(1)
        if not isinstance(line, str):
            reject(REASON_BAD_FIELDS)
            continue
        parts = line.strip().split(DELIM)
        if len(parts) != FIELDS:
            reject(REASON_BAD_FIELDS)
            continue

        at_text, room, hero, stage, note_raw = parts
        if _AT.fullmatch(at_text) is None:
            reject(REASON_BAD_AT_FORMAT)
            continue
        at = int(at_text)
        if not AT_MIN <= at <= AT_MAX:
            reject(REASON_BAD_AT_RANGE)
            continue
        if _ROOM.fullmatch(room) is None:
            reject(REASON_BAD_ROOM)
            continue
        if _HERO.fullmatch(hero) is None:
            reject(REASON_BAD_HERO)
            continue
        if stage not in _STAGE_NAMES:
            reject(REASON_BAD_STAGE)
            continue
        note = " ".join(note_raw.split())
        if not note:
            reject(REASON_BAD_NOTE_EMPTY)
            continue
        if len(note) > NOTE_MAX:
            reject(REASON_BAD_NOTE_TOO_LONG)
            continue

        record = _record((at_text, room, hero, stage, note))
        record["id"] = len(records)
        records.append(record)
    return records, reasons
