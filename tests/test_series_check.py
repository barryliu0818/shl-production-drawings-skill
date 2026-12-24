import sys
import unittest
from pathlib import Path
import ezdxf
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from series_check import check

class SeriesChecks(unittest.TestCase):
    def setUp(self):
        self.doc = ezdxf.new("R2018", setup=True, units=4)
        self.m = self.doc.modelspace()
        self.m.add_text("DEMO-A")
        self.row = dict(key="a",match=r"^A ",value=4,limits=[4.02,4.08])
        self.plan = dict(measures=[self.row],cells=["DEMO-A"])
        self.dim = self.add("A <>", 8, .5)

    def add(self, text, length, factor=1):
        dim = self.m.add_linear_dim(base=(0,5),p1=(0,0),p2=(length,0),text=text)
        for k,v in dict(dimlfac=factor,dimtol=1,dimtp=.08,dimtm=-.02).items():
            dim[k]=v
        dim.commit()
        return dim.dimension

    def test_two_positive_deviations(self):
        self.assertFalse(check(self.doc,self.plan))
        self.row["limits"][0] = 3.98
        self.assertTrue(check(self.doc,self.plan))

    def test_duplicate_dimensions(self):
        self.add("A <>",4)
        self.assertTrue(check(self.doc,self.plan))
        self.row["count"] = 2
        self.assertFalse(check(self.doc,self.plan))

    def test_corner(self):
        self.row["corner_min"] = 4.61
        self.assertFalse(check(self.doc,self.plan))
        self.row["corner_min"] = 4.63
        self.assertTrue(check(self.doc,self.plan))

    def test_bad_cell(self):
        self.plan["cells"]=["DEMO-B"]
        self.assertTrue(check(self.doc,self.plan))

    def test_chain(self):
        self.add("B <>",3)
        self.plan["measures"].append(dict(key="b",match="^B ",value=3))
        self.plan["equations"]=[dict(terms={"a":1,"b":-1},result=1)]
        self.assertFalse(check(self.doc,self.plan))
        self.plan["equations"][0]["result"]=7
        self.assertTrue(check(self.doc,self.plan))

    def test_fixed(self):
        self.dim.dxf.text="A 4"
        self.assertTrue(check(self.doc,self.plan))

    def test_column_order(self):
        self.m.add_text("DEMO-B",dxfattribs={"insert":(0,6)})
        self.plan["columns"]=[dict(rect=[-1,-1,1,7],rows=["DEMO-B","DEMO-A"])]
        self.assertFalse(check(self.doc,self.plan))
        self.plan["columns"][0]["rows"].reverse()
        self.assertTrue(check(self.doc,self.plan))

    def test_invalid(self):
        self.row["value"]=float("nan")
        with self.assertRaises(ValueError):
            check(self.doc,self.plan)
