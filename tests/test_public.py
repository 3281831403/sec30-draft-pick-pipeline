"""Public checks for the Draft pick pipeline.

The batch below is generated deterministically, so a failure is reproducible.
Nothing here measures a budget; it pins the contract the counted targets are
built on: what a batch reports about itself, what a hit looks like, how the
stage floor narrows a result, that a returned payload round-trips, and that a
malformed line never reaches the action list.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from draftpick import index, pipeline  # noqa: E402

ROOMS = ("room-ash", "room-birch", "room-cedar", "room-dune", "room-ember", "room-flint", "room-gorse", "room-hazel")
HEROES = ("iron-veil", "salt-warden", "glass-oracle", "moss-hunter", "ember-scribe", "tide-lancer", "ash-reaver", "dusk-pilot", "flint-brute", "rune-keeper", "storm-herald", "cinder-monk")
VOCAB = ("opening", "counter", "flex", "ban", "pocket", "roam", "lane", "split", "dive", "peel", "tempo", "scout", "siege", "swap", "anchor", "burst", "kite", "ward", "gank", "reset")
STAGES = ("ban_first", "pick_first", "ban_second", "pick_final")
WEIGHTS = (0.30, 0.26, 0.26, 0.18)
RANK = {name: position for position, name in enumerate(STAGES)}
ENTITY_KEY = "room"
FLOOR_KEY = "min_stage"
CAPACITY = 4

EXPECTED_FIELDS = {'accepted', 'rejected', 'reject_reasons', 'records', 'rooms', 'requests', 'hits', 'cache_hits', 'cache_misses', 'latest_at', 'version'}
NOTE_MAX = 140
UNTIL = 1900000000


def row(at, room, hero, stage, note="draft ready"):
    return "%d;%s;%s;%s;%s" % (at, room, hero, stage, note)


def crafted_lines():
    """Eight actions for one room: the four newest sit below the floor."""
    room = ROOMS[2]
    rows = []
    for offset, stage in (
        (100, STAGES[0]), (90, STAGES[1]), (80, STAGES[0]), (70, STAGES[1]),
        (60, STAGES[2]), (50, STAGES[2]), (40, STAGES[3]), (30, STAGES[3]),
    ):
        rows.append(row(1700000000 + offset, room, HEROES[offset % len(HEROES)], stage))
    return rows


def bad_lines():
    """Ten lines that must not survive intake."""
    room = ROOMS[0]
    hero = HEROES[0]
    return [
        "not-a-record-line",
        "1700000000;%s;%s;%s" % (room, hero, STAGES[0]),
        "170000000;%s;%s;%s;draft ready" % (room, hero, STAGES[0]),
        "1500000000;%s;%s;%s;draft ready" % (room, hero, STAGES[0]),
        "1700000000;%s;%s;%s;draft ready" % (room.upper(), hero, STAGES[0]),
        "1700000000;%s;%s;%s;draft ready" % (room, hero.upper(), STAGES[0]),
        "1700000000;%s;%s;frozen;draft ready" % (room, hero),
        "1700000000;%s;%s;%s;   " % (room, hero, STAGES[0]),
        "1700000000;%s;%s;%s;" % (room, hero, STAGES[0]) + "x" * (NOTE_MAX + 1),
        "1700000000;%s;%s;%s;draft ready;extra" % (room, hero, STAGES[0]),
    ]


def make_lines(seed, n):
    """Deterministic batch of well formed lines."""
    import random

    rng = random.Random(seed)
    at = 1700000000
    lines = []
    for _ in range(n):
        at += rng.randint(17, 57)
        stage = rng.choices(STAGES, weights=WEIGHTS)[0]
        room = rng.choice(ROOMS)
        hero = rng.choice(HEROES)
        note = "%s %s draft ready" % (rng.choice(VOCAB), rng.choice(VOCAB))
        lines.append(row(at, room, hero, stage, note))
    return lines


def test_batch_counts_clean_and_malformed():
    lines = make_lines(1300 + 11, 24) + bad_lines()[:5]
    state = pipeline.build(lines)
    report = pipeline.summarize(state)
    assert report["accepted"] == 24
    assert report["rejected"] == 5
    assert report["records"] == 24
    assert sum(report["reject_reasons"].values()) == 5


def test_payload_roundtrip_is_stable():
    lines = make_lines(1300 + 12, 60)
    state = pipeline.build(lines)
    data = index.serialize(state["index"])
    assert isinstance(data, bytes) and data
    assert len(data) <= 30000
    assert index.serialize(index.deserialize(data)) == data


def test_until_floor_and_limit():
    lines = crafted_lines()
    state = pipeline.build(lines)
    spec = {
        ENTITY_KEY: ROOMS[2],
        FLOOR_KEY: STAGES[2],
        "until": UNTIL,
        "limit": 2,
    }
    answer = pipeline.search(state, spec)
    assert answer["ok"] is True
    got = [hit["id"] for hit in answer["hits"]]
    assert got == [4, 5]
    assert all(RANK[hit["stage"]] >= RANK[STAGES[2]] for hit in answer["hits"])


def test_repeat_conditions_and_summary():
    lines = make_lines(1300 + 13, 40)
    state = pipeline.build(lines)
    specs = [
        {
            ENTITY_KEY: ROOMS[position % 3],
            FLOOR_KEY: STAGES[position % len(STAGES)],
            "until": UNTIL,
            "limit": 3,
        }
        for position in range(6)
    ]
    first = [pipeline.search(state, spec)["hits"] for spec in specs]
    second = [pipeline.search(state, spec)["hits"] for spec in specs]
    assert first == second
    report = pipeline.summarize(state)
    assert set(report) == EXPECTED_FIELDS
    assert report["cache_hits"] + report["cache_misses"] == 12
    assert report["version"] == "draft-1"


def test_invalid_lines_and_conditions_refused():
    noisy = bad_lines()[:5]
    state = pipeline.build(noisy)
    report = pipeline.summarize(state)
    assert report["accepted"] == 0
    assert report["rejected"] == 5
    assert report["records"] == 0
    before = (pipeline.text(state), index.serialize(state["index"]))
    bad_specs = [
        {
            ENTITY_KEY: ROOMS[0].upper(),
            FLOOR_KEY: STAGES[0],
            "until": UNTIL,
            "limit": 5,
        },
        {
            ENTITY_KEY: ROOMS[1],
            FLOOR_KEY: "frozen",
            "until": UNTIL,
            "limit": 5,
        },
        {
            ENTITY_KEY: ROOMS[1],
            FLOOR_KEY: STAGES[0],
            "until": UNTIL,
            "limit": 99,
        },
        "not a condition",
    ]
    for spec in bad_specs:
        answer = pipeline.search(state, spec)
        assert answer["ok"] is False
        assert isinstance(answer.get("reason"), str) and answer["reason"]
    assert (pipeline.text(state), index.serialize(state["index"])) == before
