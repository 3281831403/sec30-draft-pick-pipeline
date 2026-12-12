"""Regression checks for the prose clauses behind the counted targets.

These reuse the deterministic generators and independent reference shipped in
``tools/bench.py``; the counted budget rows themselves live in that bench.
"""

from __future__ import annotations

import importlib.util
import json
import random
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

_spec = importlib.util.spec_from_file_location("bench_pub", ROOT / "tools" / "bench.py")
bench = importlib.util.module_from_spec(_spec)
sys.modules["bench_pub"] = bench
_spec.loader.exec_module(bench)

from draftpick import cache as cache_mod  # noqa: E402
from draftpick import index, pipeline, query  # noqa: E402


@pytest.fixture(scope="module")
def main_batch():
    lines = bench.batch_with_rejects(1300 + 41, bench.CORPUS, bench.BATCH_BAD)
    reference = bench.parse_reference(lines)
    state = pipeline.build(lines, capacity=bench.CAPACITY)
    return lines, reference, state


def test_counts_reasons_and_eleven_fields(main_batch):
    lines, reference, state = main_batch
    report = pipeline.summarize(state)
    assert report["accepted"] == 304
    assert report["rejected"] == 16
    assert report["records"] == 304
    assert sum(report["reject_reasons"].values()) == 16
    assert set(report) == {
        "accepted", "rejected", "reject_reasons", "records", "rooms",
        "requests", "hits", "cache_hits", "cache_misses", "latest_at", "version",
    }
    assert report["rooms"] == sorted({r["room"] for r in reference})


def test_32_and_limit1_and_large_sequences_are_exact(main_batch):
    _, reference, state = main_batch
    for spec in bench.make_specs(1300 + 101, 32):
        assert pipeline.search(state, spec)["hits"] == bench.reference_hits(reference, spec)

    ops_lines = bench.batch_with_rejects(1300 + 21, bench.CORPUS, bench.BATCH_BAD)
    ops_ref = bench.parse_reference(ops_lines)
    one_state = pipeline.build(ops_lines, capacity=8)
    for spec in bench.make_specs(1300 + 32, 32, limit=1):
        assert pipeline.search(one_state, spec)["hits"] == bench.reference_hits(ops_ref, spec)
    assert one_state["meter"].ops <= bench.QUERY_OPS_ONE_MAX

    large_lines = bench.batch_with_rejects(1300 + 71, bench.LARGE_CORPUS, bench.LARGE_BAD)
    large_ref = bench.parse_reference(large_lines)
    large_state = pipeline.build(large_lines, capacity=8)
    for spec in bench.make_specs(1300 + 201, bench.LARGE_QUERIES):
        assert pipeline.search(large_state, spec)["hits"] == bench.reference_hits(large_ref, spec)
    assert pipeline.summarize(large_state)["accepted"] == 3040
    assert pipeline.summarize(large_state)["rejected"] == 160
    assert large_state["meter"].ops <= bench.LARGE_QUERY_OPS_MAX


@pytest.mark.parametrize("cap", [0, 1, 3, 8])
def test_capacity_and_access_orders(main_batch, cap):
    lines, reference, _ = main_batch
    specs = bench.make_specs(1300 + 101, bench.QUERIES)
    shuffled = list(specs)
    random.Random(20261212).shuffle(shuffled)
    maps = []
    for order in (specs, list(reversed(specs)), shuffled):
        state = pipeline.build(lines, capacity=cap)
        answers = {}
        for spec in order:
            got = pipeline.search(state, spec)["hits"]
            assert got == bench.reference_hits(reference, spec)
            answers[json.dumps(spec, sort_keys=True)] = got
        maps.append(answers)
    assert maps[0] == maps[1] == maps[2]


def test_arrival_permutation_matches_its_own_reference(main_batch):
    lines, _, _ = main_batch
    shuffled = list(lines)
    random.Random(20261212).shuffle(shuffled)
    reference = bench.parse_reference(shuffled)
    state = pipeline.build(shuffled, capacity=8)
    assert pipeline.summarize(state)["rejected"] == 16
    for spec in bench.make_specs(1300 + 101, 32):
        assert pipeline.search(state, spec)["hits"] == bench.reference_hits(reference, spec)


def test_returned_list_mutation_is_isolated(main_batch):
    lines, reference, _ = main_batch
    state = pipeline.build(lines, capacity=6)
    spec = bench.make_specs(1300 + 101, 32)[3]
    first = pipeline.search(state, spec)["hits"]
    snapshot = json.dumps(first, sort_keys=True)
    first.clear()
    second = pipeline.search(state, spec)["hits"]
    for row in second:
        row["taint"] = 1
    second.append({"id": -1})
    third = pipeline.search(state, spec)["hits"]
    assert json.dumps(third, sort_keys=True) == snapshot
    assert third == bench.reference_hits(reference, spec)


