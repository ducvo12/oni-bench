"""Menu access and bounded waits for the offline colony."""

from typing import TYPE_CHECKING

from .contract import CYCLE, Call, Reply

if TYPE_CHECKING:
    from .environment import Colony

_TERRAINS = ("rock", "air", "ladder", "pod", "outhouse", "cot")
_MENUS = {
    "world": ("report", "inspect", "pan", "advance", "batch", "native_frame", "wait"),
    "resources": ("search", "pin"),
    "priorities": ("priority", "priorities"),
}


def _error(reason: str) -> Reply:
    return {"ok": False, "error": reason}


class Controls:
    def __init__(self):
        self.menu = "world"
        self.pins: list[str] = []

    def handle(self, env: "Colony", call: Call) -> Reply | None:
        tool = call.get("tool")
        keys = call.keys()
        if tool == "menu":
            name = call.get("name")
            if keys != {"tool", "name"} or not isinstance(name, str) or name not in _MENUS:
                return _error("invalid")
            self.menu = name
            return {"ok": True}

        if tool not in _MENUS[self.menu]:
            if any(tool in tools for tools in _MENUS.values()):
                return _error("unavailable")
            return _error("invalid")

        if tool == "search":
            if keys != {"tool", "query"} or not isinstance(call["query"], str):
                return _error("invalid")
            query = call["query"].casefold()
            return {"ok": True, "data": {name: units for name, units in env._stock.items()
                                         if query in name.casefold()}}

        if tool == "pin":
            name = call.get("name")
            if (keys != {"tool", "name", "enabled"} or not isinstance(name, str)
                    or name not in env._stock or type(call["enabled"]) is not bool):
                return _error("invalid")
            if call["enabled"] and name not in self.pins:
                self.pins.append(name)
            elif not call["enabled"] and name in self.pins:
                self.pins.remove(name)
            return {"ok": True}

        if tool == "priorities":
            if keys != {"tool"}:
                return _error("invalid")
            return {"ok": True, "data": [
                {"x": x, "y": y, "value": value}
                for (x, y), value in env._priorities.items()
                if not env._visibility_error((x, y))
            ]}

        if tool not in ("priority", "wait"):
            return None
        if type(call.get("x")) is not int or type(call.get("y")) is not int:
            return _error("invalid")
        point = call["x"], call["y"]
        if tool == "priority":
            value = call.get("value")
            if keys != {"tool", "x", "y", "value"} or type(value) is not int or not 1 <= value <= 9:
                return _error("invalid")
            error = env._visibility_error(point)
            if error:
                return _error(error)
            if point not in env._priorities:
                return _error("invalid")
            env._priorities[point] = value
            return {"ok": True}

        timeout = call.get("timeout")
        if (keys != {"tool", "x", "y", "terrain", "timeout"}
                or call["terrain"] not in _TERRAINS or type(timeout) is not int or timeout < 1):
            return _error("invalid")
        if timeout > CYCLE - env._time:
            return _error("limit")
        error = env._visibility_error(point)
        if error:
            return _error(error)
        elapsed = 0
        while env._cell(point)["terrain"] != call["terrain"]:
            if elapsed == timeout:
                return {"ok": True, "data": {"reason": "timeout", "elapsed": elapsed}}
            env._advance(1)
            elapsed += 1
        return {"ok": True, "data": {"reason": "matched", "elapsed": elapsed}}
