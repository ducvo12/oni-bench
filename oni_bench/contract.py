"""Wire format for the offline pilot. All coordinates are absolute, y grows down."""

from typing import Any, TypedDict

SCHEMA = "oni-bench/2"
CYCLE = 600
MAX_CALLS = 32
Call = dict[str, Any]
Reply = dict[str, Any]


class Cell(TypedDict):
    x: int
    y: int
    terrain: str  # fog, rock, air, ladder, pod, outhouse, cot
    order: str | None  # dig or pending structure name, never an order in fog
    dupe: str | None  # visible name, never a name in fog


class View(TypedDict):
    time: int
    revision: int
    paused: bool
    menu: str
    pins: dict[str, int]
    cells: list[Cell]  # current viewport only, row-major


class Step(TypedDict):
    call: Call
    reply: Reply
    view: View  # after the call


class _FixtureMetadata(TypedDict, total=False):
    challenge: str


class Trace(_FixtureMetadata):
    schema: str
    initial: View
    steps: list[Step]
    stop: str
    usage: dict[str, int | None]


INITIAL_STOCK = {"sandstone": 3, "lumber": 3}
COST = {"ladder": ("sandstone", 1), "outhouse": ("sandstone", 2), "cot": ("lumber", 1)}
