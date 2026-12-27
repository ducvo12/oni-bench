"""Operator-only validation and review. Nothing here is a participant tool."""
import base64
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess

from .scene import A, B, C, INS, Scene, load_bundle, require
from .starter_questions import draft

HERE = Path(__file__).parent
RATINGS = ("Pending", "Both", "A only", "B only", "Neither", "Uncertain")


def demo(folder):
    subprocess.run(["node", str(HERE / "demo.mjs"), str(folder)], check=True)


def validate_images(snapshot, pitch, synthetic, data):
    images = [base64.b64encode(data[k]).decode() for k in (A, B)]
    task = dict(snapshot=snapshot, pitch=pitch, synthetic=synthetic, images=images)
    p = subprocess.run(["node", str(HERE / "check.mjs")], capture_output=True,
                       input=json.dumps(task, allow_nan=False).encode(), timeout=30)
    require(p.returncode == 0, p.stderr.decode(errors="replace")[:240] or "Image check failed")
    for k, png in zip((A, B), json.loads(p.stdout), strict=True):
        data[k] = base64.b64decode(png)


def check_live(truth, stats, w, h, pitch):
    require((w, h) == (47, 25) and pitch <= 29, "Expected the live 47 × 25 crop")
    require(type(truth["left"]) is int and type(truth["topExclusive"]) is int and
            math.isfinite(truth["timeSeconds"]) and truth["timeSeconds"] >= 0,
            "Missing crop or clock evidence")
    first, last = stats["nativeFrame"], stats["filteredFrame"]
    require(type(first) is int and type(last) is int and 0 <= first < last,
            "Invalid frame order")
    sw, sh = stats["screen"]
    x, y, pw, ph = stats["nativeRectBottomLeft"]
    require(0 <= x and 0 <= y and pw >= w * 8 and ph >= h * 8 and
            x + pw <= sw + .001 and y + ph <= sh + .001 and
            abs(pw/w - ph/h) < .01, "Native crop or scale inconsistent")
    warnings = [f"{k} = {stats[k]}" for k in
                ("unreadable", "unreadablePipes", "readingFailures", "missingObjects")
                if stats.get(k)]
    if stats.get("tilesExpected") != stats.get("tilesSubmitted"):
        warnings.append("Tile counts differ")
    if last != first + 1:
        warnings.append(f"Frames {first} → {last}. Check for movement")
    return warnings


def check_facts(snapshot, inspection):
    w = snapshot["width"]
    require(set(inspection) == {"cells", "entities"}, "Extra inspection fields")
    for c in snapshot["cells"]:
        row = inspection["cells"][c["y"] * w + c["x"]]
        require((row is None) == (not c["visible"]), "Snapshot fog disagrees with tools")
        if row is not None:
            require(all(row[k] == c[k] for k in ("element", "phase")), "Terrain differs")
            require(isinstance(row["reading"], str) and
                    (row["lux"] is None or type(row["lux"]) is int), "Invalid tile reading")

    def identity(e, raw):
        coords = [(p["x"], p["y"]) if raw else tuple(p) for p in e["cells"]]
        if not raw:
            require(all(isinstance(e[k], str) for k in ("reading", "transport", "badge") if k in e),
                    "Invalid object reading")
            require(all(type(p[0]) is int and type(p[1]) is int and isinstance(p[3], str)
                        for p in e.get("ports", [])), "Invalid port")
        return e["kind"], e["id"], tuple(sorted(coords)), json.dumps(e.get("utility"), sort_keys=True)

    require(Counter(identity(e, True) for e in snapshot["entities"]) ==
            Counter(identity(e, False) for e in inspection["entities"]), "Footprints or links differ")


class Capture:
    def __init__(self, path):
        self.path = Path(path)
        meta, data = load_bundle(path)
        self.meta = meta
        self.fingerprint = hashlib.sha256(json.dumps(meta, sort_keys=True).encode()).hexdigest()
        self.w, self.h, self.pitch = meta["width"], meta["height"], meta["pitch"]
        self.scene_id, self.synthetic = meta["sceneId"], meta["synthetic"]
        require(re.fullmatch("[a-f0-9]{32}", self.scene_id), "Invalid scene ID")
        truth = data.pop("GroundTruth.json")
        self.stats = data.pop("Performance.json")
        snap = truth["snapshot"]
        self.cycle = snap["cycle"]
        require((snap["width"], snap["height"]) == (self.w, self.h), "Snapshot grid differs")
        self.warnings = []
        if not self.synthetic:
            self.warnings = check_live(truth, self.stats, self.w, self.h, self.pitch)
        if not self.synthetic or "observations" in truth:
            require(truth["observations"] == data[INS], "Private observations differ")
        validate_images(snap, self.pitch, self.synthetic, data)
        self.scene = Scene(self.w, self.h, self.synthetic, data)
        self.scene.scene_id = self.scene_id
        self.images = [data[A], data[B]]
        self.compact = data[C]
        check_facts(snap, data[INS])
        self.questions = draft(self.scene)
        self.ratings = {q["id"]: "Pending" for q in self.questions}
        self.aligned = False
        self.clean = False

    def approved(self):
        require(self.aligned and self.clean, "Confirm alignment and clean views first")
        chosen = [q for q in self.questions if self.ratings[q["id"]] == "Both"]
        require(chosen, "Mark at least one verified question Both")
        return chosen
