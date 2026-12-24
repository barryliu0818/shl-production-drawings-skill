import json
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from profiles import dashed, lobes, thread, tip_station
from draw import build


class TestProfiles(unittest.TestCase):
    def test_tip_and_pitch(self):
        end, total = tip_station(11, 37, 5)
        self.assertEqual((end, total), (43, 48))
        rows, lines = thread(17, end, 0, 6, 2, 1)
        self.assertEqual(len(lines), 26)
        self.assertEqual(rows[1][-1][0], end)
        self.assertEqual([x for x, y in rows[1] if y == 6], list(range(18, 43, 2)))
        self.assertTrue(all(17 <= x <= end for line in lines for x, y in line))

    def test_invalid(self):
        with self.assertRaises(ValueError):
            tip_station(0, 2, 3)
        with self.assertRaises(ValueError):
            thread(0, 24, 0, 5, 0, 1)
        with self.assertRaises(ValueError):
            lobes(1, 2, 3)

    def test_dashes(self):
        seg = dashed((15, 9), (6, 2))
        self.assertEqual(seg[0][0], (15, 9))
        self.assertLess(math.dist(seg[-1][-1], (6, 2)), 1e-8)
        self.assertGreater(len(seg), 1)

    def test_lobes_are_tangent(self):
        arcs = lobes(4.2, 3.1, 0.8)
        self.assertEqual(len(arcs), 12)
        def point(arc, side):
            x, y, r, start, end = arc
            t = math.radians((start, end)[side])
            return x+r*math.cos(t), y+r*math.sin(t)
        for k, arc in enumerate(arcs):
            following = arcs[(k+1) % len(arcs)]
            self.assertAlmostEqual(math.dist(arc[:2], following[:2]), arc[2]+following[2])
            self.assertLess(math.dist(point(arc, 1-k%2), point(following, 1-k%2)), 1e-8)

    def test_example(self):
        data = json.loads((ROOT/"tests/profiles.json").read_text(encoding="utf-8-sig"))
        doc = build(data)
        self.assertFalse(doc.audit().errors)
        self.assertTrue(all("初稿" in t.dxf.text for t in doc.modelspace().query("TEXT")))
        self.assertEqual(len(doc.modelspace().query("ARC")), 12)
        self.assertEqual(len(doc.modelspace().query("DIMENSION")), 9)
        data["views"][1]["thread"]["start"] = 0
        with self.assertRaises(ValueError):
            build(data)

    def test_simplify(self):
        try:
            from simplify import simplify, pending
        except ModuleNotFoundError as e:
            if e.name == "opencc":
                self.skipTest("Optional OpenCC missing")
            raise
        import ezdxf
        doc = ezdxf.new()
        layer = "\u5716\u5c64"
        doc.layers.add(layer)
        note = doc.modelspace().add_mtext("\u7dda\u5f91", dxfattribs={"layer": layer})
        simplify(doc)
        self.assertEqual((note.dxf.layer, note.text), ("图层", "线径"))
        self.assertFalse(pending(doc))


if __name__ == "__main__":
    unittest.main()
