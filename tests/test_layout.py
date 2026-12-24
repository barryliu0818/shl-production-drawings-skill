import sys
import unittest
from pathlib import Path
import ezdxf

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from layout_check import check, chain, overlap


class Layout(unittest.TestCase):
    def setUp(self):
        self.doc = ezdxf.new('R2018', setup=True, units=4)
        self.m = self.doc.modelspace()
        self.doc.layers.add("Leader")
        self.zone = dict(name='table', rect=[0, 0, 10, 10], layers=['Leader'])
        d = self.m.add_linear_dim(base=(0, 25),p1=(0, 18),p2=(20, 18),text='(7)<>')
        d['dimlfac'] = .5
        d.render()

    def test_factor_and_missing_item(self):
        self.assertFalse(check(self.doc, {'dimensions':[(r'\(7\)',10)]}))
        self.assertTrue(check(self.doc, {'dimensions':[(r'\(8\)',10)]}))
        self.assertTrue(check(self.doc, {'dimensions':[(r'\(7\)',20)]}))

    def test_leader_avoids_title(self):
        self.m.add_lwpolyline([(3,12),(12,12),(12,3)],dxfattribs={'layer':'Leader'})
        self.assertFalse(check(self.doc, {'reserved':[self.zone]}))
        self.m.add_line((3,12),(3,2),dxfattribs={'layer':'Leader'})
        self.assertTrue(check(self.doc, {'reserved':[self.zone]}))

    def test_chain_and_text(self):
        self.assertTrue(chain([1.2, 2.3], 3.5))
        self.assertFalse(chain([1.2, 2.3], 3.7))
        self.assertFalse(overlap([0,0,3,2], [3,0,4,2]))
        self.assertTrue(overlap([0,0,3,2], [3,0,4,2], .2))

    def test_missing_native_dimension(self):
        self.assertTrue(check(ezdxf.new(units=4),{}))
