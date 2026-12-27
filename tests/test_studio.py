"""No display, actual provider, game, capture, or network needed."""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from perception.studio.capture import Capture, demo
from perception.studio.runner import ARMS
from perception.studio.scene import A, B, C, D, INS, Scene
from perception.studio.trials import Script, compare, metrics, run_trial, save

TRUTH = "GroundTruth.json"
PERF = "Performance.json"
MANIFEST = "Manifest.json"


class StudioTests(TestCase):
    @classmethod
    def setUpClass(cls):
        with TemporaryDirectory() as path:
            demo(path)
            cls.original = {p.name: p.read_bytes() for p in Path(path).iterdir()}

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        for name, data in self.original.items():
            (self.folder/name).write_bytes(data)

    def read(self, name):
        return json.loads((self.folder/name).read_bytes())

    def put(self, name, data):
        blob = data if isinstance(data, bytes) else json.dumps(data).encode()
        (self.folder/name).write_bytes(blob)
        if name != MANIFEST:
            meta = self.read(MANIFEST)
            meta["sha256"][name] = hashlib.sha256(blob).hexdigest()
            self.put(MANIFEST, meta)

    def approved(self):
        c = Capture(self.folder)
        c.aligned = c.clean = True
        c.ratings["element"] = "Both"
        c.ratings["liquid"] = "A only"
        return c

    def test_evidence_and_operator_gates(self):
        c = Capture(self.folder)
        self.assertEqual((c.w, c.h, c.pitch), (47, 25, 16))
        with self.assertRaisesRegex(ValueError, "alignment"):
            run_trial(c)
        c.aligned = c.clean = True
        with self.assertRaisesRegex(ValueError, "Mark"):
            run_trial(c)
        self.assertEqual(c.scene.call("inspect_tile", dict(x=0,y=0))["cell"], {"unknown":True})
        self.assertIn("error", c.scene.call("inspect_region", dict(x=3,y=1,width=6,height=1)))

    def test_all_hashes_and_references(self):
        for name, data in self.original.items():
            if name == MANIFEST:
                continue
            (self.folder/name).write_bytes(data+b" ")
            with self.assertRaisesRegex(ValueError, "file mismatch"):
                Capture(self.folder)
            (self.folder/name).write_bytes(data)
        self.put(D, dict(image=B, text=C))
        with self.assertRaisesRegex(ValueError, "hybrid"):
            Capture(self.folder)

    def test_projection_and_frames_with_synthetic_pixels(self):
        meta = self.read(MANIFEST)
        meta["synthetic"] = False
        self.put(MANIFEST, meta)
        self.put(TRUTH, dict(self.read(TRUTH), timeSeconds=2400, left=1, topExclusive=50))
        stats = dict(nativeFrame=80, filteredFrame=81, screen=[1440,900],
                     nativeRectBottomLeft=[12,10,940,500], missingObjects=2)
        self.put(PERF, stats)
        self.assertIn("missingObjects = 2", Capture(self.folder).warnings)
        for key, value in (("filteredFrame",80),("screen",[640,480]),
                           ("nativeRectBottomLeft",[10,10,939,500])):
            self.put(PERF, {**stats, key:value})
            with self.assertRaises(ValueError):
                Capture(self.folder)

    def test_fog_pixels_and_private_snapshot_must_agree(self):
        truth = self.read(TRUTH)
        truth["snapshot"]["cells"][4] = dict(x=4,y=0,visible=False)
        self.put(TRUTH, truth)
        with self.assertRaisesRegex(ValueError, "fog"):
            Capture(self.folder)
        self.put(TRUTH, self.original[TRUTH])
        truth = self.read(TRUTH)
        truth["snapshot"]["cells"][4]["element"] = "Dirt"
        self.put(TRUTH, truth)
        with self.assertRaisesRegex(ValueError, "Terrain"):
            Capture(self.folder)

    def test_metadata_and_compact_text_leak_boundaries(self):
        for change in (lambda text:text["legend"].update(Z="SECRET"),
                       lambda text:text["objects"].append(["building","SECRET",None,[]])):
            text = json.loads(self.original[C])
            change(text)
            self.put(C, text)
            with self.assertRaises(ValueError):
                Capture(self.folder)
        self.put(C, self.original[C])
        self.put(B, self.original[A])
        with self.assertRaisesRegex(ValueError, "Identical"):
            Capture(self.folder)

    def test_feature_in_v5_bundle(self):
        truth, inspection, text = self.read(TRUTH), self.read(INS), self.read(C)
        feature = dict(kind="feature", id="SetLocker", cells=[[9, 8], [9, 7]])
        inspection["entities"].append(feature)
        truth["observations"] = inspection
        points = [dict(x=x, y=y) for x,y in feature["cells"]]
        truth["snapshot"].update(version=5, entities=[dict(feature, cells=points)])
        text["objects"].append(["feature", "SetLocker", None, [feature["cells"]]])
        self.put(TRUTH, truth)
        self.put(INS, inspection)
        self.put(C, text)
        capture = Capture(self.folder)
        s = capture.scene
        for x,y in feature["cells"]:
            self.assertEqual(s.call("inspect_tile", dict(x=x,y=y))["entities"], [feature])
            self.assertFalse(s.call("inspect_building", dict(x=x,y=y))["entities"])
        self.assertEqual(s.call("inspect_region", dict(x=9,y=7,width=1,height=2))["entities"], [feature])
        self.assertEqual([a for a in "ABCDE" if "SetLocker" in s.initial(a)[0]], list("CDE"))
        self.assertEqual(next(q["answer"] for q in capture.questions if q["id"]=="feature"), "SetLocker")
        self.put(C, self.original[C])
        with self.assertRaisesRegex(ValueError, "structured footprints"):
            Capture(self.folder)
        self.put(C, text)
        feature["reading"] = "PRIVATE_CONTENTS"
        self.put(INS, inspection)
        self.put(TRUTH, truth)
        with self.assertRaisesRegex(ValueError, "feature"):
            Capture(self.folder)

    def test_v015_windows_demo_semantics(self):
        # Recorded C# demo layout. This checks the reader and generator independently of PNGs.
        from perception.studio.starter_questions import draft
        point = [1,1]
        def e(kind, name, *cells, **kw):
            return dict(kind=kind, id=name, cells=list(cells), **kw)
        critter = e("critter","SyntheticCritter",point)
        entities = [e("building","Machine",point,[1,0],badge="No power",ports=[[1,1,"liquid","Input"]]),
                    critter,critter,e("blueprint","Ladder",[0,1])]
        for x, links in [(1,"E"), (2,"W")]:
            entities.append(e("building","LiquidConduit",[x,1],utility=dict(network="liquid",connections=links)))
        text = dict(legend=dict(A="Oxygen",B="Dirt"), rows=["AAA?","AAAA","BBBB"],
                    objects=[["blueprint","Ladder",None,[[0,1]]],["building","Machine","No power",[[point,[1,0]]]],
                             ["critter","SyntheticCritter",None,[point,point]]])
        cells = [None if i==3 else dict(element="Oxygen" if i<8 else "Dirt",
                 phase="gas" if i<8 else "solid",reading="Sample",lux=0) for i in range(12)]
        scene = Scene(4,3,True,{A:b"a",B:b"b",C:text,INS:dict(cells=cells,entities=entities)})
        scene.scene_id = "demo"
        self.assertEqual({q["id"]:q["answer"] for q in draft(scene)},
                         dict(element="Oxygen",lux="0",building="Machine",footprint="2",
                              blueprint="Ladder",critter="2",links="E",status="No power"))

    def test_bound_fresh_sessions_and_private_outputs(self):
        c = self.approved()
        c.questions[0]["answer"] = "PRIVATE_KEY"
        starts = []
        start = Script.start
        def observe(script, *args):
            starts.append(args)
            return start(script, *args)
        with patch.object(Script,"start",observe), patch("socket.socket",side_effect=AssertionError):
            report = run_trial(c, repeats=2)
        self.assertEqual(len(starts),10)
        self.assertEqual(len(set(r["binding"] for r in report["sessions"])),10)
        for marker in ["PRIVATE_KEY","PRIVATE_DEMO",c.scene_id,c.fingerprint,str(self.folder),"liquid element ID"]:
            self.assertNotIn(marker,repr(starts))
        a,b,t,d,e = starts[:5]
        self.assertEqual(a[:3],b[:3])
        self.assertNotEqual(a[3],b[3])
        self.assertEqual(t[2],d[2])
        self.assertEqual(t[2],e[2])
        self.assertEqual((a[3],b[3],None),(d[3],e[3],t[3]))
        for args in starts:
            self.assertEqual((a[:2],a[-1]),(args[:2],args[-1]))
        self.assertTrue(all(r["correct"] is False for r in report["sessions"]))
        with TemporaryDirectory() as tmp:
            dest = save(report,tmp)
            self.assertEqual(json.loads((dest/"questions.json").read_bytes()), [c.questions[0]])
            self.assertEqual((dest/"report.json").stat().st_mode & 0o777,0o600)
            with self.assertRaises(FileExistsError):
                save(report,tmp)

    def test_missing_duplicate_swapped_and_reused_sessions(self):
        report = run_trial(self.approved())
        rows, cfg, key = report["sessions"], report["config"], report["questions"]
        self.assertEqual(report["summary"]["pairs"]["AB"]["both"],1)
        for corrupt in (rows[1:],rows+[rows[0]],[dict(rows[0],binding=rows[1]["binding"])]+rows[1:],
                        [dict(rows[0],expected="changed")]+rows[1:],
                        [dict(rows[0],answer="misfiled reply")]+rows[1:]):
            with self.assertRaises(ValueError):
                compare(cfg,key,corrupt)
        with self.assertRaises(ValueError):
            compare(dict(cfg,trial="another"),key,rows)

    def test_failures_and_usage_stay_in_denominator(self):
        c = self.approved()
        for mode,status in [("Empty reply","empty"),("Request error","error"),
                            ("Invalid reply","invalid"),("Abstain","answered")]:
            result = run_trial(c,mode=mode)
            for a in ARMS:
                score = result["summary"]["arms"][a]
                self.assertEqual((score["accuracy"],score["statuses"]),(0,{status:1}))
                self.assertIsNone(score["tokens_per_correct"])
        limited = run_trial(c,limit=0)["summary"]["arms"]["A"]
        self.assertEqual((limited["attempted_tools"],limited["tools"],limited["accuracy"]),(1,0,0))
        rows = run_trial(c)["sessions"][:1] + result["sessions"][:1]
        self.assertIsNone(metrics(rows)["tokens_per_correct"])
        for row in rows:
            for req in row["requests"]:
                req["usage"].update(input_tokens=10,output_tokens=4,reasoning_tokens=3,cache_read_input_tokens=6)
        # Two requests for a hit, one for a miss. Reasoning and cache reads are subsets.
        self.assertEqual(metrics(rows)["tokens_per_correct"],42)
        rows[-1]["requests"][0]["usage"]["input_tokens"] = None
        self.assertIsNone(metrics(rows)["tokens_per_correct"])
