"""Deterministic, paused synthetic fixture for the offline pilot."""

from .contract import COST, CYCLE, INITIAL_STOCK, Call, Cell, Reply, View
from .controls import Controls

Point = tuple[int, int]
_WIDTH, _HEIGHT = 10, 6
_MAP_WIDTH, _MAP_HEIGHT = 20, 10
_FOG = {(9, 0), (18, 1), (19, 1), (19, 2)}
_DUPES = {(2, 2): "Gossmann", (6, 3): "Camille", (8, 3): "Ren"}
_WORK_SECONDS = 10


def _error(reason: str) -> Reply:
    return {"ok": False, "error": reason}


def _coordinates(data: dict) -> bool:
    return type(data.get("x")) is int and type(data.get("y")) is int


VARIANTS = {"A": "east-bunkhouse", "B": "east-bunkhouse-b"}


def fixture(challenge: str) -> "Colony":
    if challenge == VARIANTS["A"]:
        env = Colony()
    elif challenge == VARIANTS["B"]:
        env = Colony({(13, 4): "rock"})
    else:
        raise ValueError("unknown challenge")
    env.challenge = challenge
    return env


class Colony:
    challenge: str | None = None

    def __init__(self, overrides: dict[Point, str] | None = None):
        self._initial = {(x, y): "air" for x in range(2, 9) for y in range(1, 4)}
        self._initial.update({(x, y): "air" for x in range(13, 18) for y in range(2, 5)})
        self._initial.update({(1, 3): "ladder", (6, 3): "pod"})
        self._initial.update(overrides or {})
        self.reset()

    def reset(self) -> View:
        self._left = self._top = self._time = self._revision = 0
        self._terrain = self._initial.copy()
        # Insertion order gives FIFO work and direct cancellation by cell.
        self._queue: dict[Point, tuple[str, int]] = {}
        self._priorities: dict[Point, int] = {}
        self._stock = INITIAL_STOCK.copy()
        self.finished: dict[Point, int] = {}
        self._controls = Controls()
        return self.view()

    def built(self, building: str) -> dict[Point, int]:
        """Grader only. Completion times of new structures of the given kind."""
        return {p: t for p, t in self.finished.items() if self._terrain[p] == building}

    def _visibility_error(self, point: Point) -> str | None:
        x, y = point
        if not (0 <= x - self._left < _WIDTH and 0 <= y - self._top < _HEIGHT):
            return "offscreen"
        return "fog" if point in _FOG else None

    def _cell(self, point: Point) -> Cell:
        x, y = point
        if point in _FOG:
            return Cell(x=x, y=y, terrain="fog", order=None, dupe=None)
        return Cell(x=x, y=y, terrain=self._terrain.get(point, "rock"),
                    order=self._queue[point][0] if point in self._queue else None,
                    dupe=_DUPES.get(point))

    def view(self) -> View:
        cells = [self._cell((x, y))
                 for y in range(self._top, self._top + _HEIGHT)
                 for x in range(self._left, self._left + _WIDTH)]
        return View(time=self._time, revision=self._revision, paused=True, cells=cells,
                    menu=self._controls.menu,
                    pins={k: self._stock[k] for k in self._controls.pins})

    def call(self, call: Call) -> Reply:
        if not isinstance(call, dict):
            return _error("invalid")
        tool = call.get("tool")
        reply = self._controls.handle(self, call)
        if reply is not None:
            if reply["ok"] and tool in ("wait", "priority"):
                self._revision += 1
            return reply
        keys = call.keys()
        if tool == "native_frame" and keys == {"tool"}:
            return _error("unavailable")
        if tool == "report" and keys == {"tool"}:
            return {"ok": True, "data": {"time": self._time, "roster": list(_DUPES.values())}}
        if tool == "inspect" and keys == {"tool", "x", "y"} and _coordinates(call):
            point = call["x"], call["y"]
            error = self._visibility_error(point)
            return _error(error) if error else {"ok": True, "data": self._cell(point)}
        result: Reply = {"ok": True}
        if tool == "pan" and keys == {"tool", "dx", "dy"}:
            if type(call["dx"]) is not int or type(call["dy"]) is not int:
                return _error("invalid")
            left, top = self._left + call["dx"], self._top + call["dy"]
            if not (0 <= left <= _MAP_WIDTH - _WIDTH and 0 <= top <= _MAP_HEIGHT - _HEIGHT):
                return _error("invalid")
            self._left, self._top = left, top
        elif tool == "advance" and keys == {"tool", "seconds"}:
            seconds = call["seconds"]
            if type(seconds) is not int or seconds < 1:
                return _error("invalid")
            if self._time + seconds > CYCLE:
                return _error("limit")
            self._advance(seconds)
        elif tool == "batch" and keys == {"tool", "revision", "orders"}:
            result = self._batch(call)
            if not result["ok"]:
                return result
        else:
            return _error("invalid")
        self._revision += 1
        return result

    def _batch(self, call: Call) -> Reply:
        if type(call["revision"]) is not int:
            return _error("invalid")
        if call["revision"] != self._revision:
            return _error("stale")
        error = self._validate_batch(call["orders"])
        if error:
            return _error(error)
        result: Reply = {"ok": True}
        exhausted: list[str] = []
        for order in call["orders"]:
            material = self._apply(order)
            if material and material not in exhausted:
                exhausted.append(material)
        if exhausted:
            result["exhausted"] = exhausted
        return result

    def _validate_batch(self, orders: list) -> str | None:
        if not isinstance(orders, list) or not orders:
            return "invalid"
        if len(orders) > 64:
            return "limit"

        # Check the entire footprint before consulting terrain or existing work.
        for order in orders:
            if not isinstance(order, dict) or not _coordinates(order):
                return "invalid"
            error = self._visibility_error((order["x"], order["y"]))
            if error:
                return error

            op = order.get("op")
            if op == "build" and order.keys() == {"op", "x", "y", "building"}:
                if not isinstance(order["building"], str) or order["building"] not in COST:
                    return "invalid"
            elif op not in ("dig", "cancel") or order.keys() != {"op", "x", "y"}:
                return "invalid"
        return None

    def _apply(self, order: dict) -> str | None:
        """Apply one validated order and return any material shortage."""
        point = order["x"], order["y"]
        if order["op"] == "cancel":
            if point in self._queue:
                action, _ = self._queue.pop(point)
                del self._priorities[point]
                if action in COST:
                    material, units = COST[action]
                    self._stock[material] += units
            return None

        required = "rock" if order["op"] == "dig" else "air"
        if point in self._queue or point in _DUPES or self._terrain.get(point, "rock") != required:
            return None
        action = order.get("building", "dig")
        if action in COST:
            material, units = COST[action]
            if self._stock[material] < units:
                return material
            self._stock[material] -= units
        self._queue[point] = action, _WORK_SECONDS
        self._priorities[point] = 5
        return None

    def _advance(self, seconds: int) -> None:
        self._time += seconds
        while seconds and self._queue:
            point = max(self._queue, key=self._priorities.__getitem__)
            action, remaining = self._queue[point]
            if seconds < remaining:
                self._queue[point] = action, remaining - seconds
                break
            seconds -= remaining
            del self._queue[point]
            del self._priorities[point]
            if action == "dig":
                self._terrain[point] = "air"
            else:
                self._terrain[point] = action
                self.finished[point] = self._time - seconds