def test_twelve_bad_specs_refused_without_state_movement(main_batch):
    state = pipeline.build(bench.make_lines(1300 + 22, 60), capacity=8)
    for spec in bench.make_specs(1300 + 101, 3):
        pipeline.search(state, spec)
    text_before = pipeline.text(state)
    bytes_before = index.serialize(state["index"])
    report_before = pipeline.summarize(state)
    meter_before = state["meter"].ops
    bad_specs = [
        {bench.ENTITY_KEY: bench.ROOMS[0].upper(), bench.FLOOR_KEY: bench.STAGES[0], "until": bench.UNTIL_POINTS[2], "limit": 5},
        {bench.ENTITY_KEY: bench.ROOMS[0], bench.FLOOR_KEY: "frozen", "until": bench.UNTIL_POINTS[2], "limit": 5},
        {bench.ENTITY_KEY: bench.ROOMS[0], bench.FLOOR_KEY: bench.STAGES[0], "until": bench.UNTIL_POINTS[2], "limit": 0},
        {bench.ENTITY_KEY: bench.ROOMS[0], bench.FLOOR_KEY: bench.STAGES[0], "until": bench.UNTIL_POINTS[2], "limit": 41},
        {bench.ENTITY_KEY: bench.ROOMS[0], bench.FLOOR_KEY: bench.STAGES[0], "until": bench.UNTIL_POINTS[2], "limit": True},
        {bench.ENTITY_KEY: bench.ROOMS[0], bench.FLOOR_KEY: bench.STAGES[0], "until": bench.UNTIL_POINTS[2], "limit": "5"},
        {bench.ENTITY_KEY: "", bench.FLOOR_KEY: bench.STAGES[0], "until": bench.UNTIL_POINTS[2], "limit": 5},
        {bench.ENTITY_KEY: 7, bench.FLOOR_KEY: bench.STAGES[0], "until": bench.UNTIL_POINTS[2], "limit": 5},
        {bench.ENTITY_KEY: bench.ROOMS[0], bench.FLOOR_KEY: bench.STAGES[0], "until": "1900000000", "limit": 5},
        {bench.ENTITY_KEY: bench.ROOMS[0], bench.FLOOR_KEY: bench.STAGES[0], "limit": 5},
        {bench.ENTITY_KEY: bench.ROOMS[0], bench.FLOOR_KEY: bench.STAGES[0], "until": bench.UNTIL_POINTS[2], "limit": 5, "extra": 1},
        "not a condition",
    ]
    for spec in bad_specs:
        answer = pipeline.search(state, spec)
        assert answer["ok"] is False and answer["reason"]
    assert pipeline.text(state) == text_before
    assert index.serialize(state["index"]) == bytes_before
    assert pipeline.summarize(state) == report_before
    assert state["meter"].ops == meter_before


def test_export_roundtrip_and_twenty_replays(main_batch):
    lines, reference, state = main_batch
    data = index.serialize(state["index"])
    assert len(data) <= bench.INDEX_BYTES_MAX
    restored = index.deserialize(data)
    assert index.serialize(restored) == data
    shelf = cache_mod.Cache(4)
    for spec in bench.make_specs(20261212, 20):
        assert query.run(restored, shelf, spec) == bench.reference_hits(reference, spec)


def test_duplicate_batches_byte_and_text_identical():
    lines = bench.make_lines(1300 + 23, 200)
    specs = bench.make_specs(1300 + 24, 16)
    first = pipeline.build(lines, capacity=8)
    second = pipeline.build(lines, capacity=8)
    for spec in specs:
        pipeline.search(first, spec)
        pipeline.search(second, spec)
    assert index.serialize(first["index"]) == index.serialize(second["index"])
    assert pipeline.text(first) == pipeline.text(second)


def test_warm_replay_is_free_at_capacity_group(main_batch):
    lines, reference, _ = main_batch
    warm = [
        {bench.ENTITY_KEY: bench.ROOMS[i % 3], bench.FLOOR_KEY: bench.STAGES[i % 4],
         "until": bench.UNTIL_POINTS[1], "limit": 5}
        for i in range(8)
    ]
    state = pipeline.build(lines, capacity=8)
    before = state["meter"].ops
    first = [pipeline.search(state, spec)["hits"] for spec in warm]
    cold_cost = state["meter"].ops - before
    before = state["meter"].ops
    second = [pipeline.search(state, spec)["hits"] for spec in warm]
    warm_cost = state["meter"].ops - before
    assert warm_cost == 0
    assert first == second
    assert all(rows == bench.reference_hits(reference, spec) for rows, spec in zip(first, warm))
    assert warm_cost / cold_cost <= bench.WARM_RATIO_MAX
