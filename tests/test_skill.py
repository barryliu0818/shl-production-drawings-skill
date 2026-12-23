import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from draw import build
from dwg import inspect, verify
from limits import compare
from trace import gaps


class TestDrawing(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((ROOT / "tests/example.json").read_text(encoding="utf-8-sig"))

    def test_model(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "part.dxf"
            build(self.data).saveas(path)
            self.assertEqual(sorted(d[2] for d in inspect(path)["dimensions"]), [6, 7, 16, 16, 36, 37])

    def test_changes(self):
        with TemporaryDirectory() as tmp:
            original, changed, bad = [Path(tmp)/s for s in ("a.dxf", "b.dxf", "b.dwg")]
            build(self.data).saveas(original)
            self.data["views"][0]["segments"][0][0] += 1
            build(self.data).saveas(changed)
            self.assertNotEqual(inspect(original)["dimensions"], inspect(changed)["dimensions"])
            bad.write_bytes(b"invalid")
            with self.assertRaisesRegex(ValueError, "AC1032"):
                verify(original, bad, changed)

    def test_invalid_socket(self):
        self.data["views"][0]["socket_af"] = 20
        with self.assertRaises(ValueError):
            build(self.data)

    def test_negative(self):
        self.data["views"][0]["segments"][0][0] = -4
        with self.assertRaises(ValueError):
            build(self.data)

    def test_limits(self):
        for inp, expected in [("12 -.1 .1 12 -.1 .1", "equal"), ("12 -.1 .1 12 -.06 .04", "inside"),
                              ("12 -.1 .1 12 0 .15", "exceeds"), ("12 -.1 .1 15 -.1 .1", "disjoint")]:
            self.assertEqual(compare(*inp.split())["status"], expected)
        with self.assertRaises(ValueError):
            compare(*"10 .3 .2 10 .1 .2".split())

    def test_trace(self):
        row = {k:"sample" for k in "part revision item source phase requirement operation method frequency record reaction".split()}
        row.update(status="checked", special=False, changed=False)
        self.assertFalse(list(gaps([row])))
        row.update(special=True, changed=True, approval="待核")
        self.assertEqual(set(next(gaps([row]))["missing"]),
                         {"approval","verification","change_id","symbol","pfmea","control_plan"})
        row.update(special=False, changed=False, status="conflict")
        self.assertTrue(list(gaps([row])))


if __name__ == "__main__":
    unittest.main()
