"""Render only the local, already visibility-filtered snapshot."""

from .contract import Cell, View

_SYMBOL = {"rock": "#", "air": ".", "ladder": "H", "pod": "P", "cot": "C", "outhouse": "O"}


def _glyph(cell: Cell) -> str:
    if cell["terrain"] == "fog":
        return "?"
    order = cell["order"]
    if order:
        return "d" if order == "dig" else _SYMBOL[order].lower()
    return _SYMBOL[cell["terrain"]]


def render(view: View) -> str:
    """Each column uses one tile symbol and an optional duplicant initial."""
    lines = [f"time={view['time']} revision={view['revision']} paused={str(view['paused']).lower()} "
             f"menu={view['menu']}"]
    if view["pins"]:
        lines.append("Pinned  " + "  ".join(f"{k}={v}" for k, v in sorted(view["pins"].items())))
    rows: dict[int, list[str]] = {}
    labels = []
    columns = sorted({cell["x"] for cell in view["cells"]})
    for cell in view["cells"]:
        x, y = cell["x"], cell["y"]
        name = cell["dupe"] if cell["terrain"] != "fog" else None
        if name:
            labels.append(f"[{name[0]}] {name} ({x},{y})")
        rows.setdefault(y, []).append(f" {_glyph(cell)}{name[0] if name else ' '}")
    lines.append("y/x " + "".join(f"{x:>2} " for x in columns).rstrip())
    lines.extend(f"{y:>4}" + "".join(row).rstrip() for y, row in rows.items())
    lines.extend(labels)
    lines.append("# rock  . air  ? fog  H ladder  P pod  C cot  O outhouse  d dig  lowercase = planned")
    return "\n".join(lines)


def svg(view: View) -> str:
    """A single synthetic frame, using the same visible cells as the text grid."""
    from html import escape

    cells = view["cells"]
    left, top = cells[0]["x"], cells[0]["y"]
    colors = {"rock": "#66564e", "air": "#203c49", "fog": "#111722",
              "pod": "#7f5b9e", "ladder": "#925c38", "cot": "#18675d", "outhouse": "#854669"}
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 760 516" width="760" height="516">',
        f'<title>{escape(render(view))}</title>',
        '<rect width="760" height="516" fill="#101e29"/>',
        '<g fill="#e1edf1" font-family="monospace" font-size="14">',
        f'<text x="32" y="34" font-weight="bold">ONI BENCH  /  {escape(view["menu"]).upper()}</text>',
        f'<text x="728" y="34" text-anchor="end">PAUSED   {view["time"]}s   ·   rev {view["revision"]}</text>',
    ]
    for cell in cells:
        x, y = 50 + 68 * (cell["x"] - left), 80 + 56 * (cell["y"] - top)
        if cell["y"] == top:
            parts.append(f'<text x="{x+33}" y="68" text-anchor="middle">{cell["x"]}</text>')
        if cell["x"] == left:
            parts.append(f'<text x="28" y="{y+32}">{cell["y"]}</text>')
        kind = cell["terrain"]
        label = {"rock": "#", "fog": "?", "air": ""}.get(kind, kind)
        if cell["order"] and kind != "fog":
            label = "+" + cell["order"]
        parts.append(f'<rect x="{x}" y="{y}" width="66" height="54" rx="4" fill="{colors[kind]}"/>')
        name = cell["dupe"] if kind != "fog" else None
        ty = y + (19 if name else 31)
        parts.append(f'<text x="{x+33}" y="{ty}" font-size="11" text-anchor="middle">{escape(label)}</text>')
        if name:
            parts.append(f'<rect x="{x+2}" y="{y+25}" width="62" height="24" rx="7" fill="#ffd473"/>')
            parts.append(f'<text x="{x+33}" y="{y+41}" fill="#18222b" font-size="11" '
                         f'font-weight="bold" text-anchor="middle">{escape(name)}</text>')
    pins = "  ".join(f"{k}={v}" for k, v in sorted(view["pins"].items()))
    parts += [
        '<text x="50" y="454"># rock     ? fog     blank air     + queued work</text>',
        '<text x="50" y="484" fill="#ffd473">Gold labels mark visible duplicants</text>',
        f'<text x="710" y="484" fill="#aeead6" text-anchor="end">{escape(pins)}</text>',
        '</g></svg>',
    ]
    return "\n".join(parts)
