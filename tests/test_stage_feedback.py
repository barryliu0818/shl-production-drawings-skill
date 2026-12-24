import unittest,sys
from pathlib import Path
import ezdxf
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from skill_feedback import features

class StageFeedback(unittest.TestCase):
    def setUp(self):
        self.doc=ezdxf.new("R2018",units=4)
        self.m=self.doc.modelspace()

    def test_bent_leader_change(self):
        a=self.m.add_lwpolyline([(0,0),(3,5),(8,5)],dxfattribs={"layer":"引线"})
        old=features(self.m)
        a.translate(2,0,0)
        new=features(self.m)
        self.assertNotEqual(old["leader"],new["leader"])
        self.assertEqual(old["geometry"],new["geometry"])

    def test_datum_moves_on_same_layer(self):
        a=self.m.add_text("A",dxfattribs={"layer":"形位公差"})
        old=features(self.m)
        a.dxf.insert=(8,4,0)
        self.assertNotEqual(old["leader"],features(self.m)["leader"])

    def test_thread_callout(self):
        a=self.m.add_text("M4×0.5")
        old=features(self.m)
        a.dxf.text="M4×0.7"
        self.assertNotEqual(old["thread"],features(self.m)["thread"])

    def test_not_every_thin_line_is_thread(self):
        a=self.m.add_line((1,1),(3,3),dxfattribs={"layer":"细实线"})
        old=features(self.m)
        a.dxf.end=(8,4)
        self.assertEqual(old["thread"],features(self.m)["thread"])
        self.assertNotEqual(old["geometry"],features(self.m)["geometry"])

    def test_outline_unchanged_when_note_arrow_added(self):
        old=features(self.m)
        self.m.add_solid([(1,0),(0,1),(0,-1)],dxfattribs={"layer":"CALLOUT"})
        self.assertEqual(old["geometry"],features(self.m)["geometry"])
        self.assertNotEqual(old["leader"],features(self.m)["leader"])

