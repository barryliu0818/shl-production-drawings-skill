import unittest
from pathlib import Path
import sys
import ezdxf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from audit_dimensions import audit


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.doc = ezdxf.new("R2018", setup=True, units=4)
        self.m = self.doc.modelspace()
        d = self.m.add_linear_dim(base=(0, 8), p1=(0, 0), p2=(64, 0), text="A <>")
        d.update({"dimlfac": .5, "dimtol": 1, "dimtm": .15, "dimtp": .05})
        d.render()
        self.d = d.dimension
        self.row = dict(match="^A ", value=32, lower=-.15, upper=.05)

    def test_signed_limits(self):
        self.assertEqual(audit(self.doc, [self.row]), [])
        self.assertTrue(audit(self.doc, [dict(self.row, lower=-.05)]))
        self.assertTrue(audit(self.doc, [dict(self.row, value=64)]))

    def test_override_and_duplicate(self):
        self.d.dxf.text = "A 32"
        self.assertTrue(audit(self.doc, [self.row]))
        self.m.add_linear_dim(base=(0, 7), p1=(0, 0), p2=(32, 0), text="A <>")
        self.assertEqual(audit(self.doc, [self.row])[0][-1], 2)

    def test_input(self):
        with self.assertRaises(ValueError):
            audit(self.doc, [])
        self.doc.units = 1
        with self.assertRaises(ValueError):
            audit(self.doc, [self.row])
