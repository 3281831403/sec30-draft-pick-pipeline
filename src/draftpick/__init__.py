"""Draft pick ledger pipeline.

Stages exchange plain dicts, and the shapes below are the contract; they do not
move between versions:

    Record = {"id": int, "at": int, "room": str, "hero": str, "stage": str, "note": str}
    Hit    = {"id": int, "at": int, "room": str, "hero": str, "stage": str}
    Spec   = {"room": str, "min_stage": str, "until": int, "limit": int}

Stage names run ban_first, pick_first, ban_second, pick_final, and a floor names
one of them: an action at that stage or a later one is eligible.  A condition
limit stops at 40, and an action time must sit inside [1600000000, 1900000000].

Work is counted in abstract units: a stage charges for every item it examines.
A caller may hand in a meter; otherwise the stage charges a throw-away one, so
nothing depends on module level state and a replay costs the same every time.
"""

__all__ = ["Meter", "__version__"]

__version__ = "draft-1"
VERSION = "draft-1"

STAGES = ("ban_first", "pick_first", "ban_second", "pick_final")
RANK = {name: position for position, name in enumerate(STAGES)}
ENTITY_KEY = "room"
STAGE_KEY = "stage"
FLOOR_KEY = "min_stage"
LIMIT_MAX = 40
POSITIONAL = ("id", "at", "room", "hero", "stage")


class Meter:
    """Accumulates abstract work units."""

    __slots__ = ("ops",)

    def __init__(self):
        self.ops = 0

    def charge(self, units=1):
        units = int(units)
        if units > 0:
            self.ops += units

    def reset(self):
        self.ops = 0

    def __repr__(self):  # pragma: no cover - debugging aid
        return "Meter(ops=%d)" % self.ops
